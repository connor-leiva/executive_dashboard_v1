"""The ad-spend tiles beside an Event's seat goal, and the migration that stores their settings.

Every fixture here is invented: a made-up "Springfield" event, made-up contact ids, made-up
prices. The point of using another city is that the tiles must work for ANY event by changing
settings only, so nothing in the code may know about Dallas.
"""
import datetime as dt
import importlib.util
import uuid
from decimal import Decimal
from pathlib import Path

import pytest
import sqlalchemy as sa
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.operations import Operations
from alembic.script import ScriptDirectory
from sqlalchemy import select

from app.db import SessionLocal, engine
from app.models import (Ad, AdAccount, AdCampaign, AdInsightDaily, Base, Business, ForumEvent,
                        ForumEventGuest, ForumEventWeekly, Integration, MetricRecord, Tenant)
from app.services import forum_event as FE
from app.services.forum_event_ads import ads_tiles, break_even, clean_ads_settings

ROOT = Path(__file__).resolve().parents[1]
MIGRATION = ROOT / "alembic/versions/0119_forum_event_ads.py"
TODAY = dt.date(2026, 12, 8)


# ── the pure math ─────────────────────────────────────────────────────────────────────────
def _cfg(**over):
    return clean_ads_settings({"ads_brand_group": "Forum Springfield", **over})


def test_tied_cost_and_all_seats_cost_differ_when_a_seat_is_not_from_an_ad():
    t = ads_tiles(_cfg(min_paid_seats_for_trend=2), spend=600, paid_all=3, paid_tied=2, goal=20,
                  toward_goal=3, recent_paid=0, today=TODAY, sales_close=None)
    assert t["cost_per_paid"] == {"tied": 300.0, "all": 200.0}
    assert t["paid"] == {"all": 3, "tied": 2, "untied": 1}
    assert t["too_early"] is False


def test_one_seat_is_too_early_but_spend_and_count_still_show():
    t = ads_tiles(_cfg(), spend=850.5, paid_all=1, paid_tied=1, goal=50, toward_goal=1,
                  recent_paid=1, today=TODAY, sales_close=None)
    assert t["too_early"] is True
    assert "Too early" in t["too_early_note"] and "1 paid seat " in t["too_early_note"]
    assert t["spend"] == 850.5 and t["paid"]["all"] == 1
    # Never projected from a too-early number.
    assert t["projected_spend"] is None and "Too early" in t["projected_note"]
    assert t["over_break_even"] is None


def test_projection_with_zero_paid_seats_does_not_divide_by_zero():
    t = ads_tiles(_cfg(), spend=400, paid_all=0, paid_tied=0, goal=50, toward_goal=0,
                  recent_paid=0, today=TODAY, sales_close=TODAY + dt.timedelta(days=9))
    assert t["cost_per_paid"] == {"tied": None, "all": None}
    assert t["seats_needed"] == 50
    assert t["projected_spend"] is None
    assert t["pace"]["days_left"] == 10 and t["pace"]["needed_per_day"] == 5.0
    assert t["pace"]["state"] == "behind"
    # No goal: nothing to project, and still no error.
    t = ads_tiles(_cfg(), spend=0, paid_all=0, paid_tied=0, goal=None, toward_goal=0,
                  recent_paid=0, today=TODAY, sales_close=None)
    assert t["seats_needed"] is None and t["projected_spend"] is None


def test_projection_and_pace_from_the_tied_cost():
    t = ads_tiles(_cfg(min_paid_seats_for_trend=2), spend=600, paid_all=3, paid_tied=2, goal=20,
                  toward_goal=3, recent_paid=14, today=TODAY, sales_close=TODAY + dt.timedelta(days=12))
    assert t["seats_needed"] == 17
    assert t["projected_spend"] == 5100.0          # 17 seats x $300 per tied seat
    assert t["pace"]["needed_per_day"] == round(17 / 13, 2)
    assert t["pace"]["last7_per_day"] == 2.0 and t["pace"]["state"] == "on_pace"
    closed = ads_tiles(_cfg(), spend=0, paid_all=0, paid_tied=0, goal=20, toward_goal=3,
                       recent_paid=0, today=TODAY, sales_close=TODAY - dt.timedelta(days=1))
    assert closed["pace"]["state"] == "closed" and closed["pace"]["days_left"] == 0


