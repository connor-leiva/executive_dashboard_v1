"""The Forum weekly read-out: settings, the numbers, the rendering, the Monday job, the migration.

Every fixture here is invented: a made-up "Springfield" event, made-up ads, made-up people and
example.test addresses. Another city on purpose: the read-out must work for any event by
changing settings only, so nothing in the code may know about Dallas.
"""
import datetime as dt
import importlib.util
import os
import uuid
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace as NS

import pytest
import sqlalchemy as sa
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.operations import Operations
from alembic.script import ScriptDirectory
from sqlalchemy import delete, func, select

from app.config import settings
from app.db import SessionLocal, engine
from app.models import (Ad, AdAccount, AdCampaign, AdDigest, AdInsightDaily, AdReadout, Base, Business,
                        ForumEvent, Integration, MetricRecord, Tenant, User)
from app.services import forum_event as FE
from app.services import forum_readout as FR
from app.services import mailer
from app.services.forum_people import clean_forum_block, forum_funnel_config

ROOT = Path(__file__).resolve().parents[1]
MIGRATION = ROOT / "alembic/versions/0120_ad_readout.py"
SNAPSHOT = ROOT / "tests/fixtures/forum_readout/readout.txt"
TODAY = dt.date(2026, 12, 9)                 # a Wednesday
WEEK = (dt.date(2026, 11, 30), dt.date(2026, 12, 6))
START = dt.date(2026, 11, 16)
RULES = [{"match": "contains", "value": "springfield", "label": "Forum Springfield"}]


# ── settings ──────────────────────────────────────────────────────────────────────────────
def test_off_and_to_nobody_by_default():
    ro = FR.readout_settings(forum_funnel_config(None))
    assert ro["enabled"] is False and ro["recipients"] == []
    assert ro["learning_min_events"] == 50 and ro["frequency_refresh_at"] == 4
    assert ro["optimization_actions"] == [] and ro["form_open_actions"] == []
    assert ro["member_direct_text"] == ""


def test_the_settings_save_validates_and_keeps_other_forum_settings():
    block = clean_forum_block({"weekly_readout": {
        "enabled": True, "recipients": "One@Example.test, two@example.test",
        "learning_min_events": "40", "frequency_refresh_at": 2.5,
        "optimization_actions": ["Lead"], "form_open_actions": "offsite_conversion.custom.111",
        "audience_contains": ["List"], "member_direct_text": "  Members buy  directly. "}},
        {"labels": {"requests": "Abandoned cart"}})
    ro = block["weekly_readout"]
    assert ro["recipients"] == ["one@example.test", "two@example.test"]
    assert ro["learning_min_events"] == 40 and ro["frequency_refresh_at"] == 2.5
    assert ro["optimization_actions"] == ["lead"]
    assert ro["form_open_actions"] == ["offsite_conversion.custom.111"]
    assert ro["member_direct_text"] == "Members buy directly."
    assert block["labels"] == {"requests": "Abandoned cart"}          # untouched
    for bad in ({"recipients": ["not-an-address"]}, {"learning_min_events": 0},
                {"frequency_refresh_at": "often"}, {"form_open_actions": ["Bad Type!"]},
                {"surprise": 1}, {"member_direct_text": "x" * 501},
                {"recipients": [f"p{i}@example.test" for i in range(21)]}):
        with pytest.raises(ValueError):
            clean_forum_block({"weekly_readout": bad})
    # "enabled" is only ever switched on by a real true.
    assert clean_forum_block({"weekly_readout": {"enabled": "yes"}})["weekly_readout"]["enabled"] is False
    # A bad stored block is read leniently and never raises.
    assert FR.readout_settings({"weekly_readout": {"recipients": ["bad"], "enabled": True}})["recipients"] == []


def test_the_week_is_the_last_full_monday_to_sunday():
    assert FR.last_full_week(TODAY) == WEEK
    assert FR.last_full_week(dt.date(2026, 12, 7)) == WEEK            # Monday morning
    assert FR.last_full_week(dt.date(2026, 12, 6)) == (dt.date(2026, 11, 23), dt.date(2026, 11, 29))
    assert FR.week_of(dt.date(2026, 12, 3)) == WEEK


