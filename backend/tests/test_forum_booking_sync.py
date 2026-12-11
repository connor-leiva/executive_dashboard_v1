"""Booked calls read by GoHighLevel id, with diagnostics instead of a silent zero.

The calendar that takes the Forum's discovery calls is named after the call, not after the
person ("The Forum Discovery Call with ..."), so a typed person's name never matched it and the
sync returned 0 with nothing to say whether nobody booked or nothing was looked at. Ids picked in
Ads Settings are now read directly; names stay as a fallback, normalised; and every run returns
(and stores) what it matched, how many events each target returned, and why anything was missed.

Everything here runs against a fake GoHighLevel. Names, ids and emails are invented.
"""
import datetime as dt
import uuid
from types import SimpleNamespace as NS

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete, select

from app.db import SessionLocal
from app.integrations import ghl
from app.main import app
from app.models import AdAccount, Business, Integration, MetricRecord
from app.security import enc
from app.seed import seed
from app.services import sync as S
from app.services.forum_people import (
    BOOKING_SYNC_KEY, booking_matches, booking_sync_line, build_people, clean_forum_block,
    forum_funnel_config, norm_name,
)

NOW = dt.datetime(2026, 12, 8, 17, 0, tzinfo=dt.timezone.utc)
TZ = dt.timezone.utc
CAL = {"id": "calDiscovery01", "name": "The Forum: Discovery Call with Sam"}
OTHER_CAL = {"id": "calEvents02", "name": "The Forum Events"}
USER = {"id": "usrCloser01", "firstName": "Sam", "lastName": "Closer"}


def _resp(status=200, body=None):
    return NS(status_code=status, json=lambda: body or {}, text="" if status == 200 else "denied")


class FakeGhl:
    """GET-only stand-in for GoHighLevel. Records every request it is asked for."""

    def __init__(self, *, calendars=(CAL, OTHER_CAL), users=(USER,), users_status=200,
                 events=None, event_status=None):
        self.calendars, self.users, self.users_status = list(calendars), list(users), users_status
        self.events = events or {}              # (param, id) -> [event, ...]
        self.event_status = event_status or {}  # (param, id) -> status code
        self.calls = []

    async def __call__(self, method, path, *, token, location_id="", params=None, **kw):
        assert method == "GET", "the booked-call sync must only read"
        self.calls.append((path, dict(params or {})))
        if path == "/calendars/":
            return _resp(200, {"calendars": self.calendars})
        if path == "/users/":
            return _resp(self.users_status, {"users": self.users} if self.users_status == 200 else {})
        if path == "/calendars/events":
            p = params or {}
            key = ("calendarId", p["calendarId"]) if "calendarId" in p else ("userId", p["userId"])
            status = self.event_status.get(key, 200)
            if status != 200:
                return _resp(status)
            lo, hi = p["startTime"], p["endTime"]
            got = [e for e in self.events.get(key, [])
                   if lo <= e["_ms"] < hi or e.get("_every_chunk")]
            return _resp(200, {"events": [{k: v for k, v in e.items() if not k.startswith("_")}
                                          for e in got]})
        raise AssertionError(f"unexpected path {path}")

    def event_calls(self):
        return [p for path, p in self.calls if path == "/calendars/events"]


def _ev(eid, *, cal=CAL["id"], user=USER["id"], status="confirmed", day=dt.datetime(2026, 12, 6, 15)):
    ms = int(day.replace(tzinfo=dt.timezone.utc).timestamp() * 1000)
    return {"id": eid, "calendarId": cal, "assignedUserId": user, "appointmentStatus": status,
            "contactId": f"contact-{eid}", "title": f"Discovery call {eid}",
            "dateAdded": day.isoformat() + "Z", "startTime": day.isoformat() + "Z", "_ms": ms}


@pytest.fixture(scope="module", autouse=True)
async def _seeded():
    await seed()


async def _biz():
    async with SessionLocal() as s:
        b = (await s.execute(select(Business).where(Business.key == "springb"))).scalar_one()
        await s.execute(delete(MetricRecord).where(MetricRecord.tenant_id == b.tenant_id,
                                                   MetricRecord.kind == "forum_booking"))
        await s.commit()
        return b.tenant_id, b.id