def test_break_even_math_and_the_do_not_exceed_line_only_when_set():
    cfg = _cfg(member_conversion_rate=0.2, member_annual_value=10000, seat_margin_pct=50)
    # 500 + 0.2 x 10,000 x 50% = 1,500
    assert break_even(500, cfg) == 1500.0
    assert break_even(500, _cfg(member_conversion_rate=0.2, member_annual_value=10000)) == 2500.0
    # Any input missing: no line at all, rather than a line built on a guess.
    assert break_even(500, _cfg(member_conversion_rate=0.2)) is None
    assert break_even(None, cfg) is None
    over = ads_tiles({**cfg, "min_paid_seats_for_trend": 1}, spend=4000, paid_all=2, paid_tied=2,
                     goal=10, toward_goal=2, recent_paid=0, today=TODAY, sales_close=None, seat_price=500)
    assert over["break_even"] == 1500.0 and over["over_break_even"] is True
    unset = ads_tiles(_cfg(min_paid_seats_for_trend=1), spend=4000, paid_all=2, paid_tied=2, goal=10,
                      toward_goal=2, recent_paid=0, today=TODAY, sales_close=None, seat_price=500)
    assert unset["break_even"] is None and unset["over_break_even"] is None


def test_settings_defaults_and_validation():
    assert clean_ads_settings(None) == {
        "ads_brand_group": None, "ads_start_on": None, "member_conversion_rate": None,
        "member_annual_value": None, "seat_margin_pct": 100, "min_paid_seats_for_trend": 5,
        "scope_to_event": False, "opportunity_sources": []}
    ok = clean_ads_settings({"ads_brand_group": "  Forum   Springfield ", "ads_start_on": "2026-11-15",
                             "member_conversion_rate": "0.25", "seat_margin_pct": 40,
                             "min_paid_seats_for_trend": 3}, strict=True)
    assert ok["ads_brand_group"] == "Forum Springfield" and ok["ads_start_on"] == "2026-11-15"
    assert ok["member_conversion_rate"] == 0.25 and ok["seat_margin_pct"] == 40
    assert ok["min_paid_seats_for_trend"] == 3
    for bad in ({"member_conversion_rate": 1.5}, {"seat_margin_pct": 140}, {"ads_start_on": "soon"},
                {"min_paid_seats_for_trend": 0}, {"member_annual_value": "lots"}, {"nope": 1}):
        with pytest.raises(ValueError):
            clean_ads_settings(bad, strict=True)
    # A bad stored value is dropped on read, never raised.
    assert clean_ads_settings({"member_conversion_rate": 9})["member_conversion_rate"] is None


# ── the migration: additive only, existing rows kept ──────────────────────────────────────
def _module():
    spec = importlib.util.spec_from_file_location("mig0119", MIGRATION)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _run(conn, fn):
    with Operations.context(MigrationContext.configure(conn)):
        fn()


def test_the_migration_is_the_single_head_and_fits_the_version_column():
    mod = _module()
    assert mod.down_revision == "0118_forum_event_scope"
    assert len(mod.revision) <= 32
    assert ForumEvent.__table__.c["ads_settings"].nullable
    script = ScriptDirectory.from_config(Config(str(ROOT / "alembic.ini")))
    heads = script.get_heads()
    assert len(heads) == 1                                  # one head, with this revision on its path
    assert mod.revision in {r.revision for r in script.iterate_revisions(heads[0], "base")}
    text = MIGRATION.read_text().upper()
    for word in ("DROP TABLE", "DELETE FROM", "TRUNCATE", "UPDATE "):
        assert word not in text