# ── the numbers, from rows already loaded ─────────────────────────────────────────────────
def _acts(**kw):
    return [{"action_type": k.replace("__", "."), "value": str(v)} for k, v in kw.items()]


def _fixture():
    c1 = NS(id="c1", external_id="cmp-1", name="Springfield Seat Push", status="ACTIVE")
    c2 = NS(id="c2", external_id="cmp-2", name="Another Brand Push", status="ACTIVE")
    ads = [NS(id="a1", external_id="ad-1", campaign_id="c1", name="Hook Story", status="ACTIVE",
              adset_external_id="as-1", adset_name="Past guests list"),
           NS(id="a2", external_id="ad-2", campaign_id="c1", name="Hook Proof", status="ACTIVE",
              adset_external_id="as-2", adset_name="Broad agents"),
           NS(id="a9", external_id="ad-9", campaign_id="c2", name="Other ad", status="ACTIVE",
              adset_external_id="as-9", adset_name="Other set")]
    rows = []

    def ins(ad, day, spend, imps, reach, leads, opens=0):
        acts = _acts(lead=leads, **({"offsite_conversion__custom__111": opens} if opens else {}))
        rows.append(NS(ad_id=ad, campaign_id={"a9": "c2"}.get(ad, "c1"), occurred_on=day,
                       spend=Decimal(str(spend)), impressions=imps, reach=reach, inline_link_clicks=0,
                       leads=leads, actions=acts))

    for d in (1, 2, 3):
        day = dt.date(2026, 12, d)
        ins("a1", day, 100, 2000, 400, 4, opens=5)      # five times a day per person reached
        ins("a2", day, 50, 600, 300, 1)
        ins("a9", day, 999, 9999, 999, 9)               # another brand: never counted
    ins("a1", dt.date(2026, 11, 20), 200, 1000, 500, 6)  # before the week, after the start
    ins("a2", dt.date(2026, 11, 10), 400, 800, 400, 1)   # before the ads' start date

    def person(pid, steps, ad=None, adset=None, why=None):
        return {"id": pid, "name": f"Person {pid}", "steps": steps, "ad": ad, "adset": adset,
                "campaign": "cmp-1" if (ad or adset) else None, "why": why, "via": {}, "utm": {}}

    p_req = person("p1", {"requests": "2026-12-01", "paid": "2026-12-03"}, "ad-1", "as-1")
    p_req2 = person("p2", {"requests": "2026-12-02"}, "ad-2", "as-2")
    p_book = person("p3", {"requests": "2026-12-02", "booked": "2026-12-04"}, "ad-1", "as-1")
    p_member = person("p4", {"paid": "2026-12-04"},
                      why="The GoHighLevel contact has no ad details (no UTMs on the link or the contact).")
    p_old = person("p5", {"requests": "2026-11-20", "paid": "2026-11-25"}, "ad-1", "as-1")
    week = [p_req, p_req2, p_book, p_member]
    return {"campaigns": [c1, c2], "ads": ads, "insights": rows,
            "people_week": week, "people_since": week + [p_old]}


EVENT = {"name": "Springfield guest night", "brand_group": "Forum Springfield", "start_on": START,
         "break_even": 1500.0, "min_paid": 2}


def _section(cfg_block=None, readout=None, event=None, today=TODAY):
    block = {"labels": {"requests": "Abandoned cart"}, **(cfg_block or {})}
    if readout is not None:
        block["weekly_readout"] = readout
    cfg = forum_funnel_config({"forum": clean_forum_block(block)})
    return FR.section_from(event or EVENT, **_fixture(), cfg=cfg, ro=FR.readout_settings(cfg),
                           week_start=WEEK[0], week_end=WEEK[1], today=today, rules=RULES)


