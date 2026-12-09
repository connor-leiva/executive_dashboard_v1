"""The Follow Up Boss tracking rows on the lending board, the loan-destination counts, and the
Flywheel's lost-to fix. docs/specs/axcion_fub_tags_spec.md §5.4, §5.5, §7.

One small brokerage, week of Mon 2026-10-12. Tag names never appear: a lead carries only the KEYS
("zhl", "sympli_intro") of the workspace's configured tags, which is all these rows read.
"""
import datetime as dt
import json
import uuid
from decimal import Decimal

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app.db import SessionLocal, engine
from app.main import app
from app.models import (Agent, Base, Business, Domain, Integration, Lead, ScorecardGroup, ScorecardMetric,
                        Tenant, Transaction, User)
from app.security import enc, hash_pw, make_token
from app.seed_sympli_scorecard import load_data, load_sympli_scorecard
from app.services import metrics, roles
from app.services import scorecard_resolvers as R
from app.services import scorecard_sympli as Y
from app.services import sympli_tracking as K
from app.services import tracking_tags as tt
from app.services.scorecard_resolvers import UNAVAILABLE

W = (dt.date(2026, 10, 12), dt.date(2026, 10, 18))
IN_W, BEFORE_W = dt.date(2026, 10, 14), dt.date(2026, 9, 1)
SLC, DAVIS = 43957, 43958
SYMPLI, OTHER_PLACEHOLDER, NOT_SELECTED, BANK, ZHL, SELLER = 155743, 99, 98, 77, 66, 12
NAMES = {str(SYMPLI): "Sympli Mortgage of Utah", str(OTHER_PLACEHOLDER): "Mortgage (Other)",
         str(NOT_SELECTED): "No Mortgage Vendor Selected", str(BANK): "Big Bank Mortgage",
         str(ZHL): "Zillow Home Loans", str(SELLER): "Seller Finance"}
TRANSPORT = ASGITransport(app=app)


def _tracking(enabled=True, ready=True, **extra) -> dict:
    """FUB settings with both tags configured, and fub_state saying each was read in full."""
    stored = tt.with_revisions({}, tt.validate({"enabled": enabled, "tags": {
        "zhl": {"fub_tag": "tag_a"}, "sympli_intro": {"fub_tag": "tag_b"}}, **extra}))
    now = dt.datetime.now(dt.timezone.utc).isoformat()
    keys = {k: {"fp": tt.key_fingerprint(stored, k) if ready else "stale", "complete_at": now, "flagged": 1}
            for k in tt.KEYS}
    return {"tracking_tags": stored, "fub_state": {"tracking_tags": {"keys": keys, "filter": "ok"}}}


@pytest.fixture
async def world():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    async with SessionLocal() as s:
        t = Tenant(slug=f"st-{uuid.uuid4().hex[:8]}", name="Tracking", status="active", plan="portfolio")
        s.add(t); await s.flush()
        s.add(Domain(tenant_id=t.id, hostname=f"{t.slug}.localhost", is_primary=True))
        re_b = Business(tenant_id=t.id, key="ulrg", name="Brokerage", tag="re", kind=roles.REAL_ESTATE, sort_order=0)
        jv_b = Business(tenant_id=t.id, key="sympli", name="Lender", tag="jv", kind=roles.COMMISSION_JV, sort_order=1)
        s.add_all([re_b, jv_b]); await s.flush()
        now = dt.datetime.now(dt.timezone.utc)
        sisu = Integration(tenant_id=t.id, provider="sisu", business_id=re_b.id, status="connected", last_synced_at=now,
                           config={"sympli_mortgage_vids": [SYMPLI], "cash_vids": [SELLER], "lender_names": NAMES})
        fub_i = Integration(tenant_id=t.id, provider="fub", business_id=re_b.id, status="connected",
                            access_token_enc=enc("fka_test"), config=_tracking())
        s.add_all([sisu, fub_i]); await s.flush()
        ag = {}
        for nm, office in (("Zed Young", SLC), ("Amy Adams", SLC), ("Mo Moss", DAVIS)):
            a = Agent(tenant_id=t.id, business_id=re_b.id, source="sisu", external_id=nm, name=nm,
                      is_active=True, sisu_group_ids=[office])
            s.add(a); await s.flush()
            ag[nm.split()[0]] = a.id
        await s.commit()
        yield {"tid": t.id, "re": re_b.id, "jv": jv_b.id, "ag": ag, "fub": fub_i.id, "host": f"{t.slug}.localhost"}


