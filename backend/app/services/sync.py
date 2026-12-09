"""Per-provider sync into snapshots. Idempotent upserts keyed on
(tenant, source, external_id). QBO refresh-token rotation is persisted on every
call. Upserts target Postgres (prod); the worker does not run against SQLite.
"""
import datetime as dt
import json
import re
import unicodedata
import urllib.parse
import uuid
from decimal import Decimal
from zoneinfo import ZoneInfo

from sqlalchemy import select, delete, insert
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from ..config import settings
from ..models import Integration, Transaction, Agent, Lead, PLSnapshot, SyncRun, MetricRecord, Business
from ..security import enc, dec
from ..integrations import fub, sisu, qbo, ghl, arive, stripe_legacy
from . import sync_policy


def _tz(name: str) -> dt.tzinfo:
    try:
        return ZoneInfo(name or "UTC")
    except Exception:  # noqa: BLE001 — unknown tz name → UTC
        return dt.timezone.utc


def _biz_tz() -> dt.tzinfo:
    """GHL location timezone (its createdAt/fulfilledAt display in this tz)."""
    return _tz(settings.BILLING_TIMEZONE or "America/Denver")


def _local_date(value, tz: dt.tzinfo) -> dt.date | None:
    """A timestamp (ISO string, epoch-ms, or epoch-seconds) → calendar date in `tz`.
    GHL stores UTC; taking the UTC date put the dashboard a day ahead of GHL for
    early-morning charges — converting to the business tz fixes the day AND the dedupe."""
    if value in (None, "", []):
        return None
    try:
        if isinstance(value, (int, float)) or (isinstance(value, str) and str(value).isdigit()):
            v = int(value)
            secs = v / 1000 if v > 10_000_000_000 else v          # GHL ms vs Stripe seconds
            d = dt.datetime.fromtimestamp(secs, dt.timezone.utc)
        else:
            d = dt.datetime.fromisoformat(str(value).replace("Z", "+00:00"))
            if d.tzinfo is None:
                d = d.replace(tzinfo=dt.timezone.utc)
        return d.astimezone(tz).date()
    except (ValueError, OverflowError, OSError, TypeError):
        return None


def _parse_ghl_dt(v) -> dt.date | None:
    """GHL timestamps arrive as ISO strings or epoch-ms; return the calendar date."""
    if v is None:
        return None
    try:
        if isinstance(v, (int, float)) or (isinstance(v, str) and v.isdigit()):
            return dt.datetime.utcfromtimestamp(int(v) / 1000).date()
        return dt.datetime.fromisoformat(str(v).replace("Z", "+00:00")).date()
    except (ValueError, OverflowError, OSError):
        return None


def _parse_any_date(v) -> dt.date | None:
    """A GHL custom-field date value → date. Handles ISO / epoch-ms (via _parse_ghl_dt)
    plus the human formats GHL date pickers emit (MM/DD/YYYY, 'Jan 5, 2026', …)."""
    if v in (None, "", []):
        return None
    d = _parse_ghl_dt(v)
    if d:
        return d
    sv = str(v).strip()
    for fmt in ("%m/%d/%Y", "%m-%d-%Y", "%Y/%m/%d", "%d/%m/%Y", "%b %d, %Y", "%B %d, %Y"):
        try:
            return dt.datetime.strptime(sv, fmt).date()
        except ValueError:
            continue
    return None


def _parse_money(v) -> float | None:
    if v in (None, "", []):
        return None
    try:
        return round(float(str(v).replace("$", "").replace(",", "").strip()), 2)
    except (ValueError, TypeError):
        return None


def _membership_field_ids(defs: list[dict], cfg: dict) -> dict:
    """Map our semantic membership keys → GHL custom-field ids by matching the field
    NAME (case-insensitive keyword), with config override cfg['membership_fields']
    (semantic_key → field name or id). Degrades to {} when nothing matches, so the
    projection simply falls back to subscriptions."""
    override = {k: str(v).strip().lower() for k, v in (cfg.get("membership_fields") or {}).items()}
    by_name = {}
    ids = set()
    for d in defs:
        nm = (d.get("name") or "").strip().lower()
        if nm:
            by_name.setdefault(nm, d.get("id"))
        ids.add(d.get("id"))

    def pick(key, kws, prefer=None):
        ov = override.get(key)
        if ov:
            return by_name.get(ov) or (ov if ov in ids else None)
        for require in ([True, False] if prefer else [False]):
            for d in defs:
                nm = (d.get("name") or "").lower()
                if key == "status" and "renewal" in nm:
                    continue
                if any(kw in nm for kw in kws) and (not require or prefer in nm):
                    return d.get("id")
        return None

    out = {}
    for key, kws, prefer in [
        ("renewal_date", ["renewal"], "date"),
        ("enrollment_date", ["enroll"], "date"),
        ("total_cost", ["total", "cost", "amount"], "member"),
        ("payment_plan", ["payment plan", "pay plan", "plan type", "payment type", "membership plan"], None),
        # Richer CRM "Membership Details" fields for the roster view.
        ("member_type", ["member type", "membership type"], None),
        ("member_tier", ["member tier", "tier", "membership level"], None),
        # "status" must not match "Renewal Status" — that field is renewal_status, below.
        ("status", ["status"], "member"),           # prefer a "member/membership status" field
        ("brokerage", ["brokerage", "affiliation"], None),
        ("stripe_account", ["stripe account", "stripe acct"], None),
    ]:
        fid = pick(key, kws, prefer)
        if fid:
            out[key] = fid
    for d in defs:
        nm = (d.get("name") or "").strip().lower()
        fk = (d.get("fieldKey") or d.get("field_key") or "").strip().lower()
        if nm == "renewal status" or fk.endswith("renewal_status"):
            out["renewal_status"] = d.get("id")
            break
    return out


def _utm_meta(cvals: dict, utm_ids: dict) -> dict:
    """The five contact-UTM values, keyed the way attribution reads them.

    `_utm_field_ids` finds content and term. Callers used to keep only source, medium and
    campaign, so utm_content never reached bc_shift_reg and nightly attribution wrote nothing."""
    raw = {k: _clean_str((cvals or {}).get(vid)) for k, vid in (utm_ids or {}).items()}
    return {
        "utm_source": raw.get("source"),
        "utm_medium": raw.get("medium"),
        "utm_campaign": raw.get("campaign"),
        "utm_content": raw.get("content"),
        "utm_term": raw.get("term"),
    }


def _utm_field_ids(defs: list[dict]) -> dict:
    """Map {source, medium, campaign, content, term} → GHL custom-field id — the contact-UTM
    fields ('[Paid Events] Contact UTM' folder) used to attribute Shift registrants to a channel."""
    out = {}
    for d in defs:
        nm, fk = (d.get("name") or "").lower(), (d.get("fieldKey") or "").lower()
        for short in ("source", "medium", "campaign", "content", "term"):
            if short not in out and (f"utm_{short}" in nm or f"utm_{short}" in fk or f"utm {short}" in nm):
                out[short] = d.get("id")
    return out


def _clean_str(v) -> str | None:
    """A GHL custom-field value → a trimmed string (first element of a multi-select),
    or None when blank."""
    if isinstance(v, (list, tuple)):
        v = v[0] if v else None
    s = str(v if v is not None else "").strip()
    return s or None


def _member_type(v: str | None) -> str | None:
    """Normalize the CRM 'Member Type' RADIO label → 'primary' | 'add_on' | 'admin'
    (raw kept too). Live options are Primary Member / Add-On Member / Admin."""
    d = (v or "").lower()
    if not d:
        return None
    if "admin" in d:                                      # staff seat, not a paying member
        return "admin"
    if "add" in d or "secondary" in d or "spouse" in d:   # Add-On / Secondary / Spouse
        return "add_on"
    if "primary" in d or "main" in d:
        return "primary"
    return None


# A membership whose CRM "Status" field reads one of these is NOT a current member,
# even if the Member Type field is still populated (a member can go inactive without
# anyone clearing their type). Conservative on purpose — payment states (past_due /
# failed) and transitional ones (pending / resigning) are handled elsewhere and are
# NOT dropped here. Overridable per tenant via cfg['inactive_statuses'].
_INACTIVE_MEMBER_STATUS = ("inactive", "not active", "non-active", "cancel",
                           "lapsed", "expired", "former", "terminated", "churn")


def _is_inactive_status(v: str | None, vocab=_INACTIVE_MEMBER_STATUS) -> bool:
    d = (v or "").strip().lower()
    return bool(d) and any(k in d for k in vocab)


def _read_membership(values: dict, field_ids: dict) -> dict:
    """A contact's custom-field values (id→value) → the semantic membership record."""
    from .billing import normalize_payment_plan
    out = {}
    rd = _parse_any_date(values.get(field_ids.get("renewal_date")))
    ed = _parse_any_date(values.get(field_ids.get("enrollment_date")))
    tc = _parse_money(values.get(field_ids.get("total_cost")))
    pp = normalize_payment_plan(values.get(field_ids.get("payment_plan")))
    if rd:
        out["renewal_date"] = rd.isoformat()
    if ed:
        out["enrollment_date"] = ed.isoformat()
    if tc is not None:
        out["total_cost"] = tc
    if pp:
        out["payment"] = pp
    # Richer roster fields — kept as trimmed labels, blanks dropped.
    mt = _clean_str(values.get(field_ids.get("member_type")))
    if mt:
        out["member_type"] = mt
        norm = _member_type(mt)
        if norm:
            out["member_kind"] = norm            # primary | add_on
    for key in ("status", "brokerage", "stripe_account", "member_tier", "renewal_status"):
        val = _clean_str(values.get(field_ids.get(key)))
        if val:
            out[key] = val
    return out


def _member_decision(detail: dict, tset: set, member_tags: set, typed: bool, inactive_vocab) -> tuple:
    """Field-driven membership decision shared by the Forum + beCollective syncs. When the
    Member Type field is mapped (`typed`), membership is defined by that field and an
    inactive Status field drops a lapsed member; otherwise it falls back to the member-tag
    union. Returns (is_member, member_kind, inactive)."""
    kind = detail.get("member_kind")                     # primary | add_on | admin | None
    typed_member = kind in ("primary", "add_on", "admin")
    inactive = typed and typed_member and _is_inactive_status(detail.get("status"), inactive_vocab)
    is_member = (typed_member and not inactive) if typed else bool(tset & member_tags)
    return is_member, kind, inactive


async def _valid_access_token(s: AsyncSession, integ: Integration) -> str:
    now = dt.datetime.now(dt.timezone.utc)                 # tz-aware
    exp = integ.token_expires_at
    if exp is not None and exp.tzinfo is None:             # Postgres returns aware, SQLite naive
        exp = exp.replace(tzinfo=dt.timezone.utc)
    if exp and exp - now > dt.timedelta(minutes=2):
        return dec(integ.access_token_enc)
    tok = await qbo.refresh(dec(integ.refresh_token_enc))
    integ.access_token_enc = enc(tok["access_token"])
    integ.refresh_token_enc = enc(tok["refresh_token"])   # rotation: persist the new one
    integ.token_expires_at = now + dt.timedelta(seconds=int(tok["expires_in"]))
    await s.commit()
    return tok["access_token"]


async def _upsert_many(s: AsyncSession, model, rows: list[dict], index_elements, update_keys, chunk=500):
    """Batched INSERT ... ON CONFLICT DO UPDATE (uses `excluded` for the SET)."""
    for i in range(0, len(rows), chunk):
        part = rows[i:i + chunk]
        stmt = pg_insert(model).values(part)
        stmt = stmt.on_conflict_do_update(
            index_elements=index_elements,
            set_={k: stmt.excluded[k] for k in update_keys},
        )
        await s.execute(stmt)
    await s.commit()


_TXN_UPDATE_KEYS = [
    "side", "status", "gci", "agent_commission", "sale_price", "address", "buyer_name",
    "buyer_email", "mortgage_vid", "title_vid", "buyer_email2", "buyer_phone",
    "agent_id", "contract_date", "close_date", "expected_close_date",
    "appt_set_date", "appt_met_date", "signed_date", "lead_date", "listing_date", "sisu_status_code", "lead_type",
    # Lead-source report (spec §4.3). The commission lines (trans_fee, company_dollar, ...) and
    # lead_id are NOT here: services/lead_source_sync writes them, and a bulk re-sync must not
    # blank them.
    "closed_volume", "lost_signal",
]


def _sisu_creds(integ: Integration) -> sisu.SisuCreds:
    """Sisu needs a username + API token. Both live encrypted together in access_token_enc
    (the Arive pattern), and the optional base_url override sits in the non-secret config.
    Raises rather than falling back to any process-wide account: a tenant whose credentials
    are missing must fail its own sync loudly, never quietly sync somebody else's team."""
    raw = dec(integ.access_token_enc) if integ.access_token_enc else None
    if not raw:
        raise ValueError("Sisu needs credentials (username + API token).")
    d = json.loads(raw)
    username, token = (d.get("username") or "").strip(), (d.get("token") or "").strip()
    if not (username and token):
        raise ValueError("Sisu credentials incomplete (need username and token).")
    return sisu.SisuCreds(username=username, token=token,
                          base_url=((integ.config or {}).get("base_url") or ""))


def _fub_creds(integ: Integration) -> fub.FubCreds:
    """Follow Up Boss needs one API key. Same rule as Sisu: no ambient fallback."""
    key = (dec(integ.access_token_enc) if integ.access_token_enc else "") or ""
    if not key.strip():
        raise ValueError("Follow Up Boss needs an API key.")
    return fub.FubCreds(api_key=key.strip(),
                        base_url=((integ.config or {}).get("base_url") or ""))


async def sync_sisu(s: AsyncSession, tenant_id: uuid.UUID, integ: Integration):
    """Fetch the whole team's clients from Sisu (concurrently) and batch-upsert.
    Also refreshes the vendor directory → the attach-flywheel config (which mortgage
    vendor ids are Sympli / cash, and the vid→lender-name map)."""
    business_id = integ.business_id
    creds = _sisu_creds(integ)

    def _prog(done, total, n):
        print(f"[sisu] page {done}/{total} · {n} rows", flush=True)

    # Vendor directory → resolve Sympli / cash vids + lender names (best-effort; the
    # flywheel reads these off the Sisu integration config). Seeds referral_domains.
    try:
        vendors = await sisu.get_team_vendors(creds)
        if vendors:
            vc = sisu.resolve_vendor_config(vendors)
            cfg = dict(integ.config or {})
            cfg.update(vc)
            # No default referral domain. This used to setdefault the FIRST CUSTOMER'S domain,
            # so a new customer's very first Sisu sync wrote someone else's company into their
            # own config as the thing that identifies their referrals — and their flywheel then
            # reconciled to zero forever, with no screen anywhere showing why. Unset means the
            # flywheel has nothing to match on, which is visibly empty rather than confidently
            # wrong. Migration 0046 preserves the existing value for anyone already relying on it.
            integ.config = cfg
            await s.commit()
            print(f"[sisu] vendors: {len(vc['sympli_mortgage_vids'])} sympli, "
                  f"{len(vc['cash_vids'])} cash, {len(vc['lender_names'])} lenders", flush=True)
    except Exception as e:  # noqa: BLE001 — never fail the sync on the vendor pull
        print(f"[sisu] vendor sync skipped: {e}", flush=True)

    mapped, agents = await sisu.fetch_all_clients(creds, progress=_prog)
    print(f"[sisu] fetched {len(mapped)} transactions, {len(agents)} agents", flush=True)

    # Enrich agent_commission (= GCI − company dollar) for the financials-relevant
    # subset via the per-deal commission-info endpoint. Best-effort.
    try:
        def _cprog(done, total):
            print(f"[sisu] commissions {done}/{total}", flush=True)
        n = await sisu.enrich_commissions(creds, mapped, progress=_cprog)
        print(f"[sisu] enriched {n} commissions", flush=True)
    except Exception as e:  # noqa: BLE001 — never fail the sync on commission enrichment
        print(f"[sisu] commission enrichment skipped: {e}", flush=True)

    # 1) Batch-upsert the agent roster.
    agent_rows = [
        dict(tenant_id=tenant_id, business_id=business_id, source="sisu",
             external_id=a["external_id"], name=a["name"], email=a.get("email"),
             is_active=a.get("is_active", True))
        for a in agents.values()
    ]
    await _upsert_many(s, Agent, agent_rows, ["tenant_id", "source", "external_id"],
                       ["name", "email", "is_active"])
    print(f"[sisu] upserted {len(agent_rows)} agents", flush=True)

    agent_map = {
        a.external_id: a.id
        for a in (await s.execute(
            select(Agent).where(Agent.tenant_id == tenant_id, Agent.source == "sisu"))
        ).scalars().all()
    }

    # 2) Batch-upsert transactions. Where SkySlope owns this business's deals, every row is written as
    # an ACTIVITY row: its lead, appointment and signed dates kept, every deal fact blank, so the
    # deals are counted once, from SkySlope, and the activity still reaches the funnel and scorecards.
    # Everywhere else the rows are whole, exactly as before (services/skyslope_project.py).
    from .skyslope_project import as_activity, production_source
    biz = await s.get(Business, business_id) if business_id else None
    activity_only = biz is not None and await production_source(s, tenant_id, biz) == "skyslope"
    if activity_only:
        print("[sisu] this business's deals come from SkySlope: writing activity rows only", flush=True)
    txn_rows = [
        dict(tenant_id=tenant_id, business_id=business_id, source="sisu",
             external_id=t["external_id"], side=t.get("side"), status=t["status"],
             gci=t.get("gci"), agent_commission=t.get("agent_commission"),
             sale_price=t.get("sale_price"), address=t.get("address"),
             buyer_name=t.get("buyer_name"), buyer_email=t.get("buyer_email"),
             mortgage_vid=t.get("mortgage_vid"), title_vid=t.get("title_vid"),
             buyer_email2=t.get("buyer_email2"),
             buyer_phone=t.get("buyer_phone"),
             agent_id=agent_map.get(t.get("agent_external_id")),
             contract_date=t.get("contract_date"), close_date=t.get("close_date"),
             expected_close_date=t.get("expected_close_date"),
             appt_set_date=t.get("appt_set_date"), appt_met_date=t.get("appt_met_date"),
             signed_date=t.get("signed_date"), lead_date=t.get("lead_date"),
             listing_date=t.get("listing_date"),
             sisu_status_code=t.get("sisu_status_code"),
             # In _TXN_UPDATE_KEYS since 0098, but never in the row, so every sync wrote NULL over
             # it and the lending board's lead-source rows stayed "Sisu hasn't re-synced lead_type".
             lead_type=t.get("lead_type"),
             closed_volume=t.get("closed_volume"), lost_signal=t.get("lost_signal"))
        for t in mapped
    ]
    if activity_only:
        txn_rows = [as_activity(r) for r in txn_rows]
    await _upsert_many(s, Transaction, txn_rows, ["tenant_id", "source", "external_id"],
                       _TXN_UPDATE_KEYS)
    print(f"[sisu] upserted {len(txn_rows)} transactions", flush=True)

    # The lead-source report's join and commission lines, for people inside an active lead-source
    # group only, bounded per run. Isolated: the report must never cost the dashboard its deals.
    # Last run's record goes first, so a pass that fails below cannot leave it standing as if it
    # were this run's.
    integ.config = {k: v for k, v in (integ.config or {}).items() if k != "lead_source_last_run"}
    if not activity_only:
        try:
            from .lead_source_sync import after_sisu
            stats = await after_sisu(s, tenant_id, integ, creds, mapped)
            print(f"[sisu] lead sources: {stats}", flush=True)
        except Exception as e:  # noqa: BLE001
            await s.rollback()
            print(f"[sisu] lead-source pass skipped: {type(e).__name__}: {e}", flush=True)
    return len(agent_rows) + len(txn_rows)