async def _run(fake, monkeypatch, *, names=(), calendar_ids=(), user_ids=()):
    monkeypatch.setattr(ghl, "ghl_request", fake)
    tid, biz = await _biz()
    async with SessionLocal() as s:
        diag = await S.sync_forum_bookings(s, tid, biz, "fake-token", "loc-test", list(names), TZ,
                                           calendar_ids=list(calendar_ids), user_ids=list(user_ids),
                                           now=NOW)
    async with SessionLocal() as s:
        rows = (await s.execute(select(MetricRecord).where(
            MetricRecord.tenant_id == tid, MetricRecord.kind == "forum_booking"))).scalars().all()
    return diag, rows


async def test_a_picked_calendar_id_is_read_even_when_no_name_would_match_it(monkeypatch):
    fake = FakeGhl(events={("calendarId", CAL["id"]): [_ev("e1"), _ev("e2")]})
    diag, rows = await _run(fake, monkeypatch, calendar_ids=[CAL["id"]])
    assert diag["appointments"] == 2
    assert diag["targets"] == [{"kind": "calendar", "id": CAL["id"], "label": CAL["name"],
                                "matched_by": "id", "events": 2, "error": None}]
    assert diag["warnings"] == []
    assert {r.external_id for r in rows} == {"e1", "e2"}
    assert all(r.meta["calendar_name"] == CAL["name"] for r in rows)
    assert all("calendarId" in p for p in fake.event_calls())


async def test_a_picked_team_member_id_reads_their_bookings_on_any_calendar(monkeypatch):
    fake = FakeGhl(events={("userId", USER["id"]): [_ev("u1"), _ev("u2", cal=OTHER_CAL["id"])]})
    diag, rows = await _run(fake, monkeypatch, user_ids=[USER["id"]])
    assert diag["appointments"] == 2
    t = diag["targets"][0]
    assert (t["kind"], t["id"], t["label"], t["matched_by"], t["events"]) == \
        ("user", USER["id"], "Sam Closer", "id", 2)
    assert {r.meta["assigned_user"] for r in rows} == {"Sam Closer"}


async def test_a_typed_name_still_works_and_is_normalised(monkeypatch):
    """The person's name matches the team member, not the calendar named after the call; a
    calendar phrase matches through its punctuation and capitals."""
    fake = FakeGhl(events={("userId", USER["id"]): [_ev("n1")],
                           ("calendarId", CAL["id"]): [_ev("n1"), _ev("n2")]})
    diag, rows = await _run(fake, monkeypatch, names=["  sam   CLOSER. ", "forum discovery-call"])
    by = {(t["kind"], t["id"]): t for t in diag["targets"]}
    assert by[("user", USER["id"])]["matched_by"] == "name"
    assert by[("calendar", CAL["id"])]["matched_by"] == "name"
    assert ("calendar", OTHER_CAL["id"]) not in by
    assert diag["appointments"] == 2                       # n1 seen by both targets, kept once
    assert diag["warnings"] == []


def test_name_normalisation():
    assert norm_name("The Forum: Discovery-Call with  Sam") == "the forum discovery call with sam"
    assert norm_name("José   Núñez") == "jose nunez"
    assert norm_name(None) == ""


async def test_no_match_is_a_warning_and_a_zero_that_says_why(monkeypatch):
    fake = FakeGhl()
    diag, rows = await _run(fake, monkeypatch, names=["Nobody Here"])
    assert diag["appointments"] == 0 and diag["targets"] == [] and rows == []
    assert "No calendar or team member matched 'Nobody Here'." in diag["warnings"]
    assert any("no appointments were read" in w for w in diag["warnings"])
    assert fake.event_calls() == []
    line = booking_sync_line(diag)
    assert line.startswith("Last booking sync: matched 0 targets, 0 appointments.")
    assert "Nobody Here" in line


async def test_users_forbidden_is_a_warning_and_calendars_still_work(monkeypatch):
    fake = FakeGhl(users_status=403, events={("calendarId", CAL["id"]): [_ev("c1")]})
    diag, rows = await _run(fake, monkeypatch, names=["Sam Closer", "discovery call"])
    assert diag["users_status"] == 403
    assert any("Team members list unavailable (HTTP 403" in w and "users.readonly" in w
               for w in diag["warnings"])
    assert "No calendar or team member matched 'Sam Closer'." in diag["warnings"]
    assert [t["id"] for t in diag["targets"]] == [CAL["id"]]
    assert diag["appointments"] == 1 and len(rows) == 1