def test_upgrade_keeps_every_existing_event_guest_and_weekly_row(tmp_path):
    eng = sa.create_engine(f"sqlite:///{(tmp_path / 'm.db').as_posix()}")
    with eng.begin() as conn:
        conn.execute(sa.text(
            "CREATE TABLE forum_event (id CHAR(36) PRIMARY KEY, name TEXT, slug TEXT, guest_goal INT,"
            " paid_tags TEXT, goal_basis TEXT, updated_at TEXT)"))
        conn.execute(sa.text(
            "CREATE TABLE forum_event_guest (id CHAR(36) PRIMARY KEY, event_id CHAR(36),"
            " contact_id TEXT, kind TEXT, tags TEXT)"))
        conn.execute(sa.text(
            "CREATE TABLE forum_event_weekly (id CHAR(36) PRIMARY KEY, event_id CHAR(36),"
            " week_start TEXT, guests INT, paid INT)"))
        conn.execute(sa.text(
            "INSERT INTO forum_event VALUES ('e1', 'Q4 event', 'q4', 60, '[\"x paid\"]', 'paid', '2026-10-01')"))
        for i in range(24):
            conn.execute(sa.text("INSERT INTO forum_event_guest VALUES (:id, 'e1', :c, 'guest', '[]')"),
                         {"id": f"g{i}", "c": f"c{i}"})
        conn.execute(sa.text("INSERT INTO forum_event_weekly VALUES ('w1', 'e1', '2026-09-28', 24, 20)"))

    def snapshot(conn):
        return {t: [tuple(r) for r in conn.execute(sa.text(f"SELECT * FROM {t} ORDER BY id"))]
                for t in ("forum_event", "forum_event_guest", "forum_event_weekly")}

    with eng.connect() as conn:
        before = snapshot(conn)
    mod = _module()
    with eng.begin() as conn:
        _run(conn, mod.upgrade)
        _run(conn, mod.upgrade)          # repeatable
    with eng.connect() as conn:
        after = snapshot(conn)
        cols = [c["name"] for c in sa.inspect(conn).get_columns("forum_event")]
        assert "ads_settings" in cols
        assert conn.execute(sa.text("SELECT ads_settings FROM forum_event")).scalar() is None
    # Every pre-existing row is still there with every value it had; the event row only gained
    # a trailing NULL.
    assert after["forum_event_guest"] == before["forum_event_guest"]
    assert after["forum_event_weekly"] == before["forum_event_weekly"]
    assert [r[:-1] for r in after["forum_event"]] == before["forum_event"]
    assert len(after["forum_event_guest"]) == 24