async def sync_agent_offices(s: AsyncSession, tenant_id: uuid.UUID) -> int:
    """Refresh each Sisu agent's group memberships (agent.sisu_group_ids) from Sisu's edit-agent
    endpoint — the live source for per-team scorecard attribution (the client feed has no sub-team).
    Runs daily (see worker.roster_tick), one edit-agent call per agent. A failed fetch leaves that
    agent's stored memberships untouched. Returns the number of agents refreshed."""
    agents = (await s.execute(select(Agent).where(
        Agent.tenant_id == tenant_id, Agent.source == "sisu"))).scalars().all()
    if not agents:
        return 0
    # This job runs outside a sync (worker.roster_tick), so it resolves the tenant's own
    # Sisu integration itself. No integration, no refresh — never a shared account.
    integ = (await s.execute(select(Integration).where(
        Integration.tenant_id == tenant_id, Integration.provider == "sisu"))).scalars().first()
    if not integ:
        return 0
    creds = _sisu_creds(integ)
    departed = await _sync_team_roster(s, tenant_id, integ, creds, agents)
    if departed is not None:
        agents = (await s.execute(select(Agent).where(
            Agent.tenant_id == tenant_id, Agent.source == "sisu"))).scalars().all()
    # A departed agent keeps the office they left from: Sisu tends to strip a leaver's groups, and
    # refreshing them would move that departure out of its office's Offboardings/Net rows.
    frozen = {a.id for a in agents if not a.is_active and a.ended_date is not None
              and (departed is None or a.id not in departed)}
    todo = [a for a in agents if a.id not in frozen]
    records = await sisu.fetch_agent_records(creds, [a.external_id for a in todo])
    updated = 0
    for a in todo:
        rec = records.get(str(a.external_id))
        if rec is None:                                 # None = fetch failed → keep prior value
            continue
        if departed and a.id in departed:
            if a.sisu_group_ids is None:                # never knew their office: take Sisu's last word
                a.sisu_group_ids = sisu.agent_group_ids(rec)
            # Sisu keeps no leave date; the record's last update is the deactivation for a fresh exit
            a.ended_date = sisu.parse_dt(rec.get("updated_ts")) or a.ended_date
        else:
            a.sisu_group_ids = sisu.agent_group_ids(rec)
        updated += 1
    await s.commit()
    print(f"[sisu] refreshed group memberships for {updated}/{len(agents)} agents", flush=True)
    return updated


async def _sync_team_roster(s: AsyncSession, tenant_id, integ, creds, agents) -> set | None:
    """Bring the agent table in line with Sisu's CURRENT team list (get-team-agents): add agents who
    have no clients yet (the client feed never shows them), record each one's start date, and mark
    agents who have dropped off the list as departed (is_active False, ended_date set from today and
    corrected to Sisu's last-update date by the caller). Returns the ids that need an ended_date
    from their Sisu record, or None when the team list couldn't be read — then NOTHING is marked
    departed, because "couldn't look" must never read as "everybody left"."""
    team = await sisu.fetch_team_agents(creds)
    if not team:
        print("[sisu] team roster unavailable; departures not checked", flush=True)
        return None
    by_ext = {a.external_id: a for a in agents}
    on_team = set()
    added = 0
    for t in team:
        ext = str(t.get("agent_id") or "")[:64]
        if not ext:
            continue
        on_team.add(ext)
        a = by_ext.get(ext)
        if a is None:
            name = " ".join(p for p in [t.get("first_name"), t.get("last_name")] if p).strip()
            a = Agent(tenant_id=tenant_id, business_id=integ.business_id, source="sisu", external_id=ext,
                      name=(name or f"Agent {ext}")[:200], email=(t.get("email") or None) and t["email"][:255],
                      is_active=True)
            s.add(a)
            by_ext[ext] = a
            added += 1
        a.is_active, a.ended_date = True, None          # on the team today (a rejoin clears the exit)
        a.start_date = sisu.parse_dt(t.get("start_dt")) or sisu.parse_dt(t.get("created_ts")) or a.start_date
    active_before = [a for a in agents if a.is_active or a.external_id in on_team]
    # A list far shorter than the roster we hold is a partial response, not a mass exit.
    if len(on_team) < 0.5 * len(active_before):
        print(f"[sisu] team roster returned {len(on_team)} of ~{len(active_before)} agents; "
              f"departures not checked", flush=True)
        await s.flush()
        return set()
    # The offices a scorecard attributes to. Only an inactive agent still carrying one of these is a
    # recent exit worth dating; the hundreds of long-gone agents in the client feed are not.
    from ..models import ScorecardGroup
    offices = set((await s.execute(select(ScorecardGroup.sisu_group_id).where(
        ScorecardGroup.tenant_id == tenant_id, ScorecardGroup.sisu_group_id.is_not(None)))).scalars().all())
    departed = set()
    today = dt.date.today()
    for a in agents:
        if a.external_id in on_team:
            continue
        # gone from the team: newly (was active) or never dated (inactive, no ended_date, but still
        # in an office — a recent exit the client feed flagged before this roster sync existed)
        if a.is_active or (a.ended_date is None and set(a.sisu_group_ids or []) & offices):
            a.is_active = False
            a.ended_date = a.ended_date or today
            departed.add(a.id)
    await s.flush()
    print(f"[sisu] team roster: {len(on_team)} on the team, {added} added, {len(departed)} departed", flush=True)
    return departed


async def _workspace_tz(s: AsyncSession, tenant_id) -> dt.tzinfo:
    """The workspace's own timezone (the portal's setting), else the business default."""
    from ..models import IntranetWorkspace
    name = (await s.execute(select(IntranetWorkspace.timezone).where(
        IntranetWorkspace.tenant_id == tenant_id))).scalars().first()
    return _tz(name) if name else _biz_tz()


async def sync_fub(s: AsyncSession, tenant_id: uuid.UUID, integ: Integration) -> int:
    """Follow Up Boss: identity, users, the people and tasks Needs You Today reads, and a slice of
    the whole CRM for the funnel's history. See services/fub_sync for why it is split that way.

    It used to read every person into memory and then insert them one statement at a time with a
    Postgres-only upsert -- which the SQLite test suite could not run, so nothing noticed that
    `created_at_src` went in as a string. asyncpg refused it on every production run: 26 runs,
    26 errors, 0 leads, each after eight minutes of paging.
    """
    from . import fub_sync
    return await fub_sync.full_sync(s, tenant_id, integ, _fub_creds(integ))


async def _metric_snapshot(s: AsyncSession, tenant_id, business_id, source: str, kind: str, rows: list[dict]):
    """Replace the prior record set of (source, kind) for this business (so drops
    fall out). Dialect-agnostic INSERT (no ON CONFLICT — delete-then-insert), so the
    metric syncs are exercisable against SQLite in tests, not just Postgres."""
    await s.execute(delete(MetricRecord).where(
        MetricRecord.tenant_id == tenant_id, MetricRecord.business_id == business_id,
        MetricRecord.source == source, MetricRecord.kind == kind))
    for i in range(0, len(rows), 500):
        await s.execute(insert(MetricRecord).values(rows[i:i + 500]))
    await s.commit()


async def _ghl_snapshot(s: AsyncSession, tenant_id, business_id, kind: str, rows: list[dict]):
    await _metric_snapshot(s, tenant_id, business_id, "ghl", kind, rows)


# ── Forum feeds for the Spring B L10 scorecard ──────────────────────────────────────────────────
# Two things the board needs that the Forum snapshot never kept: WHEN a sales-funnel opportunity
# changed stage (the 'recruiting' snapshot holds only its CURRENT stage, so "VIP Guests Added this
# week" was unanswerable), and the Forum calendar's appointments (cfg.forum_calendar_id was set but
# nothing read it). Both are append/upsert kinds, never snapshotted, because each holds history.

_FORUM_CAL_LOOKBACK_DAYS = 14        # every sync: re-read the recent past so confirmed → showed lands
_FORUM_CAL_BACKFILL_DAYS = 120       # first sync only: this quarter + last, so the board has history
_FORUM_CAL_LOOKAHEAD_DAYS = 30
_FORUM_CAL_CHUNK_DAYS = 30           # ask GHL's calendar endpoint one month at a time


def _forum_stage_group(stage: str | None) -> str:
    """A funnel stage → its group, from the name's prefix: 'VIP Guest: Opt-In' → 'vip_guest'.
    Data-driven, so a new stage under an existing prefix needs no code. Fits MetricRecord.segment."""
    head = (stage or "").split(":", 1)[0]
    slug = re.sub(r"[^a-z0-9]+", "_", head.lower()).strip("_")
    return (slug or "other")[:32]


_UTM_KEYS = ("utm_source", "utm_medium", "utm_campaign", "utm_content", "utm_term", "utm_id")
# utm_source values that mean the click came from a Meta ad. Lowercased before the lookup.
_META_UTM_SOURCES = frozenset({
    "meta", "facebook", "fb", "instagram", "ig", "facebook_ads", "fb_ads", "meta_ads",
    "facebook.com", "instagram.com", "m.facebook.com", "l.facebook.com", "an", "msg", "th",
})
_DASHES = ("‐", "‑", "‒", "–", "—", "―", "−")


def _decode_utm(value) -> str:
    """URL-decode a UTM value, twice at most, so %E2%80%93 becomes an en dash.

    An en dash that was decoded with the wrong character set arrives as 'â€“'. That is
    put back too, because it is the same dash and the same ad name."""
    s = str(value or "").strip()
    for _ in range(2):
        nxt = urllib.parse.unquote(s)
        if nxt == s:
            break
        s = nxt.strip()
    if "â€" in s or "Ã" in s:
        try:
            s = s.encode("cp1252").decode("utf-8")
        except (UnicodeEncodeError, UnicodeDecodeError):
            pass
    return s


def _norm_utm_label(value) -> str:
    """Case, whitespace, plus-sign and dash folding, so the name on the link still matches
    the name Meta reports.

    Meta writes an en dash, a hyphen, or the en dash as %E2%80%93. All three are the same name.
    A '+' in a query string is a space, and some tools store it undecoded.
    """
    s = unicodedata.normalize("NFKC", _decode_utm(value))
    for ch in _DASHES:
        s = s.replace(ch, "-")
    s = s.replace("+", " ").replace(" ", " ").strip().strip('"').strip("'")
    return re.sub(r"\s+", " ", s).strip().lower()


def _query_params(raw: str) -> dict:
    if "?" in raw:
        query = raw.split("?", 1)[1].split("#", 1)[0]
    elif "utm_" in raw and "=" in raw:
        query = raw
    else:
        return {}
    return urllib.parse.parse_qs(query, keep_blank_values=False)


def utms_from_url(url) -> dict:
    """utm_* query parameters on an attribution URL, decoded but not lowercased.

    A URL that was itself stored percent-encoded is decoded once and read again."""
    raw = str(url or "").strip()
    if not raw:
        return {}
    params: dict = {}
    for attempt in (raw, _decode_utm(raw)):
        params = _query_params(attempt)
        if any(k in params for k in _UTM_KEYS) or "fbclid" in params:
            break
    out = {}
    for key in _UTM_KEYS:
        vals = params.get(key)
        if vals and str(vals[0]).strip():
            out[key] = _decode_utm(vals[0])
    if params.get("fbclid"):
        out["fbclid"] = "1"
    return out


def utms_from_block(block) -> dict:
    """One GHL attribution object: its URL, then its own utm fields, which win."""
    if not isinstance(block, dict):
        return {}
    out = utms_from_url(block.get("pageUrl") or block.get("url") or block.get("page_url"))
    if block.get("medium") and not out.get("utm_medium"):
        out["utm_medium"] = _decode_utm(block.get("medium"))
    if block.get("campaign") and not out.get("utm_campaign"):
        out["utm_campaign"] = _decode_utm(block.get("campaign"))
    for src, dst in (
        ("utmSource", "utm_source"), ("utm_source", "utm_source"),
        ("utmMedium", "utm_medium"), ("utm_medium", "utm_medium"),
        ("utmCampaign", "utm_campaign"), ("utm_campaign", "utm_campaign"),
        ("utmContent", "utm_content"), ("utm_content", "utm_content"),
        ("utmTerm", "utm_term"), ("utm_term", "utm_term"),
        ("utmId", "utm_id"), ("utm_id", "utm_id"), ("utmCampaignId", "utm_id"),
    ):
        if block.get(src):
            out[dst] = _decode_utm(block.get(src))
    if block.get("fbclid") or block.get("fbc"):
        out["fbclid"] = "1"
    return {k: v for k, v in out.items() if v}


def _names_an_ad(utms: dict) -> bool:
    return any(utms.get(k) for k in ("utm_campaign", "utm_content", "utm_term", "utm_id"))


def looks_like_meta(utms: dict | None) -> bool:
    """The click came from a Meta ad: a Meta utm_source, Meta's own utm_id, or an fbclid."""
    utms = utms or {}
    src = str(utms.get("utm_source") or "").strip().lower()
    if src in _META_UTM_SOURCES or "facebook" in src or "instagram" in src:
        return True
    return bool(utms.get("fbclid")) or (bool(utms.get("utm_id")) and str(utms.get("utm_id")).isdigit())


def _attribution_blocks(obj: dict) -> tuple[list, list, list]:
    """(latest, middle, first) attribution objects off a contact or an opportunity."""
    contact = obj.get("contact") if isinstance(obj.get("contact"), dict) else {}
    first, middle, latest = [], [], []
    for src in (contact, obj):
        for key in ("lastAttributionSource", "lastAttribution"):
            if isinstance(src.get(key), dict):
                latest.append(src[key])
        attrs = src.get("attributions")
        if isinstance(attrs, dict):
            attrs = [attrs]
        if isinstance(attrs, list):
            attrs = [a for a in attrs if isinstance(a, dict)]
            flagged_last = [a for a in attrs if a.get("isLast")]
            flagged_first = [a for a in attrs if a.get("isFirst")]
            rest = [a for a in attrs if not a.get("isLast") and not a.get("isFirst")]
            if flagged_last or flagged_first:
                latest.extend(flagged_last)
                middle.extend(reversed(rest))
                first.extend(flagged_first)
            elif attrs:
                if len(attrs) > 1:
                    latest.append(attrs[-1])
                    middle.extend(reversed(attrs[1:-1]))
                first.append(attrs[0])
        for key in ("attributionSource", "firstAttribution"):
            if isinstance(src.get(key), dict):
                first.append(src[key])
    return latest, middle, first


def contact_utms(obj: dict | None, custom: dict | None = None) -> dict:
    """The click's UTMs, taken WHOLE from one place, never stitched from several.

    Where they can come from, in order of trust:
      1. the '[Paid Events] Contact UTM' custom fields, written when the person opted in;
      2. UTMs already stored on our row by an earlier sync;
      3. the contact's latest attribution;
      4. the attribution page URL stored on our row;
      5. any older attribution, newest first; the first attribution last, because it is
         often an old CSV import with no UTMs at all.
    The first of those that came from a Meta ad wins. If none did, the first that has any
    UTM wins. Mixing keys across sources could pair one ad's campaign with another ad's
    name and invent a match, so the only key ever borrowed is Meta's campaign id (utm_id),
    and only from a source that names the same campaign.
    """
    obj = obj or {}
    meta = obj.get("meta") if isinstance(obj.get("meta"), dict) else {}
    latest, middle, first = _attribution_blocks(obj)
    candidates: list[dict] = []
    if custom:
        candidates.append({k: _decode_utm(custom.get(k)) for k in _UTM_KEYS if custom.get(k)})
    candidates.append({k: _decode_utm(meta.get(k)) for k in _UTM_KEYS if meta.get(k)})
    candidates.extend(utms_from_block(b) for b in latest)
    candidates.append(utms_from_url(meta.get("page_url")))
    candidates.extend(utms_from_block(b) for b in middle)
    candidates.extend(utms_from_block(b) for b in first)
    candidates = [c for c in candidates if c and _names_an_ad(c)]
    if not candidates:
        return {}
    chosen = next((c for c in candidates if looks_like_meta(c)), candidates[0])
    out = {k: v for k, v in chosen.items() if v and k in _UTM_KEYS}
    if not out.get("utm_id") and out.get("utm_campaign"):
        camp = _norm_utm_label(out["utm_campaign"])
        for other in candidates:
            if other.get("utm_id") and _norm_utm_label(other.get("utm_campaign")) == camp:
                out["utm_id"] = other["utm_id"]
                break
    return out


def _quoted(value) -> str:
    return f"“{_decode_utm(value)}”"


def explain_match(utms: dict | None, catalog: list[dict] | None) -> dict:
    """Which campaign, ad set and ad this click belongs to, and why not when it does not.

    Returns {"campaign", "adset", "ad"} external ids (each None when unknown), the method
    that tied it, and a plain-English reason when the ad itself could not be named.

    Order, and both live link shapes are accepted:
      1. An ad id on the link (utm_content={{ad.id}}, or utm_term={{ad.id}}) names the ad.
      2. The campaign is Meta's utm_id (the campaign id), else utm_campaign by name.
      3. Inside that campaign, utm_content names the ad set and utm_term names the ad.
         When two ads share the name, the ad set narrows it. When the link has no ad
         name, an ad set with exactly one ad names that ad.
    Names are compared after decoding, with en dashes, hyphens, '+' and case folded. Meta
    reports an ad's CURRENT name. A link published under an older name will not match,
    and the reason says so.
    """
    out = {"campaign": None, "adset": None, "ad": None, "method": None, "reason": None}
    utms = utms or {}
    if not catalog:
        out["reason"] = "No Meta ads are synced yet, so nobody can be tied to one."
        return out
    if not _names_an_ad(utms):
        if utms.get("utm_source"):
            out["reason"] = (f"The contact came from {_quoted(utms.get('utm_source'))} "
                             "with no campaign or ad on the link.")
        else:
            out["reason"] = "The GoHighLevel contact has no ad details (no UTMs on the link or the contact)."
        return out
    by_id = {str(a.get("external_id") or ""): a for a in catalog if a.get("external_id")}

    def _full(ad, method):
        out.update(ad=str(ad["external_id"]),
                   adset=str(ad.get("adset_external_id") or "") or None,
                   campaign=str(ad.get("campaign_external_id") or "") or None,
                   method=method, reason=None)
        return out

    for key in ("utm_content", "utm_term"):
        raw = _decode_utm(utms.get(key) or "")
        if raw and raw in by_id:
            return _full(by_id[raw], "ad id on the link")

    campaign_id = _decode_utm(utms.get("utm_id") or "")
    campaign_name = _norm_utm_label(utms.get("utm_campaign"))
    pool: list[dict] = []
    if campaign_id:
        pool = [a for a in catalog if str(a.get("campaign_external_id") or "") == campaign_id]
    if not pool and campaign_name:
        pool = [a for a in catalog if _norm_utm_label(a.get("campaign_name")) == campaign_name]
    term = _norm_utm_label(utms.get("utm_term"))
    content = _norm_utm_label(utms.get("utm_content"))
    if not pool:
        if not (campaign_id or campaign_name) and (term or content):
            # No utm_id and no utm_campaign: the names alone carry the tie. The ad name, narrowed
            # by the ad set name when two ads share it; failing that, an ad set name that only one
            # ad set in the account has.
            found = _tie_without_campaign(utms, catalog, term, content, out, _full)
            if found is not None:
                return found
        if not looks_like_meta(utms):
            src = utms.get("utm_source")
            out["reason"] = (f"Not from a Meta ad: the link says utm_source {_quoted(src)}."
                             if src else "The link does not say it came from Meta, and its "
                             "campaign is not in the synced Meta account.")
        elif campaign_name or campaign_id:
            label = _quoted(utms.get("utm_campaign")) if campaign_name else f"id {campaign_id}"
            out["reason"] = f"The campaign on the link ({label}) is not in the synced Meta account."
        elif term:
            out["reason"] = (f"The link has no campaign (no utm_id or utm_campaign), and no synced ad is "
                             f"named {_quoted(utms.get('utm_term'))}. The ad may have been renamed after "
                             "it was published.")
        elif content:
            out["reason"] = (f"The link has no campaign (no utm_id or utm_campaign) and no ad name, and no "
                             f"synced ad set is named {_quoted(utms.get('utm_content'))}.")
        else:
            out["reason"] = "The link names no campaign, ad set or ad, so it cannot be tied to an ad."
        return out

    camps = {str(a.get("campaign_external_id") or "") for a in pool}
    if len(camps) == 1:
        out["campaign"] = next(iter(camps)) or None
        out["method"] = "campaign id on the link" if campaign_id and str(
            pool[0].get("campaign_external_id")) == campaign_id else "campaign name on the link"
    in_set = [a for a in pool if content and _norm_utm_label(a.get("adset_name")) == content]
    set_ids = {str(a.get("adset_external_id") or _norm_utm_label(a.get("adset_name"))) for a in in_set}
    if len(set_ids) == 1 and in_set[0].get("adset_external_id"):
        out["adset"] = str(in_set[0]["adset_external_id"])
        out["method"] = "ad set name on the link"
    if term:
        named = [a for a in pool if _norm_utm_label(a.get("name")) == term]
        if named:
            narrowed = [a for a in named if a in in_set] or named
            if len({a["external_id"] for a in narrowed}) == 1:
                return _full(narrowed[0], "ad name on the link")
            out["reason"] = (f"{len(narrowed)} ads in this campaign are named {_quoted(utms.get('utm_term'))}, "
                             "and the ad set on the link does not tell them apart.")
            narrowed_sets = {str(a.get("adset_external_id") or "") for a in narrowed}
            if out["adset"] is None and len(narrowed_sets) == 1 and next(iter(narrowed_sets)):
                out["adset"] = next(iter(narrowed_sets))
            return out
        if in_set and len({a["external_id"] for a in in_set}) == 1:
            return _full(in_set[0], "the only ad in the ad set on the link")
        out["reason"] = (f"No ad in this campaign is named {_quoted(utms.get('utm_term'))}. "
                         "The ad may have been renamed after it was published.")
        return out
    if in_set and len({a["external_id"] for a in in_set}) == 1:
        return _full(in_set[0], "the only ad in the ad set on the link")
    if in_set:
        out["reason"] = ("The link names the ad set but not the ad, and that ad set has "
                         f"{len({a['external_id'] for a in in_set})} ads.")
    elif content:
        out["reason"] = (f"The link has no ad name, and no ad set in this campaign is named "
                         f"{_quoted(utms.get('utm_content'))}.")
    else:
        out["reason"] = "The link names the campaign but not the ad set or the ad."
    return out