def test_last_week_by_ad_set_and_ad_from_stored_rows():
    sec = _section()
    t = sec["week"]["totals"]
    assert t["spend"] == 450.0                        # the other brand's 2,997 is not here
    assert t["reach"] == 2100 and t["impressions"] == 7800 and t["frequency"] == round(7800 / 2100, 2)
    assert t["leads"] == 15 and t["cpl"] == 30.0
    assert t["requests"] == {"all": 3, "tied": 3, "cost_per": 150.0, "cost_per_tied": 150.0}
    assert t["booked"]["all"] == 1 and t["booked"]["cost_per"] == 450.0
    # The member's seat is real but no ad's doing: in "all", not in "tied".
    assert t["paid"] == {"all": 2, "tied": 1, "cost_per": 225.0, "cost_per_tied": 450.0}
    assert t["vs_break_even"] == "too_early"         # 1 tied paid seat is not a trend
    names = [r["name"] for r in sec["week"]["adsets"]]
    assert names == ["Past guests list", "Broad agents", "Not tied to an ad"]
    story = sec["week"]["adsets"][0]
    assert (story["spend"], story["reach"], story["frequency"]) == (300.0, 1200, 5.0)
    assert (story["requests"], story["cost_per_request"], story["paid"]) == (2, 150.0, 1)
    assert [a["name"] for a in sec["week"]["ads"]] == ["Hook Story", "Hook Proof"]
    assert sec["labels"]["requests"] == "Abandoned cart"


def test_since_the_ads_started_counts_from_the_events_start_date():
    t = _section()["since_start"]["totals"]
    assert t["spend"] == 650.0                        # Nov 20 in, Nov 10 (before the start) out
    assert t["requests"]["all"] == 4 and t["paid"] == {"all": 3, "tied": 2, "cost_per": pytest.approx(216.67, abs=0.01),
                                                        "cost_per_tied": 325.0}
    assert t["vs_break_even"] == "under"              # 2 tied seats, the event's trend floor


def test_learning_from_the_date_setting_or_too_few_optimization_events():
    by_date = _section({"learning_ends_on": "2026-12-20"})["learning"]
    assert by_date["active"] is True and "until 2026-12-20" in by_date["reasons"][0]
    events = _section()["learning"]
    # 12 and 3 leads last week, both under Meta's 50: learning.
    assert events["active"] is True and events["optimization_actions"] == ["lead"]
    assert any(r.startswith("Past guests list: 12 optimization events") for r in events["reasons"])
    done = _section(readout={"learning_min_events": 3})["learning"]
    assert done["active"] is False and done["reasons"] == []


def test_recommendations_are_sentences_prefixed_while_learning():
    sec = _section({"verdict": {"min_requests": 1, "min_paid": 1}},
                   readout={"frequency_refresh_at": 4, "form_open_actions": ["offsite_conversion.custom.111"],
                            "member_direct_text": "Members can buy a guest seat directly."})
    recs = sec["recommendations"]
    assert recs and all(r.startswith(FR.HOLD) for r in recs)
    # Judged on everything since the start: one set is cheapest per cart, the other per paid seat.
    assert any("toward the ad set “Broad agents”: lowest cost per abandoned cart" in r
               and "1 abandoned cart)" in r for r in recs)
    assert any("toward the ad set “Past guests list”: lowest cost per paid seat" in r
               and "2 paid seats)" in r for r in recs)
    assert any("Refresh the creative on “Hook Story”" in r and "5.0 times a day" in r for r in recs)
    assert any("Meta saw 15 form opens" in r and "3 abandoned carts" in r for r in recs)
    assert sec["member_direct"] == "Members can buy a guest seat directly."
    # Not learning: no prefix. A higher refresh bar: no refresh line.
    quiet = _section({"verdict": {"min_requests": 1, "min_paid": 1}},
                     readout={"learning_min_events": 1, "frequency_refresh_at": 6})
    assert quiet["recommendations"] and not any(r.startswith(FR.HOLD) for r in quiet["recommendations"])
    assert not any("Refresh" in r for r in quiet["recommendations"])
    assert not any("retargeting" in r for r in quiet["recommendations"])     # no form-open types set


def test_one_seat_is_not_a_trend_and_list_audiences_narrow_the_comparison():
    sec = _section()                                  # verdict minimums: 3 requests, 5 paid
    assert any("Too early to compare ad sets on cost per paid" in n for n in sec["notes"])
    assert not any("per paid" in r for r in sec["recommendations"])
    listed = _section({"verdict": {"min_requests": 1, "min_paid": 1}}, readout={"audience_contains": ["list"]})
    assert any("Fewer than two ad sets match" in n for n in listed["notes"])
    assert not any("Shift budget" in r for r in listed["recommendations"])


