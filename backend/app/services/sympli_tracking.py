"""Sympli tracking from Follow Up Boss tags: three lending-board rows and the loan-destination counts.

docs/specs/axcion_fub_tags_spec.md §5.4. Same contract as every resolver: a number, None (looked,
nothing there) or UNAVAILABLE (could not look, so nothing stored is touched).

  sympli_intro_rate         of buyer deals whose appointment was met in the window, team leads that
                            are not Zillow, the share whose linked FUB lead carries the "Sympli intro"
                            tag. Deals with no linked lead are counted on their own, never dropped.
  sympli_attach_team_leads  buyer contracts in the window, team leads that are not Zillow, with a
                            Sympli vendor in Sisu, over all such (financed) contracts. Deals with no
                            lender recorded stay in the total and are counted on their own.
  zhl_tag_rate              of Zillow buyer deals whose appointment was met in the window, the share
                            whose linked lead carries the "ZHL" tag. "ZHL tagged", not pre-approvals.

A tag has no date in Follow Up Boss, so the tag rates are cohorts of the linked deal's appointment-met
date, never "tags added this week". A tag row reads UNAVAILABLE until the tag is configured, switched
on and read in full (tracking_tags.key_status), so a half-read tag never shows as a low rate.

COMPLIANCE (spec §2 rule 3 and 4): reporting only. Nothing here is read by follow-ups, lead routing,
contests, leaderboards or pay (tests/test_tracking_tags_guard.py). The drills name agents and clients,
so they are leadership-only (AGENT_LEVEL_KEYS, enforced in routers/ulrg.py) and listed alphabetically
by agent; nothing here ranks, scores or sorts anyone by a count.
"""
from __future__ import annotations

import datetime as dt

from sqlalchemy import select

from ..integrations import sisu as sisu_mod
from ..models import Lead, ScorecardGroup, Transaction
from . import tracking_tags as tt
from .scorecard_resolvers import UNAVAILABLE, _agent_names, _office_agent_ids, resolver
from .scorecard_sympli import _brokerage, _contracts, _deal_row, _office_ids, _sisu_cfg, lead_bucket

INTRO_KEY = "sympli_intro_rate"
TEAM_ATTACH_KEY = "sympli_attach_team_leads"
ZHL_KEY = "zhl_tag_rate"
KEYS = frozenset({INTRO_KEY, TEAM_ATTACH_KEY, ZHL_KEY})
TAG_OF = {INTRO_KEY: "sympli_intro", ZHL_KEY: "zhl"}

# Where a buyer's loan went, from the deal's Sisu mortgage vendor.
BUCKETS = ("sympli", "zhl", "other", "unknown", "cash")
BUCKET_LABELS = {"sympli": "Sympli", "zhl": "ZHL", "other": "Other named lender",
                 "unknown": "Unknown", "cash": "Cash or seller finance"}
SOURCE_LABELS = {"zillow": "Zillow", "realtor": "Realtor.com and similar", "sphere": "Sphere and other"}


# ── classification ────────────────────────────────────────────────────────────────────────────────

class Classes:
    """Zillow and "team lead, not Zillow", from the workspace's tracking settings (spec §7).

    Zillow is the existing lead_bucket() unless `zillow_sources` lists the exact Sisu lead types /
    FUB sources. A team lead is a `team_lead_sources` match that is not Zillow; with no list set it
    is every deal that is not Zillow, which is provisional (SOI and referrals are not team leads),
    and the drill says so."""

    def __init__(self, cfg: dict):
        self.zillow = {tt.norm(v) for v in cfg.get("zillow_sources") or [] if tt.norm(v)}
        self.team = {tt.norm(v) for v in cfg.get("team_lead_sources") or [] if tt.norm(v)}
        self.provisional = not self.team

    @staticmethod
    def _labels(t, lead) -> set[str]:
        return {tt.norm(t.lead_type), tt.norm(lead.origin if lead is not None else None)} - {""}

    def is_zillow(self, t, lead=None) -> bool:
        if self.zillow:
            return bool(self._labels(t, lead) & self.zillow)
        return lead_bucket(t.lead_type) == "zillow"

    def is_team(self, t, lead=None) -> bool:
        if self.is_zillow(t, lead):
            return False
        return bool(self._labels(t, lead) & self.team) if self.team else True


