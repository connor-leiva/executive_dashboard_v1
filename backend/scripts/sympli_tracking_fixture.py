"""Development fixture for the Follow Up Boss tracking rows on the Sympli lending board, on the
`springb` workspace that `python -m app.seed` builds (run scripts.lead_source_fixture first, for the
brokerage's agents).

    python -m app.seed
    python -m scripts.lead_source_fixture
    python -m scripts.sympli_tracking_fixture              # tags set and read
    python -m scripts.sympli_tracking_fixture --tags none  # the card's empty state
    python -m scripts.sympli_tracking_fixture --tags no-people

DEVELOPMENT ONLY, like app.seed: it refuses to run against a deployed database. Everything it writes is
invented: the buyers, the deals, the lender list and the tag names, which are the placeholders `tag_a`
and `tag_b` because nobody has confirmed the real ones (docs/specs/axcion_fub_tags_spec.md §2 rule 1).
It exists so the screenshots in the pull request can show the screens with something in them.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import datetime as dt
import random
from decimal import Decimal

from sqlalchemy import delete, select
from sqlalchemy.orm.attributes import flag_modified

from app.db import SessionLocal
from app.models import (Agent, Business, Integration, Lead, ScorecardGroup, ScorecardMetric, Tenant,
                        Transaction)
from app.security import enc
from app.seed_sympli_scorecard import load_sympli_scorecard
from app.services import sympli_tracking, tracking_tags as tt
from app.services.scorecard_resolvers import RESOLVERS, _recent_weeks, _write
from app.startup_checks import is_deployed

RNG = random.Random(20261209)
PREFIX = "stf-"
OFFICES = (43957, 43958, 45345)              # the board's Salt Lake City, Davis and Utah County groups
SYMPLI, OTHER_PLACEHOLDER, NOT_SELECTED, BANK, CREDIT_UNION, ZHL, SELLER = (
    900001, 900002, 900003, 900004, 900005, 900006, 900007)
LENDERS = {str(SYMPLI): "Sympli Mortgage of Utah", str(OTHER_PLACEHOLDER): "Mortgage (Other)",
           str(NOT_SELECTED): "No Mortgage Vendor Selected", str(BANK): "Example Bank Mortgage",
           str(CREDIT_UNION): "Sample Credit Union Mortgage", str(ZHL): "Zillow Home Loans",
           str(SELLER): "Seller Finance"}
SOURCES = ["Realtor.com"] * 4 + ["Pond"] * 2 + ["Zillow Flex"] * 3 + ["SOI"] * 2 + ["Opcity"]
FIRST = ["Ava", "Liam", "Sofia", "Noah", "Isla", "Ethan", "Mila", "Lucas", "Aria", "Mason", "Zoe", "Owen",
         "Hazel", "Caleb", "Nora", "Wyatt", "Leah", "Eli", "Ruby", "Jonah"]
LAST = ["Nguyen", "Carter", "Patel", "Brooks", "Larsen", "Hughes", "Diaz", "Fischer", "Morales", "Price",
        "Kimura", "Lindqvist", "Ochoa", "Barrett", "Holm", "Sato"]


def _tracking(mode: str) -> tuple[dict, dict]:
    """(the tracking_tags settings block, the tag pass's saved state) for the card state asked for."""
    if mode == "none":
        return tt.default_config(), {}
    stored = tt.with_revisions({}, tt.validate({"enabled": True, "tags": {
        "zhl": {"fub_tag": "tag_a"}, "sympli_intro": {"fub_tag": "tag_b"}}}))
    now = dt.datetime.now(dt.timezone.utc).isoformat()
    keys = {k: {"fp": tt.key_fingerprint(stored, k), "since": now, "complete_at": now, "last_at": now, "found": 0}
            for k in tt.KEYS}
    if mode == "no-people":
        keys["zhl"]["flagged"] = 0
        keys["sympli_intro"].pop("complete_at")      # still on its first read
    return stored, {"keys": keys, "filter": "ok", "filter_at": now, "reread_at": now}


async def main(mode: str) -> None:
    if is_deployed():
        raise SystemExit("[refused] the Sympli tracking fixture is for a laptop database only.")
    async with SessionLocal() as s:
        t = (await s.execute(select(Tenant).where(Tenant.slug == "springb"))).scalar_one()
        ulrg = (await s.execute(select(Business).where(Business.tenant_id == t.id, Business.key == "ulrg"))).scalar_one()
        sympli = (await s.execute(select(Business).where(Business.tenant_id == t.id, Business.key == "sympli"))).scalar_one()
        cfg = dict(t.config or {})
        if not cfg.get("fiscal_quarters"):
            cfg["fiscal_quarters"] = [{"key": "2026Q4", "start": "2026-10-31", "end": "2027-01-31"}]
            t.config = cfg
        await s.commit()
        await load_sympli_scorecard(s, t.id)
        now = dt.datetime.now(dt.timezone.utc)

        sisu = (await s.execute(select(Integration).where(Integration.tenant_id == t.id,
                                                          Integration.provider == "sisu"))).scalars().first()
        if sisu is None:
            sisu = Integration(tenant_id=t.id, provider="sisu", business_id=ulrg.id, status="connected")
            s.add(sisu)
        sisu.status, sisu.last_synced_at = "connected", now
        sisu.config = {**(sisu.config or {}), "sympli_mortgage_vids": [SYMPLI], "cash_vids": [SELLER],
                       "lender_names": LENDERS}

        fub = (await s.execute(select(Integration).where(Integration.tenant_id == t.id,
                                                         Integration.provider == "fub"))).scalars().first()
        if fub is None:
            fub = Integration(tenant_id=t.id, provider="fub", business_id=ulrg.id, status="connected",
                              access_token_enc=enc("fka_dev_fixture"))
            s.add(fub)
        fub.status = "connected"
        block, state = _tracking(mode)
        fub_state = dict((fub.config or {}).get("fub_state") or {})
        fub_state[tt.STATE_KEY] = state
        fub.config = {**(fub.config or {}), "tracking_tags": block, "fub_state": fub_state}

        agents = (await s.execute(select(Agent).where(Agent.tenant_id == t.id, Agent.source == "sisu",
                                                      Agent.business_id == ulrg.id).order_by(Agent.name))).scalars().all()
        if not agents:
            raise SystemExit("No Sisu agents on ULRG + Team. Run python -m scripts.lead_source_fixture first.")
        for i, a in enumerate(agents):
            a.sisu_group_ids = [OFFICES[i % len(OFFICES)]]

        await s.execute(delete(Transaction).where(Transaction.tenant_id == t.id,
                                                  Transaction.external_id.like(f"{PREFIX}%")))
        await s.execute(delete(Lead).where(Lead.tenant_id == t.id, Lead.external_id.like(f"{PREFIX}%")))
        await s.flush()

        today = now.date()
        n_people = {"zhl": 0, "sympli_intro": 0}
        for i in range(140):
            agent = agents[i % len(agents)]
            src = RNG.choice(SOURCES)
            zillow = src.startswith("Zillow")
            appt = today - dt.timedelta(days=RNG.randint(0, 90))
            linked = RNG.random() < 0.85
            tags = None
            if linked and mode != "none":
                hit = RNG.random() < (0.55 if zillow else 0.42)
                tags = (["zhl"] if zillow else ["sympli_intro"]) if hit else None
                if mode == "no-people" and tags == ["zhl"]:
                    tags = None
            lead_id = None
            name = f"{RNG.choice(FIRST)} {RNG.choice(LAST)}"
            if linked:
                lead = Lead(tenant_id=t.id, business_id=ulrg.id, source="fub", external_id=f"{PREFIX}{i}", name=name,
                            origin=src, stage="Active Client", tracking_tags=tags,
                            tracking_tags_at=now if mode != "none" else None)
                s.add(lead)
                await s.flush()
                lead_id = lead.id
                for k in tags or []:
                    n_people[k] += 1
            contract = appt + dt.timedelta(days=RNG.randint(5, 30)) if RNG.random() < 0.6 else None
            closed = contract is not None and contract + dt.timedelta(days=30) <= today
            vid = None
            if contract:
                vid = RNG.choices([SYMPLI, ZHL if zillow else BANK, CREDIT_UNION, OTHER_PLACEHOLDER, None, SELLER],
                                  weights=[38 if not zillow else 12, 30 if zillow else 14, 12, 12, 8, 4])[0]
            s.add(Transaction(
                tenant_id=t.id, business_id=ulrg.id, source="sisu", external_id=f"{PREFIX}{i}", side="buy",
                status="closed" if closed else ("pending" if contract else "active"),
                sale_price=Decimal(RNG.randrange(380, 760) * 1000), buyer_name=name,
                buyer_email=f"{PREFIX}{i}@example.test", agent_id=agent.id, lead_type=src, lead_id=lead_id,
                appt_set_date=appt - dt.timedelta(days=3), appt_met_date=appt, contract_date=contract,
                close_date=contract + dt.timedelta(days=30) if closed else None, mortgage_vid=vid))
        if mode != "none":
            for k in tt.KEYS:
                if state["keys"][k].get("flagged") is None:
                    state["keys"][k]["flagged"] = state["keys"][k]["found"] = n_people[k]
            # The state dict was flushed above and changed in place since, so SQLAlchemy's snapshot
            # changed with it: say outright that the column changed, or the counts are never written.
            fub.config = json.loads(json.dumps({**fub.config, "fub_state": {**fub_state, tt.STATE_KEY: state}}))
            flag_modified(fub, "config")
        await s.commit()

        work = (await s.execute(
            select(ScorecardMetric.id, ScorecardMetric.resolver_key, ScorecardGroup.key, ScorecardGroup.sisu_group_id,
                   ScorecardGroup.lo_email)
            .join(ScorecardGroup, ScorecardMetric.group_id == ScorecardGroup.id)
            .where(ScorecardMetric.tenant_id == t.id, ScorecardGroup.business_id == sympli.id,
                   ScorecardMetric.resolver_key.in_(sorted(sympli_tracking.KEYS | {
                       "sympli_attach", "sympli_lender_recorded", "sympli_attach_realtor",
                       "sympli_attach_zillow", "sympli_attach_sphere"}))))).all()
    written = 0
    for mid, key, gkey, sgid, lo in work:
        for ws, we in _recent_weeks(today, 13):
            async with SessionLocal() as s:
                val = await RESOLVERS[key](s, t.id, sympli.id, ws, we,
                                           group={"key": gkey, "sisu_group_id": sgid, "lo_email": lo})
                await _write(s, t.id, mid, ws, val, key)
                await s.commit()
                written += 1
    print(f"Sympli tracking fixture ({mode}): 140 invented buyer deals, {n_people} tagged people, "
          f"{written} board cells computed.")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--tags", choices=("set", "none", "no-people"), default="set")
    asyncio.run(main(ap.parse_args().tags))
