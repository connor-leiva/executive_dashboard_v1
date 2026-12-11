"""Stages picked by GoHighLevel id, a per-event scope, and a check that says what matched.

GoHighLevel renamed the funnel's stages to names with no event in them ("VIP: Call Booked"), so
every future event shares them. A typed stage name stopped matching the day it was renamed, and a
stage alone can no longer say which event an opportunity is for. So:

  - each step's stages are picked by id (a rename keeps the id); typed names stay as the
    fallback for rows synced before stage ids were stored;
  - an event can scope the funnel to its own people: an opportunity source set on the event,
    or the event's own tags. Off by default, so nothing changes until somebody turns it on;
  - the sync logs which settings matched which stage, and Settings warns on any that match
    nothing.

Every name, id, source, tag and email here is invented.
"""
import datetime as dt
import json
import uuid
from decimal import Decimal
from types import SimpleNamespace as NS

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete, select

from app.db import SessionLocal
from app.integrations import ghl
from app.main import app
from app.models import AdAccount, Business, ForumEvent, Integration, MetricRecord
from app.security import enc
from app.seed import seed
from app.services import sync as S
from app.services.forum_event_ads import clean_ads_settings, event_scope, scope_for
from app.services.forum_people import (
    STAGE_CHECK_KEY, build_people, check_settings, clean_forum_block, forum_funnel_config,
    make_scope, merge_scopes, stage_check_lines, stage_check_status, step_stage_hit, tags_in_scope,
)

START, END = dt.date(2026, 12, 1), dt.date(2026, 12, 7)
PIPE = "01.1 - Forum Main Sales Funnel"          # the default pipeline name already on main
OPT, BOOK, SEAT = "stgOptIn01", "stgBooked02", "stgSeat03"
PIPELINES = [{"id": "pipeMain", "name": PIPE, "stages": [
    {"id": OPT, "name": "VIP: Opt-In (Abandoned Cart)"},
    {"id": BOOK, "name": "VIP: Call Booked"},
    {"id": SEAT, "name": "VIP: Seat Confirmed"}]}]
SRC_A = "Springfield Guest Seat Opt-In"
SRC_B = "Shelbyville Guest Seat Opt-In"
PICKED = {"forum": {"seat_request_stage_ids": [OPT], "booked_stage_ids": [BOOK], "paid_stage_ids": [SEAT]}}


def _rec(kind, **kw):
    base = dict(kind=kind, name=None, email=None, external_id=uuid.uuid4().hex, status=None,
                amount=None, source="ghl", source_url=None, segment=None, occurred_on=None, meta={})
    base.update(kw)
    return NS(**base)


def _snap(contact, stage_id, stage, *, source=None, tags=None, changed="2026-12-03T15:00:00Z", name=None):
    """An open opportunity as the sync's snapshot stores it."""
    meta = {"contact_id": contact, "stage": stage, "stage_id": stage_id, "pipeline": PIPE,
            "last_stage_change_at": changed}
    if source:
        meta["opp_source"] = source
    if tags:
        meta["tags"] = list(tags)
    return _rec("recruiting", external_id=f"opp-{contact}-{stage_id}", name=name or f"Person {contact}",
                status="open", meta=meta)


def _src(**kw):
    out = {"events": [], "recruiting": [], "appts": [], "bookings": [], "payments": [], "guests": [],
           "users": {}}
    out.update(kw)
    return out


def _steps(people):
    return {p["name"]: set(p["steps"]) for p in people}


@pytest.fixture(scope="module", autouse=True)
async def _seeded():
    await seed()


# ── the settings ──────────────────────────────────────────────────────────────────────────
def test_stage_ids_are_settings_kept_exactly_and_empty_by_default():
    cfg = forum_funnel_config(None)
    assert cfg["seat_request_stage_ids"] == cfg["booked_stage_ids"] == cfg["paid_stage_ids"] == []
    block = clean_forum_block({"booked_stage_ids": [BOOK, " ", BOOK, "a1B2-c3_D4"]})
    assert block["booked_stage_ids"] == [BOOK, "a1B2-c3_D4"]           # case kept, blanks and repeats dropped
    assert block["booked_stages"] == cfg["booked_stages"]               # the typed fallback is untouched
    with pytest.raises(ValueError):
        clean_forum_block({"paid_stage_ids": ["not an id"]})
    # A save that names one step's ids keeps the others' picks.
    base = clean_forum_block({"seat_request_stage_ids": [OPT]})
    both = clean_forum_block({"booked_stage_ids": [BOOK]}, base)
    assert both["seat_request_stage_ids"] == [OPT] and both["booked_stage_ids"] == [BOOK]