async def _lead(w, n, tags=None, origin=None):
    async with SessionLocal() as s:
        l = Lead(tenant_id=w["tid"], business_id=w["re"], source="fub", external_id=str(n), origin=origin,
                 name=f"Client {n}", tracking_tags=tags, tracking_tags_at=dt.datetime.now(dt.timezone.utc))
        s.add(l)
        await s.commit()
        return l.id


async def _deal(w, n, agent, lead_type, *, lead=None, side="buy", status="active", appt=None, contract=None,
                close=None, vid=None, email=None, price=400000):
    async with SessionLocal() as s:
        s.add(Transaction(tenant_id=w["tid"], business_id=w["re"], source="sisu", external_id=f"d{n}", side=side,
                          status=status, sale_price=Decimal(price), buyer_name=f"Buyer {n}", agent_id=w["ag"][agent],
                          lead_type=lead_type, lead_id=lead, appt_met_date=appt, contract_date=contract,
                          close_date=close, mortgage_vid=vid, buyer_email=email))
        await s.commit()


async def _appointments(w):
    """d1, d2 tagged intro; d3 linked, untagged; d4 not linked; d5/d6 Zillow; d7-d9 outside the set."""
    await _deal(w, 1, "Zed", "Realtor.com", lead=await _lead(w, 1, ["sympli_intro"]), appt=IN_W)
    await _deal(w, 2, "Amy", "Pond", lead=await _lead(w, 2, ["sympli_intro"]), appt=IN_W)
    await _deal(w, 3, "Mo", "Realtor.com", lead=await _lead(w, 3), appt=IN_W)
    await _deal(w, 4, "Amy", "Realtor.com", appt=IN_W)
    await _deal(w, 5, "Zed", "Zillow Flex", lead=await _lead(w, 5, ["zhl"]), appt=IN_W)
    await _deal(w, 6, "Mo", "Zillow Preferred", lead=await _lead(w, 6), appt=IN_W)
    await _deal(w, 7, "Zed", "Realtor.com", lead=await _lead(w, 7, ["sympli_intro"]), appt=IN_W, status="dead")
    await _deal(w, 8, "Zed", "Realtor.com", lead=await _lead(w, 8, ["sympli_intro"]), appt=BEFORE_W)
    await _deal(w, 9, "Zed", "Realtor.com", lead=await _lead(w, 9, ["sympli_intro"]), appt=IN_W, side="sell")


async def _contracts(w):
    """Sympli, no lender, a placeholder, another lender, cash, a Zillow deal and a sphere ZHL deal."""
    await _deal(w, 21, "Zed", "Realtor.com", contract=IN_W, vid=SYMPLI, status="pending")
    await _deal(w, 22, "Amy", "Pond", contract=IN_W, vid=None, status="pending")
    await _deal(w, 23, "Mo", "Realtor.com", contract=IN_W, vid=OTHER_PLACEHOLDER, status="pending")
    await _deal(w, 24, "Amy", "Realtor.com", contract=IN_W, vid=BANK, status="pending")
    await _deal(w, 25, "Zed", "Realtor.com", contract=IN_W, vid=SELLER, status="pending")
    await _deal(w, 26, "Mo", "Zillow Flex", contract=IN_W, vid=SYMPLI, status="pending")
    await _deal(w, 27, "Zed", "SOI", contract=IN_W, vid=ZHL, status="pending")


async def _run(key, w, **group):
    async with SessionLocal() as s:
        return await R.RESOLVERS[key](s, w["tid"], w["jv"], *W, group=group or None)


async def _set_fub(w, config):
    async with SessionLocal() as s:
        integ = await s.get(Integration, w["fub"])
        integ.config = config
        await s.commit()


# ── the three rows ───────────────────────────────────────────────────────────────────────────

async def test_intro_rate_counts_linked_team_lead_appointments(world):
    await _appointments(world)
    assert await _run("sympli_intro_rate", world) == 66.7          # d1, d2 of d1-d3
    assert await _run("sympli_intro_rate", world, sisu_group_id=SLC) == 100.0
    assert await _run("sympli_intro_rate", world, sisu_group_id=DAVIS) == 0.0
    assert await _run("zhl_tag_rate", world) == 50.0                # d5 of d5, d6


async def test_a_tag_that_is_unset_off_or_half_read_cannot_be_looked_at(world):
    await _appointments(world)
    await _set_fub(world, _tracking(ready=False))
    assert await _run("sympli_intro_rate", world) is UNAVAILABLE
    await _set_fub(world, _tracking(enabled=False))
    assert await _run("zhl_tag_rate", world) is UNAVAILABLE
    await _set_fub(world, {})
    assert await _run("sympli_intro_rate", world) is UNAVAILABLE
    assert await _run("sympli_attach_team_leads", world) is not UNAVAILABLE, "the attach row needs no tag"