def _tie_without_campaign(utms: dict, catalog: list[dict], term: str, content: str, out: dict, full):
    """Tie a click whose link names no campaign (no utm_id, no utm_campaign) by names alone.

    Returns the finished match, a partial one (campaign or ad set, with the reason the ad could
    not be named), or None when the names match nothing and the caller should explain that."""
    named = [a for a in catalog if term and _norm_utm_label(a.get("name")) == term]
    in_set = [a for a in catalog if content and _norm_utm_label(a.get("adset_name")) == content]
    if named:
        narrowed = [a for a in named if a in in_set] or named
        if len({a["external_id"] for a in narrowed}) == 1:
            return full(narrowed[0], "ad name on the link")
        _partial_from(narrowed, out, "ad name on the link (no campaign on it)")
        out["reason"] = (f"The link has no campaign (no utm_id or utm_campaign), and "
                         f"{len({a['external_id'] for a in narrowed})} synced ads are named "
                         f"{_quoted(utms.get('utm_term'))}, so the ad cannot be told apart.")
        return out
    if not in_set:
        return None
    sets = {str(a.get("adset_external_id") or "") for a in in_set}
    if len(sets) != 1 or not next(iter(sets)):
        out["reason"] = (f"The link has no campaign (no utm_id or utm_campaign), and "
                         f"{len(sets)} ad sets are named {_quoted(utms.get('utm_content'))}.")
        return out
    if not term and len({a["external_id"] for a in in_set}) == 1:
        return full(in_set[0], "the only ad in the ad set on the link")
    _partial_from(in_set, out, "ad set name on the link (no campaign on it)")
    if term:
        out["reason"] = (f"No ad in the ad set on the link is named {_quoted(utms.get('utm_term'))}. "
                         "The ad may have been renamed after it was published.")
    else:
        out["reason"] = ("The link names the ad set but no campaign and no ad, and that ad set has "
                         f"{len({a['external_id'] for a in in_set})} ads.")
    return out


def _partial_from(ads: list[dict], out: dict, method: str) -> None:
    """Fill the campaign and ad set a group of candidate ads agree on, and nothing they do not."""
    camps = {str(a.get("campaign_external_id") or "") for a in ads}
    sets = {str(a.get("adset_external_id") or "") for a in ads}
    if len(camps) == 1 and next(iter(camps)):
        out["campaign"] = next(iter(camps))
        out["method"] = method
    if len(sets) == 1 and next(iter(sets)):
        out["adset"] = next(iter(sets))
        out["method"] = method


def match_ad(utms: dict | None, catalog: list[dict] | None) -> str | None:
    """The ad id this click belongs to, or None when it cannot be named. See explain_match."""
    return explain_match(utms, catalog)["ad"]


# Contact tags worth keeping on a Forum funnel row. Everything else is noise for this, and a
# long-time contact can carry dozens of tags, which would push the paid tag off a short list.
_FORUM_TAG_WORDS = ("forum", "vip", "guest", "paid", "dallas", "event", "comp")


def forum_tags_of(tags) -> list[str]:
    out = []
    for t in tags or []:
        low = str(t or "").strip().lower()
        if low and any(w in low for w in _FORUM_TAG_WORDS) and low not in out:
            out.append(low[:120])
        if len(out) >= 40:
            break
    return out


def best_click(contact_click: dict | None, opp_signals: dict | None) -> dict:
    """The UTMs to store on a Forum opportunity row: the contact's click when it names a
    Meta ad, else whatever the opportunity itself carried, else the contact's click."""
    contact_click = {k: v for k, v in (contact_click or {}).items() if k in _UTM_KEYS and v}
    opp = {k: v for k, v in (opp_signals or {}).items() if k in _UTM_KEYS and v}
    if contact_click and looks_like_meta(contact_click):
        return contact_click
    if opp and looks_like_meta(opp):
        return opp
    return contact_click or opp


def forum_opp_signals(o: dict) -> dict:
    """The fields that separate Spring's VIP-page leads from Justin's Sisu registrations.

    opportunity.source is the primary signal (read-only HighLevel pass, Nov 10 2026). The contact
    tag and the last attribution URL are fallbacks for an opportunity whose source was left blank.
    Accepts either a raw GHL opportunity or the recruiting wrapper the stage recorder already sees.
    """
    meta = o.get("meta") if isinstance(o.get("meta"), dict) else {}
    contact = o.get("contact") if isinstance(o.get("contact"), dict) else {}
    source = o.get("source") or meta.get("opp_source") or contact.get("source")
    tags: list[str] = []
    for bag in (o.get("tags"), contact.get("tags"), meta.get("tags")):
        if isinstance(bag, list):
            tags.extend(str(t) for t in bag if t)
        elif isinstance(bag, str) and bag.strip():
            tags.append(bag.strip())
    seen: list[str] = []
    for t in tags:
        if t not in seen:
            seen.append(t)
    url = meta.get("page_url")
    attrs = o.get("attributions") or contact.get("attributions") or []
    if isinstance(attrs, dict):
        attrs = [attrs]
    if not url and attrs:
        last = attrs[-1] or {}
        url = last.get("pageUrl") or last.get("url")
    if not url:
        for key in ("lastAttribution", "attributionSource"):
            block = contact.get(key) or o.get(key)
            if isinstance(block, dict):
                url = block.get("pageUrl") or block.get("url")
                if url:
                    break
    out = {"opp_source": source or None, "tags": seen[:24],
           "page_url": (str(url)[:400] if url else None)}
    # Latest attribution and the Paid Events custom fields, whichever actually has the ad.
    # Prefer the URL's own parameters when the stored page is longer than the 400 we keep.
    for key, val in contact_utms(o).items():
        if val:
            out[key] = str(val)[:300]
    return out


# Guest SEATS on the Forum sales pipeline (HighLevel, Nov 10 2026). Opt-In is not a seat.
# Attended counts only when the opportunity never sat in a confirmed stage — the previous
# snapshot is all the sync can see, so Confirmed → Attended does not emit a second seat.
_SEAT_CONFIRMED_IDS = {
    "33081fcb-978a-48f0-9b98-3e7df8b8bce7",  # VIP Guest: Confirmed
    "679012b7-49c0-4811-8503-048a2c42d688",  # Dallas VIP guest confirmed
}
_SEAT_ATTENDED_ID = "aa0836b4-6caf-4367-8e02-d5870a911504"  # VIP Guest: Attended
_SEAT_CONFIRMED_NAMES = {"vip guest: confirmed", "dallas vip guest confirmed"}


def _stage_name(name) -> str:
    return (name or "").strip().lower()


def is_confirmed_seat(name, stage_id=None) -> bool:
    if stage_id and str(stage_id) in _SEAT_CONFIRMED_IDS:
        return True
    return _stage_name(name) in _SEAT_CONFIRMED_NAMES


def is_attended_stage(name, stage_id=None) -> bool:
    if stage_id and str(stage_id) == _SEAT_ATTENDED_ID:
        return True
    return _stage_name(name) == "vip guest: attended"


def enters_guest_seat(new_name, new_id, old_name, old_id) -> bool:
    """First arrival in a guest seat. Confirmed (or Dallas confirmed) from anywhere else,
    or Attended when the previous stage was not itself a seat."""
    if is_confirmed_seat(new_name, new_id) and not is_confirmed_seat(old_name, old_id):
        return True
    if (is_attended_stage(new_name, new_id) and not is_confirmed_seat(old_name, old_id)
            and not is_attended_stage(old_name, old_id)):
        return True
    return False


async def materialize_vip_seat_proxies(s: AsyncSession, tenant_id, business_id) -> int:
    """One vip_guest_seat event per open opportunity currently sitting in a confirmed seat stage.

    GHL's opportunity search has no stage history, so this dates the seat by lastStageChangeAt.
    People who already left Confirmed are not reconstructed — the count undercounts them.
    Idempotent on opportunity id."""
    rows = (await s.execute(select(MetricRecord).where(
        MetricRecord.tenant_id == tenant_id, MetricRecord.business_id == business_id,
        MetricRecord.source == "ghl", MetricRecord.kind == "recruiting",
        MetricRecord.status == "open"))).scalars().all()
    have = set((await s.execute(select(MetricRecord.external_id).where(
        MetricRecord.tenant_id == tenant_id, MetricRecord.business_id == business_id,
        MetricRecord.source == "ghl", MetricRecord.kind == "forum_stage_event",
        MetricRecord.segment == "vip_guest_seat"))).scalars().all())
    fresh = []
    for r in rows:
        meta = r.meta or {}
        if not is_confirmed_seat(meta.get("stage"), meta.get("stage_id")):
            continue
        ext = f"{r.external_id}:vip_guest_seat"[:64]
        if ext in have:
            continue
        on = _parse_any_date(meta.get("last_stage_change_at")) or dt.date.today()
        fresh.append(dict(
            tenant_id=tenant_id, business_id=business_id, source="ghl", kind="forum_stage_event",
            external_id=ext, name=r.name, status="entered", segment="vip_guest_seat", occurred_on=on,
            meta={"opp_id": r.external_id, "to_stage": meta.get("stage"),
                  **({"to_stage_id": str(meta["stage_id"])} if meta.get("stage_id") else {}), "proxy": True,
                  "proxy_note": "lastStageChangeAt; GHL search has no stage history"}))
        have.add(ext)
    if fresh:
        await s.execute(insert(MetricRecord).values(fresh))
        print(f"[ghl] {len(fresh)} VIP seat proxy event(s) from opps still in Confirmed "
              f"(undercounts anyone who already left that stage)", flush=True)
    return len(fresh)


async def _record_forum_stage_changes(s: AsyncSession, tenant_id, biz, opps: list[dict], tz) -> int:
    """Append a `forum_stage_event` for each open sales-funnel opportunity whose stage GROUP changed
    since the last sync, or that is new to the funnel. Must run BEFORE the 'recruiting' snapshot is
    replaced — that snapshot IS the previous state. Group-level on purpose: VIP Guest: Opt-In →
    Confirmed is one VIP guest, not two. With no prior snapshot at all, this sync is the baseline and
    nothing is emitted, so counts are accurate from the first real diff forward — never a backfill
    guess. Dated by GHL's lastStageChangeAt (business-local), falling back to today."""
    prior = {ext: (meta or {}) for ext, meta in (await s.execute(
        select(MetricRecord.external_id, MetricRecord.meta).where(
            MetricRecord.tenant_id == tenant_id, MetricRecord.business_id == biz,
            MetricRecord.source == "ghl", MetricRecord.kind == "recruiting"))).all()}
    if not prior:
        return 0
    today = dt.datetime.now(tz).date()
    # The day tracking began. GHL keeps no stage history, so any week that ended before this was
    # never observed: the VIP Guests resolver reads this marker to answer UNAVAILABLE for those weeks
    # rather than a misleading 0. Written once, on the first real diff.
    marked = await s.scalar(select(MetricRecord.id).where(
        MetricRecord.tenant_id == tenant_id, MetricRecord.business_id == biz,
        MetricRecord.source == "ghl", MetricRecord.kind == "forum_stage_tracking").limit(1))
    if marked is None:
        s.add(MetricRecord(tenant_id=tenant_id, business_id=biz, source="ghl",
                           kind="forum_stage_tracking", external_id="since", occurred_on=today,
                           status="tracking"))
    events = []
    for o in opps:
        meta = o.get("meta") or {}
        stage = meta.get("stage") or ""
        stage_id = meta.get("stage_id")
        group = _forum_stage_group(stage)
        known = o["external_id"] in prior
        before_meta = prior.get(o["external_id"]) or {}
        before = before_meta.get("stage") if known else None
        before_id = before_meta.get("stage_id") if known else None
        on = _local_date(meta.get("last_stage_change_at"), tz) or today
        sig = forum_opp_signals(o)
        base_meta = {"opp_id": o["external_id"], "from_stage": before, "to_stage": stage, **sig}
        # The stage ids too, so a stage renamed in GoHighLevel still matches the stage picked in
        # Ads Settings. Rows written before this carry names only; the funnel's names cover them.
        if stage_id:
            base_meta["to_stage_id"] = str(stage_id)
        if before_id:
            base_meta["from_stage_id"] = str(before_id)
        # Who it is and which pipeline, so a booked call or a payment can be tied back to
        # this person without the opportunity snapshot, which forgets closed deals.
        for key in ("contact_id", "email", "pipeline", "forum_tags"):
            if meta.get(key):
                base_meta[key] = meta[key]
        # Group entry (Opt-In and Confirmed share vip_guest, so that step is not a second group event).
        if not known or _forum_stage_group(before) != group:
            events.append(dict(
                tenant_id=tenant_id, business_id=biz, source="ghl", kind="forum_stage_event",
                external_id=f"{o['external_id']}:{group}:{on.isoformat()}"[:64], name=o.get("name"),
                status="entered", segment=group, occurred_on=on, meta=dict(base_meta)))
        # First time this opportunity takes a guest seat, including one created already Confirmed.
        if enters_guest_seat(stage, stage_id, before, before_id):
            events.append(dict(
                tenant_id=tenant_id, business_id=biz, source="ghl", kind="forum_stage_event",
                external_id=f"{o['external_id']}:vip_guest_seat"[:64], name=o.get("name"),
                status="entered", segment="vip_guest_seat", occurred_on=on,
                meta={**base_meta, "proxy": False}))
    if not events:
        return 0
    seen = set((await s.execute(select(MetricRecord.external_id).where(
        MetricRecord.tenant_id == tenant_id, MetricRecord.source == "ghl",
        MetricRecord.kind == "forum_stage_event",
        MetricRecord.external_id.in_([e["external_id"] for e in events])))).scalars().all())
    fresh = [e for e in events if e["external_id"] not in seen]
    if fresh:
        await s.execute(insert(MetricRecord).values(fresh))
    return len(fresh)


async def sync_forum_calendar(s: AsyncSession, tenant_id, biz, token: str, location_id: str,
                              calendar_ids: list[str], tz, *, now: dt.datetime | None = None) -> int:
    """The Forum's appointment calendar(s) → two upserted kinds per appointment: `forum_appt` dated
    by its START and carrying GHL's appointmentStatus ('showed' = Met), and `forum_appt_set` dated by
    when it was BOOKED (= Set). Upserted by event id, not snapshotted: each sync reads only a window,
    and a snapshot would forget everything older.

    Per calendar: the first sync of a calendar backfills _FORUM_CAL_BACKFILL_DAYS (a `forum_appt_cal`
    marker records that it has been done, so a calendar added later still gets its history); later
    syncs re-read the recent past so an appointment later marked 'showed' moves into Met.

    A non-200 RAISES. ghl_json turns any error into {} — which read as "0 appointments" for a calendar
    the token couldn't see, a deleted calendar, or a bad id. One bad calendar doesn't stop the others:
    the good ones are written, then every failure is raised together so the sync log names it."""
    now = now or dt.datetime.now(dt.timezone.utc)
    done = set((await s.execute(select(MetricRecord.external_id).where(
        MetricRecord.tenant_id == tenant_id, MetricRecord.business_id == biz,
        MetricRecord.source == "ghl", MetricRecord.kind == "forum_appt_cal"))).scalars().all())
    events: dict[str, tuple[str, dict]] = {}             # event id → (calendar id, event)
    failures, fresh_cals = [], []
    for cal in calendar_ids:
        back = _FORUM_CAL_LOOKBACK_DAYS if cal in done else _FORUM_CAL_BACKFILL_DAYS
        lo, hi = now - dt.timedelta(days=back), now + dt.timedelta(days=_FORUM_CAL_LOOKAHEAD_DAYS)
        got: dict[str, tuple[str, dict]] = {}
        cur, ok = lo, True
        while cur < hi:
            nxt = min(cur + dt.timedelta(days=_FORUM_CAL_CHUNK_DAYS), hi)
            r = await ghl.ghl_request("GET", "/calendars/events", token=token, location_id=location_id,
                                      params={"locationId": location_id, "calendarId": cal,
                                              "startTime": int(cur.timestamp() * 1000),
                                              "endTime": int(nxt.timestamp() * 1000)})
            if r.status_code != 200:
                failures.append(f"calendar {cal}: HTTP {r.status_code} {r.text[:160]}")
                ok = False
                break
            for ev in (r.json() or {}).get("events") or []:
                if ev.get("id"):
                    got[str(ev["id"])[:64]] = (cal, ev)  # by id: a boundary event is kept once
            cur = nxt
        if ok:
            events.update(got)
            if cal not in done:
                fresh_cals.append(cal)
    existing = {(r.kind, r.external_id): r for r in (await s.execute(select(MetricRecord).where(
        MetricRecord.tenant_id == tenant_id, MetricRecord.source == "ghl",
        MetricRecord.kind.in_(("forum_appt", "forum_appt_set")),
        MetricRecord.external_id.in_(list(events) or [""])))).scalars().all()}
    for eid, (cal, ev) in events.items():
        status = (ev.get("appointmentStatus") or "").strip().lower()[:32] or None
        booked = ev.get("dateAdded") or ev.get("createdAt")
        meta = {"calendar_id": cal, "contact_id": str(ev.get("contactId") or "") or None,
                "start": ev.get("startTime"), "booked": booked,
                # Who the call is with, so the Ads funnel can count one team member's bookings.
                "assigned_user_id": str(ev.get("assignedUserId") or "") or None}
        name = (ev.get("title") or "")[:200] or None
        for kind, on in (("forum_appt", _local_date(ev.get("startTime"), tz)),
                         ("forum_appt_set", _local_date(booked, tz))):
            row = existing.get((kind, eid))
            if row is None:
                s.add(MetricRecord(tenant_id=tenant_id, business_id=biz, source="ghl", kind=kind,
                                   external_id=eid, name=name, status=status, occurred_on=on,
                                   meta=dict(meta)))
            else:                                        # fresh dict, never the loaded one
                row.status, row.occurred_on, row.name, row.meta = status, on, name, dict(meta)
    for cal in fresh_cals:                               # backfilled → later syncs only re-read recent
        s.add(MetricRecord(tenant_id=tenant_id, business_id=biz, source="ghl", kind="forum_appt_cal",
                           external_id=str(cal)[:64], occurred_on=now.astimezone(tz).date(),
                           status="backfilled"))
    await s.commit()                                     # keep what the good calendars returned...
    if failures:
        raise RuntimeError("; ".join(failures))          # ...then make the bad ones visible
    return len(events)


async def _booking_settings(s: AsyncSession, tenant_id, biz) -> dict | None:
    """What the booked-call sync looks for, merged across the ad accounts on this business:
    typed names (calendar or team member), and calendar / team-member ids picked in Ads Settings.
    None when no ad account reports on this business: nobody would read the bookings."""
    from ..models import AdAccount
    from .forum_people import forum_funnel_config
    accts = (await s.execute(select(AdAccount).where(
        AdAccount.tenant_id == tenant_id, AdAccount.business_id == biz))).scalars().all()
    if not accts:
        return None
    out: dict[str, list[str]] = {"names": [], "calendar_ids": [], "user_ids": []}
    for a in accts:
        cfg = forum_funnel_config(a.funnel_override)
        for key, src in (("names", "booking_calendars"), ("calendar_ids", "booking_calendar_ids"),
                         ("user_ids", "booking_user_ids")):
            for raw in cfg.get(src) or []:
                text = " ".join(str(raw or "").split())
                if text and text not in out[key]:
                    out[key].append(text)
    return out