# ── matching by id, names as the fallback ──────────────────────────────────────────────────
def test_a_renamed_stage_counts_once_it_is_picked():
    row = _snap("c1", BOOK, "VIP: Call Booked")
    # The typed name from before the rename matches nothing: this was the silent zero.
    assert step_stage_hit(row, forum_funnel_config(None), "booked") is False
    assert step_stage_hit(row, forum_funnel_config(PICKED), "booked") is True


def test_ids_win_for_rows_that_carry_one_and_names_cover_older_rows():
    cfg = forum_funnel_config({"forum": {"booked_stage_ids": [BOOK],
                                         "booked_stages": ["Dallas VIP: Call Booked"]}})
    older = _rec("forum_stage_event", meta={"to_stage": "Dallas VIP: Call Booked", "pipeline": PIPE})
    assert step_stage_hit(older, cfg, "booked") is True                 # no id stored: the name counts
    other = _rec("forum_stage_event", meta={"to_stage": "Dallas VIP: Call Booked", "to_stage_id": "stgElse",
                                            "pipeline": PIPE})
    assert step_stage_hit(other, cfg, "booked") is False                # an id that was not picked
    picked = _rec("forum_stage_event", meta={"to_stage": "Anything At All", "to_stage_id": BOOK})
    assert step_stage_hit(picked, cfg, "booked") is True
    # A step with nothing picked keeps the name rule exactly as before.
    old_opt = _rec("forum_stage_event", meta={"to_stage": "Dallas VIP: Opt-In (cart open)", "pipeline": PIPE})
    assert step_stage_hit(old_opt, cfg, "requests") is True


def test_every_step_counts_by_its_picked_stage():
    src = _src(
        events=[_rec("forum_stage_event", name="Avery Example", occurred_on=dt.date(2026, 12, 2), segment="vip",
                     meta={"opp_id": "opp-a", "contact_id": "c-a", "to_stage": "VIP: Opt-In (Abandoned Cart)",
                           "to_stage_id": OPT, "pipeline": PIPE})],
        recruiting=[_snap("c-a", BOOK, "VIP: Call Booked", name="Avery Example"),
                    _snap("c-b", SEAT, "VIP: Seat Confirmed", changed="2026-12-04T10:00:00Z", name="Blair Example")])
    picked = _steps(build_people(src, forum_funnel_config(PICKED), START, END, None))
    assert picked["Avery Example"] >= {"requests", "booked"}
    assert "paid" in picked["Blair Example"]
    # Without picks, the renamed booked and paid stages count nobody.
    plain = _steps(build_people(src, forum_funnel_config(None), START, END, None))
    assert "booked" not in plain.get("Avery Example", set())
    assert "paid" not in plain.get("Blair Example", set())


def test_a_confirmed_seat_reads_its_stage_id_after_a_rename():
    confirmed_id = sorted(S._SEAT_CONFIRMED_IDS)[0]       # the seat stage ids already on main
    seat = _rec("forum_stage_event", name="Casey Example", occurred_on=dt.date(2026, 12, 5),
                segment="vip_guest_seat",
                meta={"opp_id": "opp-c", "contact_id": "c-c", "to_stage": "VIP: Seat Confirmed",
                      "to_stage_id": confirmed_id})
    got = _steps(build_people(_src(events=[seat]), forum_funnel_config(None), START, END, None))
    assert "seats" in got["Casey Example"]
    no_id = _rec("forum_stage_event", name="Drew Example", occurred_on=dt.date(2026, 12, 5),
                 segment="vip_guest_seat",
                 meta={"opp_id": "opp-d", "contact_id": "c-d", "to_stage": "VIP: Seat Confirmed"})
    assert build_people(_src(events=[no_id]), forum_funnel_config(None), START, END, None) == []