async def test_a_window_with_no_appointments_is_none_not_zero(world):
    assert await _run("sympli_intro_rate", world) is None


async def test_attach_team_leads_keeps_unknown_lenders_in_the_total(world):
    await _contracts(world)
    # d21-d24 and d27 (sphere counts as a team lead until defined); cash d25 and Zillow d26 are out.
    assert await _run("sympli_attach_team_leads", world) == 20.0
    await _set_fub(world, _tracking(team_lead_sources=["Realtor.com", "pond"]))
    assert await _run("sympli_attach_team_leads", world) == 25.0, "SOI isn't a team lead once defined"


async def test_zillow_can_be_defined_by_the_leads_own_source(world):
    await _deal(world, 31, "Zed", "Internet", lead=await _lead(world, 31, ["zhl"], origin="Zillow Flex"), appt=IN_W)
    await _deal(world, 32, "Amy", "Zillow", lead=await _lead(world, 32), appt=IN_W)
    assert await _run("zhl_tag_rate", world) == 0.0                 # default: Sisu lead_type only
    await _set_fub(world, _tracking(zillow_sources=["zillow flex"]))
    assert await _run("zhl_tag_rate", world) == 100.0               # FUB's source names d31 Zillow


async def test_every_new_row_is_track_only_in_the_seed():
    rows = [m for g in load_data()["groups"] for m in g.get("metrics", [])
            if m.get("resolver_key") in K.KEYS]
    assert len(rows) == 12 and all(m["goal"] == 0 for m in rows)
    assert {m["resolver_key"] for m in rows} == set(K.KEYS) <= Y.AGENT_LEVEL_KEYS
    assert not any("pre-approval" in m["name"].lower() for m in rows)


# ── the drill ────────────────────────────────────────────────────────────────────────────────

async def test_the_drill_lists_by_agent_and_shows_what_it_left_out(world):
    await _appointments(world)
    async with SessionLocal() as s:
        d = await K.drill("sympli_intro_rate", s, world["tid"], *W)
    assert [(r["agent"], r["captured"]) for r in d["records"]] == [
        ("Amy Adams", True), ("Mo Moss", False), ("Zed Young", True)], "A to Z by agent, never by count"
    assert [(r["agent"], r["detail"]) for r in d["excluded"]] == [("Amy Adams", "Not linked to a Follow Up Boss lead")]
    assert d["notes"][0].startswith("1 deal of 4 in this window is not linked")
    assert any("Team leads are not defined" in n for n in d["notes"])
    assert d["flag_label"] == "Intro made" and d["order"] == "agent"


async def test_the_attach_drill_counts_unknown_lenders_on_their_own(world):
    await _contracts(world)
    async with SessionLocal() as s:
        d = await K.drill("sympli_attach_team_leads", s, world["tid"], *W)
    labels = {r["id"]: (r["captured"], r["detail"]) for r in d["records"]}
    assert labels == {"d21": (True, "Sympli"), "d22": (False, "Unknown"), "d23": (False, "Unknown"),
                      "d24": (False, "Other named lender"), "d27": (False, "ZHL")}
    assert d["notes"][0].startswith("2 deals of 5 have no lender recorded")
    assert [r["agent"] for r in d["records"]] == sorted(r["agent"] for r in d["records"])


async def _headers(w, role="member", tabs=None):
    async with SessionLocal() as s:
        u = User(tenant_id=w["tid"], email=f"{uuid.uuid4().hex[:6]}@x.test", name="x", password_hash=hash_pw("pw123456"),
                 role=role, status="active", tab_access=tabs, token_version=0)
        s.add(u)
        await s.commit()
        return {"Authorization": f"Bearer {make_token(u.id, w['tid'], 0)}", "x-tenant-host": w["host"]}


async def test_the_drills_are_leadership_only_and_the_headline_is_not(world):
    await _appointments(world)
    async with SessionLocal() as s:
        await load_sympli_scorecard(s, world["tid"])
        metric = (await s.execute(select(ScorecardMetric).join(ScorecardGroup, ScorecardMetric.group_id == ScorecardGroup.id)
                                  .where(ScorecardGroup.tenant_id == world["tid"], ScorecardGroup.key == "lead_source",
                                         ScorecardMetric.resolver_key == "sympli_intro_rate"))).scalar_one()
    member = await _headers(world, tabs=["sympli"])
    owner = await _headers(world, role="owner")
    q = f"/api/v1/ulrg/metric/{metric.id}/records?week_start=2026-10-12&week_end=2026-10-18"
    async with AsyncClient(transport=TRANSPORT, base_url="http://testserver") as c:
        r = await c.get(q, headers=member)
        assert r.status_code == 200 and r.json()["restricted"] is True and r.json()["records"] == []
        assert "excluded" not in r.json() and "notes" not in r.json(), "nothing about the deals leaks"
        r = await c.get(q, headers=owner)
        assert r.status_code == 200 and "restricted" not in r.json()
        assert [x["agent"] for x in r.json()["records"]] == ["Amy Adams", "Mo Moss", "Zed Young"]
        assert r.json()["source_label"] == "Sisu and Follow Up Boss"
        board = await c.get("/api/v1/ulrg/scorecard?scope=sympli", headers=member)
        assert board.status_code == 200 and "Sympli Intro Rate" in board.text