async def _booking_names(s: AsyncSession, tenant_id, biz) -> list[str]:
    """The typed booking names alone (older callers). Empty when nothing reports on this business."""
    found = await _booking_settings(s, tenant_id, biz)
    return list((found or {}).get("names") or [])


def _ghl_list(r, key: str) -> tuple[list[dict], int | None]:
    """A GoHighLevel list response -> (items, HTTP status). Never raises on a bad body."""
    status = getattr(r, "status_code", None)
    if status != 200:
        return [], status
    try:
        body = r.json() or {}
    except ValueError:
        return [], status
    items = body.get(key) if isinstance(body, dict) else None
    return (items if isinstance(items, list) else []), status


def _ghl_user_name(u: dict) -> str:
    return str(u.get("name") or " ".join(p for p in (u.get("firstName"), u.get("lastName")) if p) or "")


async def ghl_calendars_and_users(token: str, location_id: str) -> dict:
    """The location's calendars and team members, GET only, with the HTTP status of each list.

    Users need the users.readonly scope. Without it GoHighLevel answers 401/403 and the
    calendars still come back: the caller says which list is missing and why."""
    cal_r = await ghl.ghl_request("GET", "/calendars/", token=token, location_id=location_id,
                                  params={"locationId": location_id})
    calendars, cal_status = _ghl_list(cal_r, "calendars")
    try:
        user_r = await ghl.ghl_request("GET", "/users/", token=token, location_id=location_id,
                                       params={"locationId": location_id})
        users, user_status = _ghl_list(user_r, "users")
    except Exception as exc:  # noqa: BLE001 - the users list is optional; calendars still work
        users, user_status = [], None
        print(f"[ghl] users list unavailable: {type(exc).__name__}", flush=True)
    return {
        "calendars": [{"id": str(c.get("id")), "name": str(c.get("name") or "")}
                      for c in calendars if isinstance(c, dict) and c.get("id")],
        "users": [{"id": str(u.get("id")), "name": _ghl_user_name(u)}
                  for u in users if isinstance(u, dict) and u.get("id")],
        "calendars_status": cal_status,
        "users_status": user_status,
    }


def _list_warning(what: str, status, scope: str) -> str:
    code = f"HTTP {status}" if status is not None else "no answer"
    hint = f" (missing {scope}?)" if status in (401, 403) else ""
    return f"{what} list unavailable ({code}{hint})."


async def sync_forum_bookings(s: AsyncSession, tenant_id, biz, token: str, location_id: str,
                              names: list[str], tz, *, calendar_ids: list[str] | None = None,
                              user_ids: list[str] | None = None,
                              now: dt.datetime | None = None) -> dict:
    """Appointments on the picked calendars and team members, plus any whose NAME matches `names`.

    GET only: the location's calendars and users, then each target's events for the last
    _FORUM_CAL_BACKFILL_DAYS and the next _FORUM_CAL_LOOKAHEAD_DAYS, a month at a time. Upserted
    by event id as kind `forum_booking`, dated by when the call was BOOKED. A team member is read
    by userId, so their bookings on any calendar are found.

    Returns the diagnostics: which targets matched (id, label, kind, how), how many events each
    returned, and warnings for a name that matched nothing, a list GoHighLevel would not give, or
    a target whose events could not be read. "0 appointments" then says whether nobody booked or
    nothing was looked at."""
    from .forum_people import norm_name
    now = now or dt.datetime.now(dt.timezone.utc)
    wanted = [(raw, norm_name(raw)) for raw in names if norm_name(raw)]
    cal_ids = [str(c) for c in (calendar_ids or []) if str(c or "").strip()]
    usr_ids = [str(u) for u in (user_ids or []) if str(u or "").strip()]
    found = await ghl_calendars_and_users(token, location_id)
    warnings: list[str] = []
    if found["calendars_status"] != 200:
        warnings.append(_list_warning("Calendars", found["calendars_status"], "calendars.readonly"))
    if found["users_status"] != 200:
        warnings.append(_list_warning("Team members", found["users_status"], "users.readonly"))
    cal_name = {c["id"]: c["name"] for c in found["calendars"]}
    user_name = {u["id"]: u["name"] for u in found["users"]}

    targets: dict[tuple[str, str], dict] = {}          # (param, id) -> target

    def _add(param: str, oid: str, label: str, how: str) -> None:
        key = (param, oid)
        if key not in targets:
            targets[key] = {"kind": "calendar" if param == "calendarId" else "user", "id": oid,
                            "label": label, "matched_by": how, "events": 0, "error": None}

    for cid in cal_ids:
        _add("calendarId", cid, cal_name.get(cid) or cid, "id")
        if found["calendars_status"] == 200 and cid not in cal_name:
            warnings.append(f"Calendar id {cid} is not in this location's calendar list; reading it anyway.")
    for uid in usr_ids:
        _add("userId", uid, user_name.get(uid) or uid, "id")
        if found["users_status"] == 200 and uid not in user_name:
            warnings.append(f"Team member id {uid} is not in this location's team list; reading it anyway.")
    for raw, low in wanted:
        hit = False
        for cid, nm in cal_name.items():
            if low in norm_name(nm):
                _add("calendarId", cid, nm, "name")
                hit = True
        for uid, nm in user_name.items():
            if low in norm_name(nm):
                _add("userId", uid, nm, "name")
                hit = True
        if not hit:
            warnings.append(f"No calendar or team member matched '{raw}'.")
    if not targets and (wanted or cal_ids or usr_ids):
        warnings.append("Nothing matched the booking settings, so no appointments were read.")

    lo, hi = now - dt.timedelta(days=_FORUM_CAL_BACKFILL_DAYS), now + dt.timedelta(days=_FORUM_CAL_LOOKAHEAD_DAYS)
    events: dict[str, tuple[str, dict]] = {}
    for (param, oid), target in targets.items():
        seen: set[str] = set()
        cur = lo
        while cur < hi:
            nxt = min(cur + dt.timedelta(days=_FORUM_CAL_CHUNK_DAYS), hi)
            r = await ghl.ghl_request("GET", "/calendars/events", token=token, location_id=location_id,
                                      params={"locationId": location_id, param: oid,
                                              "startTime": int(cur.timestamp() * 1000),
                                              "endTime": int(nxt.timestamp() * 1000)})
            if r.status_code != 200:
                target["error"] = f"HTTP {r.status_code}"
                warnings.append(f"Could not read appointments for {target['kind']} "
                                f"'{target['label']}' (HTTP {r.status_code}).")
                print(f"[ghl] booked-call {param} {target['label']!r}: HTTP {r.status_code}", flush=True)
                break
            for ev in (_ghl_list(r, "events")[0]):
                if isinstance(ev, dict) and ev.get("id"):
                    eid = str(ev["id"])[:64]
                    seen.add(eid)
                    events[eid] = (target["label"], ev)
            cur = nxt
        target["events"] = len(seen)
    existing = {r.external_id: r for r in (await s.execute(select(MetricRecord).where(
        MetricRecord.tenant_id == tenant_id, MetricRecord.business_id == biz,
        MetricRecord.source == "ghl", MetricRecord.kind == "forum_booking",
        MetricRecord.external_id.in_(list(events) or [""])))).scalars().all()}
    for eid, (label, ev) in events.items():
        status = (ev.get("appointmentStatus") or "").strip().lower()[:32] or None
        booked = ev.get("dateAdded") or ev.get("createdAt")
        uid = str(ev.get("assignedUserId") or "") or None
        cal = str(ev.get("calendarId") or "") or None
        meta = {"calendar_id": cal, "calendar_name": cal_name.get(cal or "") or None,
                "assigned_user_id": uid, "assigned_user": user_name.get(uid or "") or None,
                "matched": label, "contact_id": str(ev.get("contactId") or "") or None,
                "start": ev.get("startTime"), "booked": booked}
        on = _local_date(booked, tz) or _local_date(ev.get("startTime"), tz)
        name = (ev.get("title") or "")[:200] or None
        row = existing.get(eid)
        if row is None:
            s.add(MetricRecord(tenant_id=tenant_id, business_id=biz, source="ghl", kind="forum_booking",
                               external_id=eid, name=name, status=status, occurred_on=on, meta=meta))
        else:
            row.status, row.occurred_on, row.name, row.meta = status, on, name, dict(meta)
    await s.commit()
    return {
        "ran_at": now.isoformat(),
        "targets": list(targets.values()),
        "appointments": len(events),
        "warnings": warnings,
        "calendars_status": found["calendars_status"],
        "users_status": found["users_status"],
        "looked_for": {"names": [raw for raw, _ in wanted], "calendar_ids": cal_ids, "user_ids": usr_ids},
    }


async def _record_forum_stage_check(s: AsyncSession, tenant_id, biz, integ: Integration,
                                    pipelines: list[dict], opps: list[dict],
                                    now: dt.datetime | None = None) -> dict | None:
    """Log which Forum stage settings match GoHighLevel's stages, for each ad account on this
    business, and keep the result beside the booked-call diagnostics (one key on the
    integration's config). Reads what the sync already fetched: no extra GoHighLevel call."""
    from collections import Counter

    from ..models import AdAccount
    from .forum_people import (STAGE_CHECK_KEY, check_settings, forum_funnel_config,
                               stage_check_lines, step_labels)
    accts = (await s.execute(select(AdAccount).where(
        AdAccount.tenant_id == tenant_id, AdAccount.business_id == biz))).scalars().all()
    if not accts:
        return None
    open_by_stage = Counter(str(o.get("pipelineStageId")) for o in opps
                            if o.get("status") == "open" and o.get("pipelineStageId"))
    out = {}
    for a in accts:
        cfg = forum_funnel_config(a.funnel_override)
        check = check_settings(cfg, pipelines=pipelines, open_by_stage=open_by_stage)
        who = a.name or "ad account"
        for line in stage_check_lines(check, step_labels(cfg)):
            print(f"[ghl] forum stages ({who}): {line}", flush=True)
        for warning in check["warnings"]:
            print(f"[ghl] forum stages ({who}) WARNING: {warning}", flush=True)
        out[str(a.id)] = {"stages": check["stages"], "warnings": check["warnings"],
                          "notes": check["notes"]}
    stored = {"checked_at": (now or dt.datetime.now(dt.timezone.utc)).isoformat(), "accounts": out}
    integ.config = {**dict(integ.config or {}), STAGE_CHECK_KEY: stored}
    await s.commit()
    return stored


async def _store_booking_sync(s: AsyncSession, integ: Integration, diag: dict) -> None:
    """Keep the latest booked-call diagnostics on the GoHighLevel integration's config, beside
    the settings it already holds. Only this one key is written."""
    from .forum_people import BOOKING_SYNC_KEY
    integ.config = {**dict(integ.config or {}), BOOKING_SYNC_KEY: diag}
    await s.commit()