# ── the scope ────────────────────────────────────────────────────────────────────────────
SCOPE = make_scope(sources=[SRC_A.upper()], guest_tags=["Springfield Guest"],
                   exact_tags=["springfield member"], events=["Springfield guest night"])


def _scoped_src():
    pay = lambda contact: _rec("payment", name="payment", status="succeeded", amount=997,  # noqa: E731
                               occurred_on=dt.date(2026, 12, 6), meta={"contact_id": contact,
                                                                       "charge_id": f"ch-{contact}"})
    return _src(
        recruiting=[
            _snap("c-in", OPT, "VIP: Opt-In (Abandoned Cart)", source=SRC_A, name="Inside Source"),
            _snap("c-out", BOOK, "VIP: Call Booked", source=SRC_B, name="Other Event"),
            _snap("c-tag", OPT, "VIP: Opt-In (Abandoned Cart)", source=SRC_B,
                  tags=["Springfield Guest Paid"], name="Tagged Guest"),
        ],
        bookings=[_rec("forum_booking", name="Other Event", status="confirmed",
                       occurred_on=dt.date(2026, 12, 3), meta={"contact_id": "c-out"})],
        payments=[pay("c-in"), pay("c-nobody")])


def test_without_a_scope_everyone_counts_as_before():
    names = _steps(build_people(_scoped_src(), forum_funnel_config(PICKED), START, END, None))
    assert {"Inside Source", "Other Event", "Tagged Guest"} <= set(names)


def test_a_scope_counts_only_the_events_opportunities_and_people():
    stats = {}
    got = _steps(build_people(_scoped_src(), forum_funnel_config(PICKED), START, END, None, stats=stats,
                              scope=SCOPE))
    assert got["Inside Source"] == {"requests", "paid"}      # its source, then its $997 payment
    assert "requests" in got["Tagged Guest"]                 # another source, but the event's tag
    assert "Other Event" not in got                          # another event's opportunity and its booking
    assert all("c-nobody" not in json.dumps(p) for p in got)
    assert stats["out_of_scope"] == 2                        # Other Event, and the payment nobody owns


def test_an_opportunity_from_another_event_does_not_count_for_this_one():
    src = _src(recruiting=[_snap("c-two", OPT, "VIP: Opt-In (Abandoned Cart)", source=SRC_A, name="Two Opps"),
                           _snap("c-two", BOOK, "VIP: Call Booked", source=SRC_B, name="Two Opps")])
    got = _steps(build_people(src, forum_funnel_config(PICKED), START, END, None, scope=SCOPE))
    assert got["Two Opps"] == {"requests"}                   # the booked stage is the other event's


def test_scopes_and_tags():
    assert make_scope() is None and merge_scopes([None, None]) is None
    a = make_scope(sources=[SRC_A], events=["A"])
    b = make_scope(sources=[SRC_B, SRC_A.lower()], guest_tags=["b guest"], events=["B"])
    both = merge_scopes([a, None, b])
    assert both["sources"] == [SRC_A.lower(), SRC_B.lower()] and both["events"] == ["A", "B"]
    assert tags_in_scope(["springfield guest paid"], SCOPE)               # guest tags: substring
    assert tags_in_scope(["Springfield Member"], SCOPE)                   # member tags: exact
    assert not tags_in_scope(["springfield member 2025"], SCOPE)
    assert not tags_in_scope([], SCOPE)


# ── the event's settings ─────────────────────────────────────────────────────────────────
def test_the_event_scope_is_off_by_default_and_built_from_the_event():
    ev = NS(name="Springfield guest night", ads_settings=None, guest_tags=["Springfield Guest"],
            member_tags=["springfield member"], paid_tags=None)
    assert event_scope(ev) is None
    ev.ads_settings = {"scope_to_event": True, "opportunity_sources": [SRC_A]}
    sc = event_scope(ev)
    assert sc["sources"] == [SRC_A.lower()] and sc["guest_tags"] == ["springfield guest"]
    assert "springfield member" in sc["exact_tags"] and "springfield guest paid" in sc["exact_tags"]
    assert sc["events"] == ["Springfield guest night"]
    # On, but nothing to scope by: everyone counts rather than nobody.
    bare = NS(name="Empty", ads_settings={"scope_to_event": True}, guest_tags=None, member_tags=None,
              paid_tags=None)
    assert event_scope(bare) is None