async def test_a_picked_user_id_is_read_even_without_the_users_scope(monkeypatch):
    fake = FakeGhl(users_status=403, events={("userId", USER["id"]): [_ev("x1")]})
    diag, _ = await _run(fake, monkeypatch, user_ids=[USER["id"]])
    assert diag["appointments"] == 1
    assert diag["targets"][0]["label"] == USER["id"]       # no name to show, the id instead


async def test_the_window_is_read_in_30_day_chunks_and_an_event_on_two_chunks_counts_once(monkeypatch):
    early = _ev("old", day=dt.datetime(2026, 8, 20, 12))
    late = _ev("ahead", day=dt.datetime(2026, 12, 30, 12))
    both = {**_ev("edge"), "_every_chunk": True}
    fake = FakeGhl(events={("calendarId", CAL["id"]): [early, late, both]})
    diag, rows = await _run(fake, monkeypatch, calendar_ids=[CAL["id"]])
    calls = fake.event_calls()
    lo = int((NOW - dt.timedelta(days=S._FORUM_CAL_BACKFILL_DAYS)).timestamp() * 1000)
    hi = int((NOW + dt.timedelta(days=S._FORUM_CAL_LOOKAHEAD_DAYS)).timestamp() * 1000)
    assert len(calls) == 5                                 # 150 days, a month at a time
    assert calls[0]["startTime"] == lo and calls[-1]["endTime"] == hi
    for a, b in zip(calls, calls[1:]):
        assert a["endTime"] == b["startTime"]              # contiguous, no gap, no overlap
    assert diag["appointments"] == 3 and {r.external_id for r in rows} == {"old", "ahead", "edge"}


async def test_a_target_that_cannot_be_read_says_so(monkeypatch):
    fake = FakeGhl(event_status={("calendarId", CAL["id"]): 403})
    diag, _ = await _run(fake, monkeypatch, calendar_ids=[CAL["id"]])
    assert diag["targets"][0]["error"] == "HTTP 403"
    assert any("Could not read appointments for calendar" in w for w in diag["warnings"])


async def test_an_unknown_picked_id_is_read_and_flagged(monkeypatch):
    fake = FakeGhl(events={("calendarId", "calGone99"): [_ev("g1", cal="calGone99")]})
    diag, _ = await _run(fake, monkeypatch, calendar_ids=["calGone99"])
    assert diag["appointments"] == 1
    assert any("calGone99 is not in this location's calendar list" in w for w in diag["warnings"])


def _booking(status, **meta):
    return NS(kind="forum_booking", name="Test Person", email=None, external_id=uuid.uuid4().hex,
              status=status, amount=None, source="ghl", source_url=None, segment=None,
              occurred_on=dt.date(2026, 12, 6), meta={"contact_id": "contact-t1", **meta})


def test_ids_match_bookings_and_cancelled_ones_still_do_not_count():
    cfg = forum_funnel_config({"forum": {"booking_calendars": [], "booking_calendar_ids": [CAL["id"]]}})
    kept = _booking("confirmed", calendar_id=CAL["id"])
    cancelled = NS(**{**vars(_booking("cancelled", calendar_id=CAL["id"])),
                      "meta": {"contact_id": "contact-t2", "calendar_id": CAL["id"]}})
    elsewhere = NS(**{**vars(_booking("confirmed", calendar_id=OTHER_CAL["id"])),
                      "meta": {"contact_id": "contact-t3", "calendar_id": OTHER_CAL["id"]}})
    assert booking_matches(kept, cfg) and booking_matches(cancelled, cfg)
    assert not booking_matches(elsewhere, cfg)
    people = build_people({"bookings": [kept, cancelled, elsewhere]}, cfg,
                          dt.date(2026, 12, 1), dt.date(2026, 12, 7), [])
    assert [p["contact_id"] for p in people] == ["contact-t1"]

    by_user = forum_funnel_config({"forum": {"booking_calendars": [], "booking_user_ids": [USER["id"]]}})
    assert booking_matches(_booking("confirmed", assigned_user_id=USER["id"]), by_user)
    assert not booking_matches(_booking("confirmed", assigned_user_id="usrSomeoneElse"), by_user)
    # Nothing set at all still means every appointment counts, as it always has.
    assert booking_matches(elsewhere, forum_funnel_config({"forum": {"booking_calendars": []}}))