def lender_bucket(vid, sympli_vids, cash_vids, names) -> str:
    """sympli | zhl | other | unknown | cash for one deal's Sisu mortgage vendor id. Sisu's own
    placeholders ("Mortgage (Other)", "No Mortgage Vendor Selected", "Mortgage (None)") and an id the
    vendor list can't name are Unknown; cash and seller finance are not a lender at all."""
    if vid is None:
        return "unknown"
    if vid in sympli_vids:
        return "sympli"
    name = names.get(str(vid))
    if vid in cash_vids or sisu_mod.is_cash_lender(name):
        return "cash"
    if sisu_mod.is_unknown_lender(name):
        return "unknown"
    return "zhl" if sisu_mod.is_zhl_lender(name) else "other"


# ── shared loading ────────────────────────────────────────────────────────────────────────────────

async def _settings(s, tenant_id):
    integ = await tt.fub_integration(s, tenant_id)
    return integ, tt.config_of(integ)


async def _leads_for(s, tenant_id, deals) -> dict:
    ids = {t.lead_id for t in deals if t.lead_id}
    if not ids:
        return {}
    rows = (await s.execute(select(Lead).where(Lead.tenant_id == tenant_id, Lead.id.in_(ids)))).scalars().all()
    return {l.id: l for l in rows}


async def _appt_deals(s, tenant_id, brokerage_id, ws, we, ids):
    """Buyer deals, closed or open (not dead), whose appointment was met in the window."""
    q = select(Transaction).where(
        Transaction.tenant_id == tenant_id, Transaction.business_id == brokerage_id,
        Transaction.side == "buy", Transaction.status != "dead",
        Transaction.appt_met_date >= ws, Transaction.appt_met_date <= we)
    if ids is not None:
        q = q.where(Transaction.agent_id.in_(ids))
    return list((await s.execute(q)).scalars().all())


async def _tag_cohort(key, s, tenant_id, ws, we, group):
    """The deal set behind a tag rate, or UNAVAILABLE. `linked` is the rate's denominator, `hit` its
    numerator (deal ids), `unlinked` the deals no FUB lead is joined to."""
    b = await _brokerage(s, tenant_id)
    if not b:
        return UNAVAILABLE
    integ, cfg = await _settings(s, tenant_id)
    tag = TAG_OF[key]
    if not tt.key_status(integ)[tag]["ready"]:
        return UNAVAILABLE                      # not set, switched off, or not read in full yet
    ok, ids = await _office_ids(s, tenant_id, group)
    if not ok:
        return UNAVAILABLE
    cls = Classes(cfg)
    deals = await _appt_deals(s, tenant_id, b.id, ws, we, ids)
    leads = await _leads_for(s, tenant_id, deals)
    want = cls.is_zillow if key == ZHL_KEY else cls.is_team
    cohort = [t for t in deals if want(t, leads.get(t.lead_id))]
    linked = [t for t in cohort if t.lead_id in leads]
    hit = {t.id for t in linked if tag in (leads[t.lead_id].tracking_tags or [])}
    return {"linked": linked, "unlinked": [t for t in cohort if t.lead_id not in leads],
            "hit": hit, "classes": cls, "label": cfg["tags"][tag]["label"]}


async def _team_contracts(s, tenant_id, ws, we, group):
    """Team-lead buyer contracts in the window with each deal's lender bucket, or UNAVAILABLE."""
    b = await _brokerage(s, tenant_id)
    if not b:
        return UNAVAILABLE
    ok, ids = await _office_ids(s, tenant_id, group)
    if not ok:
        return UNAVAILABLE
    sisu = await _sisu_cfg(s, tenant_id)
    vids = set(sisu.get("sympli_mortgage_vids") or [])
    if not vids:
        return UNAVAILABLE                      # no Sympli vendor known: can't tell a Sympli deal
    cash = set(sisu.get("cash_vids") or [])
    names = sisu.get("lender_names") or {}
    _integ, cfg = await _settings(s, tenant_id)
    cls = Classes(cfg)
    deals = await _contracts(s, tenant_id, b.id, cash, ws, we, ids)
    leads = await _leads_for(s, tenant_id, deals)
    cohort = [t for t in deals if cls.is_team(t, leads.get(t.lead_id))]
    return {"deals": cohort, "bucket": {t.id: lender_bucket(t.mortgage_vid, vids, cash, names) for t in cohort},
            "classes": cls}