def test_the_scope_settings_are_validated():
    cfg = clean_ads_settings({"scope_to_event": True,
                              "opportunity_sources": f"  {SRC_A} \n{SRC_A.upper()}\n\n{SRC_B}"}, strict=True)
    assert cfg["scope_to_event"] is True and cfg["opportunity_sources"] == [SRC_A, SRC_B]
    for bad in ({"scope_to_event": "yes"}, {"opportunity_sources": ["x" * 121]},
                {"opportunity_sources": {"a": 1}}):
        with pytest.raises(ValueError):
            clean_ads_settings(bad, strict=True)
    assert clean_ads_settings({"scope_to_event": "yes"})["scope_to_event"] is False   # lenient read


async def _biz():
    async with SessionLocal() as s:
        b = (await s.execute(select(Business).where(Business.key == "springb"))).scalar_one()
        return b.tenant_id, b.id


async def test_a_brand_group_uses_its_linked_events_and_other_views_use_every_scoped_event():
    tid, biz = await _biz()
    tag = uuid.uuid4().hex[:6]
    made = []
    async with SessionLocal() as s:
        for name, group, src, on in (("Springfield", "Forum Springfield", SRC_A, True),
                                     ("Shelbyville", "Forum Shelbyville", SRC_B, True),
                                     ("Ogdenville", "Forum Ogdenville", "Ogdenville Opt-In", False)):
            ev = ForumEvent(tenant_id=tid, business_id=biz, name=f"{name} {tag}", slug=f"{name.lower()}-{tag}",
                            is_active=True, ads_settings={"ads_brand_group": group, "scope_to_event": on,
                                                          "opportunity_sources": [src]})
            s.add(ev)
            made.append(ev)
        await s.commit()
        ids = [e.id for e in made]
    try:
        async with SessionLocal() as s:
            spring = await scope_for(s, tid, biz, brand="Forum Springfield")
            shelby = await scope_for(s, tid, biz, brand="forum  shelbyville")
            other = await scope_for(s, tid, biz, brand="Forum Ogdenville")     # its event's scope is off
            every = await scope_for(s, tid, biz)
        assert spring["sources"] == [SRC_A.lower()]
        assert shelby["sources"] == [SRC_B.lower()]
        assert set(other["sources"]) == set(every["sources"]) == {SRC_A.lower(), SRC_B.lower()}
        async with SessionLocal() as s:
            for eid in ids[:2]:
                (await s.get(ForumEvent, eid)).is_active = False
            await s.commit()
        async with SessionLocal() as s:
            assert await scope_for(s, tid, biz) is None                    # nobody scoped: count everyone
    finally:
        async with SessionLocal() as s:
            await s.execute(delete(ForumEvent).where(ForumEvent.id.in_(ids)))
            await s.commit()


# ── the check ────────────────────────────────────────────────────────────────────────────
def test_typed_names_that_match_nothing_are_warnings_until_a_stage_is_picked():
    check = check_settings(forum_funnel_config(None), pipelines=PIPELINES)
    text = " ".join(check["warnings"])
    assert "Seat request stage name “Dallas VIP: Opt-In (cart open)” matches no stage" in text
    assert "Booked call stage name “Dallas VIP: Call Booked” matches no stage" in text
    assert "Pick the stage instead" in text and not check["notes"]

    cfg = forum_funnel_config({"forum": {"booked_stage_ids": [BOOK, "stgGone"],
                                         "labels": {"booked": "Discovery call"}}})
    check = check_settings(cfg, pipelines=PIPELINES, open_by_stage={BOOK: 3})
    text = " ".join(check["warnings"])
    assert "Discovery call stage stgGone is not in GoHighLevel any more" in text
    assert "Discovery call stage name" not in text                         # picked: the name is a note
    assert any("still counts older rows" in n for n in check["notes"])
    hit = next(i for i in check["stages"] if i["kind"] == "id" and i["value"] == BOOK)
    assert hit["matches"] == [{"id": BOOK, "name": "VIP: Call Booked", "pipeline": PIPE, "open": 3}]
    lines = stage_check_lines(check, {"booked": "Discovery call"})
    assert "Discovery call by id “stgBooked02”: “VIP: Call Booked” [stgBooked02] in “" + PIPE + "”, 3 open" in lines
    assert "Discovery call by id “stgGone”: matches nothing" in lines