def test_the_settings_keep_ids_exactly_and_refuse_anything_else():
    block = clean_forum_block({"booking_calendar_ids": [" calDiscovery01 ", "calDiscovery01"],
                               "booking_user_ids": "usrCloser01\nusr_2-b"})
    assert block["booking_calendar_ids"] == ["calDiscovery01"]
    assert block["booking_user_ids"] == ["usrCloser01", "usr_2-b"]
    with pytest.raises(ValueError):
        clean_forum_block({"booking_calendar_ids": ["not an id!"]})
    # A patch that names only the ids keeps the typed names already saved.
    kept = clean_forum_block({"booking_calendar_ids": ["calX"]}, {"booking_calendars": ["Someone"]})
    assert kept["booking_calendars"] == ["Someone"]


async def _ghl_integration():
    async with SessionLocal() as s:
        b = (await s.execute(select(Business).where(Business.key == "springb"))).scalar_one()
        integ = (await s.execute(select(Integration).where(
            Integration.tenant_id == b.tenant_id, Integration.provider == "ghl",
            Integration.business_id == b.id))).scalar_one_or_none()
        if integ is None:
            integ = Integration(tenant_id=b.tenant_id, provider="ghl", business_id=b.id,
                                status="connected", config={})
            s.add(integ)
        integ.access_token_enc = enc("fake-token")
        integ.config = {**(integ.config or {}), "location_id": "loc-test", "member_tags": ["x"]}
        await s.commit()
        return b.tenant_id, b.id, integ.id


async def test_the_diagnostics_are_stored_beside_the_config_and_read_back(monkeypatch):
    tid, biz, integ_id = await _ghl_integration()
    async with SessionLocal() as s:
        integ = await s.get(Integration, integ_id)
        await S._store_booking_sync(s, integ, {"targets": [{"kind": "calendar", "id": "c", "label": "C",
                                                            "matched_by": "id", "events": 4}],
                                               "appointments": 4, "warnings": []})
    async with SessionLocal() as s:
        integ = await s.get(Integration, integ_id)
        assert integ.config["location_id"] == "loc-test"           # nothing else touched
        assert integ.config[BOOKING_SYNC_KEY]["appointments"] == 4
        from app.services.forum_people import booking_sync_status
        status = await booking_sync_status(s, tid, biz)
    assert status["summary"] == "Last booking sync: matched 1 target, 4 appointments."


async def test_the_booking_settings_merge_every_ad_account_on_the_business():
    tid, biz, integ_id = await _ghl_integration()
    async with SessionLocal() as s:
        await s.execute(delete(AdAccount).where(AdAccount.tenant_id == tid))
        for i, block in enumerate(({"booking_calendars": ["Name One"], "booking_calendar_ids": ["calA"]},
                                   {"booking_calendars": [], "booking_user_ids": ["usrB"]})):
            s.add(AdAccount(tenant_id=tid, integration_id=integ_id, business_id=biz, platform="meta",
                            external_id=f"act_test_{i}", name=f"Test {i}", funnel_override={"forum": block}))
        await s.commit()
    async with SessionLocal() as s:
        got = await S._booking_settings(s, tid, biz)
        await s.execute(delete(AdAccount).where(AdAccount.tenant_id == tid))
        await s.commit()
    assert got == {"names": ["Name One"], "calendar_ids": ["calA"], "user_ids": ["usrB"]}


async def test_the_pick_list_route_reads_ids_and_names_only(monkeypatch):
    tid, biz, integ_id = await _ghl_integration()
    users = [{**USER, "email": "sam@example.test", "phone": "+15550000000"}]
    monkeypatch.setattr(ghl, "ghl_request", FakeGhl(users=users))
    async with SessionLocal() as s:
        await s.execute(delete(AdAccount).where(AdAccount.tenant_id == tid))
        acct = AdAccount(tenant_id=tid, integration_id=integ_id, business_id=biz, platform="meta",
                         external_id="act_test_pick", name="Test pick")
        s.add(acct)
        await s.commit()
        acct_id = str(acct.id)
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as c:
        tok = (await c.post("/api/v1/auth/login",
                            json={"email": "spring@springb.com", "password": "springtime"})).json()["token"]
        r = await c.get(f"/api/v1/ads/booking-options?account={acct_id}",
                        headers={"Authorization": f"Bearer {tok}"})
    async with SessionLocal() as s:
        await s.execute(delete(AdAccount).where(AdAccount.tenant_id == tid))
        await s.commit()
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["available"] is True
    assert body["users"] == [{"id": USER["id"], "name": "Sam Closer"}]
    assert {c["id"] for c in body["calendars"]} == {CAL["id"], OTHER_CAL["id"]}
    assert "example.test" not in r.text and "555" not in r.text