async def sync_ghl(s: AsyncSession, tenant_id: uuid.UUID, integ: Integration):
    """Snapshot The Forum from Go High Level into metric_record, across the three
    surfaces the team actually uses (see the reference audit):
      • members      — union of member_tags (the official 70), segmented Forum/IC
      • registration — contacts tagged for the next event (event_tag)
      • membership   — open opps in the renewals pipeline → ARR + renewal month
      • onboarded    — sales-funnel opps in the "Won: Onboarded" stage → new members
      • subscription — active GHL subscriptions → MRR (monthly-payer subset)
    Members/registration/opps are the contract; subscriptions degrade to a skip if
    the payments scope is missing, so that never fails the whole sync."""
    cfg = integ.config or {}
    location_id = cfg.get("location_id")
    member_tags = {t.lower() for t in cfg.get("member_tags", [])}
    # Sub-segmentation is OPT-IN. These defaulted to the first customer's literal tag names
    # ("the forum active", "inner circle active"), which no other customer uses — so every other
    # workspace's member split rendered empty with no field in the connect form to correct it.
    # Empty means no sub-segmentation: ghl.member_segment returns "member" for everyone, which
    # is right for a customer running one programme. Migration 0046 writes the old literals onto
    # the integrations that were relying on them.
    forum_tags = {t.lower() for t in (cfg.get("forum_tags") or [])}
    ic_tags = {t.lower() for t in (cfg.get("innercircle_tags") or [])}
    event_tag = (cfg.get("event_tag") or "").lower().strip()
    renewals_match = (cfg.get("renewals_pipeline_match") or "renewals").lower()
    onboarded_match = (cfg.get("onboarded_stage_match") or "won: onboarded").lower()
    sales_match = (cfg.get("sales_pipeline_match") or "sales").lower()
    token = dec(integ.access_token_enc) if integ.access_token_enc else None
    if not (location_id and member_tags and token):
        raise ValueError("Go High Level needs a token, location_id, and member_tags in config.")

    biz = integ.business_id

    # 1) Contacts → members + event registrations (tag).
    #    A registration whose contact is NOT a member is a guest (prospect seat).
    contacts = await ghl.get_contacts(token, location_id)
    # Map the location's custom fields once, then read each contact's membership detail
    # (member type / renewal / enrollment / cost / plan / brokerage / Stripe account).
    field_ids, utm_ids = {}, {}
    try:
        defs = await ghl.get_custom_fields(token, location_id)
        field_ids = _membership_field_ids(defs, cfg)
        utm_ids = _utm_field_ids(defs)
    except Exception as e:  # noqa: BLE001 — custom fields optional; never fail the sync
        print(f"[ghl] custom fields skipped: {e}", flush=True)
    if field_ids:
        print(f"[ghl] membership fields mapped: {sorted(field_ids)}", flush=True)

    # GHL is the definitive source of truth for the roster: a member is a contact typed
    # in the CRM "Member Type" field (Primary / Add-On / Admin). Admins are staff — kept
    # as records (status='admin') so they surface in the roster drawer, but excluded from
    # every active-member count. Tags no longer *define* membership (they were noisy —
    # cohort/guest tags leaked in and tag-less members were missed); they still segment
    # Forum vs Inner Circle. Falls back to the tag union only if the field isn't mapped.
    # A member whose "Status" field reads inactive is dropped from the count even if the
    # Member Type field is still set (that field alone no longer keeps a lapsed member on
    # the roster — the Status field is the authoritative active/inactive signal).
    typed = bool(field_ids.get("member_type"))
    inactive_vocab = tuple(str(x).lower() for x in
                           (cfg.get("inactive_statuses") or _INACTIVE_MEMBER_STATUS))
    members, regs = [], []
    utm_by_contact = {}
    # The contact's own facts, for the Forum funnel rows built from opportunities below: the
    # click that brought them (Paid Events fields, else latest attribution), email and the
    # Forum tags. An opportunity search result does not carry the contact's attribution.
    click_by_contact: dict = {}
    person_by_contact: dict = {}
    n_admin = n_inactive = 0
    for c in contacts:
        tset = set(ghl.contact_tags(c))
        cid = str(c.get("id"))
        if utm_ids:
            utm_by_contact[cid] = _utm_meta(ghl.contact_custom_values(c), utm_ids)
        try:
            click = contact_utms(c, custom=utm_by_contact.get(cid))
        except Exception:  # noqa: BLE001 - one odd contact must not stop the roster
            click = {}
        if click:
            click_by_contact[cid] = click
        person_by_contact[cid] = {"email": (c.get("email") or None),
                                  "forum_tags": forum_tags_of(ghl.contact_tags(c))}
        base = dict(tenant_id=tenant_id, business_id=biz, source="ghl",
                    external_id=cid, name=ghl.contact_name(c)[:200],
                    email=(c.get("email") or None),
                    source_url=ghl.contact_url(location_id, c.get("id")))
        detail = _read_membership(ghl.contact_custom_values(c), field_ids) if field_ids else {}
        is_member, kind, inactive = _member_decision(detail, tset, member_tags, typed, inactive_vocab)
        if inactive:
            n_inactive += 1
        if is_member:
            if kind == "admin":
                n_admin += 1
            members.append({**base, "kind": "member",
                            "status": "admin" if kind == "admin" else "active",
                            "segment": ghl.member_segment(tset, forum_tags, ic_tags),
                            "meta": {"membership": detail}})
        if event_tag and event_tag in tset:
            regs.append({**base, "kind": "registration", "status": "registered",
                         "meta": {"event_tag": event_tag, "guest": not is_member, "contact_id": cid}})
    await _ghl_snapshot(s, tenant_id, biz, "member", members)
    # contact_id → payment plan from the field, to drive the membership payment mix below.
    plan_by_contact = {m["external_id"]: (m["meta"]["membership"].get("payment"))
                       for m in members if (m["meta"]["membership"] or {}).get("payment")}
    await _ghl_snapshot(s, tenant_id, biz, "registration", regs)
    n_records = len(members) + len(regs)
    print(f"[ghl] {len(members) - n_admin} members (+{n_admin} admin) via "
          f"{'Member Type field' if typed else 'membership tags'}"
          f"{f', {n_inactive} inactive excluded' if n_inactive else ''}, {len(regs)} registered "
          f"for '{event_tag}' (from {len(contacts)} contacts)", flush=True)

    # 2) Opportunities → memberships (renewals pipeline) + onboarded (sales funnel).
    try:
        pipelines = await ghl.get_pipelines(token, location_id)
        stage_name = {st.get("id"): st.get("name") for p in pipelines for st in (p.get("stages") or [])}
        pipe_label = {p.get("id"): (p.get("name") or "") for p in pipelines}
        ren_ids = {p.get("id") for p in pipelines if renewals_match in (p.get("name") or "").lower()}
        sales_ids = {p.get("id") for p in pipelines if sales_match in (p.get("name") or "").lower()}
        # Stage order within the sales pipeline → funnel position (top = 0).
        stage_pos = {st.get("id"): i for p in pipelines if p.get("id") in sales_ids
                     for i, st in enumerate(p.get("stages") or [])}
        opps = await ghl.get_opportunities(token, location_id)
        memberships, onboarded, recruiting, lost = [], [], [], []
        for o in opps:
            stage = (stage_name.get(o.get("pipelineStageId")) or "").strip()
            cid = str(o.get("contactId") or "")
            base = dict(tenant_id=tenant_id, business_id=biz, source="ghl",
                        external_id=str(o.get("id")), name=ghl.opp_name(o)[:200],
                        source_url=ghl.contact_url(location_id, o.get("contactId")))
            if o.get("pipelineId") in ren_ids and o.get("status") == "open":
                memberships.append({**base, "kind": "membership", "status": "active",
                                    "amount": float(o.get("monetaryValue") or 0),
                                    "meta": {"renewal_month": stage, "contact_id": cid}})
            elif o.get("pipelineId") in ren_ids and o.get("status") == "lost":
                # A member who didn't renew → ARR-bridge churn input.
                lost.append({**base, "kind": "membership_lost", "status": "lost",
                             "amount": float(o.get("monetaryValue") or 0),
                             "occurred_on": _parse_ghl_dt(o.get("lastStatusChangeAt")),
                             "meta": {"stage": stage, "contact_id": cid}})
            elif onboarded_match in stage.lower():
                onboarded.append({**base, "kind": "onboarded", "status": o.get("status") or "won",
                                  "occurred_on": _parse_ghl_dt(o.get("lastStatusChangeAt")),
                                  "amount": float(o.get("monetaryValue") or 0),
                                  "meta": {"stage": stage, "contact_id": cid}})
            elif o.get("pipelineId") in sales_ids and o.get("status") == "open":
                # Open recruiting opps in the sales funnel → the pipeline card.
                # Source, tags and attribution URL ride along so a VIP-guest count can split
                # Spring's pages from Justin's Sisu registrations without another GHL read.
                person = person_by_contact.get(cid) or {}
                sig = forum_opp_signals(o)
                click = best_click(click_by_contact.get(cid), sig)
                recruiting.append({**base, "kind": "recruiting", "status": "open",
                                   "email": person.get("email") or (o.get("contact") or {}).get("email") or None,
                                   "amount": float(o.get("monetaryValue") or 0) or None,
                                   "meta": {"stage": stage, "stage_id": o.get("pipelineStageId"),
                                            "stage_position": stage_pos.get(o.get("pipelineStageId"), 99),
                                            "last_stage_change_at": o.get("lastStageChangeAt"),
                                            "created_at": o.get("createdAt"),
                                            "pipeline": (pipe_label.get(o.get("pipelineId")) or "")[:120] or None,
                                            "contact_id": cid or None,
                                            "email": person.get("email"),
                                            "forum_tags": person.get("forum_tags") or [],
                                            **{k: v for k, v in sig.items() if k not in _UTM_KEYS},
                                            # One click, whole: never one source's campaign
                                            # beside another source's ad name.
                                            **{k: click.get(k) for k in _UTM_KEYS}}})
        # Which Forum stage settings still match a GoHighLevel stage (a renamed stage stops
        # matching its typed name). Logged and kept for Ads Settings. Isolated like the step below.
        try:
            await _record_forum_stage_check(s, tenant_id, biz, integ, pipelines, opps)
        except Exception as e:  # noqa: BLE001
            await s.rollback()
            await s.refresh(integ)
            print(f"[ghl] forum stage check skipped: {e}", flush=True)
        # Stage-change events for the Spring B scorecard, read against the PRIOR 'recruiting'
        # snapshot — so this must run before that snapshot is replaced just below. Isolated: a
        # failure here must never cost the Forum its own snapshot.
        try:
            n_moves = await _record_forum_stage_changes(s, tenant_id, biz, recruiting, _biz_tz())
            if n_moves:
                print(f"[ghl] {n_moves} forum funnel stage change(s) recorded", flush=True)
        except Exception as e:  # noqa: BLE001
            # Nothing else is pending here (every snapshot so far committed), so a rollback only
            # discards the events. But a rollback EXPIRES `integ`, and the Edge / event syncs that
            # run after this read integ.config — on an async session that lazy reload raises
            # MissingGreenlet and they'd silently skip. Reload it explicitly.
            await s.rollback()
            await s.refresh(integ)
            print(f"[ghl] forum stage tracking skipped: {e}", flush=True)
        await _ghl_snapshot(s, tenant_id, biz, "membership", memberships)
        await _ghl_snapshot(s, tenant_id, biz, "onboarded", onboarded)
        await _ghl_snapshot(s, tenant_id, biz, "recruiting", recruiting)
        try:
            await materialize_vip_seat_proxies(s, tenant_id, biz)
            await s.commit()
        except Exception as e:  # noqa: BLE001
            await s.rollback()
            await s.refresh(integ)
            print(f"[ghl] VIP seat proxy skipped: {e}", flush=True)
        await _ghl_snapshot(s, tenant_id, biz, "membership_lost", lost)
        n_records += len(memberships) + len(onboarded) + len(recruiting) + len(lost)
        arr = sum(m["amount"] for m in memberships)
        print(f"[ghl] {len(memberships)} renewals (ARR ${arr:,.0f}), {len(onboarded)} onboarded, "
              f"{len(recruiting)} recruiting, {len(lost)} lost", flush=True)
    except Exception as e:  # noqa: BLE001 — opportunities scope optional
        print(f"[ghl] opportunities skipped: {e}", flush=True)

    # 2b) The Forum's appointment calendar(s) → appointments set / met for the Spring B scorecard.
    #     Its own key, deliberately NOT cfg.forum_calendar_id: that one points at "The Forum Events"
    #     (the quarterly-event calendar), which holds no prospect appointments. Optional and isolated:
    #     a calendar failure must not cost payments.
    appt_cals = [str(c) for c in (cfg.get("forum_appointment_calendar_ids") or []) if c]
    if appt_cals:
        try:
            n_appts = await sync_forum_calendar(s, tenant_id, biz, token, location_id,
                                                appt_cals, _biz_tz())
            n_records += n_appts
            print(f"[ghl] {n_appts} forum calendar appointment(s)", flush=True)
        except Exception as e:  # noqa: BLE001
            await s.rollback()
            await s.refresh(integ)                  # see the stage-tracking note above
            print(f"[ghl] forum calendar skipped: {e}", flush=True)

    # 2c) The Ads funnel's booked-call calendars (Ads → Settings → Forum funnel, "Booking
    #     calendars"), found by calendar or team-member NAME. Stored as their own kind so the
    #     scorecard's Appointments Set / Met lines, which count forum_appt_set, do not move.
    #     Read-only, optional and isolated like the calendar step above.
    try:
        wanted = await _booking_settings(s, tenant_id, biz)
        if wanted and (wanted["names"] or wanted["calendar_ids"] or wanted["user_ids"]):
            diag = await sync_forum_bookings(s, tenant_id, biz, token, location_id, wanted["names"],
                                             _biz_tz(), calendar_ids=wanted["calendar_ids"],
                                             user_ids=wanted["user_ids"])
            n_records += diag["appointments"]
            print(f"[ghl] {diag['appointments']} booked-call appointment(s) from "
                  f"{len(diag['targets'])} target(s): "
                  + ", ".join(f"{t['kind']} {t['label']!r} by {t['matched_by']} = {t['events']}"
                              for t in diag["targets"])
                  + ("" if not diag["warnings"] else " | " + " ".join(diag["warnings"])), flush=True)
            await _store_booking_sync(s, integ, diag)
    except Exception as e:  # noqa: BLE001
        await s.rollback()
        await s.refresh(integ)
        print(f"[ghl] booked-call calendars skipped: {e}", flush=True)
        try:                                        # say so on the Ads screens, not only the log
            await _store_booking_sync(s, integ, {
                "ran_at": dt.datetime.now(dt.timezone.utc).isoformat(), "targets": [],
                "appointments": 0, "failed": True,
                "warnings": [f"The booked-call sync failed ({type(e).__name__}); counts may be stale."]})
        except Exception:  # noqa: BLE001
            await s.rollback()
            await s.refresh(integ)

    # 3) Payments (Stripe via GHL) → cash / failures / MRR. Best effort; needs the
    #    payments scope. Transactions first (they feed installment counts), then the
    #    enriched subscriptions. See spring-command-center-SPEC-forum-billing.md.
    from .billing import classify_stream, classify_installment, next_charge_date
    stream_overrides = cfg.get("stream_overrides") or {}
    installment_cfg = {"installment_plan_names": cfg.get("installment_plan_names") or []}
    tz = _biz_tz()
    try:
        txns = await ghl.ghl_transactions(token, location_id)
        pay_rows, sub_succeeded = [], {}
        for t in txns:
            status = ghl.txn_status(t)
            sub_id = t.get("subscriptionId")
            name = t.get("entitySourceName")
            # CSV-imported transactions (entitySourceSubType='imported_csv') carry the
            # IMPORT DAY in createdAt; their REAL payment date is `fulfilledAt`. Native
            # Stripe rows use createdAt. Resolve in the business tz so the day matches GHL.
            imported = (t.get("entitySourceSubType") == "imported_csv") or (t.get("entityType") == "external")
            raw = t.get("fulfilledAt") if imported else t.get("createdAt")
            occurred = _local_date(raw, tz) or _local_date(t.get("createdAt"), tz)
            if status == "succeeded" and sub_id:
                sub_succeeded[sub_id] = sub_succeeded.get(sub_id, 0) + 1
            pay_rows.append(dict(
                tenant_id=tenant_id, business_id=biz, source="ghl", kind="payment",
                external_id=str(t.get("_id") or t.get("chargeId") or t.get("id")),
                name=(t.get("contactName") or name or "Payment")[:200],
                email=(t.get("contactEmail") or None),
                amount=float(t.get("amount") or 0), status=status, occurred_on=occurred,
                source_url=ghl.contact_url(location_id, t.get("contactId")),
                meta={"stream": classify_stream(name, stream_overrides),
                      "entity_source_name": name,
                      "entity_source_type": t.get("entitySourceType"),
                      "imported": imported,
                      "subscription_id": sub_id, "charge_id": t.get("chargeId"),
                      "amount_refunded": float(t.get("amountRefunded") or 0),
                      "contact_id": str(t.get("contactId") or "")}))
        await _ghl_snapshot(s, tenant_id, biz, "payment", pay_rows)
        n_records += len(pay_rows)
        print(f"[ghl] {len(pay_rows)} payments "
              f"({sum(1 for r in pay_rows if r['status'] == 'failed')} failed)", flush=True)

        subs = await ghl.get_subscriptions(token, location_id)
        sub_rows = []
        for sub in subs:
            sid_stripe = sub.get("subscriptionId")
            plan = sub.get("entitySourceName")
            start_d, end_d = sub.get("subscriptionStartDate"), sub.get("subscriptionEndDate")
            detail = {}
            if sid_stripe or sub.get("_id"):
                try:
                    detail = await ghl.ghl_subscription_detail(token, location_id,
                                                               sub.get("_id") or sid_stripe)
                except Exception:  # noqa: BLE001 — detail optional
                    detail = {}
            interval = ghl.sub_interval(detail)
            sub_type, inst_total = classify_installment(plan, start_d, end_d, installment_cfg)
            # GHL's list omits the upcoming-payment date; derive it from the billing
            # cadence (start date + interval) so forward-billing / next-30 isn't $0.
            npd = next_charge_date(start_d, interval, dt.date.today()) if ghl.sub_is_active(sub) else None
            sub_rows.append(dict(
                tenant_id=tenant_id, business_id=biz, source="ghl", kind="subscription",
                external_id=str(sub.get("_id") or sid_stripe or sub.get("id")),
                name=(sub.get("contactName") or plan or "Subscription")[:200],
                email=(sub.get("contactEmail") or None),
                amount=ghl.sub_monthly_amount(sub),
                status="active" if ghl.sub_is_active(sub) else (sub.get("status") or "inactive").lower(),
                source_url=ghl.contact_url(location_id, sub.get("contactId")),
                meta={"raw_status": sub.get("status"), "contact_id": str(sub.get("contactId") or ""),
                      "plan_name": plan, "interval": interval,
                      "start_date": (str(start_d)[:10] if start_d else None),
                      "end_date": (str(end_d)[:10] if end_d else None),
                      "sub_type": sub_type, "installments_total": inst_total,
                      "installments_collected": sub_succeeded.get(sid_stripe, 0),
                      "next_payment_date": (npd.isoformat() if npd else None),
                      "next_payment_amount": ghl.sub_monthly_amount(sub)}))
        await _ghl_snapshot(s, tenant_id, biz, "subscription", sub_rows)
        n_records += len(sub_rows)
        active_n = sum(1 for r in sub_rows if r["status"] == "active")
        print(f"[ghl] {active_n}/{len(sub_rows)} active subscriptions "
              f"({sum(1 for r in sub_rows if r['meta']['sub_type'] == 'installment')} installment)", flush=True)

        # 4) Payment type on memberships: monthly if the member has a live
        #    (active/past_due) subscription (match on contact), else PIF.
        payers = {r["meta"]["contact_id"] for r in sub_rows
                  if r["status"] in ("active", "past_due") and r["meta"].get("contact_id")}
        mrs = (await s.execute(select(MetricRecord).where(
            MetricRecord.tenant_id == tenant_id, MetricRecord.business_id == biz,
            MetricRecord.source == "ghl", MetricRecord.kind == "membership"))).scalars().all()
        matched, from_field = 0, 0
        for m in mrs:
            meta = dict(m.meta or {})
            # Prefer the ClickUp-sourced payment-plan field; else infer from a live sub.
            field_plan = plan_by_contact.get(meta.get("contact_id"))
            is_monthly = meta.get("contact_id") in payers
            meta["payment"] = field_plan or ("monthly" if is_monthly else "pif")
            m.meta = meta
            from_field += 1 if field_plan else 0
            matched += 1 if meta["payment"] in ("monthly", "financed") else 0
        await s.commit()
        print(f"[ghl] payment type: {matched}/{len(mrs)} recurring "
              f"({from_field} from the plan field, {len(payers)} live sub payers)", flush=True)
    except Exception as e:  # noqa: BLE001 — scope/endpoint optional
        print(f"[ghl] subscriptions skipped: {e}", flush=True)

    # 5) Registration pace snapshot (append-only: one row per event per day).
    if event_tag:
        try:
            today = dt.date.today()
            days_out = None
            if cfg.get("event_date"):
                try:
                    days_out = (dt.date.fromisoformat(str(cfg["event_date"])) - today).days
                except (ValueError, TypeError):
                    days_out = None
            member_regs = sum(1 for r in regs if not (r["meta"] or {}).get("guest"))
            ext = f"{event_tag}:{today.isoformat()}"
            row = (await s.execute(select(MetricRecord).where(
                MetricRecord.tenant_id == tenant_id, MetricRecord.source == "ghl",
                MetricRecord.kind == "reg_count", MetricRecord.external_id == ext))).scalar_one_or_none()
            if row:
                row.amount = member_regs
                row.meta = {"event_tag": event_tag, "days_out": days_out}
            else:
                s.add(MetricRecord(tenant_id=tenant_id, business_id=biz, source="ghl",
                                   kind="reg_count", external_id=ext, amount=member_regs,
                                   occurred_on=today, meta={"event_tag": event_tag, "days_out": days_out}))
            await s.commit()
        except Exception as e:  # noqa: BLE001
            print(f"[ghl] reg_count skipped: {e}", flush=True)

    return n_records


async def snapshot_launch_opps(s: AsyncSession, tenant_id, biz, opps: list[dict],
                               stage_name: dict, pipeline_name: dict, plan_by_contact: dict,
                               financed_contacts: set, location_id: str = "",
                               today: dt.date | None = None) -> int:
    """Section 7 — snapshot the active launch's opportunities into bc_launch_opp records
    (delete-then-insert per BUSINESS, so the table only ever holds the ACTIVE launch's opps —
    meta.launch_id records which launch that was, it does not scope the delete) + upsert this
    ISO week's LaunchWeekly.
    Read-only against GHL; classification is stage_map-driven (no stage literals here).
    Returns the number of launch-opp records written (0 when no active launch)."""
    from .launch import active_launch_for, classify_stage, classify_payment
    from ..models import LaunchWeekly, SalesCall

    today = today or dt.date.today()
    launch = await active_launch_for(s, tenant_id, biz, today)
    if not launch:
        return 0

    match = (launch.pipeline_match or "").lower().strip()   # only the launch's own pipeline
    lid = str(launch.id)
    stage_map = launch.stage_map or {}
    ppm = launch.payment_plan_map or {}
    grace = dt.timedelta(days=launch.won_grace_days or 0)

    # The Sales Desk event log is the AUTHORITY on how a member pays (the rep sets Payment Type
    # on the opp; sync_sales_calls records it). Prefer it over the legacy contact-field/tag/stage
    # classifier so the drill + "unknown payment type" warning agree with the Desk's payment mix.
    _sc_legacy = {"PIF": "pif", "Financed": "plan", "Monthly": "plan", "Custom": "custom"}
    sc_pay = {c.opportunity_id: _sc_legacy.get(c.payment_type) for c in
              (await s.execute(select(SalesCall).where(
                  SalesCall.launch_id == launch.id, SalesCall.is_current.is_(True)))).scalars()
              if c.payment_type}

    rows, wk_optins, wk_calls, wk_closes, enrolled_cum = [], 0, 0, 0, 0
    monday = today - dt.timedelta(days=today.weekday())
    for o in opps:
        pname = (pipeline_name.get(o.get("pipelineId")) or "").lower()
        if match and match not in pname:
            continue
        stage = (stage_name.get(o.get("pipelineStageId")) or "").strip()
        group, app_in = classify_stage(stage, stage_map)
        cid = str(o.get("contactId") or "")
        financed = cid in financed_contacts
        pay = None
        if group in ("committed", "enrolled"):
            pay = (sc_pay.get(str(o.get("id")))
                   or classify_payment(plan_by_contact.get(cid), financed, ppm, stage.lower()))
        won = _parse_ghl_dt(o.get("lastStatusChangeAt"))
        if group == "enrolled" and won and not (launch.window_start <= won <= launch.window_end + grace):
            continue                       # won outside this cohort's window → not ours
        rows.append(dict(
            tenant_id=tenant_id, business_id=biz, source="ghl", kind="bc_launch_opp",
            external_id=str(o.get("id")), name=(ghl.opp_name(o) or "")[:200],
            status=o.get("status") or "open",
            # The deal's contract value, as the membership and recruiting snapshots already
            # keep it. Without it a commission statement cannot show what a member signed for
            # or what is still to come, and there is nowhere else to get it: the membership
            # snapshot holds the FIRST cohort and carries 0.00, and the ticket price on the
            # launch disagrees with the contract (14,000 against a 14,400 monthly plan).
            # `or None` so an unset value reads as unknown rather than as free.
            amount=float(o.get("monetaryValue") or 0) or None,
            source_url=ghl.contact_url(location_id, o.get("contactId")),
            occurred_on=won,
            meta={"launch_id": lid, "group": group, "payment_type": pay, "app_in": app_in,
                  "stage": stage, "contact_id": cid}))
        created = _parse_ghl_dt(o.get("createdAt") or o.get("dateAdded"))
        if group == "enrolled":
            enrolled_cum += 1
            if won and won >= monday:
                wk_closes += 1
        if created and created >= monday:
            if group == "leads":
                wk_optins += 1
            elif group in ("booked", "deciding"):
                wk_calls += 1

    await _ghl_snapshot(s, tenant_id, biz, "bc_launch_opp", rows)

    # Upsert this ISO week's momentum row (calls are a proxy until real appointments wire in).
    existing = (await s.execute(select(LaunchWeekly).where(
        LaunchWeekly.launch_id == launch.id, LaunchWeekly.week_start == monday))).scalar_one_or_none()
    if existing:
        existing.optins, existing.calls, existing.closes = wk_optins, wk_calls, wk_closes
        existing.enrolled_cum, existing.calls_source = enrolled_cum, "proxy"
    else:
        s.add(LaunchWeekly(tenant_id=tenant_id, launch_id=launch.id, week_start=monday,
                           optins=wk_optins, calls=wk_calls, closes=wk_closes,
                           enrolled_cum=enrolled_cum, calls_source="proxy"))
    await s.commit()
    print(f"[ghl_bc] launch '{launch.name}': {len(rows)} opps snapshotted "
          f"(week {monday}: {wk_optins} opt-ins, {wk_closes} closes)", flush=True)
    return len(rows)