def test_a_renamed_pipeline_and_the_booking_settings_are_checked_too():
    cfg = forum_funnel_config({"forum": {"pipelines": ["Old Funnel Name"]}})
    assert any("Pipeline “Old Funnel Name” matches no pipeline" in w
               for w in check_settings(cfg, pipelines=PIPELINES)["warnings"])

    cals = [{"id": "calA", "name": "The Forum: Discovery Call with Sam"}]
    users = [{"id": "usrA", "name": "Sam Closer"}]
    names_only = forum_funnel_config({"forum": {"booking_calendars": ["Nobody Here", "sam"]}})
    check = check_settings(names_only, calendars=cals, users=users)
    assert check["warnings"] == ["Booking name “Nobody Here” matches no calendar or team member in "
                                 "GoHighLevel, so no calendar bookings are read for it. Pick the calendar instead."]
    sam = next(i for i in check["booking"] if i["value"] == "sam")
    assert {m["id"] for m in sam["matches"]} == {"calA", "usrA"}

    picked = forum_funnel_config({"forum": {"booking_calendars": ["Nobody Here"],
                                            "booking_calendar_ids": ["calA", "calGone"],
                                            "booking_user_ids": ["usrGone"]}})
    check = check_settings(picked, calendars=cals, users=users)
    assert any("Booking calendar calGone is not in GoHighLevel" in w for w in check["warnings"])
    assert any("Booking team member usrGone is not in GoHighLevel" in w for w in check["warnings"])
    assert not any("Nobody Here" in w for w in check["warnings"])
    # A list that was not read is not judged.
    assert check_settings(picked) == {"stages": [], "booking": [], "warnings": [], "notes": []}


async def _ghl_integration():
    tid, biz = await _biz()
    async with SessionLocal() as s:
        integ = (await s.execute(select(Integration).where(
            Integration.tenant_id == tid, Integration.provider == "ghl",
            Integration.business_id == biz).limit(1))).scalar_one_or_none()
        if integ is None:
            integ = Integration(tenant_id=tid, business_id=biz, provider="ghl", status="connected", config={})
            s.add(integ)
        integ.access_token_enc = enc("fake-token")
        integ.config = {**(integ.config or {}), "location_id": "loc-test"}
        await s.commit()
        return tid, biz, integ.id


async def _account(tid, biz, integ_id, override=None, name="Stage check account"):
    async with SessionLocal() as s:
        await s.execute(delete(AdAccount).where(AdAccount.tenant_id == tid))
        acct = AdAccount(tenant_id=tid, integration_id=integ_id, business_id=biz, platform="meta",
                         external_id=f"act_{uuid.uuid4().hex[:8]}", name=name, funnel_override=override)
        s.add(acct)
        await s.commit()
        return acct.id


async def _drop_accounts(tid):
    async with SessionLocal() as s:
        await s.execute(delete(AdAccount).where(AdAccount.tenant_id == tid))
        await s.commit()


async def test_the_sync_logs_what_matched_and_stores_it_beside_the_booking_check(capsys):
    tid, biz, integ_id = await _ghl_integration()
    acct_id = await _account(tid, biz, integ_id, {"forum": {"booked_stage_ids": [BOOK]}})
    opps = [{"status": "open", "pipelineStageId": BOOK}, {"status": "open", "pipelineStageId": BOOK},
            {"status": "lost", "pipelineStageId": BOOK}, {"status": "open", "pipelineStageId": OPT}]
    try:
        async with SessionLocal() as s:
            integ = await s.get(Integration, integ_id)
            stored = await S._record_forum_stage_check(s, tid, biz, integ, PIPELINES, opps,
                                                       now=dt.datetime(2026, 12, 8, tzinfo=dt.timezone.utc))
        out = capsys.readouterr().out
        assert "[ghl] forum stages (Stage check account): Booked call by id “stgBooked02”: " \
               "“VIP: Call Booked” [stgBooked02]" in out and "2 open" in out
        assert "WARNING: Seat request stage name “Dallas VIP: Opt-In (cart open)” matches no stage" in out
        async with SessionLocal() as s:
            integ = await s.get(Integration, integ_id)
            assert integ.config["location_id"] == "loc-test"            # nothing else on the config touched
            assert integ.config[STAGE_CHECK_KEY] == stored
            got = await stage_check_status(s, tid, biz, acct_id)
        assert got["checked_at"].startswith("2026-12-08")
        assert any("Dallas VIP: Opt-In" in w for w in got["warnings"])
    finally:
        await _drop_accounts(tid)