def _body():
    return {"kind": "forum_weekly_readout", "account": "Fake account",
            "week": {"start": "2026-11-30", "end": "2026-12-06", "partial": False, "through": "2026-12-06"},
            "generated_on": TODAY.isoformat(), "connected_crm": True, "hidden": 2,
            "settings": {"enabled": True, "recipients": 1, "learning_min_events": 50, "frequency_refresh_at": 4},
            "sections": [_section({"verdict": {"min_requests": 1, "min_paid": 1}},
                                  readout={"form_open_actions": ["offsite_conversion.custom.111"],
                                           "member_direct_text": "Members can buy a guest seat directly."})]}


def test_the_text_render_matches_the_snapshot():
    text = FR.render_text(_body())
    if os.environ.get("UPDATE_SNAPSHOTS") == "1":     # rewrite on purpose, then review the diff
        SNAPSHOT.parent.mkdir(parents=True, exist_ok=True)
        SNAPSHOT.write_text(text)
    assert text == SNAPSHOT.read_text()
    assert FR.subject(_body()) == "Weekly ads read-out, week of Mon Nov 30, 2026"


def test_the_html_render_escapes_names_and_carries_the_same_numbers():
    body = _body()
    body["sections"][0]["week"]["ads"][0]["name"] = "<script>x</script> & co"
    page = FR.render_html(body)
    assert "<script>" not in page and "&lt;script&gt;x&lt;/script&gt; &amp; co" in page
    assert "Hold until learning ends." in page and "$450" in page and "Member-direct path" in page


def test_an_account_with_no_event_says_so():
    body = {"kind": "forum_weekly_readout", "account": "A", "week": {"start": "2026-11-30",
            "end": "2026-12-06", "partial": True, "through": "2026-12-02"}, "connected_crm": False,
            "sections": [], "hidden": 0, "empty_note": "Nothing to read out."}
    text = FR.render_text(body)
    assert "numbers run through 2026-12-02" in text and "Nothing to read out." in text
    assert "not connected to a GoHighLevel business" in text


# ── the migration: additive only, existing rows kept ──────────────────────────────────────
def _module():
    spec = importlib.util.spec_from_file_location("mig0120", MIGRATION)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _run(conn, fn):
    with Operations.context(MigrationContext.configure(conn)):
        fn()


def test_the_migration_is_the_single_head_and_only_adds_a_table():
    mod = _module()
    assert mod.down_revision == "0119_forum_event_ads" and len(mod.revision) <= 32
    assert ScriptDirectory.from_config(Config(str(ROOT / "alembic.ini"))).get_heads() == [mod.revision]
    text = MIGRATION.read_text().upper()
    for word in ("DROP TABLE", "DROP_TABLE", "DROP_COLUMN", "DELETE FROM", "TRUNCATE", "UPDATE ", "ALTER TABLE",
                 "ALTER_COLUMN", "OP.EXECUTE"):
        assert word not in text


def test_upgrade_keeps_every_existing_ads_and_event_row(tmp_path):
    eng = sa.create_engine(f"sqlite:///{(tmp_path / 'm.db').as_posix()}")
    tables = {
        "ad_digest": "id TEXT PRIMARY KEY, ad_account_id TEXT, digest_on TEXT, body TEXT, emailed INT",
        "ad_insight_daily": "id TEXT PRIMARY KEY, ad_account_id TEXT, occurred_on TEXT, spend TEXT",
        "forum_event": "id TEXT PRIMARY KEY, name TEXT, ads_settings TEXT",
        "metric_record": "id TEXT PRIMARY KEY, kind TEXT, amount TEXT",
    }
    with eng.begin() as conn:
        for name, cols in tables.items():
            conn.execute(sa.text(f"CREATE TABLE {name} ({cols})"))
        for i in range(30):
            conn.execute(sa.text("INSERT INTO ad_insight_daily VALUES (:i, 'acct', '2026-11-30', '12.50')"),
                         {"i": f"i{i}"})
        conn.execute(sa.text("INSERT INTO ad_digest VALUES ('d1', 'acct', '2026-12-01', '{}', 1)"))
        conn.execute(sa.text("INSERT INTO forum_event VALUES ('e1', 'Q4 event', '{\"ads_brand_group\": \"X\"}')"))
        conn.execute(sa.text("INSERT INTO metric_record VALUES ('m1', 'payment', '500')"))

    def snapshot(conn):
        return {t: [tuple(r) for r in conn.execute(sa.text(f"SELECT * FROM {t} ORDER BY id"))] for t in tables}

    with eng.connect() as conn:
        before = snapshot(conn)
    with eng.begin() as conn:
        _run(conn, _module().upgrade)
        _run(conn, _module().upgrade)            # repeatable
    with eng.connect() as conn:
        assert snapshot(conn) == before
        assert "ad_readout" in sa.inspect(conn).get_table_names()
        assert conn.execute(sa.text("SELECT COUNT(*) FROM ad_readout")).scalar() == 0
        uniques = sa.inspect(conn).get_unique_constraints("ad_readout")
        assert any(set(u["column_names"]) == {"ad_account_id", "week_start"} for u in uniques)