# ── loan destination ─────────────────────────────────────────────────────────────────────────

async def _closings(w):
    c = dt.date(2026, 10, 2)
    await _deal(w, 41, "Zed", "Realtor.com", status="closed", close=c, vid=SYMPLI, email="a@x.test")
    await _deal(w, 42, "Amy", "Pond", status="closed", close=c, vid=OTHER_PLACEHOLDER, email="b@x.test")
    await _deal(w, 43, "Mo", "Zillow Flex", status="closed", close=c, vid=ZHL, email="c@x.test")
    await _deal(w, 44, "Mo", "Realtor.com", status="closed", close=c, vid=SELLER, email="d@x.test")
    await _deal(w, 45, "Zed", "SOI", status="closed", close=c, vid=BANK, email="e@x.test")
    await _deal(w, 46, "Amy", "Realtor.com", status="closed", close=c, vid=None, email="f@x.test")


def test_lender_buckets_read_sisu_placeholders_as_unknown():
    b = lambda vid: K.lender_bucket(vid, {SYMPLI}, {SELLER}, NAMES)   # noqa: E731
    assert [b(v) for v in (SYMPLI, ZHL, BANK, OTHER_PLACEHOLDER, NOT_SELECTED, None, 12345, SELLER)] == [
        "sympli", "zhl", "other", "unknown", "unknown", "unknown", "unknown", "cash"]
    assert K.lender_bucket(5, set(), set(), {"5": "Seller Finance"}) == "cash", "by name, even if not listed"
    assert K.lender_bucket(5, set(), set(), {"5": "Mortgage (None)"}) == "unknown"


async def test_loan_destinations_by_office_and_lead_source_carry_no_names(world):
    await _closings(world)
    async with SessionLocal() as s:
        await load_sympli_scorecard(s, world["tid"])
    outsider = await _headers(world, tabs=["ulrg"])
    member = await _headers(world, tabs=["sympli"])
    q = "/api/v1/ulrg/sympli/loan-destinations?start=2026-10-01&end=2026-10-31"
    async with AsyncClient(transport=TRANSPORT, base_url="http://testserver") as c:
        assert (await c.get(q, headers=outsider)).status_code == 403
        r = await c.get(q, headers=member)
    assert r.status_code == 200
    d = r.json()
    assert {k: d["overall"][k] for k in ("sympli", "zhl", "other", "unknown", "cash", "total")} == {
        "sympli": 1, "zhl": 1, "other": 1, "unknown": 2, "cash": 1, "total": 6}
    assert d["overall"]["unknown_pct"] == 40.0 and d["overall"]["sympli_pct"] == 20.0
    offices = {o["key"]: o["total"] for o in d["offices"]}
    assert offices["slc"] == 4 and offices["davis"] == 2
    sources = {x["key"]: x["total"] for x in d["lead_sources"]}
    assert sources == {"zillow": 1, "realtor": 3, "sphere": 2}
    flat = json.dumps(d)
    assert not any(n in flat for n in ("Zed", "Amy", "Mo Moss", "Buyer ", "@x.test"))


# ── the Flywheel's lost-to list ──────────────────────────────────────────────────────────────

async def test_sisu_placeholders_are_not_a_named_competitor_on_the_flywheel(world):
    await _closings(world)
    async with SessionLocal() as s:
        ctx = await metrics.build_sympli_ctx(s, world["tid"])
        cap = await metrics.sympli_capture(ctx, s, world["tid"], dt.date(2026, 10, 1), dt.date(2026, 10, 31))
    assert dict(cap["lost"]) == {"Unknown / not recorded": 2, "Zillow Home Loans": 1, "Big Bank Mortgage": 1}
    # Labels only: the same deals are counted, and the per-agent tally is what it always was.
    assert len(cap["fin"]) == 5 and len(cap["cap_ids"]) == 1
    ag = world["ag"]
    assert cap["tally"] == {ag["Zed"]: {"buys": 2, "caps": 1}, ag["Amy"]: {"buys": 2, "caps": 0},
                            ag["Mo"]: {"buys": 1, "caps": 0}}