async def test_new_stage_change_rows_carry_the_stage_ids():
    tid, biz = await _biz()
    run = uuid.uuid4().hex[:8]
    prior_ext, moved_ext, new_ext = f"opp-prior-{run}", f"opp-moved-{run}", f"opp-new-{run}"
    async with SessionLocal() as s:
        had_marker = await s.scalar(select(MetricRecord.id).where(
            MetricRecord.tenant_id == tid, MetricRecord.business_id == biz,
            MetricRecord.kind == "forum_stage_tracking").limit(1))
        for ext, stage, sid in ((prior_ext, "Nurture: Cold", "stgCold"), (moved_ext, "Nurture: Cold", "stgCold")):
            s.add(MetricRecord(tenant_id=tid, business_id=biz, source="ghl", kind="recruiting",
                               external_id=ext, name="Prior Example", status="open",
                               meta={"stage": stage, "stage_id": sid, "contact_id": f"c-{ext}"}))
        await s.commit()
    opps = [{"external_id": moved_ext, "name": "Moved Example",
             "meta": {"stage": "VIP: Opt-In (Abandoned Cart)", "stage_id": OPT, "contact_id": f"c-{moved_ext}",
                      "last_stage_change_at": "2026-12-02T12:00:00Z", "pipeline": PIPE}},
            {"external_id": new_ext, "name": "New Example",
             "meta": {"stage": "VIP: Call Booked", "stage_id": BOOK, "contact_id": f"c-{new_ext}",
                      "last_stage_change_at": "2026-12-03T12:00:00Z", "pipeline": PIPE}}]
    try:
        async with SessionLocal() as s:
            await S._record_forum_stage_changes(s, tid, biz, opps, dt.timezone.utc)
            await s.commit()
        async with SessionLocal() as s:
            rows = (await s.execute(select(MetricRecord).where(
                MetricRecord.tenant_id == tid, MetricRecord.kind == "forum_stage_event",
                MetricRecord.external_id.like(f"opp-%-{run}:%")))).scalars().all()
            prior = (await s.execute(select(MetricRecord).where(
                MetricRecord.tenant_id == tid, MetricRecord.kind == "recruiting",
                MetricRecord.external_id.in_([prior_ext, moved_ext])))).scalars().all()
        by_opp = {r.meta["opp_id"]: r.meta for r in rows}
        assert by_opp[moved_ext]["to_stage_id"] == OPT and by_opp[moved_ext]["from_stage_id"] == "stgCold"
        assert by_opp[new_ext]["to_stage_id"] == BOOK and "from_stage_id" not in by_opp[new_ext]
        # The snapshot rows the diff read are exactly as they were.
        assert {r.external_id: r.meta["stage_id"] for r in prior} == {prior_ext: "stgCold", moved_ext: "stgCold"}
        # And the new rows count by their picked stage.
        got = _steps(build_people(_src(events=rows), forum_funnel_config(PICKED), START, END, None))
        assert "requests" in got["Moved Example"] and "booked" in got["New Example"]
    finally:
        async with SessionLocal() as s:
            await s.execute(delete(MetricRecord).where(
                MetricRecord.tenant_id == tid, MetricRecord.external_id.like(f"opp-%-{run}%")))
            if had_marker is None:
                await s.execute(delete(MetricRecord).where(
                    MetricRecord.tenant_id == tid, MetricRecord.business_id == biz,
                    MetricRecord.kind == "forum_stage_tracking"))
            await s.commit()