async def sync_becollective_ghl(s: AsyncSession, tenant_id: uuid.UUID, integ: Integration) -> int:
    """Snapshot beCollective from its OWN Go High Level location into bc_* metric
    records. beCollective is a separate GHL account (own location + token), and a
    cohort program (one-time membership, PIF/Financed) — so, unlike The Forum, there
    are no renewals pipeline and no subscriptions. The surfaces:
      • bc_member       — contacts carrying an active-member tag
      • bc_registration — contacts tagged for the next event (guest = non-member)
      • bc_membership   — won-onboarded opps → contract value + PIF/Financed split
      • bc_onboarded    — the same won-onboarded opps, dated → new members in-period
      • bc_recruiting   — open opps in the sales funnel → the pipeline funnel
    Records are written under source='ghl' with bc_-prefixed kinds, so they never
    collide with the Forum's records on the shared Spring B business."""
    cfg = integ.config or {}
    location_id = cfg.get("location_id")
    member_tags = {t.lower() for t in (cfg.get("member_tags") or [])}
    # Which member tag(s) mean a payment plan (Financed) vs paid-in-full.
    financed_tags = {t.lower() for t in (cfg.get("financed_tags") or ["be collective financed"])}
    event_tag = (cfg.get("event_tag") or "").lower().strip()
    onboarded_match = (cfg.get("onboarded_stage_match") or "won: onboarded").lower()
    sales_match = (cfg.get("sales_pipeline_match") or "be collective main sales funnel").lower()
    token = dec(integ.access_token_enc) if integ.access_token_enc else None
    if not (location_id and member_tags and token):
        raise ValueError("beCollective GHL needs a token, location_id, and member_tags in config.")

    biz = integ.business_id

    # 1) Contacts → members + registrations — FIELD-DRIVEN, exactly like the Forum. The
    #    GHL "Membership Details" fields (Member Type / Status / Tier / Enrollment / Renewal
    #    / Payment Plan) are the source of truth; tags only fall back when the Member Type
    #    field isn't mapped on this location, and a financed tag is a payment-plan fallback.
    #    Segment stays 'becollective' (no Forum/Inner-Circle split here).
    contacts = await ghl.get_contacts(token, location_id)
    field_ids, utm_ids, defs = {}, {}, []
    try:
        defs = await ghl.get_custom_fields(token, location_id)
        field_ids = _membership_field_ids(defs, cfg)
        utm_ids = _utm_field_ids(defs)
    except Exception as e:  # noqa: BLE001 — custom fields optional; never fail the sync
        print(f"[ghl_bc] custom fields skipped: {e}", flush=True)
    if field_ids:
        print(f"[ghl_bc] membership fields mapped: {sorted(field_ids)}", flush=True)
    typed = bool(field_ids.get("member_type"))
    inactive_vocab = tuple(str(x).lower() for x in
                           (cfg.get("inactive_statuses") or _INACTIVE_MEMBER_STATUS))
    # The active launch's Shift registrant tag SET (top-of-funnel webinar) + UTM attribution.
    from .launch import active_launch_for, classify_shift_source
    _launch = await active_launch_for(s, tenant_id, biz)
    shift_tags = campaign_match = None
    if _launch:
        raw = _launch.shift_reg_tags or ([_launch.shift_reg_tag] if _launch.shift_reg_tag else [])
        shift_tags = {str(t).lower().strip() for t in raw if t}
        campaign_match = _launch.shift_campaign_match or "shift"
    members, regs, shift_regs, financed_contacts = [], [], [], set()
    n_admin = n_inactive = 0
    for c in contacts:
        tset = set(ghl.contact_tags(c))
        cid = str(c.get("id"))
        if tset & financed_tags:
            financed_contacts.add(cid)
        base = dict(tenant_id=tenant_id, business_id=biz, source="ghl",
                    external_id=cid, name=ghl.contact_name(c)[:200],
                    email=(c.get("email") or None),
                    source_url=ghl.contact_url(location_id, c.get("id")))
        cvals = ghl.contact_custom_values(c)
        detail = _read_membership(cvals, field_ids) if field_ids else {}
        is_member, kind, inactive = _member_decision(detail, tset, member_tags, typed, inactive_vocab)
        if inactive:
            n_inactive += 1
        if is_member:
            if kind == "admin":
                n_admin += 1
            members.append({**base, "kind": "bc_member",
                            "status": "admin" if kind == "admin" else "active",
                            "segment": "becollective", "meta": {"membership": detail}})
        if event_tag and event_tag in tset:
            regs.append({**base, "kind": "bc_registration", "status": "registered",
                         "meta": {"event_tag": event_tag, "guest": not is_member, "contact_id": cid}})
        matched = (tset & shift_tags) if shift_tags else set()
        if matched:
            utm = _utm_meta(cvals, utm_ids)
            is_comp = any("comp" in t for t in matched)
            channel = classify_shift_source(
                {"source": utm.get("utm_source"), "medium": utm.get("utm_medium"),
                 "campaign": utm.get("utm_campaign"), "content": utm.get("utm_content"),
                 "term": utm.get("utm_term")},
                is_comp, campaign_match)
            # THE COHORT DAY. Every bc_shift_reg row was written undated until now, which
            # meant a registration had no date, an identity had no cohort, and the ads module's
            # AdAttribution.first_seen_on had no source at all - measured at 0 of 1416 by
            # ads_probe. Phase 4 (cohort maturity, the curve, every projection) is unbuildable
            # without it.
            #
            # dateAdded is when the IDENTITY first appeared, not when they registered. Connor
            # chose it deliberately over the tag-applied date: first touch is what attribution
            # means, and GHL does not expose a per-tag timestamp on the contact anyway. The
            # known cost is that somebody already on the list who registers later lands in the
            # cohort they actually arrived in, which is right for crediting an ad and reads
            # oddly against a launch window.
            #
            # Set on THIS append rather than on `base`, which is shared with bc_member and
            # bc_registration - dateAdded is not their date and would quietly redefine them.
            reg_day = _parse_ghl_dt(c.get("createdAt") or c.get("dateAdded"))
            shift_regs.append({**base, "kind": "bc_shift_reg", "status": "registered",
                               "occurred_on": reg_day,
                               "meta": {"shift_tags": sorted(matched), "channel": channel,
                                        **utm, "contact_id": cid, "is_member": is_member}})
    await _ghl_snapshot(s, tenant_id, biz, "bc_member", members)
    if shift_tags:      # only touch the Shift store when a launch defines the registrant tags
        await _ghl_snapshot(s, tenant_id, biz, "bc_shift_reg", shift_regs)
        from collections import Counter as _Ctr
        print(f"[ghl_bc] Shift {sorted(shift_tags)}: {len(shift_regs)} registrants; "
              f"channels={dict(_Ctr(r['meta']['channel'] for r in shift_regs))}", flush=True)
    # contact_id → payment plan from the field, so opps below prefer it over the tag.
    plan_by_contact = {m["external_id"]: (m["meta"]["membership"].get("payment"))
                       for m in members if (m["meta"]["membership"] or {}).get("payment")}
    await _ghl_snapshot(s, tenant_id, biz, "bc_registration", regs)
    n_records = len(members) + len(regs)
    print(f"[ghl_bc] {len(members) - n_admin} members (+{n_admin} admin) via "
          f"{'Member Type field' if typed else 'membership tags'}"
          f"{f', {n_inactive} inactive excluded' if n_inactive else ''}, {len(regs)} registered "
          f"for '{event_tag}' (from {len(contacts)} contacts)", flush=True)

    # 2) Opportunities → memberships + onboarded (won-onboarded) + recruiting (funnel).
    try:
        pipelines = await ghl.get_pipelines(token, location_id)
        stage_name = {st.get("id"): st.get("name") for p in pipelines for st in (p.get("stages") or [])}
        pipeline_name = {p.get("id"): p.get("name") for p in pipelines}
        sales_ids = {p.get("id") for p in pipelines if sales_match in (p.get("name") or "").lower()}
        stage_pos = {st.get("id"): i for p in pipelines if p.get("id") in sales_ids
                     for i, st in enumerate(p.get("stages") or [])}
        opps = await ghl.get_opportunities(token, location_id)
        memberships, onboarded, recruiting = [], [], []
        for o in opps:
            stage = (stage_name.get(o.get("pipelineStageId")) or "").strip()
            cid = str(o.get("contactId") or "")
            base = dict(tenant_id=tenant_id, business_id=biz, source="ghl",
                        external_id=str(o.get("id")), name=ghl.opp_name(o)[:200],
                        source_url=ghl.contact_url(location_id, o.get("contactId")))
            if onboarded_match in stage.lower():
                amount = float(o.get("monetaryValue") or 0)
                # Prefer the member's Payment Plan field; fall back to the financed tag.
                payment = plan_by_contact.get(cid) or ("monthly" if cid in financed_contacts else "pif")
                memberships.append({**base, "kind": "bc_membership", "status": "active",
                                    "amount": amount,
                                    "meta": {"payment": payment, "stage": stage, "contact_id": cid}})
                onboarded.append({**base, "kind": "bc_onboarded", "status": o.get("status") or "won",
                                  "occurred_on": _parse_ghl_dt(o.get("lastStatusChangeAt")),
                                  "amount": amount, "meta": {"stage": stage, "contact_id": cid}})
            elif o.get("pipelineId") in sales_ids and o.get("status") == "open":
                recruiting.append({**base, "kind": "bc_recruiting", "status": "open",
                                   "amount": float(o.get("monetaryValue") or 0) or None,
                                   "meta": {"stage": stage,
                                            "stage_position": stage_pos.get(o.get("pipelineStageId"), 99)}})
        await _ghl_snapshot(s, tenant_id, biz, "bc_membership", memberships)
        await _ghl_snapshot(s, tenant_id, biz, "bc_onboarded", onboarded)
        await _ghl_snapshot(s, tenant_id, biz, "bc_recruiting", recruiting)
        n_records += len(memberships) + len(onboarded) + len(recruiting)
        value = sum(m["amount"] for m in memberships)
        fin = sum(1 for m in memberships if m["meta"]["payment"] == "monthly")
        print(f"[ghl_bc] {len(memberships)} memberships (value ${value:,.0f}, {fin} financed), "
              f"{len(onboarded)} onboarded, {len(recruiting)} recruiting", flush=True)
        # Sales Desk (SPEC-becollective-salesdesk §6): diff the launch pipeline's opps into the
        # append-only SalesCall event log. Runs BEFORE the launch snapshot so a Payment Type set
        # today reaches the snapshot's payment classification in the SAME sync (no one-cycle lag).
        # Isolated so a Desk failure never breaks the bc sync.
        try:
            from .sales_desk import sync_sales_calls
            warn = await sync_sales_calls(s, tenant_id, biz, token, location_id, opps, pipeline_name)
            print(f"[ghl_bc] sales desk synced (warnings: {dict(warn) or 'none'})", flush=True)
        except Exception as e:  # noqa: BLE001 — never break the bc sync, but make the failure loud
            import traceback
            print(f"[ghl_bc] sales desk FAILED: {type(e).__name__}: {e}\n{traceback.format_exc()}", flush=True)
        # Commissions: record the cash that actually arrived, attributed to the rep who closed
        # the member. AFTER the Desk sync, because attribution reads the SalesCall rows it has
        # just written. Isolated for the same reason - a payments-scope failure must not cost
        # the whole bc sync, and a stale commission report is recoverable while a missing
        # membership sync is not.
        try:
            from .commissions import sync_commission_payments
            from .launch import active_launch_for
            _lc = await active_launch_for(s, tenant_id, biz)
            if _lc is not None:
                cstat = await sync_commission_payments(s, tenant_id, _lc, token, location_id)
                if cstat:
                    print(f"[ghl_bc] commissions {cstat}", flush=True)
        except Exception as e:  # noqa: BLE001
            import traceback
            print(f"[ghl_bc] commissions FAILED: {type(e).__name__}: {e}", flush=True)
            traceback.print_exc()
        # Launch section (Section 7): snapshot the active cohort launch's pipeline opps.
        n_records += await snapshot_launch_opps(
            s, tenant_id, biz, opps, stage_name, pipeline_name, plan_by_contact,
            financed_contacts, location_id=location_id)
    except Exception as e:  # noqa: BLE001 — opportunities scope optional
        print(f"[ghl_bc] opportunities/launch skipped: {e}", flush=True)

    return n_records


def _arive_creds(integ: Integration) -> tuple[str, str, str]:
    """Arive needs three secrets; we store them as one encrypted JSON blob in
    access_token_enc (the client_id/api_key are semi-public, the secret is private —
    keeping all three encrypted together is simplest)."""
    raw = dec(integ.access_token_enc) if integ.access_token_enc else None
    if not raw:
        raise ValueError("Arive needs credentials (Client ID, Secret Key, API Key).")
    import json
    d = json.loads(raw)
    cid, secret, api_key = d.get("client_id"), d.get("secret"), d.get("api_key")
    if not (cid and secret and api_key):
        raise ValueError("Arive credentials incomplete (need client_id, secret, api_key).")
    return cid, secret, api_key


async def sync_arive(s: AsyncSession, tenant_id: uuid.UUID, integ: Integration) -> int:
    """Snapshot Sympli's ARIVE pipeline into metric_record (kind='loan', source=
    'arive'). One row per loan carrying its current status, loan amount, and the
    borrower's email/phone (for the ULRG→Sympli flywheel join). Segment marks the
    loan funded / pipeline / dead so the dashboard counts funded loans once —
    post-funding statuses (broker check, commission) are the SAME funded loan."""
    cid, secret, api_key = _arive_creds(integ)
    biz = integ.business_id
    loans = await arive.get_loans(cid, secret, api_key)

    rows = []
    for ln in loans:
        status = arive.loan_status(ln)
        seg = "funded" if arive.is_funded(status) else ("dead" if arive.is_dead(status) else "pipeline")
        b = arive.loan_borrower(ln)
        prop = ln.get("subjectProperty") if isinstance(ln.get("subjectProperty"), dict) else {}
        rows.append(dict(
            tenant_id=tenant_id, business_id=biz, source="arive", kind="loan",
            external_id=arive.loan_display_id(ln) or str(ln.get("sysGUID") or ""),
            name=(b["name"] or f"Loan {arive.loan_display_id(ln)}")[:200],
            email=b["email"],
            amount=arive.loan_amount(ln),
            status=status or "UNKNOWN",
            segment=seg,
            occurred_on=_parse_ghl_dt(arive.loan_status_date(ln)),
            source_url=arive.loan_deep_link(ln),
            meta={
                "status": status, "segment": seg,
                "purpose": arive.pick(ln, "loanPurpose", "loan_purpose"),
                "mortgage_type": arive.pick(ln, "mortgageType", "mortgage_type"),
                "lo_email": (arive.pick(ln, "loanOriginatorEmail", "loanOfficerEmail") or "").lower() or None,
                "borrower_email": b["email"], "borrower_phone": b["phone"],
                "property_state": arive.pick(prop, "state", "propertyState") or arive.pick(ln, "subjectPropertyState"),
                "created_on": str(arive.pick(ln, "createDateTime", "createdAt") or "")[:10] or None,
            },
        ))
    # Enrich funded loans with their referral source (only in full detail, not list
    # rows) — how we tell a loan came from Utah Life. This drives the flywheel's
    # Sympli-side capture + per-agent attribution. Best-effort; cap the fan-out.
    funded_rows = [r for r in rows if r["segment"] == "funded"]
    # The weekly scorecard also needs every loan's status history in the workspace's own market, not
    # just funded ones: a pipeline count for a past week is rebuilt from when each loan moved.
    states = {str(x).upper() for x in ((integ.config or {}).get("states") or [])}
    in_market = [r for r in rows if not states or str(r["meta"].get("property_state") or "").upper() in states]
    try:
        ids = [r["external_id"] for r in funded_rows if r["external_id"]][:800]
        ids = list(dict.fromkeys(ids + [r["external_id"] for r in in_market if r["external_id"]]))[:2000]
        details = await arive.get_loans_detail(ids, cid, secret, api_key)
        for r in in_market:
            d = details.get(str(r["external_id"]))
            if d:
                r["meta"]["timeline"] = arive.loan_timeline(d)
        enriched = 0
        for r in funded_rows:
            d = details.get(str(r["external_id"]))
            if d:
                ref = arive.loan_referral(d)
                econ = arive.loan_economics(d)      # gross/net revenue + comp for the financials
                lo_name = arive.pick(d, "loanOriginatorName")   # LO display name (per-LO section)
                r["meta"].update({k: v for k, v in {**ref, **econ, "lo_name": lo_name}.items() if v is not None})
                enriched += 1
        print(f"[arive] enriched {enriched}/{len(funded_rows)} funded loans (referral + economics)", flush=True)
    except Exception as e:  # noqa: BLE001 — referral enrichment optional
        print(f"[arive] referral enrichment skipped: {e}", flush=True)

    await _metric_snapshot(s, tenant_id, biz, "arive", "loan", rows)
    pipe = sum(1 for r in rows if r["segment"] == "pipeline")
    vol = sum(r["amount"] for r in funded_rows)
    print(f"[arive] {len(rows)} loans — {len(funded_rows)} funded (${vol:,.0f}), {pipe} in pipeline", flush=True)
    return len(rows)


async def _forum_roster_emails(s: AsyncSession, tenant_id, business_id) -> set[str]:
    """The set of emails we already know are Forum, from the GHL sync — members and
    everyone the GHL feed has a payment/subscription/renewal for (incl. the CSV
    backfill's contacts). This is the deterministic filter for legacy Stripe: import
    a legacy charge only if it belongs to someone on the Forum roster, mirroring the
    validated backfill ('only members from the export')."""
    rows = (await s.execute(select(MetricRecord.email).where(
        MetricRecord.tenant_id == tenant_id, MetricRecord.business_id == business_id,
        MetricRecord.source == "ghl",
        MetricRecord.kind.in_(("member", "payment", "subscription", "membership"))))).all()
    return {em.strip().lower() for (em,) in rows if em}


async def _ingest_spring_break_charges(s, tenant_id, biz, charges, inv_label, pi_label, tz, cfg) -> int:
    """Succeeded Spring Break ticket charges on the same legacy Stripe account.

    Parallel to the Edge pull. Product names are logged so VIP vs GA can be checked
    against what Stripe actually calls them."""
    from .billing import spring_break_offering
    rows, names = [], set()
    for ch in charges:
        if stripe_legacy.charge_status(ch) != "succeeded":
            continue
        inv_id, pi = stripe_legacy.invoice_id(ch), stripe_legacy.payment_intent(ch)
        label = (inv_id and inv_label.get(inv_id)) or (pi and pi_label.get(pi))
        desc = label or stripe_legacy.charge_description(ch)
        include, tier = spring_break_offering(desc, cfg)
        if not include:
            continue
        if desc:
            names.add(desc[:120])
        rows.append(dict(
            tenant_id=tenant_id, business_id=biz, source="stripe_legacy", kind="spring_break_payment",
            external_id=str(ch.get("id")),
            name=(stripe_legacy.charge_name(ch) or stripe_legacy.charge_email(ch) or "Ticket")[:200],
            email=stripe_legacy.charge_email(ch), amount=stripe_legacy.charge_amount(ch),
            status="succeeded", occurred_on=_local_date(ch.get("created"), tz),
            source_url=stripe_legacy.dashboard_url(ch), segment=tier,
            meta={"entity_source_name": desc or None, "tier": tier, "charge_id": ch.get("id")}))
    await _metric_snapshot(s, tenant_id, biz, "stripe_legacy", "spring_break_payment", rows)
    print(f"[spring_break] {len(rows)} succeeded ticket charge(s); products={sorted(names)[:40]}",
          flush=True)
    return len(rows)


async def sync_stripe_legacy(s: AsyncSession, tenant_id: uuid.UUID, integ: Integration) -> int:
    """Snapshot Forum charges from Spring's ORIGINAL Stripe account (the one still
    wired to the old Spring B GHL location). Those legacy recurring dues never reach
    the new Forum sub-account, so we read them read-only and write them as
    source='stripe_legacy' payment records — the SAME shape as the GHL payment feed,
    filtered to the Forum roster. build_forum merges + dedupes them against the GHL
    feed (the CSV-backfill copies) so each charge is counted exactly once.

    Config (integ.config): sync_since_epoch (cap the pull; default = full history),
    extra_forum_emails / exclude_emails (roster overrides), stream_overrides."""
    from .billing import classify_stream, forum_offering, classify_installment
    key = dec(integ.access_token_enc) if integ.access_token_enc else None
    if not key:
        raise ValueError("Legacy Stripe needs a read-only API key.")
    biz = integ.business_id
    cfg = integ.config or {}

    roster = await _forum_roster_emails(s, tenant_id, biz)
    roster |= {str(e).strip().lower() for e in (cfg.get("extra_forum_emails") or [])}
    exclude = {str(e).strip().lower() for e in (cfg.get("exclude_emails") or [])}
    stream_overrides = cfg.get("stream_overrides") or {}
    since = cfg.get("sync_since_epoch")
    tz = _tz(settings.STRIPE_TIMEZONE or "UTC")   # Stripe account tz (Connor's = UTC),
    #   matching Stripe's own display AND the CSV-import copy so the two collapse in dedupe
    # Rich labels from the old Spring B GHL (what each charge is FOR): by GHL invoice id
    # (the charge's metadata.invoiceId — deterministic) and by Stripe charge id (txn hop).
    async def _ghl_map(kind):
        return {ext: nm for ext, nm in (await s.execute(select(
            MetricRecord.external_id, MetricRecord.name).where(
            MetricRecord.tenant_id == tenant_id, MetricRecord.business_id == biz,
            MetricRecord.source == "ghl_legacy", MetricRecord.kind == kind))).all()}
    inv_label = await _ghl_map("invoice")
    pi_label = await _ghl_map("label")

    # ── charges → payment records (roster member AND a Forum/IC offering) ──
    charges = await stripe_legacy.list_charges(key, created_gt=since)
    rows, off_roster, off_forum = [], 0, 0
    dropped = []                 # TEMPORARY diagnostic, see _snapshot_dropped
    for ch in charges:
        email = stripe_legacy.charge_email(ch)
        # The old-GHL label (what the charge is actually FOR) is the primary signal:
        # invoice id (charge metadata) is the deterministic join, the pi_ txn hop the fallback.
        inv_id, pi = stripe_legacy.invoice_id(ch), stripe_legacy.payment_intent(ch)
        label = (inv_id and inv_label.get(inv_id)) or (pi and pi_label.get(pi))
        # A labeled charge classifies by its label, ROSTER-INDEPENDENT — Stripe customer
        # emails don't always match the roster (e.g. an invoice paid from a different
        # address). Only UNLABELED charges keep the roster as a "is this a Forum person" gate.
        if (email in exclude) or (not label and (not email or email not in roster)):
            off_roster += 1
            dropped.append(_dropped_row(
                tenant_id, biz, "stripe_legacy", ch, email, tz,
                would_be=forum_offering(label or stripe_legacy.charge_description(ch), cfg,
                                        amount=stripe_legacy.charge_amount(ch),
                                        recurring=bool(ch.get("invoice"))),
                labelled=bool(label)))
            continue
        desc = label or stripe_legacy.charge_description(ch)
        include, segment = forum_offering(desc, cfg, amount=stripe_legacy.charge_amount(ch),
                                          recurring=bool(ch.get("invoice")))
        if not include:
            off_forum += 1
            continue
        cdt = stripe_legacy.charge_datetime(ch)
        rows.append(dict(
            tenant_id=tenant_id, business_id=biz, source="stripe_legacy", kind="payment",
            external_id=str(ch.get("id")),
            name=(stripe_legacy.charge_name(ch) or email)[:200], email=email,
            amount=stripe_legacy.charge_amount(ch), status=stripe_legacy.charge_status(ch),
            occurred_on=_local_date(ch.get("created"), tz), source_url=stripe_legacy.dashboard_url(ch),
            segment=segment,
            meta={"stream": classify_stream(desc, stream_overrides),
                  "entity_source_name": desc or None, "segment": segment,
                  "amount_refunded": stripe_legacy.charge_refunded(ch),
                  "charge_id": ch.get("id"), "payment_intent": stripe_legacy.payment_intent(ch),
                  "currency": ch.get("currency"), "legacy": True,
                  "charged_at": cdt.isoformat() if cdt else None,
                  "contact": stripe_legacy.charge_contact(ch)}))
    await _metric_snapshot(s, tenant_id, biz, "stripe_legacy", "payment", rows)
    print(f"[stripe_legacy] {len(rows)} Forum charges of {len(charges)} "
          f"({off_roster} off-roster · {off_forum} non-Forum offerings skipped · roster={len(roster)})",
          flush=True)
    await _ingest_spring_break_charges(s, tenant_id, biz, charges, inv_label, pi_label, tz, cfg)
    await _snapshot_dropped(s, tenant_id, biz, "stripe_legacy", dropped)

    # ── subscriptions → the legacy recurring book, so MRR + forward projection stop
    #    understating the legacy dues the new sub-account never received. Read-only. ──
    sub_rows, sub_skipped = [], 0
    try:
        subs = await stripe_legacy.list_subscriptions(key)
    except Exception as e:  # noqa: BLE001 — needs Subscriptions:read; degrade, don't fail the charge sync
        subs = []
        print(f"[stripe_legacy] subscriptions skipped ({e}) — grant Subscriptions:read on the key", flush=True)
    for sub in subs:
        email = stripe_legacy.sub_email(sub)
        if not email or email in exclude or email not in roster:
            sub_skipped += 1
            continue
        plan = stripe_legacy.sub_plan_name(sub) or ""
        include, segment = forum_offering(plan, cfg, is_subscription=True)
        if not include:
            sub_skipped += 1
            continue
        start, end = stripe_legacy.sub_start_date(sub), stripe_legacy.sub_end_date(sub)
        status = stripe_legacy.sub_status(sub)
        amount = stripe_legacy.sub_amount(sub)
        sub_type, inst_total = classify_installment(
            plan, start.isoformat() if start else None, end.isoformat() if end else None, {})
        npd = stripe_legacy.sub_next_charge(sub) if status == "active" else None
        sub_rows.append(dict(
            tenant_id=tenant_id, business_id=biz, source="stripe_legacy", kind="subscription",
            external_id=str(sub.get("id")),
            name=(stripe_legacy.sub_customer_name(sub) or plan or email)[:200], email=email,
            amount=amount, status=status, segment=segment,
            source_url=stripe_legacy.sub_dashboard_url(sub),
            meta={"plan_name": plan or None, "interval": stripe_legacy.sub_interval(sub),
                  "start_date": start.isoformat() if start else None,
                  "end_date": end.isoformat() if end else None,
                  "sub_type": sub_type, "installments_total": inst_total,
                  "installments_collected": None,
                  "next_payment_date": npd.isoformat() if npd else None,
                  "next_payment_amount": amount, "legacy": True, "segment": segment}))
    await _metric_snapshot(s, tenant_id, biz, "stripe_legacy", "subscription", sub_rows)
    active_n = sum(1 for r in sub_rows if r["status"] == "active")
    print(f"[stripe_legacy] {active_n}/{len(sub_rows)} active legacy subscriptions "
          f"({sub_skipped} skipped)", flush=True)

    return len(rows) + len(sub_rows)