# ── the Monday job, with the database ─────────────────────────────────────────────────────
class Outbox:
    def __init__(self):
        self.sent = []

    async def __call__(self, payload, headers):
        self.sent.append((payload, headers))
        return 200, "{}"


@pytest.fixture
def outbox(monkeypatch):
    box = Outbox()
    monkeypatch.setattr(mailer, "_post", box)
    monkeypatch.setattr(settings, "RESEND_API_KEY", "not-a-real-key")
    return box


@pytest.fixture
async def springfield():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    async with SessionLocal() as s:
        t = Tenant(slug=f"fro-{uuid.uuid4().hex[:8]}", name="Readout")
        s.add(t)
        await s.flush()
        s.add(User(tenant_id=t.id, email=f"owner-{uuid.uuid4().hex[:6]}@example.test", name="Owner",
                   role="owner", status="active"))
        b = Business(tenant_id=t.id, key=f"ro{uuid.uuid4().hex[:4]}", name="Readout business",
                     tag="ro", kind="membership", sort_order=0)
        s.add(b)
        await s.flush()
        integ = Integration(tenant_id=t.id, provider="meta_ads", business_id=b.id, status="connected")
        s.add(integ)
        await s.flush()
        acct = AdAccount(tenant_id=t.id, integration_id=integ.id, business_id=b.id, platform="meta",
                         external_id=f"act_{uuid.uuid4().hex[:6]}", name="Fake account", currency="USD",
                         timezone_name="America/Denver", status="active", group_rules=RULES,
                         funnel_override={"forum": {"paid_amount": 500, "paid_tags": ["springfield guest paid"]}})
        s.add(acct)
        await s.flush()
        camp = AdCampaign(tenant_id=t.id, ad_account_id=acct.id, external_id="cmp-spr",
                          name="Springfield Seat Push")
        s.add(camp)
        await s.flush()
        ad = Ad(tenant_id=t.id, ad_account_id=acct.id, campaign_id=camp.id, external_id="ad-spr-1",
                name="Springfield hook", adset_external_id="as-spr", adset_name="Springfield broad")
        s.add(ad)
        await s.flush()
        for day in (dt.date(2026, 11, 20), dt.date(2026, 12, 2)):
            s.add(AdInsightDaily(tenant_id=t.id, ad_account_id=acct.id, level="ad", object_external_id="ad-spr-1",
                                 campaign_id=camp.id, ad_id=ad.id, occurred_on=day, spend=Decimal("300"),
                                 impressions=1500, reach=600, leads=3, actions=_acts(lead=3)))
        s.add(ForumEvent(tenant_id=t.id, business_id=b.id, name="Springfield guest night",
                         slug="springfield", status="selling", starts_on=dt.date(2026, 12, 20),
                         window_start=dt.date(2026, 11, 1), window_end=dt.date(2026, 12, 20),
                         guest_tags=["springfield guest"], guest_goal=20, vip_price=Decimal("500"),
                         stage_map=FE.DEFAULT_STAGE_MAP,
                         ads_settings={"ads_brand_group": "Forum Springfield", "ads_start_on": "2026-11-16",
                                       "member_conversion_rate": 0.2, "member_annual_value": 5000,
                                       "min_paid_seats_for_trend": 1}))
        s.add(MetricRecord(tenant_id=t.id, business_id=b.id, source="ghl", kind="payment",
                           external_id="pay-fake-1", name="Fake person", status="succeeded",
                           amount=Decimal("500"), occurred_on=dt.date(2026, 12, 3),
                           meta={"contact_id": "c-fake-1", "charge_id": "ch-fake-1", "utm_source": "meta",
                                 "utm_id": "cmp-spr", "utm_term": "Springfield hook"}))
        s.add(AdDigest(tenant_id=t.id, ad_account_id=acct.id, digest_on=dt.date(2026, 12, 1),
                       body={"kept": 1}, emailed=True))
        await s.commit()
        yield {"tid": t.id, "acct": acct.id}
        await s.execute(delete(AdAccount).where(AdAccount.id == acct.id))
        await s.commit()