# ── rows saved before this change ─────────────────────────────────────────────────────────
def test_settings_saved_before_this_change_count_exactly_as_before():
    # A forum block saved before stage ids existed has none of the new keys.
    saved = {k: v for k, v in forum_funnel_config(None).items() if not k.endswith("_stage_ids")}
    src = _src(
        events=[_rec("forum_stage_event", name="Older Row", occurred_on=dt.date(2026, 12, 2), segment="dallas_vip",
                     meta={"opp_id": "opp-o", "contact_id": "c-o", "to_stage": "Dallas VIP: Opt-In (cart open)",
                           "pipeline": PIPE})],
        recruiting=[_rec("recruiting", external_id="opp-o", name="Older Row", status="open",
                         meta={"contact_id": "c-o", "stage": "Dallas VIP: Call Booked", "pipeline": PIPE,
                               "last_stage_change_at": "2026-12-03T15:00:00Z"})])
    before = build_people(src, saved, START, END, None)
    assert before == build_people(src, forum_funnel_config({"forum": saved}), START, END, None)
    assert _steps(before)["Older Row"] == {"requests", "booked"}


async def test_the_new_code_reads_rows_saved_before_it_and_leaves_them_as_they_were(monkeypatch):
    """Stored funnel settings, an event's ads settings and stage-change rows from before this
    change go through every new read path, and come out unchanged."""
    from app.services.ads_funnel_table import funnel_table

    tid, biz, integ_id = await _ghl_integration()
    run = uuid.uuid4().hex[:8]
    old_block = {"booked_stages": ["Dallas VIP: Call Booked"], "booking_calendars": ["Sam"]}
    acct_id = await _account(tid, biz, integ_id, {"forum": old_block, "program": {"kept": True}})
    async with SessionLocal() as s:
        ev = ForumEvent(tenant_id=tid, business_id=biz, name=f"Older event {run}", slug=f"older-{run}",
                        is_active=True, guest_tags=["older guest"],
                        ads_settings={"ads_brand_group": "Forum Older", "seat_margin_pct": 40})
        s.add(ev)
        rows = [MetricRecord(tenant_id=tid, business_id=biz, source="ghl", kind="forum_stage_event",
                             external_id=f"opp-old-{run}:dallas_vip:2026-12-02", name="Older Row",
                             status="entered", segment="dallas_vip", occurred_on=dt.date(2026, 12, 2),
                             meta={"opp_id": f"opp-old-{run}", "contact_id": f"c-old-{run}",
                                   "to_stage": "Dallas VIP: Call Booked", "pipeline": PIPE})]
        s.add_all(rows)
        await s.commit()
        ev_id, row_ids = ev.id, [r.id for r in rows]

    async def snapshot():
        async with SessionLocal() as s:
            a = await s.get(AdAccount, acct_id)
            e = await s.get(ForumEvent, ev_id)
            ms = [(await s.get(MetricRecord, rid)) for rid in row_ids]
            return (json.dumps(a.funnel_override, sort_keys=True), json.dumps(e.ads_settings, sort_keys=True),
                    [json.dumps(m.meta, sort_keys=True) for m in ms])
    try:
        first = await snapshot()
        async with SessionLocal() as s:
            acct = await s.get(AdAccount, acct_id)
            assert await scope_for(s, tid, biz) is None                   # saved before: scope off
            out = await funnel_table(s, acct, START, END, level="campaign")
            integ = await s.get(Integration, integ_id)
            await S._record_forum_stage_check(s, tid, biz, integ, PIPELINES, [])
        assert out["scope"] is None
        assert "Older Row" in json.dumps(out)                             # the old name still counts it
        assert await snapshot() == first
    finally:
        async with SessionLocal() as s:
            await s.execute(delete(MetricRecord).where(MetricRecord.id.in_(row_ids)))
            await s.execute(delete(ForumEvent).where(ForumEvent.id == ev_id))
            await s.commit()
        await _drop_accounts(tid)