def _pct(n, d):
    return round(n / d * 100, 1) if d else None


# ── resolvers (goal 0, track only, in the seed) ───────────────────────────────────────────────────

@resolver(INTRO_KEY)
async def intro_rate(s, tenant_id, business_id, week_start, week_end, group=None):
    """Team-lead (not Zillow) buyer appointments met with the Sympli intro tag on the linked lead."""
    c = await _tag_cohort(INTRO_KEY, s, tenant_id, week_start, week_end, group)
    if c is UNAVAILABLE:
        return UNAVAILABLE
    return _pct(len(c["hit"]), len(c["linked"]))


@resolver(ZHL_KEY)
async def zhl_tag_rate(s, tenant_id, business_id, week_start, week_end, group=None):
    """Zillow buyer appointments met with the ZHL tag on the linked lead. "ZHL tagged", which is not
    a count of ZHL pre-approvals: where that number really comes from is unconfirmed."""
    c = await _tag_cohort(ZHL_KEY, s, tenant_id, week_start, week_end, group)
    if c is UNAVAILABLE:
        return UNAVAILABLE
    return _pct(len(c["hit"]), len(c["linked"]))


@resolver(TEAM_ATTACH_KEY)
async def attach_team_leads(s, tenant_id, business_id, week_start, week_end, group=None):
    """Team-lead (not Zillow) buyer contracts with Sympli as the Sisu vendor, over all of them
    (cash excluded). No-lender deals stay in the denominator."""
    c = await _team_contracts(s, tenant_id, week_start, week_end, group)
    if c is UNAVAILABLE:
        return UNAVAILABLE
    return _pct(sum(1 for b in c["bucket"].values() if b == "sympli"), len(c["deals"]))


# ── the drill (leadership-only: the router checks AGENT_LEVEL_KEYS before calling this) ──────────

def _alphabetical(rows):
    """By agent, then client, A to Z with blanks last. Never by a count."""
    return sorted(rows, key=lambda r: ((r.get("agent") or "~").casefold(), (r.get("client") or "~").casefold()))


def _plural(n, one, many=None):
    return f"{n} {one if n == 1 else (many or one + 's')}"


PROVISIONAL_NOTE = ("Team leads are not defined for this account yet, so every deal that is not from "
                    "Zillow counts as a team lead here, sphere and referrals included.")


async def drill(key, s, tenant_id, ws, we, group=None, limit=500) -> dict | None:
    """What a tracking row counted, in the drawer's shape: `records` (the denominator, each flagged
    `captured`), `excluded` (deals left out, with why), and `notes` shown above the list. None for a
    key that isn't one of these; empty when the row can't be computed."""
    if key not in KEYS:
        return None
    empty = {"records": [], "excluded": [], "notes": [], "flag_label": None, "order": "agent"}
    if key == TEAM_ATTACH_KEY:
        c = await _team_contracts(s, tenant_id, ws, we, group)
        if c is UNAVAILABLE:
            return empty
        deals = c["deals"]
        names = await _agent_names(s, tenant_id, {t.agent_id for t in deals if t.agent_id})
        off = {"zhl": "ZHL", "other": "Other lender", "unknown": "Lender unknown"}
        recs = [_deal_row(t, names, t.contract_date, captured=c["bucket"][t.id] == "sympli",
                          flag_off=off.get(c["bucket"][t.id], "Other lender"),
                          detail=BUCKET_LABELS[c["bucket"][t.id]])
                for t in deals]
        unknown = sum(1 for b in c["bucket"].values() if b == "unknown")
        notes = []
        if unknown:
            notes.append(f"{_plural(unknown, 'deal')} of {len(deals)} {'has' if unknown == 1 else 'have'} no lender "
                         "recorded in Sisu, or only a placeholder such as Mortgage (Other). They stay in the "
                         "total, so the rate is not inflated by missing data.")
        if c["classes"].provisional:
            notes.append(PROVISIONAL_NOTE)
        return {"records": _alphabetical(recs)[:limit], "excluded": [], "notes": notes,
                "flag_label": "Sympli", "order": "agent", "source_label": "Sisu"}

    c = await _tag_cohort(key, s, tenant_id, ws, we, group)
    if c is UNAVAILABLE:
        return empty
    every = c["linked"] + c["unlinked"]
    names = await _agent_names(s, tenant_id, {t.agent_id for t in every if t.agent_id})
    flag = "Intro made" if key == INTRO_KEY else "ZHL tagged"
    recs = [_deal_row(t, names, t.appt_met_date, captured=t.id in c["hit"],
                      flag_off="No intro tag" if key == INTRO_KEY else "No ZHL tag",
                      detail="Appointment met") for t in c["linked"]]
    excluded = [_deal_row(t, names, t.appt_met_date, detail="Not linked to a Follow Up Boss lead")
                for t in c["unlinked"]]
    notes = []
    if every:
        notes.append(f"{_plural(len(c['unlinked']), 'deal')} of {len(every)} in this window "
                     f"{'is' if len(c['unlinked']) == 1 else 'are'} not linked to a Follow Up Boss lead, so the "
                     "rate leaves them out. They are listed below the rate.")
    notes.append("Follow Up Boss gives a tag no date, so deals are counted by the day the appointment was "
                 "met. Tags are re-read daily; a removed tag can take a day to drop off.")
    if key == ZHL_KEY:
        notes.append("ZHL tagged counts the tag in Follow Up Boss. It is not a count of ZHL pre-approvals.")
    elif c["classes"].provisional:
        notes.append(PROVISIONAL_NOTE)
    return {"records": _alphabetical(recs)[:limit], "excluded": _alphabetical(excluded)[:limit],
            "excluded_label": "Not Linked to a Follow Up Boss Lead",
            "excluded_note": "Left out of the rate: Axcion can't see this deal's tags without its lead.",
            "notes": notes, "flag_label": flag, "flag_heading": f"Tagged {'Intro Made' if key == INTRO_KEY else 'ZHL'}",
            "order": "agent", "source_label": "Sisu and Follow Up Boss"}