async def _set_readout(env, block):
    async with SessionLocal() as s:
        acct = await s.get(AdAccount, env["acct"])
        forum = dict((acct.funnel_override or {}).get("forum") or {})
        forum["weekly_readout"] = block
        acct.funnel_override = {"forum": forum}
        await s.commit()


async def _deliver(env, today=TODAY):
    async with SessionLocal() as s:
        acct = await s.get(AdAccount, env["acct"])
        out = await FR.deliver(s, acct, today=today)
        await s.commit()
    async with SessionLocal() as s:
        stored = (await s.execute(select(AdReadout).where(AdReadout.ad_account_id == env["acct"]))).scalars().all()
    return out, stored


async def test_the_job_does_nothing_by_default_or_without_recipients(springfield, outbox):
    out, stored = await _deliver(springfield)
    assert out == {"status": "off"} and stored == [] and outbox.sent == []
    await _set_readout(springfield, {"enabled": True})
    out, stored = await _deliver(springfield)
    assert out == {"status": "no_recipients"} and stored == [] and outbox.sent == []
    await _set_readout(springfield, {"enabled": False, "recipients": ["readout@example.test"]})
    out, stored = await _deliver(springfield)
    assert out == {"status": "off"} and stored == [] and outbox.sent == []


async def test_the_job_sends_only_to_the_recipients_once_a_week(springfield, outbox):
    await _set_readout(springfield, {"enabled": True, "recipients": ["readout@example.test"]})
    async with SessionLocal() as s:
        before = {"insights": (await s.execute(select(func.count()).select_from(AdInsightDaily).where(
                      AdInsightDaily.ad_account_id == springfield["acct"]))).scalar(),
                  "digest": [(d.digest_on, d.body, d.emailed) for d in (await s.execute(select(AdDigest).where(
                      AdDigest.ad_account_id == springfield["acct"]))).scalars()]}
    out, stored = await _deliver(springfield)
    assert out == {"status": "sent", "week_start": "2026-11-30"}
    assert len(outbox.sent) == 1
    payload, headers = outbox.sent[0]
    assert payload["to"] == ["readout@example.test"]          # never the owner
    assert headers["Idempotency-Key"] == f"forum-readout-{springfield['acct']}-2026-11-30"
    assert payload["subject"] == "Weekly ads read-out, week of Mon Nov 30, 2026"
    assert "Springfield guest night" in payload["text"] and "<table" in payload["html"]
    assert len(stored) == 1 and stored[0].emailed is True and stored[0].week_start == WEEK[0]
    sec = stored[0].body["sections"][0]
    assert sec["week"]["totals"]["spend"] == 300.0 and sec["since_start"]["totals"]["spend"] == 600.0
    assert sec["week"]["totals"]["paid"]["tied"] == 1 and sec["break_even"] == 1500.0
    # Same week again: nothing new is stored or sent.
    again, stored = await _deliver(springfield, today=TODAY + dt.timedelta(days=1))
    assert again["status"] == "exists" and len(outbox.sent) == 1 and len(stored) == 1
    # The rows the read-out read are exactly as they were.
    async with SessionLocal() as s:
        assert (await s.execute(select(func.count()).select_from(AdInsightDaily).where(
            AdInsightDaily.ad_account_id == springfield["acct"]))).scalar() == before["insights"]
        assert [(d.digest_on, d.body, d.emailed) for d in (await s.execute(select(AdDigest).where(
            AdDigest.ad_account_id == springfield["acct"]))).scalars()] == before["digest"]
    await _set_readout(springfield, {"enabled": False})