# ── TEMPORARY (2026-11-04): what the roster filter throws away ───────────────────────────────
# Remove this block and its three call sites together; the snapshot kind disappears with them.
def _dropped_row(tenant_id, business_id, source: str, ch, email, tz, would_be, labelled=None):
    """One charge the roster gate refused, kept so it can be counted in money and by person."""
    include, segment = would_be
    meta = {"would_be_offering": bool(include), "segment": segment,
            "description": (stripe_legacy.charge_description(ch) or None),
            "charge_id": ch.get("id"), "reason": "no_email" if not email else "off_roster"}
    if labelled is not None:
        meta["labelled"] = labelled
    return dict(
        tenant_id=tenant_id, business_id=business_id, source=source, kind="dropped_offroster",
        external_id=str(ch.get("id")), name=(stripe_legacy.charge_name(ch) or email or "")[:200],
        email=email or None, amount=stripe_legacy.charge_amount(ch),
        status=stripe_legacy.charge_status(ch),
        occurred_on=_local_date(ch.get("created"), tz),
        source_url=stripe_legacy.dashboard_url(ch), meta=meta)


async def _snapshot_dropped(s: AsyncSession, tenant_id, business_id, source: str, rows: list):
    """Replace this source's dropped set. Its own kind, so no existing query can see it."""
    await _metric_snapshot(s, tenant_id, business_id, source, "dropped_offroster", rows)
    kept = sum(1 for r in rows if (r["meta"] or {}).get("would_be_offering"))
    money = sum(float(r["amount"] or 0) for r in rows if (r["meta"] or {}).get("would_be_offering"))
    print(f"[{source}] dropped {len(rows)} off-roster charges; {kept} of them look like real "
          f"offerings, worth ${money:,.2f}", flush=True)


async def _bc_roster_emails(s: AsyncSession, tenant_id, business_id) -> set[str]:
    """Emails on the beCollective roster (from the GHL sync) — the deterministic filter for
    beCollective's Stripe account: report a charge only if it belongs to a member. beCollective
    has no GHL payments/subs, so the roster comes from bc_member / bc_membership records."""
    rows = (await s.execute(select(MetricRecord.email).where(
        MetricRecord.tenant_id == tenant_id, MetricRecord.business_id == business_id,
        MetricRecord.source == "ghl",
        MetricRecord.kind.in_(("bc_member", "bc_membership"))))).all()
    return {em.strip().lower() for (em,) in rows if em}


async def sync_becollective_stripe(s: AsyncSession, tenant_id: uuid.UUID, integ: Integration) -> int:
    """Snapshot beCollective MEMBERSHIP payments from beCollective's own dedicated Stripe
    account, read-only. The account is dedicated to beCollective but multiple product types run
    through it (event tickets, courses), so we keep membership + financed-plan charges and drop
    the rest (bc_offering), filtered to the beCollective roster. Written as source='stripe_bc'
    payment/subscription records — the SAME shape as the Forum's legacy-Stripe feed — so
    build_becollective's Cash & Billing lights up exactly like the Forum's. Reuses the generic
    stripe_legacy reader (it just reads a Stripe account).

    Config: sync_since_epoch, extra_member_emails / exclude_emails, stream_overrides, and the
    bc_offering tuning (non_bc_keywords / bc_keywords / membership_min_amount)."""
    from .billing import classify_stream, bc_offering, classify_installment
    key = dec(integ.access_token_enc) if integ.access_token_enc else None
    if not key:
        raise ValueError("beCollective Stripe needs a read-only API key.")
    biz = integ.business_id
    cfg = integ.config or {}

    roster = await _bc_roster_emails(s, tenant_id, biz)
    roster |= {str(e).strip().lower() for e in (cfg.get("extra_member_emails") or [])}
    exclude = {str(e).strip().lower() for e in (cfg.get("exclude_emails") or [])}
    stream_overrides = cfg.get("stream_overrides") or {}
    since = cfg.get("sync_since_epoch")
    tz = _tz(settings.STRIPE_TIMEZONE or "UTC")       # Stripe account tz (Connor's = UTC)

    # ── charges → payment records (roster member AND a membership offering) ──
    charges = await stripe_legacy.list_charges(key, created_gt=since)
    rows, off_roster, off_member = [], 0, 0
    dropped = []                     # TEMPORARY diagnostic, see _snapshot_dropped
    for ch in charges:
        email = stripe_legacy.charge_email(ch)
        # Dedicated account but no old-GHL label source, so the roster email is the gate
        # (a member paying from a different address needs an extra_member_emails override).
        if (email in exclude) or (not email) or (email not in roster):
            off_roster += 1
            dropped.append(_dropped_row(
                tenant_id, biz, "stripe_bc", ch, email, tz,
                would_be=bc_offering(stripe_legacy.charge_description(ch), cfg,
                                     amount=stripe_legacy.charge_amount(ch),
                                     recurring=bool(ch.get("invoice")))))
            continue
        desc = stripe_legacy.charge_description(ch)
        include, segment = bc_offering(desc, cfg, amount=stripe_legacy.charge_amount(ch),
                                       recurring=bool(ch.get("invoice")))
        if not include:
            off_member += 1
            continue
        cdt = stripe_legacy.charge_datetime(ch)
        rows.append(dict(
            tenant_id=tenant_id, business_id=biz, source="stripe_bc", kind="payment",
            external_id=str(ch.get("id")),
            name=(stripe_legacy.charge_name(ch) or email)[:200], email=email,
            amount=stripe_legacy.charge_amount(ch), status=stripe_legacy.charge_status(ch),
            occurred_on=_local_date(ch.get("created"), tz), source_url=stripe_legacy.dashboard_url(ch),
            segment=segment,
            meta={"stream": classify_stream(desc, stream_overrides),
                  "entity_source_name": desc or None, "segment": segment,
                  "amount_refunded": stripe_legacy.charge_refunded(ch),
                  "charge_id": ch.get("id"), "payment_intent": stripe_legacy.payment_intent(ch),
                  "currency": ch.get("currency"), "stripe_bc": True,
                  "charged_at": cdt.isoformat() if cdt else None,
                  "contact": stripe_legacy.charge_contact(ch)}))
    await _metric_snapshot(s, tenant_id, biz, "stripe_bc", "payment", rows)
    await _snapshot_dropped(s, tenant_id, biz, "stripe_bc", dropped)
    print(f"[stripe_bc] {len(rows)} membership charges of {len(charges)} "
          f"({off_roster} off-roster · {off_member} non-membership skipped · roster={len(roster)})",
          flush=True)

    # ── subscriptions → the beCollective financed-plan recurring book. Read-only. ──
    sub_rows, sub_skipped = [], 0
    try:
        subs = await stripe_legacy.list_subscriptions(key)
    except Exception as e:  # noqa: BLE001 — needs Subscriptions:read; degrade, don't fail the charge sync
        subs = []
        print(f"[stripe_bc] subscriptions skipped ({e}) — grant Subscriptions:read on the key", flush=True)
    for sub in subs:
        email = stripe_legacy.sub_email(sub)
        if not email or email in exclude or email not in roster:
            sub_skipped += 1
            continue
        plan = stripe_legacy.sub_plan_name(sub) or ""
        include, segment = bc_offering(plan, cfg, is_subscription=True)
        if not include:
            sub_skipped += 1
            continue
        start, end = stripe_legacy.sub_start_date(sub), stripe_legacy.sub_end_date(sub)
        status = stripe_legacy.sub_status(sub)
        amount = stripe_legacy.sub_amount(sub)
        sub_type, inst_total = classify_installment(
            plan, start.isoformat() if start else None, end.isoformat() if end else None, {})
        npd = stripe_legacy.sub_next_charge(sub) if status == "active" else None
        sub_rows.append(dict(
            tenant_id=tenant_id, business_id=biz, source="stripe_bc", kind="subscription",
            external_id=str(sub.get("id")),
            name=(stripe_legacy.sub_customer_name(sub) or plan or email)[:200], email=email,
            amount=amount, status=status, segment=segment,
            source_url=stripe_legacy.sub_dashboard_url(sub),
            meta={"plan_name": plan or None, "interval": stripe_legacy.sub_interval(sub),
                  "start_date": start.isoformat() if start else None,
                  "end_date": end.isoformat() if end else None,
                  "sub_type": sub_type, "installments_total": inst_total,
                  "installments_collected": None,
                  "next_payment_date": npd.isoformat() if npd else None,
                  "next_payment_amount": amount, "stripe_bc": True, "segment": segment}))
    await _metric_snapshot(s, tenant_id, biz, "stripe_bc", "subscription", sub_rows)
    active_n = sum(1 for r in sub_rows if r["status"] == "active")
    print(f"[stripe_bc] {active_n}/{len(sub_rows)} active beCollective subscriptions "
          f"({sub_skipped} skipped)", flush=True)

    return len(rows) + len(sub_rows)


async def sync_ghl_legacy(s: AsyncSession, tenant_id: uuid.UUID, integ: Integration) -> int:
    """Old Spring B GHL (where the legacy Stripe is wired) — read-only. Builds a
    `pi_ charge id -> real label` map so the legacy-Stripe sync can name + classify each
    charge by what it's actually FOR. The label is the transaction's entitySourceName,
    resolved to the invoice's line item for invoice-type charges (e.g. 'Spring Break
    Special Event Sponsorship' instead of 'Other'). Stored as source='ghl_legacy',
    kind='label', external_id = the pi_ id."""
    cfg = integ.config or {}
    location_id = cfg.get("location_id")
    token = dec(integ.access_token_enc) if integ.access_token_enc else None
    if not (location_id and token):
        raise ValueError("Old GHL needs a token and location_id in config.")
    biz = integ.business_id

    invoices = await ghl.get_invoices(token, location_id)
    inv_label, inv_by_id = {}, {}
    for iv in invoices:
        _id = str(iv.get("_id") or "")
        label = "; ".join(ghl.invoice_items(iv)) or (iv.get("name") or iv.get("title") or "")
        inv_label[_id] = label
        if _id and label:
            inv_by_id[_id] = dict(
                tenant_id=tenant_id, business_id=biz, source="ghl_legacy", kind="invoice",
                external_id=_id, name=label[:200],
                meta={"invoice_number": str(iv.get("invoiceNumberPrefix") or "") + str(iv.get("invoiceNumber") or "")})

    txns = await ghl.ghl_transactions(token, location_id)
    by_pi = {}
    for t in txns:
        pi = t.get("chargeId")
        if not pi or not str(pi).startswith(("pi_", "ch_")):
            continue
        est, name = t.get("entitySourceType"), (t.get("entitySourceName") or "")
        label = (inv_label.get(str(t.get("entitySourceId"))) or name) if est == "invoice" else name
        if not label:
            continue
        by_pi[str(pi)] = dict(
            tenant_id=tenant_id, business_id=biz, source="ghl_legacy", kind="label",
            external_id=str(pi), name=label[:200],
            meta={"entity_source_type": est, "entity_source_name": name})
    rows = list(by_pi.values())
    await _metric_snapshot(s, tenant_id, biz, "ghl_legacy", "label", rows)
    await _metric_snapshot(s, tenant_id, biz, "ghl_legacy", "invoice", list(inv_by_id.values()))
    print(f"[ghl_legacy] {len(rows)} pi_->label + {len(inv_by_id)} invoice labels "
          f"(from {len(txns)} txns, {len(invoices)} invoices)", flush=True)
    return len(rows) + len(inv_by_id)


# Every period the dashboard can toggle to needs its own snapshot.
_QBO_PERIODS = ("mtd", "qtd", "ytd", "last_month")


async def sync_qbo_pl(s: AsyncSession, tenant_id, integ: Integration):
    """Pull the QBO P&L for EVERY dashboard period and upsert a snapshot for each,
    so Month / Quarter / Year / Last month all have data — not just whichever one
    happened to be synced. Periods come from the same _period_range the dashboard
    reads with, so the ranges line up exactly."""
    from .metrics import _period_range, _pl_period          # local import avoids a cycle
    token = await _valid_access_token(s, integ)
    now = dt.datetime.now(dt.timezone.utc)
    for period in _QBO_PERIODS:
        fetch_start, fetch_end = _period_range(period)     # actuals through today
        ps, pe = _pl_period(period)                         # store under the fixed calendar key
        report = await qbo.profit_and_loss(integ.realm_id, token, fetch_start.isoformat(), fetch_end.isoformat())
        nums = {k: Decimal(str(v)) for k, v in qbo.parse_pl(report).items()}   # NUMERIC wants Decimal
        stmt = pg_insert(PLSnapshot).values(
            tenant_id=tenant_id, business_id=integ.business_id, period_start=ps, period_end=pe,
            source="qbo", realm_id=integ.realm_id, **nums,
        ).on_conflict_do_update(
            index_elements=["tenant_id", "business_id", "period_start", "period_end"],
            set_={**nums, "pulled_at": now},
        )
        await s.execute(stmt)
    integ.last_synced_at = now
    await s.commit()
    return len(_QBO_PERIODS)


def _find_edge_status_field(defs: list[dict], override: str = "") -> dict | None:
    """The Edge status field among a location's custom-field definitions, or None.

    Matched on "edge" AND "status" appearing in the name or the fieldKey — the real field is
    name='The Edge - Status', fieldKey='contact.the_edge__status'. The conjunction matters: the
    Forum's location has its own field called plain 'Status' with an IDENTICAL picklist, sitting
    beside Member Type and 'Stripe Account: The Forum Account'. Matching "status" alone there
    resolves 52 Inner Circle members as Edge members, none of whom pay for the Edge.
    """
    for d in defs:
        nm = (d.get("name") or "").strip().lower()
        fk = (d.get("fieldKey") or "").lower()
        if override and (nm == override or fk == override or d.get("id") == override):
            return d
        if "edge" in f"{nm} {fk}" and "status" in f"{nm} {fk}":
            return d
    return None


async def _edge_ghl_source(s: AsyncSession, tenant_id: uuid.UUID, cfg: dict):
    """Which connected GHL location holds the Edge status field — FOUND, not assumed.

    This shipped assuming the Edge lived in the Forum's location, "a segment of the same GHL".
    It does not: the field is in the ghl_legacy location, and the sync spent two rounds of
    cleverer and cleverer name-matching looking for it somewhere it had never been, reporting
    zero members the whole time while the Stripe side quietly worked.

    So the location is resolved by asking each connected GHL integration whether it actually has
    the field. Four small calls once per sync, and the answer stays right if the field moves or
    a workspace keeps its Edge somewhere else entirely. `edge_ghl_provider` pins it if anybody
    ever needs to.
    """
    pinned = str(cfg.get("edge_ghl_provider") or "").strip()
    rows = (await s.execute(select(Integration).where(
        Integration.tenant_id == tenant_id,
        Integration.provider.like("ghl%"),
        Integration.status == "connected"))).scalars().all()
    if pinned:
        rows = [i for i in rows if i.provider == pinned] or rows
    for i in rows:
        loc = (i.config or {}).get("location_id")
        if not (loc and i.access_token_enc):
            continue
        try:
            defs = await ghl.get_custom_fields(dec(i.access_token_enc), loc)
        except Exception as e:  # noqa: BLE001 — a location we cannot read is not the answer
            print(f"[ghl_edge] {i.provider}: custom fields unavailable: {e}", flush=True)
            continue
        fld = _find_edge_status_field(defs, str((i.config or {}).get("edge_status_field") or "").lower())
        if fld:
            return i, defs, fld
    return None, [], None