# ── the funnel table and the pick-list route ──────────────────────────────────────────────
async def test_the_funnel_table_counts_only_the_linked_events_people():
    from app.services.ads_funnel_table import funnel_table

    tid, biz, integ_id = await _ghl_integration()
    run = uuid.uuid4().hex[:8]
    acct_id = await _account(tid, biz, integ_id, {"forum": {"seat_request_stage_ids": [OPT]}})
    async with SessionLocal() as s:
        ev = ForumEvent(tenant_id=tid, business_id=biz, name=f"Springfield {run}", slug=f"spr-{run}",
                        is_active=True, ads_settings={"ads_brand_group": "Forum Springfield",
                                                      "scope_to_event": True, "opportunity_sources": [SRC_A]})
        s.add(ev)
        rows = []
        for who, src in (("Scoped Person", SRC_A), ("Unscoped Person", SRC_B)):
            rows.append(MetricRecord(
                tenant_id=tid, business_id=biz, source="ghl", kind="recruiting",
                external_id=f"opp-{who.split()[0].lower()}-{run}", name=who, status="open",
                meta={"contact_id": f"c-{who.split()[0].lower()}-{run}", "stage": "VIP: Opt-In (Abandoned Cart)",
                      "stage_id": OPT, "pipeline": PIPE, "opp_source": src,
                      "last_stage_change_at": "2026-12-02T12:00:00Z"}))
        s.add_all(rows)
        await s.commit()
        ev_id, row_ids = ev.id, [r.id for r in rows]
    try:
        async with SessionLocal() as s:
            out = await funnel_table(s, await s.get(AdAccount, acct_id), START, END, level="campaign",
                                     brand="Forum Springfield")
        text = json.dumps(out)
        assert "Scoped Person" in text and "Unscoped Person" not in text
        assert out["scope"]["events"] == [f"Springfield {run}"] and out["scope"]["out_of_scope"] >= 1
        assert "Counting only Springfield" in out["note"]
    finally:
        async with SessionLocal() as s:
            await s.execute(delete(MetricRecord).where(MetricRecord.id.in_(row_ids)))
            await s.execute(delete(ForumEvent).where(ForumEvent.id == ev_id))
            await s.commit()
        await _drop_accounts(tid)


def _resp(status=200, body=None):
    return NS(status_code=status, json=lambda: body or {}, text="" if status == 200 else "denied")


async def test_the_pick_list_lists_stages_by_id_and_checks_the_saved_settings(monkeypatch):
    calls = []

    async def fake(method, path, *, token, location_id="", params=None, **kw):
        assert method == "GET", "the pick list must only read"
        calls.append(path)
        if path == "/calendars/":
            return _resp(200, {"calendars": [{"id": "calA", "name": "The Forum: Discovery Call with Sam",
                                              "description": "not passed on"}]})
        if path == "/users/":
            return _resp(200, {"users": [{"id": "usrA", "firstName": "Sam", "lastName": "Closer",
                                          "email": "sam@example.test"}]})
        if path == "/opportunities/pipelines":
            return _resp(200, {"pipelines": [{**p, "dateAdded": "2026-01-01", "stages": [
                {**st, "position": i, "originId": "x"} for i, st in enumerate(p["stages"])]} for p in PIPELINES]})
        raise AssertionError(f"unexpected path {path}")

    monkeypatch.setattr(ghl, "ghl_request", fake)
    tid, biz, integ_id = await _ghl_integration()
    acct_id = await _account(tid, biz, integ_id, {"forum": {"booked_stage_ids": [BOOK, "stgGone"]}})
    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://testserver") as c:
            tok = (await c.post("/api/v1/auth/login",
                                json={"email": "spring@springb.com", "password": "springtime"})).json()["token"]
            r = await c.get(f"/api/v1/ads/booking-options?account={acct_id}",
                            headers={"Authorization": f"Bearer {tok}"})
    finally:
        await _drop_accounts(tid)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["pipelines"] == PIPELINES                                  # ids and names only
    assert "example.test" not in r.text and "originId" not in r.text and "not passed on" not in r.text
    text = " ".join(body["checks"]["warnings"])
    assert "Booked call stage stgGone is not in GoHighLevel any more" in text
    assert "Seat request stage name “Dallas VIP: Opt-In (cart open)” matches no stage" in text
    assert set(calls) == {"/calendars/", "/users/", "/opportunities/pipelines"}