async def test_the_worker_tick_sends_nothing_while_every_account_is_off(springfield, outbox):
    from app.worker import ads_readout_tick
    await _set_readout(springfield, {"enabled": False, "recipients": ["readout@example.test"]})
    await ads_readout_tick()
    assert outbox.sent == []
    async with SessionLocal() as s:
        n = (await s.execute(select(func.count()).select_from(AdReadout).where(
            AdReadout.ad_account_id == springfield["acct"]))).scalar()
    assert n == 0


async def test_the_job_is_registered_and_listed():
    from app.services import jobs
    from app.worker import build_scheduler
    job = next(j for j in build_scheduler().get_jobs() if j.func.__name__ == "ads_readout_tick")
    assert "mon" in str(job.trigger)
    assert any(e["job"] == "ads_readout_tick" for e in jobs.catalog())


async def test_each_event_counts_only_its_own_people_once_scoped(springfield, monkeypatch):
    """An event set to count only its own people (Event settings) passes that scope to the counts;
    an event left alone counts everyone, as before."""
    from app.services import forum_people as FP
    seen, real = [], FP.build_people

    def spy(*a, **kw):
        seen.append(kw.get("scope"))
        return real(*a, **kw)

    monkeypatch.setattr(FP, "build_people", spy)
    async with SessionLocal() as s:
        acct = await s.get(AdAccount, springfield["acct"])
        await FR.compose(s, acct, WEEK[0], today=TODAY)
    assert seen and all(x is None for x in seen)

    seen.clear()
    async with SessionLocal() as s:
        ev = (await s.execute(select(ForumEvent).where(
            ForumEvent.tenant_id == springfield["tid"]))).scalar_one()
        ev.ads_settings = {**ev.ads_settings, "scope_to_event": True,
                           "opportunity_sources": ["Springfield Guest Seat Opt-In"]}
        await s.commit()
        acct = await s.get(AdAccount, springfield["acct"])
        await FR.compose(s, acct, WEEK[0], today=TODAY)
    assert len(seen) == 2
    for scope in seen:
        assert scope["sources"] == ["springfield guest seat opt-in"]
        assert scope["guest_tags"] == ["springfield guest"]
        assert scope["events"] == ["Springfield guest night"]


# ── the preview route: emails nobody, stores nothing ──────────────────────────────────────
async def test_the_preview_route_returns_text_and_html_and_stores_nothing(outbox):
    from app.seed import seed
    from tests.test_forum_event import _api, _token
    await seed()
    tok = await _token()
    async with SessionLocal() as s:
        biz = (await s.execute(select(Business).where(Business.key == "springb"))).scalar_one()
        integ = Integration(tenant_id=biz.tenant_id, provider="meta_ads", business_id=biz.id, status="connected")
        s.add(integ)
        await s.flush()
        acct = AdAccount(tenant_id=biz.tenant_id, integration_id=integ.id, business_id=None, platform="meta",
                         external_id=f"act_preview_{uuid.uuid4().hex[:6]}", name="Preview account",
                         timezone_name="America/Denver",
                         funnel_override={"forum": {"weekly_readout": {"enabled": True,
                                                                       "recipients": ["readout@example.test"]}}})
        s.add(acct)
        await s.commit()
        acct_id = acct.id
    try:
        r = await _api("get", f"/api/v1/ads/readout?account={acct_id}&week=2026-12-03", tok)
        assert r.status_code == 200, r.text
        got = r.json()
        assert got["body"]["week"] == {"start": "2026-11-30", "end": "2026-12-06", "partial": False,
                                       "through": "2026-12-06"}
        assert got["subject"].startswith("Weekly ads read-out") and got["text"] and got["html"]
        assert got["stored"] is None
        assert "readout@example.test" not in r.text            # the preview names no recipient
        bad = await _api("patch", f"/api/v1/ads/accounts/{acct_id}", tok,
                         json={"funnel_override": {"forum": {"weekly_readout": {"recipients": ["nope"]}}}})
        assert bad.status_code == 400
    finally:
        async with SessionLocal() as s:
            n = (await s.execute(select(func.count()).select_from(AdReadout).where(
                AdReadout.ad_account_id == acct_id))).scalar()
            await s.execute(delete(AdAccount).where(AdAccount.id == acct_id))
            await s.commit()
    assert n == 0 and outbox.sent == []