async def sync_edge_ghl(s: AsyncSession, tenant_id: uuid.UUID, integ: Integration) -> int:
    """The Edge — members from whichever GHL location carries 'The Edge - Status' == 'Active'.

    Writes edge_* records; wholly separate from the Forum sync (never mutates its records/logic).
    No-op if no connected location has the field. Config: edge_ghl_provider (pin the location),
    edge_status_field (name/id override), edge_active_value (default 'active'), edge_event_tag,
    edge_pipeline_match.

    `integ` is the integration that triggered the dispatch (the Forum's `ghl`). Its BUSINESS is
    kept -- the Edge is a programme tab of that business -- while the token and location come
    from wherever the field actually lives, which is not the same place.
    """
    cfg = integ.config or {}
    biz = integ.business_id
    src, defs, fld = await _edge_ghl_source(s, tenant_id, cfg)
    if src is None:
        print("[ghl_edge] no connected GHL location carries an Edge status field; skipping",
              flush=True)
        return 0
    cfg = {**(src.config or {}), **{k: v for k, v in cfg.items() if k.startswith("edge_")}}
    location_id = (src.config or {})["location_id"]
    token = dec(src.access_token_enc)
    edge_field_id, edge_field_name = fld.get("id"), fld.get("name")
    active_val = str(cfg.get("edge_active_value") or "active").strip().lower()
    # Optional tag fallback, OFF unless a workspace configures it. It used to default to
    # 'the edge - active'/'the edge active'; no tag containing "edge" exists anywhere in this
    # account, so the default was dead weight that made the sync look like it had a second
    # chance it never had.
    edge_tags = {str(t).lower() for t in (cfg.get("edge_member_tags") or [])}
    print(f"[ghl_edge] location={src.provider} field={edge_field_name!r} active=={active_val!r}"
          + (f" tags={sorted(edge_tags)}" if edge_tags else ""), flush=True)
    event_tag = (cfg.get("edge_event_tag") or "").lower().strip()
    field_ids = _membership_field_ids(defs, cfg)             # reuse the shared roster fields for enrichment

    contacts = await ghl.get_contacts(token, location_id)
    members, regs = [], []
    n_field = n_tag = 0
    for c in contacts:
        vals = ghl.contact_custom_values(c)
        tset = {str(t).lower() for t in ghl.contact_tags(c)}
        status = (_clean_str(vals.get(edge_field_id)) or "").strip().lower() if edge_field_id else ""
        # EXACT. The picklist is New / Prospective / Committed / Onboarding / Active / Inactive /
        # Nurture / Lost -- and "Inactive" CONTAINS "active", so a lenient match counts every
        # cancelled member as a current one. Nothing is Inactive today, which is the only reason
        # that is not already wrong.
        by_field = bool(status) and status == active_val
        by_tag = bool(edge_tags & tset)
        if not (by_field or by_tag):
            continue
        n_field += int(by_field)
        n_tag += int(by_tag and not by_field)
        cid = str(c.get("id"))
        detail = _read_membership(vals, field_ids) if field_ids else {}
        base = dict(tenant_id=tenant_id, business_id=biz, source="ghl", external_id=cid,
                    name=ghl.contact_name(c)[:200], email=(c.get("email") or None),
                    source_url=ghl.contact_url(location_id, c.get("id")))
        kind = detail.get("member_kind")
        # EVERY address this person has, not just the primary one. People pay from a different
        # address than the CRM holds: Ronda White is ronda.white@exprealty.com in GHL and pays
        # Stripe as ronda@whitecres.com, which GHL already knows as an additionalEmail. Joining
        # on the primary alone showed her as comped while she was paying $3,666 a quarter.
        emails = [e for e in [(c.get("email") or "").strip().lower()] if e]
        for extra in (c.get("additionalEmails") or []):
            addr = ((extra or {}).get("email") if isinstance(extra, dict) else str(extra or "")).strip().lower()
            if addr and addr not in emails:
                emails.append(addr)
        members.append({**base, "kind": "edge_member",
                        "status": "admin" if kind == "admin" else "active",
                        "segment": "edge", "meta": {"membership": detail, "emails": emails}})
        if event_tag and event_tag in tset:
            regs.append({**base, "kind": "edge_registration", "status": "registered",
                         "meta": {"event_tag": event_tag, "guest": False, "contact_id": cid}})
    await _ghl_snapshot(s, tenant_id, biz, "edge_member", members)
    await _ghl_snapshot(s, tenant_id, biz, "edge_registration", regs)
    n = len(members) + len(regs)
    print(f"[ghl_edge] {len(members)} Edge members ({n_field} via status field, {n_tag} via tag only), "
          f"{len(regs)} registered (from {len(contacts)} contacts)", flush=True)

    # Opportunities → edge memberships/onboarded/recruiting, config-gated on an Edge pipeline.
    edge_pipe = (cfg.get("edge_pipeline_match") or "").lower().strip()
    if edge_pipe:
        try:
            pipelines = await ghl.get_pipelines(token, location_id)
            stage_name = {st.get("id"): st.get("name") for p in pipelines for st in (p.get("stages") or [])}
            edge_ids = {p.get("id") for p in pipelines if edge_pipe in (p.get("name") or "").lower()}
            onboarded_match = (cfg.get("edge_onboarded_stage_match") or "onboarded").lower()
            opps = await ghl.get_opportunities(token, location_id)
            memberships, onboarded, recruiting = [], [], []
            for o in opps:
                if o.get("pipelineId") not in edge_ids:
                    continue
                stage = (stage_name.get(o.get("pipelineStageId")) or "").strip()
                cid = str(o.get("contactId") or "")
                b = dict(tenant_id=tenant_id, business_id=biz, source="ghl", external_id=str(o.get("id")),
                         name=ghl.opp_name(o)[:200], source_url=ghl.contact_url(location_id, o.get("contactId")))
                if onboarded_match in stage.lower():
                    onboarded.append({**b, "kind": "edge_onboarded", "status": o.get("status") or "won",
                                      "occurred_on": _parse_ghl_dt(o.get("lastStatusChangeAt")),
                                      "amount": float(o.get("monetaryValue") or 0),
                                      "meta": {"stage": stage, "contact_id": cid}})
                elif o.get("status") == "open":
                    recruiting.append({**b, "kind": "edge_recruiting", "status": "open",
                                       "amount": float(o.get("monetaryValue") or 0) or None,
                                       "meta": {"stage": stage, "stage_position": 99, "contact_id": cid}})
            await _ghl_snapshot(s, tenant_id, biz, "edge_onboarded", onboarded)
            await _ghl_snapshot(s, tenant_id, biz, "edge_recruiting", recruiting)
            n += len(onboarded) + len(recruiting)
        except Exception as e:  # noqa: BLE001 — opportunities scope optional
            print(f"[ghl_edge] opportunities skipped: {e}", flush=True)
    return n


async def sync_edge_stripe(s: AsyncSession, tenant_id: uuid.UUID, integ: Integration) -> int:
    """The Edge shares the Forum's legacy Stripe account (reuses the `stripe_legacy` integration).
    Classify its charges/subs by product name (edge_offering) into edge_payment / edge_subscription
    records — additive; the Forum sync already excludes 'The Edge' from its own numbers, so nothing
    double-counts. Name-identified, so no roster gate is needed."""
    from .billing import edge_offering, classify_stream, classify_installment
    key = dec(integ.access_token_enc) if integ.access_token_enc else None
    if not key:
        return 0
    biz = integ.business_id
    cfg = integ.config or {}
    since = cfg.get("sync_since_epoch")
    tz = _tz(settings.STRIPE_TIMEZONE or "UTC")

    async def _ghl_map(kind):
        return {ext: nm for ext, nm in (await s.execute(select(
            MetricRecord.external_id, MetricRecord.name).where(
            MetricRecord.tenant_id == tenant_id, MetricRecord.business_id == biz,
            MetricRecord.source == "ghl_legacy", MetricRecord.kind == kind))).all()}
    inv_label = await _ghl_map("invoice")
    pi_label = await _ghl_map("label")

    charges = await stripe_legacy.list_charges(key, created_gt=since)
    rows = []
    for ch in charges:
        inv_id, pi = stripe_legacy.invoice_id(ch), stripe_legacy.payment_intent(ch)
        label = (inv_id and inv_label.get(inv_id)) or (pi and pi_label.get(pi))
        desc = label or stripe_legacy.charge_description(ch)
        include, _seg = edge_offering(desc, cfg, amount=stripe_legacy.charge_amount(ch),
                                      recurring=bool(ch.get("invoice")))
        if not include:
            continue
        cdt = stripe_legacy.charge_datetime(ch)
        rows.append(dict(
            tenant_id=tenant_id, business_id=biz, source="stripe_legacy", kind="edge_payment",
            external_id=str(ch.get("id")),
            name=(stripe_legacy.charge_name(ch) or stripe_legacy.charge_email(ch))[:200],
            email=stripe_legacy.charge_email(ch), amount=stripe_legacy.charge_amount(ch),
            status=stripe_legacy.charge_status(ch), occurred_on=_local_date(ch.get("created"), tz),
            source_url=stripe_legacy.dashboard_url(ch), segment="edge",
            meta={"stream": classify_stream(desc), "entity_source_name": desc or None, "segment": "edge",
                  "amount_refunded": stripe_legacy.charge_refunded(ch), "charge_id": ch.get("id"),
                  "currency": ch.get("currency"), "legacy": True,
                  "charged_at": cdt.isoformat() if cdt else None,
                  "contact": stripe_legacy.charge_contact(ch)}))
    await _metric_snapshot(s, tenant_id, biz, "stripe_legacy", "edge_payment", rows)

    sub_rows = []
    try:
        subs = await stripe_legacy.list_subscriptions(key)
    except Exception as e:  # noqa: BLE001 — needs Subscriptions:read; degrade
        subs = []
        print(f"[stripe_edge] subscriptions skipped ({e})", flush=True)
    for sub in subs:
        plan = stripe_legacy.sub_plan_name(sub) or ""
        include, _ = edge_offering(plan, cfg, is_subscription=True)
        if not include:
            continue
        start, end = stripe_legacy.sub_start_date(sub), stripe_legacy.sub_end_date(sub)
        status = stripe_legacy.sub_status(sub)
        amount = stripe_legacy.sub_amount(sub)
        sub_type, inst_total = classify_installment(
            plan, start.isoformat() if start else None, end.isoformat() if end else None, {})
        npd = stripe_legacy.sub_next_charge(sub) if status == "active" else None
        sub_rows.append(dict(
            tenant_id=tenant_id, business_id=biz, source="stripe_legacy", kind="edge_subscription",
            external_id=str(sub.get("id")),
            name=(stripe_legacy.sub_customer_name(sub) or plan or stripe_legacy.sub_email(sub))[:200],
            email=stripe_legacy.sub_email(sub), amount=amount, status=status, segment="edge",
            source_url=stripe_legacy.sub_dashboard_url(sub),
            meta={"plan_name": plan or None, "interval": stripe_legacy.sub_interval(sub),
                  "start_date": start.isoformat() if start else None,
                  "end_date": end.isoformat() if end else None,
                  "sub_type": sub_type, "installments_total": inst_total, "installments_collected": None,
                  "next_payment_date": npd.isoformat() if npd else None,
                  "next_payment_amount": amount, "legacy": True, "segment": "edge"}))
    await _metric_snapshot(s, tenant_id, biz, "stripe_legacy", "edge_subscription", sub_rows)
    active_n = sum(1 for r in sub_rows if r["status"] == "active")
    print(f"[stripe_edge] {len(rows)} Edge charges, {active_n} active Edge subscriptions", flush=True)
    return len(rows) + len(sub_rows)


async def _sync_integration(s: AsyncSession, tenant_id, integ: Integration, period_start, period_end):
    """Sync one integration, recording a SyncRun (with record/timing stats) and
    updating its status."""
    run = SyncRun(tenant_id=tenant_id, provider=integ.provider)
    s.add(run)
    await s.commit()
    started = dt.datetime.utcnow()
    extra_stats, extra_key = None, integ.provider
    try:
        records = None
        if integ.provider == "sisu":
            records = await sync_sisu(s, tenant_id, integ)
            # The lead-source pass's own record: lookups, links, commission reads, and the FUB ids
            # it wrote back to Sisu contacts (spec §5.2 asks for each write to be on the run).
            extra_stats = (integ.config or {}).get("lead_source_last_run")
            extra_key = "lead_sources"
        elif integ.provider == "fub":
            records = await sync_fub(s, tenant_id, integ)
            # What each pass read, and which path it took (`dueStart` accepted, the backfill's
            # page), so the real account is legible from the run history.
            extra_stats = ((integ.config or {}).get("fub_state") or {}).get("last_run")
        elif integ.provider == "skyslope":
            # Rows read and changed, the watermark and which pulls ran, so the run history can show
            # that a second run in a row changed nothing.
            from .skyslope_sync import sync_skyslope
            records, extra_stats = await sync_skyslope(s, tenant_id, integ)
        elif integ.provider == "ghl":
            records = await sync_ghl(s, tenant_id, integ)
            try:                                   # The Edge is a segment of this same location
                records = (records or 0) + await sync_edge_ghl(s, tenant_id, integ)
            except Exception as e:  # noqa: BLE001 — never let Edge break the Forum sync
                print(f"[ghl_edge] skipped: {e}", flush=True)
            try:
                # The Forum's quarterly events (FORUM-EVENT-SPEC.md). Inert until a workspace
                # creates one, and isolated for the same reason Edge is: an event's tag set is
                # tenant-entered, and a bad one must not take the Forum sync down with it.
                from .forum_event import sync_events_for_integration
                records = (records or 0) + await sync_events_for_integration(s, tenant_id, integ)
            except Exception as e:  # noqa: BLE001 — never let an event break the Forum sync
                print(f"[forum_event] skipped: {e}", flush=True)
        elif integ.provider == "ghl_bc":
            records = await sync_becollective_ghl(s, tenant_id, integ)
        elif integ.provider == "ghl_recruiting":
            # A SECOND GHL location, the brokerage's own recruiting one. It must not fall through
            # to sync_ghl: that one is membership-specific -- tags, renewals, sales pipelines --
            # and running it against a recruiting location produces plausible nonsense.
            from .recruiting_sync import sync_ghl_recruiting
            records = await sync_ghl_recruiting(s, tenant_id, integ)
        elif integ.provider == "arive":
            records = await sync_arive(s, tenant_id, integ)
        elif integ.provider == "stripe_legacy":
            records = await sync_stripe_legacy(s, tenant_id, integ)
            try:                                   # The Edge shares this same legacy Stripe account
                records = (records or 0) + await sync_edge_stripe(s, tenant_id, integ)
            except Exception as e:  # noqa: BLE001 — never let Edge break the Forum sync
                print(f"[stripe_edge] skipped: {e}", flush=True)
        elif integ.provider == "stripe_bc":
            records = await sync_becollective_stripe(s, tenant_id, integ)
        elif integ.provider == "ghl_legacy":
            records = await sync_ghl_legacy(s, tenant_id, integ)
        elif integ.provider == "meta_ads":
            # Returns a per-account summary rather than a record count: one token can carry
            # several ad accounts, and one of them failing must not blank the rest.
            from .ads_sync import sync_meta_ads
            summary = await sync_meta_ads(s, tenant_id, integ)
            records = sum(r.get("insight_rows", 0) for r in summary.get("results", []))
            # sync_meta_ads catches per-account failures so one bad account cannot blank the
            # others - which meant a run where EVERY account failed still landed here and marked
            # the integration "connected", last_error None. Settings read "Linked and synced"
            # through ten consecutive failures. If nothing succeeded, the sync did not succeed.
            errs = [r["error"] for r in summary.get("results", []) if r.get("error")]
            if errs and len(errs) == len(summary.get("results", [])):
                raise RuntimeError("; ".join(errs)[:500])
        elif integ.provider == "qbo":
            prev_synced = integ.last_synced_at                 # txn CDC cursor, pre-bump
            records = await sync_qbo_pl(s, tenant_id, integ)   # syncs all periods itself
            biz = await s.get(Business, integ.business_id)     # Books ingestion is per-entity opt-out
            bcfg = (biz.config or {}) if biz else {}
            if bcfg.get("books_enabled", True):
                # the entity's chosen backfill-start lives on the business; surface it onto
                # the integration the txn sync reads (_backfill_start), bridging create→sync.
                bf = bcfg.get("books_backfill_start")
                if bf and (integ.config or {}).get("books_backfill_start") != bf:
                    integ.config = {**(integ.config or {}), "books_backfill_start": bf}
                from .books_sync import run_books_syncs        # local import avoids a cycle
                await run_books_syncs(s, tenant_id, integ, since=prev_synced)
                # The chart map runs LAST and on its own SyncRun. It is the newest and least
                # proven of the three, and a chart-pull failure must not cost the dashboard
                # its P&L snapshot or Books its transactions (SPEC 5.1).
                from .coa_map import run_coa_sync
                await run_coa_sync(s, tenant_id, integ)
                # Balances AFTER the chart, always: a trial-balance row for an account
                # coa_map has never seen would show up to the guard as "not yet synced",
                # which is a confusing way to say "these two ran in the wrong order".
                from .coa_balances import run_balance_sync
                await run_balance_sync(s, tenant_id, integ)
        run.status, run.finished_at = "ok", dt.datetime.utcnow()
        run.stats = {"records": records,
                     "seconds": round((run.finished_at - started).total_seconds(), 1)}
        if extra_stats:
            run.stats[extra_key] = extra_stats
        # Clear any prior error and mark the source healthy again.
        integ.status, integ.last_error = "connected", None
        integ.last_synced_at = dt.datetime.utcnow()
    except Exception as e:  # noqa: BLE001 — surface error on the integration
        run.status, run.detail, run.finished_at = "error", str(e), dt.datetime.utcnow()
        run.stats = {"records": None, "seconds": round((run.finished_at - started).total_seconds(), 1)}
        integ.status, integ.last_error = "error", str(e)
    await s.commit()


async def run_all(s: AsyncSession, tenant_id: uuid.UUID, period_start: str, period_end: str,
                  *, requested: bool = False):
    """Sync a workspace's sources. `requested` means a signed-in admin of THIS workspace pressed the
    button; nothing else may set it, because it is what lets a source that must not be polled run.
    The default is the safe one: the tick, the operator console and the CLI never reach it."""
    # Include "error" so a previously-failed sync is retried (a stuck error would
    # otherwise silently skip the source). Disconnected sources are left alone.
    query = select(Integration).where(
        Integration.tenant_id == tenant_id,
        Integration.status.in_(("connected", "error")))
    if not requested:
        query = query.where(Integration.provider.notin_(sync_policy.OWN_SCHEDULE))
    integs = (await s.execute(query)).scalars().all()
    for integ in integs:
        await _sync_integration(s, tenant_id, integ, period_start, period_end)
    # Sisu just synced → recompute the ULRG scorecard now, so late/backdated entries (agents enter
    # their week's numbers over the following days) show at the Tuesday review rather than only at the
    # daily 5:15am tick. Cheap — small count queries over the 3-week look-back — and a no-op for a
    # tenant with no resolver-backed metrics. Isolated so a resolver fault never fails the sync.
    if any(i.provider == "sisu" for i in integs):
        try:
            from zoneinfo import ZoneInfo
            from ..config import settings
            from ..db import SessionLocal
            from .scorecard_resolvers import run_resolvers
            today = dt.datetime.now(ZoneInfo(settings.BILLING_TIMEZONE)).date()
            await run_resolvers(SessionLocal, tenant_id, today)
        except Exception as e:  # noqa: BLE001 — the scorecard recompute must never break the sync
            print(f"[sync] scorecard recompute skipped for {tenant_id}: {e}", flush=True)
    if any(i.provider == "qbo" for i in integs):       # Books deterministic scan after txn sync
        from .books_scan import run_scan
        await run_scan(s, tenant_id)
        # Allocations are derived per TENANT, not per entity: a contribution names two
        # businesses, so it can only be built once every entity's balances have landed. Runs
        # last, isolated — a shared-cost rule must never cost the dashboard its P&L.
        try:
            from .coa_alloc import sync_allocations
            from .coa_balances import balance_periods
            for period in balance_periods():
                await sync_allocations(s, tenant_id, period)
        except Exception as e:  # noqa: BLE001
            print(f"[coa_alloc] skipped for {tenant_id}: {type(e).__name__}: {e}", flush=True)
        # APPLIED allocations, per calendar month, after the observed ones (SPEC 5.5). Its own
        # try: a rule somebody mistyped must not cost the dashboard the observed path, which is
        # the one in production. It reads the month AccountPeriodBalance rows that
        # sync_trial_balances wrote earlier in this same pass, so the ordering matters and it
        # runs last for that reason as well as this one.
        try:
            from .alloc_engine import derive_all
            out = await derive_all(s, tenant_id, today=dt.date.today())
            if out["months"]:
                print(f"[alloc_engine] tenant={tenant_id} months={out['months']} "
                      f"rows={out['contributions']} amount={out['amount']} "
                      f"pending={len(out['pending'])}", flush=True)
        except Exception as e:  # noqa: BLE001
            print(f"[alloc_engine] skipped for {tenant_id}: {type(e).__name__}: {e}", flush=True)
    # Binder: extract newly-uploaded documents into obligation PROPOSALS (never obligations —
    # a human confirms each). Independent of integrations; key-gated and a no-op when there are
    # no pending docs. Proven on real data via the go/no-go before wiring here.
    from .binder_extract import run_binder_extraction
    await run_binder_extraction(s, tenant_id)
    # Binder reminders: stage obligations + deliver the digest on its cadence (no key needed).
    from .binder_reminders import run_reminders
    await run_reminders(s, tenant_id)


async def run_one(s: AsyncSession, tenant_id: uuid.UUID, integ_id, period_start: str, period_end: str):
    integ = (await s.execute(select(Integration).where(
        Integration.id == integ_id, Integration.tenant_id == tenant_id))).scalar_one_or_none()
    if integ:
        await _sync_integration(s, tenant_id, integ, period_start, period_end)
        if integ.provider == "qbo":
            from .books_scan import run_scan
            await run_scan(s, tenant_id)