# ── loan destination (office and lead-source counts; no agent or client names) ───────────────────

async def loan_destinations(s, tenant_id, business_id, cs: dt.date, ce: dt.date) -> dict:
    """Utah Life buyer closings in [cs, ce] by where the loan went (Sympli, ZHL, other named lender,
    unknown, cash), overall, per office on the lending board, and per lead source. Counts only.
    `available` is False when the brokerage's Sisu feed isn't live."""
    b = await _brokerage(s, tenant_id)
    if not b:
        return {"available": False}
    sisu = await _sisu_cfg(s, tenant_id)
    vids = set(sisu.get("sympli_mortgage_vids") or [])
    cash = set(sisu.get("cash_vids") or [])
    names = sisu.get("lender_names") or {}
    deals = (await s.execute(select(Transaction).where(
        Transaction.tenant_id == tenant_id, Transaction.business_id == b.id,
        Transaction.status == "closed", Transaction.side == "buy", Transaction.sale_price > 0,
        Transaction.close_date >= cs, Transaction.close_date <= ce))).scalars().all()
    bucket = {t.id: lender_bucket(t.mortgage_vid, vids, cash, names) for t in deals}

    def tally(ds):
        out = {k: 0 for k in BUCKETS}
        for t in ds:
            out[bucket[t.id]] += 1
        out["total"] = len(ds)
        financed = out["total"] - out["cash"]
        out["unknown_pct"] = _pct(out["unknown"], financed)
        out["sympli_pct"] = _pct(out["sympli"], financed)
        return out

    offices = []
    if business_id is not None:
        groups = (await s.execute(select(ScorecardGroup).where(
            ScorecardGroup.tenant_id == tenant_id, ScorecardGroup.business_id == business_id,
            ScorecardGroup.sisu_group_id.is_not(None), ScorecardGroup.active.is_(True))
            .order_by(ScorecardGroup.sort_order, ScorecardGroup.name))).scalars().all()
        for g in groups:
            ids = await _office_agent_ids(s, tenant_id, g.sisu_group_id)
            if ids is None:
                continue                        # roster not synced: a gap, not an empty office
            offices.append({"key": g.key, "name": g.name, **tally([t for t in deals if t.agent_id in ids])})
    sources = [{"key": k, "name": SOURCE_LABELS[k], **tally([t for t in deals if lead_bucket(t.lead_type) == k])}
               for k in SOURCE_LABELS]
    return {"available": True, "start": cs.isoformat(), "end": ce.isoformat(),
            "buckets": [{"key": k, "label": BUCKET_LABELS[k]} for k in BUCKETS],
            "overall": tally(deals), "offices": offices, "lead_sources": sources}