# ── through compute_event, with the database ──────────────────────────────────────────────
@pytest.fixture
async def springfield():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    async with SessionLocal() as s:
        t = Tenant(slug=f"fea-{uuid.uuid4().hex[:8]}", name="EventAds")
        s.add(t)
        await s.flush()
        b = Business(tenant_id=t.id, key=f"ea{uuid.uuid4().hex[:4]}", name="Event business",
                     tag="ea", kind="membership", sort_order=0)
        s.add(b)
        await s.flush()
        integ = Integration(tenant_id=t.id, provider="meta_ads", business_id=b.id, status="connected")
        s.add(integ)
        await s.flush()
        acct = AdAccount(tenant_id=t.id, integration_id=integ.id, business_id=b.id, platform="meta",
                         external_id="act_fake",
                         name="Fake account", currency="USD", timezone_name="America/Denver",
                         group_rules=[{"match": "contains", "value": "springfield", "label": "Forum Springfield"}],
                         funnel_override={"forum": {"paid_amount": 500, "paid_tags": ["springfield guest paid"]}})
        s.add(acct)
        await s.flush()
        mine = AdCampaign(tenant_id=t.id, ad_account_id=acct.id, external_id="cmp-spr",
                          name="Springfield Seat Push")
        other = AdCampaign(tenant_id=t.id, ad_account_id=acct.id, external_id="cmp-oth",
                           name="Another Brand Push")
        s.add_all([mine, other])
        await s.flush()
        s.add(Ad(tenant_id=t.id, ad_account_id=acct.id, campaign_id=mine.id, external_id="ad-spr-1",
                 name="Springfield hook", adset_external_id="as-spr", adset_name="Springfield broad"))
        for cid, ext, day, spend in ((mine.id, "cmp-spr", dt.date(2026, 11, 10), 100),   # before start
                                     (mine.id, "cmp-spr", dt.date(2026, 11, 16), 300),
                                     (mine.id, "cmp-spr", dt.date(2026, 12, 5), 300),
                                     (other.id, "cmp-oth", dt.date(2026, 12, 5), 999)):   # other brand
            s.add(AdInsightDaily(tenant_id=t.id, ad_account_id=acct.id, level="campaign",
                                 object_external_id=ext, campaign_id=cid, occurred_on=day,
                                 spend=Decimal(str(spend))))
        ev = ForumEvent(tenant_id=t.id, business_id=b.id, name="Springfield guest night",
                        slug="springfield", status="selling", starts_on=dt.date(2026, 12, 20),
                        window_start=dt.date(2026, 11, 1), window_end=dt.date(2026, 12, 20),
                        guest_tags=["springfield guest"], guest_goal=20, vip_price=Decimal("500"),
                        stage_map=FE.DEFAULT_STAGE_MAP)
        s.add(ev)
        await s.flush()
        sig = FE.scope_sig(ev)
        paid_tag = ["springfield guest", "springfield guest paid"]
        for cid, tags, comped in (("c-ad-1", paid_tag, False), ("c-ad-2", paid_tag, False),
                                  ("c-member", paid_tag, False), ("c-comp", ["springfield guest"], True)):
            s.add(ForumEventGuest(tenant_id=t.id, event_id=ev.id, contact_id=cid, kind="guest",
                                  group="registered", tags=tags, scope_sig=sig, is_comped=comped,
                                  registered_on=dt.date(2026, 11, 20)))
        s.add(ForumEventWeekly(tenant_id=t.id, event_id=ev.id, week_start=dt.date(2026, 11, 30),
                               guests=4, paid=3, scope_sig=sig))
        pays = (("c-ad-1", dt.date(2026, 12, 5), {"utm_source": "meta", "utm_campaign": "Springfield Seat Push",
                                                    "utm_id": "cmp-spr"}),
                ("c-ad-2", dt.date(2026, 11, 20), {"utm_source": "meta", "utm_id": "cmp-spr"}),
                ("c-member", dt.date(2026, 12, 6), {}))
        for cid, day, utm in pays:
            s.add(MetricRecord(tenant_id=t.id, business_id=b.id, source="ghl", kind="payment",
                               external_id=f"pay-{cid}", name=f"Fake {cid}", status="succeeded",
                               amount=Decimal("500"), occurred_on=day,
                               meta={"contact_id": cid, "charge_id": f"ch-{cid}", **utm}))
        await s.commit()
        yield {"tid": t.id, "eid": ev.id}


async def _compute(env, **settings):
    async with SessionLocal() as s:
        ev = await s.get(ForumEvent, env["eid"])
        if settings:
            ev.ads_settings = settings
            await s.commit()
            ev = await s.get(ForumEvent, env["eid"])
        return await FE.compute_event(s, env["tid"], ev, today=TODAY)


async def test_an_event_without_ads_settings_reads_exactly_as_before(springfield):
    out = await _compute(springfield)
    assert out["ads"]["enabled"] is False
    assert "Forum Springfield" in out["ads"]["groups"]       # offered in the settings drawer
    reg = out["registration"]
    assert reg["paid"] == 3 and reg["guests"] == 4 and reg["comped"] == 1 and reg["toward_goal"] == 3
    assert out["momentum"]["paid"]["now"] == 3
    assert out["event"]["ads_settings"]["ads_brand_group"] is None


async def test_the_tiles_from_stored_rows_for_a_settings_only_event(springfield):
    out = await _compute(springfield, ads_brand_group="Forum Springfield", ads_start_on="2026-11-15",
                         member_conversion_rate=0.2, member_annual_value=10000, seat_margin_pct=50,
                         min_paid_seats_for_trend=2)
    ads = out["ads"]
    assert ads["enabled"] is True
    assert ads["spend"] == 600.0                  # before the start date and the other brand left out
    assert ads["paid"] == {"all": 3, "tied": 2, "untied": 1}   # the member's seat is not from an ad
    assert ads["cost_per_paid"] == {"tied": 300.0, "all": 200.0}
    assert ads["seats_needed"] == 17 and ads["projected_spend"] == 5100.0
    assert ads["break_even"] == 1500.0 and ads["over_break_even"] is False
    assert ads["pace"]["last7"] == 2 and ads["pace"]["state"] == "behind"
    # The seat count itself is unchanged by the ads block.
    assert out["registration"]["paid"] == 3


async def test_the_settings_save_validates_and_round_trips():
    from app.seed import seed
    from tests.test_forum_event import _api, _token
    await seed()
    tok = await _token()
    async with SessionLocal() as s:
        biz = (await s.execute(select(Business).where(Business.key == "springb"))).scalar_one()
        ev = ForumEvent(tenant_id=biz.tenant_id, business_id=biz.id, name="Fake ads event",
                        slug=f"fake-{uuid.uuid4().hex[:6]}", is_active=False)
        s.add(ev)
        await s.commit()
        eid = ev.id
    try:
        path = f"/api/v1/businesses/springb/events/{eid}"
        r = await _api("put", path, tok, json={"ads_settings": {"member_conversion_rate": 3}})
        assert r.status_code == 400 and "between" in r.text
        r = await _api("put", path, tok, json={"ads_settings": {
            "ads_brand_group": "Forum Springfield", "ads_start_on": "2026-11-15", "seat_margin_pct": 60}})
        assert r.status_code == 200, r.text
        async with SessionLocal() as s:
            saved = (await s.get(ForumEvent, eid)).ads_settings
        assert saved["ads_brand_group"] == "Forum Springfield" and saved["seat_margin_pct"] == 60
        assert saved["min_paid_seats_for_trend"] == 5
    finally:
        async with SessionLocal() as s:
            await s.delete(await s.get(ForumEvent, eid))
            await s.commit()


# ── the morning digest's Forum line ───────────────────────────────────────────────────────
async def test_the_digest_reports_the_paid_rung_with_the_tied_cost(monkeypatch):
    from types import SimpleNamespace as NS
    from app.services import ads_digest as D

    people = [{"name": "A", "tied_to_ad": True}, {"name": "B", "tied_to_ad": True},
              {"name": "C", "tied_to_ad": False}]

    async def fake_funnels(*_a, **_k):
        return {
            "forum": {"title": "The Forum", "spend": 900.0, "rungs": [
                {"key": "seat", "label": "VIP guest seat", "n": 7, "cost_per": 128.57, "people": []},
                {"key": "paid", "label": "Paid seat", "n": 3, "cost_per": 300.0, "people": people}]},
            "edge": {"title": "The Edge", "spend": 50.0, "rungs": [
                {"key": "purchase", "label": "Purchase", "n": 1, "cost_per": 50.0, "people": []}]},
        }

    async def no_recs(*_a, **_k):
        return []

    monkeypatch.setattr(D, "build_brand_funnels", fake_funnels)
    monkeypatch.setattr(D, "recommendation_items", no_recs)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    async with SessionLocal() as s:
        acct = NS(id=uuid.uuid4(), tenant_id=uuid.uuid4(), business_id=None, group_rules=None, name="Fake",
                  weekly_budgets={}, funnel_override=None)
        body = await D.compose(s, acct, TODAY)
    forum, edge = body["seats"]
    assert forum["seats"] == 3 and forum["label"] == "Paid seat"     # the paid rung, not the stage
    assert forum["cost_per_seat"] == 300.0
    assert forum["tied"] == 2 and forum["cost_per_tied"] == 450.0
    assert edge["seats"] == 1 and "tied" not in edge                  # the Edge is unchanged
    text = D.render_text(body)
    assert "The Forum: 3 paid seats at $300 each; 2 tied to an ad at $450 each" in text
