"""ULRG L10 Scorecard + Team Rooms — API (SPEC-ulrg-scorecard Part 5).

Read is gated by the `ulrg` tab grant; all sub-tabs inherit it (team-level scoping is out of
scope, Part 8). Manual entry is owner/admin or the metric's own owner. All math is server-side
(services/scorecard.py) — this router only shapes requests and guards writes.
"""
from __future__ import annotations

import uuid

import datetime as dt
import mimetypes
import secrets
from decimal import Decimal

from fastapi import APIRouter, Depends, File, HTTPException, Query, Response, UploadFile
from pydantic import BaseModel
from sqlalchemy import select, func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from ..config import settings
from ..security import enc
from ..db import get_session
from .. import plans
from ..deps import current_user, require_tab
from ..models import (User, Business, Tenant, ScorecardGroup, ScorecardMetric, ScorecardValue,
                      ScorecardGate, ScorecardGoal, ShareLink, Integration, RecruitingCandidate,
                      RecruitingCommitment, RecruitingGoal, RecruitingQueueItem,
                      RecruitingSeat)
from ..services import (binder_storage, recruiting, recruiting_accountability,
                        recruiting_actions, recruiting_rules, recruiting_settings,
                        scorecard)
from ..services.audit import audit
from ..tenancy import tenant_app_url
from ..services import roles
from ..services.scorecard_resolvers import resolver_records, springb_drill, RESOLVERS, UNAVAILABLE
from ..services import scorecard_portfolio, scorecard_sympli, sympli_tracking
from ..services.scorecard_routing import (run_spec, spec_records, validate_spec, RESOLVER_SPECS,
                                          catalog as routing_catalog)
from ..services.tabs import effective_tabs, tenant_tabs

router = APIRouter(prefix="/ulrg", tags=["ulrg"])


# ── scorecard scopes ─────────────────────────────────────────────────────────────────────────────
# A scorecard is a BUSINESS (resolved by kind, so it's tenant-agnostic — no hardcoded keys) plus the
# tabs that grant access to it. ULRG lives under the ULRG tab; the Spring B board is company-wide and
# reachable from any of its brand tabs. Adding a scorecard is one row here plus a seed. The routes stay
# under /ulrg for now (ULRG shipped first); `scope` selects which board — default "ulrg" keeps every
# existing ULRG call identical.
SCORECARD_SCOPES = {
    "ulrg":    {"kind": roles.REAL_ESTATE, "tabs": ("ulrg",)},
    "springb": {"kind": roles.MEMBERSHIP,  "tabs": ("forum", "becollective", "edge")},
    "sympli":  {"kind": roles.COMMISSION_JV, "tabs": ("sympli",)},
    # A WORKSPACE board: kind None = it belongs to no business (its groups carry business_id NULL).
    # The owners' own Monday scorecard across every company, so admin_only — owners and admins see
    # it, a member with the Portfolio tab does not.
    "portfolio": {"kind": None, "tabs": ("portfolio",), "admin_only": True},
}
# Each board's read-only share-link scope ("ulrg_scorecard", "springb_scorecard") → its board. The
# public read (share.py) resolves the business from the LINK's scope, so a token opens one board only.
SHARE_SCOPES = {f"{k}_scorecard": k for k in SCORECARD_SCOPES}


async def _ulrg_business(s, tenant_id):
    b = await roles.real_estate(s, tenant_id)
    if not b:
        raise HTTPException(404, "No ULRG business for this tenant")
    return b


async def _scope_business(s, tenant_id, scope: str) -> Business | None:
    """The business a board belongs to, or None for a WORKSPACE board (kind None). Use
    `_group_scope(b)` / `_bid(b)` with the result, never `b.id` directly."""
    sc = SCORECARD_SCOPES.get(scope)
    if not sc:
        raise HTTPException(404, "Unknown scorecard")
    if sc["kind"] is None:
        return None
    b = await roles.primary(s, tenant_id, sc["kind"])
    if not b:
        raise HTTPException(404, "This scorecard has no business for this tenant")
    return b


def _bid(b: Business | None):
    return b.id if b is not None else None


def _group_scope(b: Business | None):
    """The WHERE clause for a board's groups: its business's, or the workspace board's (no business)."""
    return ScorecardGroup.business_id == b.id if b is not None else ScorecardGroup.business_id.is_(None)


async def _assert_scope_view(user: User, s, scope: str) -> None:
    """403 unless the user can see the scorecard — i.e. holds ANY of the scope's tabs (owners/admins
    pass implicitly, exactly like require_tab). An admin_only board is owners/admins, full stop."""
    sc = SCORECARD_SCOPES.get(scope)
    if not sc:
        raise HTTPException(404, "Unknown scorecard")
    if sc.get("admin_only") and user.role not in ("owner", "admin"):
        raise HTTPException(403, "No access to this scorecard")
    seen = set(effective_tabs(user, await tenant_tabs(s, user.tenant_id),
                              tenant=await s.get(Tenant, user.tenant_id)))
    if not seen & set(sc["tabs"]):
        raise HTTPException(403, "No access to this scorecard")


async def _metric_scope(s, m: ScorecardMetric) -> str | None:
    """The scorecard scope a metric belongs to, via its group's business kind — so a write endpoint
    can gate on the RIGHT board without the client naming it."""
    g = await s.get(ScorecardGroup, m.group_id)
    if g is not None and g.business_id is None:          # a workspace board's row
        return next((k for k, sc in SCORECARD_SCOPES.items() if sc["kind"] is None), None)
    b = await s.get(Business, g.business_id) if g else None
    if b:
        for scope, sc in SCORECARD_SCOPES.items():
            if b.kind == sc["kind"]:
                return scope
    return None


@router.get("/scorecard")
async def get_scorecard(weeks: int = Query(13, ge=1, le=52), scope: str = "ulrg",
                        user: User = Depends(current_user),
                        s: AsyncSession = Depends(get_session)):
    await _assert_scope_view(user, s, scope)
    b = await _scope_business(s, user.tenant_id, scope)
    return await scorecard.build_scorecard(s, user.tenant_id, _bid(b), weeks)


@router.get("/metric/{metric_id}/records")
async def metric_records(metric_id: str, week_start: str, week_end: str,
                         user: User = Depends(current_user),
                         s: AsyncSession = Depends(get_session)):
    """The underlying Sisu deals behind a figure — the grid drill-down (auth-only; carries client
    names, so it's never exposed on the public embed). Auto/resolver metrics return the deals that
    make up the count for [week_start, week_end]; a manual metric has no source records (the client
    opens the value editor instead). Gated on the metric's own board (ULRG or Spring B)."""
    row = (await s.execute(
        select(ScorecardMetric, ScorecardGroup.business_id, ScorecardGroup.sisu_group_id, ScorecardGroup.lo_email)
        .join(ScorecardGroup, ScorecardMetric.group_id == ScorecardGroup.id)
        .where(ScorecardMetric.tenant_id == user.tenant_id, ScorecardMetric.id == metric_id))).first()
    if not row:
        raise HTTPException(404, "Unknown metric")
    m, business_id, sisu_group_id, lo_email = row
    scope = await _metric_scope(s, m)
    if scope is None:
        raise HTTPException(404, "Unknown metric")
    await _assert_scope_view(user, s, scope)
    if not m.resolver_key and not m.source_spec:
        return {"source": "manual", "measurable": m.name, "records": []}
    try:
        ws, we = dt.date.fromisoformat(week_start), dt.date.fromisoformat(week_end)
    except ValueError:
        raise HTTPException(400, "week_start / week_end must be ISO dates")
    group = {"sisu_group_id": sisu_group_id, "lo_email": lo_email}
    if m.source_spec:                           # a routing spec wins over a resolver_key, as in the runner
        recs = await spec_records(m.source_spec, s, user.tenant_id, business_id, ws, we, group=group)
        label = {"sisu": "Sisu", "ghl": "GHL"}.get(m.source_spec.get("source"), m.source_spec.get("source"))
        return {"source": "spec", "source_label": label, "measurable": m.name, "records": recs or []}
    # The lending board's agent-level rows are for coaching, so the names behind them are leadership-only.
    if m.resolver_key in scorecard_sympli.AGENT_LEVEL_KEYS and user.role not in ("owner", "admin"):
        return {"source": "resolver", "source_label": "Sisu", "measurable": m.name, "records": [], "restricted": True}
    if m.resolver_key in sympli_tracking.KEYS:     # Follow Up Boss tracking rows: notes + unlinked deals
        detail = await sympli_tracking.drill(m.resolver_key, s, user.tenant_id, ws, we, group=group)
        return {"source": "resolver", "measurable": m.name, **detail}
    detail = await springb_drill(s, user.tenant_id, business_id, m.resolver_key, ws, we, group=group)
    if detail is not None:
        return {"source": "resolver", "measurable": m.name, "records": detail.get("records") or [],
                "excluded": detail.get("excluded") or [], "groups": detail.get("groups") or [],
                "summary": detail.get("summary"), "source_label": detail.get("source_label") or "GHL"}
    recs = await resolver_records(s, user.tenant_id, business_id, m.resolver_key, ws, we, group=group)
    label = (scorecard_sympli.source_label(m.resolver_key) if scorecard_sympli.is_sympli_key(m.resolver_key)
             else scorecard_portfolio.source_label(m.resolver_key) if scorecard_portfolio.is_portfolio_key(m.resolver_key)
             else "Books" if m.resolver_key == "sb_net_cash"
             else "Stripe" if m.resolver_key == "sb_edge_paid_added"
             else "GHL" if m.resolver_key.startswith(("forum_", "ghl_", "sb_")) else "Sisu")
    return {"source": "resolver", "source_label": label, "measurable": m.name, "records": recs or []}


@router.get("/sympli/loan-destinations")
async def sympli_loan_destinations(start: str, end: str, user: User = Depends(current_user),
                                   s: AsyncSession = Depends(get_session)):
    """Where Utah Life buyers' loans went (Sympli, ZHL, other named lender, unknown, cash), overall,
    per office and per lead source. Counts only, no agent or client names, so anyone who can see the
    lending board may read it. Data for the loan-destination view (spec §5.4); no screen reads it yet."""
    await _assert_scope_view(user, s, "sympli")
    try:
        cs, ce = dt.date.fromisoformat(start), dt.date.fromisoformat(end)
    except ValueError:
        raise HTTPException(400, "start / end must be ISO dates")
    if ce < cs or (ce - cs).days > 731:
        raise HTTPException(400, "Choose a window of up to two years")
    b = await _scope_business(s, user.tenant_id, "sympli")
    return await sympli_tracking.loan_destinations(s, user.tenant_id, _bid(b), cs, ce)


class ValueIn(BaseModel):
    metric_id: str
    week_start: str                 # ISO date (Monday of the ISO week)
    value: float | None = None      # null ≠ zero — null clears a value


@router.post("/scorecard/values", status_code=201)
async def set_value(body: ValueIn, user: User = Depends(current_user),
                    s: AsyncSession = Depends(get_session)):
    """Manual entry (Part 3.3). SELF-SERVE: anyone who can see the metric's scorecard may edit a
    hand-entered measurable — these are KPIs individuals own and update themselves, not an admin-only
    task. An AUTO (resolver-sourced) row stays locked to owner/admin (or the metric's owner): a member
    must not hand-override a live feed — that's an audited correction, and the next resolver run would
    revert it anyway. Works for any board (ULRG or Spring B); the gate follows the metric's scope."""
    m = (await s.execute(select(ScorecardMetric).where(
        ScorecardMetric.tenant_id == user.tenant_id, ScorecardMetric.id == body.metric_id))).scalar_one_or_none()
    if not m:
        raise HTTPException(404, "Unknown metric")
    scope = await _metric_scope(s, m)
    if scope is None:
        raise HTTPException(404, "Unknown metric")
    await _assert_scope_view(user, s, scope)          # must be able to see the board this metric is on
    if (m.resolver_key or m.source_spec) and user.role not in ("owner", "admin") and m.owner_user_id != user.id:
        raise HTTPException(403, "This measurable is auto-sourced — only an owner or admin can override it")
    try:
        wk = dt.date.fromisoformat(body.week_start)
    except ValueError:
        raise HTTPException(400, "week_start must be an ISO date")
    def _apply(existing) -> bool:
        overrode = bool(existing and existing.source == "resolver")
        if existing:
            existing.value = body.value
            existing.source, existing.entered_by = "manual", user.id
            existing.entered_at = dt.datetime.now(dt.timezone.utc)
        else:
            s.add(ScorecardValue(tenant_id=user.tenant_id, metric_id=m.id, week_start=wk,
                                 value=body.value, source="manual", entered_by=user.id))
        audit(s, user.tenant_id, user.id, "scorecard.value_set", "scorecard_metric", m.id,
              {"week": body.week_start, "overrode_resolver": overrode})
        return overrode

    row = (await s.execute(select(ScorecardValue).where(
        ScorecardValue.metric_id == m.id, ScorecardValue.week_start == wk))).scalar_one_or_none()
    conflict = _apply(row)
    try:
        await s.commit()
    except IntegrityError:                              # a concurrent first-write won the insert race
        await s.rollback()
        row = (await s.execute(select(ScorecardValue).where(
            ScorecardValue.metric_id == m.id, ScorecardValue.week_start == wk))).scalar_one()
        conflict = _apply(row)
        await s.commit()
    return {"ok": True, "overrode_resolver": conflict}


# ── plan gates — dated milestones on a board; owner/admin mark them done ─────────────────────────
class GateIn(BaseModel):
    done: bool


@router.patch("/gate/{gate_id}")
async def set_gate(gate_id: str, body: GateIn, user: User = Depends(current_user),
                   s: AsyncSession = Depends(get_session)):
    _require_admin(user)
    g = (await s.execute(select(ScorecardGate).where(
        ScorecardGate.tenant_id == user.tenant_id, ScorecardGate.id == gate_id))).scalar_one_or_none()
    if g is None:
        raise HTTPException(404, "Unknown gate")
    g.done_on = dt.date.today() if body.done else None
    audit(s, user.tenant_id, user.id, "scorecard.gate_set", "scorecard_gate", g.id, {"done": body.done})
    await s.commit()
    return {"ok": True, "done_on": g.done_on.isoformat() if g.done_on else None}


# ── share links (SPEC 5.3 / Step 8) — owner/admin create + manage; the public read is share.py ──
class ShareIn(BaseModel):
    scope: str = "ulrg_scorecard"
    scope_ref: str | None = None


def _require_admin(user: User) -> None:
    if user.role not in ("owner", "admin"):
        raise HTTPException(403, "Owner or admin only")


async def _share_url(s, tenant_id, token: str) -> str:
    # The web app serves the embed page; it lives on the TENANT's origin, so an embed pasted
    # into ClickUp resolves to that customer's app rather than to the platform's first tenant.
    return f"{await tenant_app_url(s, tenant_id)}/share/{token}"


@router.post("/share", status_code=201)
async def create_share(body: ShareIn, user: User = Depends(current_user),
                       s: AsyncSession = Depends(get_session)):
    """Mint a read-only share token for a scorecard (owner/admin). Returns {token, url}; the url is
    the web-app embed page ClickUp iframes. `scope` picks the board: ulrg_scorecard | springb_scorecard."""
    _require_admin(user)
    if body.scope not in SHARE_SCOPES:                   # team-room sharing arrives with Step 6
        raise HTTPException(400, "Only a full scorecard can be shared yet")
    await _scope_business(s, user.tenant_id, SHARE_SCOPES[body.scope])   # 404 if this tenant has no such board
    tenant = await s.get(Tenant, user.tenant_id)
    # Counts only LIVE links. A revoked one is not occupying anything, and making somebody delete
    # history to mint a new share would be a limit that punishes tidiness.
    live = (await s.execute(select(func.count()).select_from(ShareLink).where(
        ShareLink.tenant_id == user.tenant_id, ShareLink.revoked_at.is_(None)))).scalar_one()
    if plans.over_limit(tenant, "max_share_links", live):
        lim = plans.limits(tenant)
        raise HTTPException(402, f"The {lim['name']} plan includes {lim['max_share_links']} "
                                 f"active share links and this workspace has {live}. Revoke one "
                                 f"or upgrade.")
    token = secrets.token_urlsafe(32)
    s.add(ShareLink(tenant_id=user.tenant_id, scope=body.scope, scope_ref=body.scope_ref,
                    token=token, created_by=user.id))
    audit(s, user.tenant_id, user.id, "scorecard.share_created", "share_link", None, {"scope": body.scope})
    await s.commit()
    return {"token": token, "url": await _share_url(s, user.tenant_id, token)}


@router.get("/shares")
async def list_shares(user: User = Depends(current_user), s: AsyncSession = Depends(get_session)):
    """Live (non-revoked) share links for this tenant, owner/admin."""
    _require_admin(user)
    rows = (await s.execute(select(ShareLink).where(
        ShareLink.tenant_id == user.tenant_id, ShareLink.revoked_at.is_(None))
        .order_by(ShareLink.created_at.desc()))).scalars().all()
    return [{"id": str(link.id), "scope": link.scope, "scope_ref": link.scope_ref,
             "created_at": link.created_at.isoformat() if link.created_at else None,
             "url": await _share_url(s, user.tenant_id, link.token)} for link in rows]


@router.delete("/share/{share_id}", status_code=204)
async def revoke_share(share_id: str, user: User = Depends(current_user),
                       s: AsyncSession = Depends(get_session)):
    """Revoke a share link (owner/admin) — the token then reads as 404 everywhere."""
    _require_admin(user)
    link = (await s.execute(select(ShareLink).where(
        ShareLink.tenant_id == user.tenant_id, ShareLink.id == share_id))).scalar_one_or_none()
    if link is None:
        raise HTTPException(404, "Unknown share link")
    if link.revoked_at is None:
        link.revoked_at = dt.datetime.now(dt.timezone.utc)
        audit(s, user.tenant_id, user.id, "scorecard.share_revoked", "share_link", link.id, {})
        await s.commit()


# ── self-service office config (Step: scorecard settings) — full CRUD on offices ─────────────────
class GroupPatch(BaseModel):
    owner_name: str | None = None
    name: str | None = None          # rename the office itself
    sort_order: int | None = None    # reorder
    active: bool | None = None        # False hides the office (soft remove; metrics/history kept)


class GroupCreate(BaseModel):
    name: str
    scope: str = "ulrg"


async def _group(s: AsyncSession, tenant_id, group_id: str) -> ScorecardGroup:
    g = (await s.execute(select(ScorecardGroup).where(
        ScorecardGroup.tenant_id == tenant_id, ScorecardGroup.id == group_id))).scalar_one_or_none()
    if g is None:
        raise HTTPException(404, "Unknown group")
    return g


def _slug_key(name: str, taken: set[str]) -> str:
    """A stable, collision-free group key from a display name — fits String(40)."""
    import re
    base = re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")[:36] or "office"
    key, n = base, 2
    while key in taken:
        key = f"{base[:34]}_{n}"
        n += 1
    return key


@router.post("/group", status_code=201)
async def create_group(body: GroupCreate, user: User = Depends(current_user),
                       s: AsyncSession = Depends(get_session)):
    """Add an office to a board (owner/admin), self-service. Appended after the existing offices; its
    key is slugged from the name and kept unique within the board. Starts with no owner and no
    measurables — add those next."""
    _require_admin(user)
    b = await _scope_business(s, user.tenant_id, body.scope)
    name = (body.name or "").strip()
    if not name:
        raise HTTPException(400, "Name required")
    siblings = (await s.execute(select(ScorecardGroup).where(
        ScorecardGroup.tenant_id == user.tenant_id, _group_scope(b)))).scalars().all()
    # Inherit the board's convention: ULRG offices are team rooms (Move card + team sub-tab), Spring B's
    # are not. A new office matches its board instead of forcing one (a spurious Move card on a Spring B
    # office was what lingered on remove).
    team_room = any(x.is_team_room for x in siblings)
    g = ScorecardGroup(tenant_id=user.tenant_id, business_id=_bid(b), name=name[:120],
                       key=_slug_key(name, {x.key for x in siblings}), is_team_room=team_room,
                       sort_order=max((x.sort_order for x in siblings), default=-1) + 1, active=True)
    s.add(g)
    audit(s, user.tenant_id, user.id, "scorecard.group_create", "scorecard_group", g.id, {"name": name})
    await s.commit()
    return {"ok": True, "id": str(g.id), "key": g.key, "name": g.name}


@router.patch("/group/{group_id}")
async def edit_group(group_id: str, body: GroupPatch, user: User = Depends(current_user),
                     s: AsyncSession = Depends(get_session)):
    """Edit an office (owner/admin), self-service: its owner name, the office name, its order, or
    `active=false` to hide it. A hidden office drops off the board (build_scorecard filters active)
    but keeps its measurables + history and can be restored with active=true."""
    _require_admin(user)
    g = await _group(s, user.tenant_id, group_id)
    if body.owner_name is not None:
        g.owner_name = body.owner_name.strip() or None
    if body.name is not None:
        nm = body.name.strip()
        if not nm:
            raise HTTPException(400, "Name required")
        g.name = nm[:120]
    if body.sort_order is not None:
        g.sort_order = body.sort_order
    if body.active is not None:
        g.active = body.active
    audit(s, user.tenant_id, user.id, "scorecard.group_edit", "scorecard_group", g.id,
          {"owner_name": g.owner_name, "name": g.name, "sort_order": g.sort_order, "active": g.active})
    await s.commit()
    return {"ok": True, "id": str(g.id), "name": g.name, "owner_name": g.owner_name,
            "sort_order": g.sort_order, "active": g.active}


@router.post("/group/{group_id}/photo", status_code=201)
async def upload_group_photo(group_id: str, file: UploadFile = File(...),
                             user: User = Depends(current_user), s: AsyncSession = Depends(get_session)):
    """Upload an office/owner headshot (owner/admin). Bytes go to the shared object storage."""
    _require_admin(user)
    g = await _group(s, user.tenant_id, group_id)
    ct = file.content_type or ""
    if not ct.startswith("image/"):
        raise HTTPException(400, "Please upload an image")
    data = await file.read()
    if len(data) > 5_000_000:
        raise HTTPException(413, "Image too large (max 5 MB)")
    ref = f"{user.tenant_id}/scorecard-photos/{g.id}/{binder_storage.safe_filename(file.filename or 'photo')}"
    g.owner_photo_ref = binder_storage.put(ref, data, ct)
    audit(s, user.tenant_id, user.id, "scorecard.group_photo", "scorecard_group", g.id, {})
    await s.commit()
    return {"ok": True}


@router.get("/group/{group_id}/photo")
async def group_photo(group_id: uuid.UUID, s: AsyncSession = Depends(get_session)):
    """Serve a headshot — PUBLIC (no auth) so it shows in the app AND the read-only ClickUp embed.
    Not sensitive; the group id is an unguessable UUID — which is also why the id is typed as
    one. Declared `str`, a malformed id reached the GUID bind, which parses on Postgres but not
    on SQLite: a clean 404 in dev and the whole test suite, an unhandled 500 in production. The
    UUID type makes FastAPI reject it at the boundary with a 422, on both."""
    g = (await s.execute(select(ScorecardGroup).where(
        ScorecardGroup.id == group_id))).scalar_one_or_none()
    if g is None or not g.owner_photo_ref:
        raise HTTPException(404, "No photo")
    try:
        data = binder_storage.read(g.owner_photo_ref)
    except Exception:
        raise HTTPException(404, "No photo")
    media_type = mimetypes.guess_type(g.owner_photo_ref)[0] or "image/jpeg"
    return Response(content=data, media_type=media_type, headers={"Cache-Control": "public, max-age=300"})


# ── measurables (rename / remove) — generic names so a static number never goes stale in the label ─
class MetricPatch(BaseModel):
    name: str | None = None
    active: bool | None = None      # False removes the row from the scorecard (soft-delete; history kept)


@router.patch("/metric/{metric_id}")
async def edit_metric(metric_id: str, body: MetricPatch, user: User = Depends(current_user),
                      s: AsyncSession = Depends(get_session)):
    """Edit a measurable (owner/admin), self-service. Rename — e.g. '130 Homes Sold Q2' → 'Total Homes
    Sold (Current Quarter)' (display only; auto-sourcing keys off resolver_key, not the name). Remove —
    `active=false` drops the row from the scorecard everywhere (build_scorecard + the goals editor
    filter active); it's a SOFT delete, so the weekly history is kept and an admin can restore it by
    setting active=true. A resolver-backed row simply stops being resolved while inactive."""
    _require_admin(user)
    m = (await s.execute(select(ScorecardMetric).where(
        ScorecardMetric.tenant_id == user.tenant_id, ScorecardMetric.id == metric_id))).scalar_one_or_none()
    if m is None:
        raise HTTPException(404, "Unknown metric")
    changed = False
    if body.name is not None:
        name = body.name.strip()
        if not name:
            raise HTTPException(400, "Name required")
        m.name = name[:160]
        audit(s, user.tenant_id, user.id, "scorecard.metric_rename", "scorecard_metric", m.id, {"name": m.name})
        changed = True
    if body.active is not None:
        m.active = body.active
        audit(s, user.tenant_id, user.id, "scorecard.metric_active", "scorecard_metric", m.id, {"active": body.active})
        changed = True
    if not changed:
        raise HTTPException(400, "Nothing to update")
    await s.commit()
    return {"ok": True, "name": m.name, "active": m.active}


class MetricCreate(BaseModel):
    group_id: str
    name: str
    type: str = "flow"               # flow | rate | snapshot
    direction: str = "gte"           # gte | lte
    note: str | None = None


@router.post("/metric", status_code=201)
async def create_metric(body: MetricCreate, user: User = Depends(current_user),
                        s: AsyncSession = Depends(get_session)):
    """Add a measurable to an office (owner/admin), self-service. Starts manual (hand-entered) with a
    0 / track-only goal — set its goal per period in Goals, and (once routing lands) point it at a data
    source. Appended after the office's existing rows."""
    _require_admin(user)
    g = await _group(s, user.tenant_id, body.group_id)       # validates the office is this tenant's
    name = (body.name or "").strip()
    if not name:
        raise HTTPException(400, "Name required")
    if body.type not in ("flow", "rate", "snapshot"):
        raise HTTPException(400, "type must be flow, rate or snapshot")
    if body.direction not in ("gte", "lte"):
        raise HTTPException(400, "direction must be gte or lte")
    siblings = (await s.execute(select(ScorecardMetric.sort_order).where(
        ScorecardMetric.group_id == g.id))).scalars().all()
    m = ScorecardMetric(
        tenant_id=user.tenant_id, group_id=g.id, name=name[:160], type=body.type,
        direction=body.direction, goal=Decimal("0"), source="manual",
        note=(body.note.strip()[:160] if body.note and body.note.strip() else None),
        sort_order=max(siblings, default=-1) + 1, active=True)
    s.add(m)
    audit(s, user.tenant_id, user.id, "scorecard.metric_create", "scorecard_metric", m.id,
          {"name": name, "group_id": str(g.id), "type": body.type})
    await s.commit()
    return {"ok": True, "id": str(m.id), "name": m.name, "type": m.type}


# ── routing (SCORECARD-CONFIG-SPEC Phase 3): configure a measurable's auto-sync from the UI ─────────
# A measurable auto-syncs either via a legacy `resolver_key` (a hardcoded function) or a declarative
# `source_spec` the engine interprets. These endpoints let an admin build/preview/save a spec from
# Settings — source + dataset + date field + filters + aggregation — all drawn from the engine's
# whitelist, so the UI can never save a spec the engine would reject.

def _routing_cell(v):
    """A resolver/spec outcome as JSON: a number, null (looked, empty), or the string 'unavailable'
    (could not look). Keeps the three-outcome contract legible in the preview."""
    return "unavailable" if v is UNAVAILABLE else v


def _routing_same(a, b) -> bool:
    return (a is UNAVAILABLE and b is UNAVAILABLE) or a == b


@router.get("/routing/catalog")
async def get_routing_catalog(user: User = Depends(current_user),
                              s: AsyncSession = Depends(get_session)):
    """The whitelist the routing editor builds its dropdowns from (datasets + their date-fields and
    filterable fields, the operators and their arity, the aggregations). Admin-only, like all settings."""
    _require_admin(user)
    return routing_catalog()


@router.get("/routing")
async def get_routing(scope: str = "ulrg", user: User = Depends(current_user),
                      s: AsyncSession = Depends(get_session)):
    """Each active measurable on a board with its current auto-sync — the live `source_spec` (if routed),
    the legacy `resolver_key`, the standard twin available to start from, and whether the metric's office
    can be attributed. Drives the routing editor list."""
    _require_admin(user)
    b = await _scope_business(s, user.tenant_id, scope)
    rows = (await s.execute(
        select(ScorecardMetric.id, ScorecardMetric.name, ScorecardMetric.type,
               ScorecardMetric.resolver_key, ScorecardMetric.source_spec,
               ScorecardGroup.name, ScorecardGroup.sisu_group_id)
        .join(ScorecardGroup, ScorecardMetric.group_id == ScorecardGroup.id)
        .where(ScorecardMetric.tenant_id == user.tenant_id, _group_scope(b),
               ScorecardGroup.active.is_(True), ScorecardMetric.active.is_(True))
        .order_by(ScorecardGroup.sort_order, ScorecardMetric.sort_order))).all()
    return {"metrics": [
        {"metric_id": str(mid), "name": name, "type": mtype, "group": gname,
         "resolver_key": rkey, "source_spec": spec, "routed": spec is not None,
         "default_spec": RESOLVER_SPECS.get(rkey), "has_twin": rkey in RESOLVER_SPECS,
         "attributable": sgid is not None}
        for (mid, name, mtype, rkey, spec, gname, sgid) in rows]}


class RoutingPreviewIn(BaseModel):
    metric_id: str
    spec: dict
    weeks: int = 8


@router.post("/routing/preview")
async def preview_routing(body: RoutingPreviewIn, user: User = Depends(current_user),
                          s: AsyncSession = Depends(get_session)):
    """Dry-run a spec for one measurable: validate it, then run BOTH the spec and the metric's current
    resolver over the last N weeks for that metric's office, so the editor shows the two side by side
    (and whether they agree) BEFORE anything is saved. Read-only — writes nothing."""
    _require_admin(user)
    row = (await s.execute(
        select(ScorecardMetric, ScorecardGroup.business_id, ScorecardGroup.key, ScorecardGroup.sisu_group_id)
        .join(ScorecardGroup, ScorecardMetric.group_id == ScorecardGroup.id)
        .where(ScorecardMetric.tenant_id == user.tenant_id, ScorecardMetric.id == body.metric_id))).first()
    if not row:
        raise HTTPException(404, "Unknown metric")
    m, business_id, gkey, sgid = row
    errs = validate_spec(body.spec)
    if errs:
        return {"valid": False, "errors": errs, "weeks": []}
    group = {"key": gkey, "sisu_group_id": sgid}
    fn = RESOLVERS.get(m.resolver_key)
    n = max(1, min(body.weeks, 26))
    today = dt.date.today()
    monday = today - dt.timedelta(days=today.weekday())
    out = []
    for i in range(n):
        ws = monday - dt.timedelta(days=7 * i)
        we = ws + dt.timedelta(days=6)
        sv = await run_spec(body.spec, s, user.tenant_id, business_id, ws, we, group=group)
        cv = await fn(s, user.tenant_id, business_id, ws, we, group=group) if fn else None
        out.append({"week_start": ws.isoformat(), "spec": _routing_cell(sv),
                    "current": _routing_cell(cv) if fn else None,
                    "match": _routing_same(sv, cv) if fn else None})
    return {"valid": True, "errors": [], "has_current": fn is not None, "weeks": out}


class RoutingIn(BaseModel):
    spec: dict | None = None        # null clears source_spec → back to the resolver_key path


@router.put("/metric/{metric_id}/routing")
async def set_routing(metric_id: str, body: RoutingIn, user: User = Depends(current_user),
                      s: AsyncSession = Depends(get_session)):
    """Point a measurable at a declarative `source_spec` (the engine resolves it from now on), or clear
    it (back to its `resolver_key`). owner/admin, gated on the metric's own board. The spec is validated
    against the registry before it is stored, so an unroutable spec can never be saved. The number does
    not change until the worker next resolves — flip deliberately, after previewing the parity."""
    _require_admin(user)
    m = (await s.execute(select(ScorecardMetric).where(
        ScorecardMetric.tenant_id == user.tenant_id, ScorecardMetric.id == metric_id))).scalar_one_or_none()
    if m is None:
        raise HTTPException(404, "Unknown metric")
    if await _metric_scope(s, m) is None:
        raise HTTPException(404, "Unknown metric")
    if body.spec is not None:
        errs = validate_spec(body.spec)
        if errs:
            raise HTTPException(400, "; ".join(errs))
    m.source_spec = body.spec                   # fresh value from the request, not a mutated load
    audit(s, user.tenant_id, user.id, "scorecard.metric_routing", "scorecard_metric", m.id,
          {"routed": body.spec is not None, "source": (body.spec or {}).get("source"),
           "dataset": (body.spec or {}).get("dataset")})
    await s.commit()
    return {"ok": True, "routed": m.source_spec is not None, "source_spec": m.source_spec}


# ── measurement periods (Phase B) — the fiscal quarters live on tenant.config ──────────────────
class PeriodIn(BaseModel):
    key: str
    start: str          # ISO date (Monday-ish; boundaries drive quarter_of + QTD)
    end: str


class PeriodsIn(BaseModel):
    periods: list[PeriodIn]


@router.get("/periods")
async def get_periods(user: User = Depends(current_user), s: AsyncSession = Depends(get_session)):
    """The tenant's measurement periods (fiscal quarters), owner/admin."""
    _require_admin(user)
    t = await s.get(Tenant, user.tenant_id)
    return {"periods": (t.config or {}).get("fiscal_quarters", [])}


@router.put("/periods")
async def set_periods(body: PeriodsIn, user: User = Depends(current_user),
                      s: AsyncSession = Depends(get_session)):
    """Replace the measurement periods (owner/admin). Validates dates and sorts by start; the
    scorecard resolves the current period + QTD from these, so bad dates would skew every row."""
    _require_admin(user)
    out, seen = [], set()
    for p in body.periods:
        key = p.key.strip()
        if not key:
            raise HTTPException(400, "Every period needs a name")
        if key in seen:
            raise HTTPException(400, f"Duplicate period name: {key}")
        seen.add(key)
        try:
            sd, ed = dt.date.fromisoformat(p.start), dt.date.fromisoformat(p.end)
        except ValueError:
            raise HTTPException(400, f"{key}: dates must be YYYY-MM-DD")
        if ed <= sd:
            raise HTTPException(400, f"{key}: end must be after start")
        out.append({"key": key, "start": p.start, "end": p.end})
    out.sort(key=lambda p: p["start"])
    t = await s.get(Tenant, user.tenant_id)
    cfg = dict(t.config or {})
    cfg["fiscal_quarters"] = out
    t.config = cfg
    audit(s, user.tenant_id, user.id, "scorecard.periods_set", "tenant", user.tenant_id,
          {"count": len(out)})
    await s.commit()
    return {"ok": True, "periods": out}


# ── per-period goals (Phase C) — a goal per (metric, period); absent → the metric's default ─────
class GoalIn(BaseModel):
    metric_id: str
    goal: float                                 # weekly goal
    cumulative_goal: float | None = None        # period total (flow only); None clears any override


class GoalsIn(BaseModel):
    period: str
    goals: list[GoalIn]


@router.get("/goals")
async def get_goals(period: str, scope: str = "ulrg", user: User = Depends(current_user),
                    s: AsyncSession = Depends(get_session)):
    """Each active measurable's weekly + cumulative goal for a period (override if set, else the
    metric default / no cumulative), grouped for the editor. owner/admin. Scoped to ONE board so the
    ULRG and Spring B measurables editors never show each other's rows."""
    _require_admin(user)
    b = await _scope_business(s, user.tenant_id, scope)
    rows = (await s.execute(
        select(ScorecardMetric, ScorecardGroup.name, ScorecardGroup.sort_order)
        .join(ScorecardGroup, ScorecardMetric.group_id == ScorecardGroup.id)
        .where(ScorecardMetric.tenant_id == user.tenant_id, _group_scope(b),
               ScorecardGroup.active.is_(True), ScorecardMetric.active.is_(True))
        .order_by(ScorecardGroup.sort_order, ScorecardMetric.sort_order))).all()
    over = {str(mid): (float(gv), None if cg is None else float(cg))
            for mid, gv, cg in (await s.execute(select(
                ScorecardGoal.metric_id, ScorecardGoal.goal, ScorecardGoal.cumulative_goal).where(
                ScorecardGoal.tenant_id == user.tenant_id, ScorecardGoal.period_key == period))).all()}
    def _g(v):
        return None if v is None else float(v)

    goals = [{"metric_id": str(m.id), "name": m.name, "group": gname, "type": m.type,
              "default": _g(m.goal),
              "goal": over[str(m.id)][0] if str(m.id) in over else _g(m.goal),
              "cumulative_goal": over.get(str(m.id), (None, None))[1],
              "supports_cumulative": m.type == "flow",   # only flow metrics accumulate toward a total
              "overridden": str(m.id) in over}
             for m, gname, _ in rows]
    return {"period": period, "goals": goals}


@router.put("/goals")
async def set_goals(body: GoalsIn, user: User = Depends(current_user),
                    s: AsyncSession = Depends(get_session)):
    """Upsert per-period goals for a period (owner/admin). Only touches this period, so other periods
    keep their goals."""
    _require_admin(user)
    valid = {str(mid) for (mid,) in (await s.execute(select(ScorecardMetric.id).where(
        ScorecardMetric.tenant_id == user.tenant_id))).all()}
    targets = [g for g in body.goals if g.metric_id in valid]

    def _cum(g) -> Decimal | None:
        # a period total ≤ 0 is meaningless → clear it (fall back to weekly × weeks)
        return Decimal(str(g.cumulative_goal)) if (g.cumulative_goal and g.cumulative_goal > 0) else None

    async def _apply() -> int:
        existing = {str(r.metric_id): r for r in (await s.execute(select(ScorecardGoal).where(
            ScorecardGoal.tenant_id == user.tenant_id, ScorecardGoal.period_key == body.period))).scalars()}
        for g in targets:
            row = existing.get(g.metric_id)
            if row is not None:
                row.goal = Decimal(str(g.goal))
                row.cumulative_goal = _cum(g)
            else:
                s.add(ScorecardGoal(tenant_id=user.tenant_id, metric_id=g.metric_id,
                                    period_key=body.period, goal=Decimal(str(g.goal)),
                                    cumulative_goal=_cum(g)))
        return len(targets)

    n = await _apply()
    audit(s, user.tenant_id, user.id, "scorecard.goals_set", "tenant", user.tenant_id,
          {"period": body.period, "count": n})
    try:
        await s.commit()
    except IntegrityError:                              # a concurrent PUT won the insert race for this period
        await s.rollback()
        n = await _apply()
        audit(s, user.tenant_id, user.id, "scorecard.goals_set", "tenant", user.tenant_id,
              {"period": body.period, "count": n})
        await s.commit()
    return {"ok": True, "count": n}


# ── Recruiting (RECRUITING-SPEC §3) ──────────────────────────────────────────────────────────────
# A fourth sub-tab under the same `ulrg` grant as the Scorecard. Read-only in Phase 1: there is no
# write endpoint here yet, and the payload's `connection.writeback` says so rather than omitting it,
# so the UI has the shape it will keep and the button reads "Sending is off" from the first day.


@router.get("/recruiting")
async def get_recruiting(period: str | None = Query(None),
                         as_seat: str | None = Query(None, alias="as"),
                         user: User = Depends(current_user),
                         s: AsyncSession = Depends(get_session)):
    """The tab's whole payload. Gated on the ULRG scorecard scope -- same tab, same grant.

    `?as=` previews another seat and is owner/admin only; the service enforces that rather than
    this router, because "what a Team Leader may see" is a property of the data.
    """
    await _assert_scope_view(user, s, "ulrg")
    return await recruiting.build_recruiting(s, user.tenant_id, user,
                                             period=period, as_seat=as_seat)


@router.get("/recruiting/candidates/{candidate_id}")
async def get_recruiting_candidate(candidate_id: str,
                                   user: User = Depends(current_user),
                                   s: AsyncSession = Depends(get_session)):
    """One candidate and their timeline.

    404 rather than 403 when the viewer may not see this one. A Team Leader probing ids should
    not be able to learn that a candidate EXISTS on another Team Leader's list -- which a 403
    tells them precisely.
    """
    await _assert_scope_view(user, s, "ulrg")
    cand = (await s.execute(select(RecruitingCandidate).where(
        RecruitingCandidate.tenant_id == user.tenant_id,
        RecruitingCandidate.id == candidate_id))).scalars().first()
    if cand is None or not await recruiting.may_see_candidate(s, user.tenant_id, user, cand):
        raise HTTPException(404, "No such candidate")
    detail = await recruiting.candidate_detail(s, user.tenant_id, user, candidate_id)
    if detail is None:
        raise HTTPException(404, "No such candidate")
    return detail


# ── Settings › Recruiting (§9 Phase 1) ───────────────────────────────────────────────────────────
# Owner/admin only, and separate from the tab's own read: this is where a workspace decides which
# pipeline it is, which stages mean what, and who the seats are. The tab shows numbers; this
# decides what the numbers count.


async def _recruiting_integration(s, tenant_id) -> Integration | None:
    return (await s.execute(select(Integration).where(
        Integration.tenant_id == tenant_id,
        Integration.provider == "ghl_recruiting"))).scalars().first()


@router.get("/recruiting/settings")
async def get_recruiting_settings(user: User = Depends(current_user),
                                  s: AsyncSession = Depends(get_session)):
    """The stored configuration, the roster, and what the location actually offers.

    The options are read LIVE. There is an ordering problem otherwise: the sync stops early until
    a pipeline is chosen, so nothing has ever cached the pipeline list somebody needs in order to
    choose one.
    """
    _require_admin(user)
    integ = await _recruiting_integration(s, user.tenant_id)
    seats = list((await s.execute(select(RecruitingSeat).where(
        RecruitingSeat.tenant_id == user.tenant_id)
        .order_by(RecruitingSeat.role, RecruitingSeat.display_name))).scalars().all())
    options = await recruiting_settings.load_location_options(integ)
    cfg = recruiting_settings.clean_settings(integ.config if integ else None)
    stages = next((p["stages"] for p in options["pipelines"]
                   if p["id"] == cfg.get("pipeline_id")), [])
    return {
        "connected": integ is not None,
        "location_id": (integ.config or {}).get("location_id") if integ else None,
        "settings": cfg,
        "options": options,
        # Offered, never applied. The only name matching in the product, and a person has to
        # press Save for it to mean anything (D2).
        "suggested_groups": (recruiting_settings.suggest_groups(stages)
                             if stages and not cfg.get("recruiting_stage_groups") else None),
        # The rule SCHEMA, from the engine itself: its labels, its editable fields and their
        # bounds. Sent rather than duplicated in the browser so a threshold cannot be widened on
        # the server and silently refused by a form that still remembers the old ceiling.
        "rule_meta": [
            {"key": key, "label": recruiting_rules.RULE_LABELS.get(key, key),
             "fields": [{"name": name, "min": lo, "max": hi}
                        for name, (lo, hi) in recruiting_rules.BOUNDS.get(key, {}).items()]}
            for key in recruiting_rules.DEFAULTS
        ],
        "merge_fields": list(recruiting_rules.MERGE_FIELDS),
        # Whether the optional webhook is configured -- never the secret itself. A settings
        # screen that echoed it back would make the encrypted copy pointless.
        "webhook_configured": bool((integ.config or {}).get("webhook_secret_enc")) if integ else False,
        "seats": [{"id": str(x.id), "role": x.role, "display_name": x.display_name,
                   "title": x.title, "ghl_user_id": x.ghl_user_id, "calendar_id": x.calendar_id,
                   "from_number": x.from_number, "writeback_enabled": x.writeback_enabled,
                   "active": x.active, "user_id": str(x.user_id) if x.user_id else None}
                  for x in seats],
    }


@router.put("/recruiting/settings")
async def put_recruiting_settings(body: dict, user: User = Depends(current_user),
                                  s: AsyncSession = Depends(get_session)):
    """Replace the Settings-owned keys. Everything else on the config survives untouched -- a PUT
    that replaced the whole thing would drop `location_id`, and the connection would go on looking
    connected while syncing nothing."""
    _require_admin(user)
    integ = await _recruiting_integration(s, user.tenant_id)
    if integ is None:
        raise HTTPException(404, "No recruiting location is connected.")
    try:
        integ.config = recruiting_settings.merge_settings(integ.config, body, strict=True)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    audit(s, user.tenant_id, user.id, "recruiting.settings", category="Recruiting",
          target_type="integration", target_id=str(integ.id),
          summary="Updated recruiting pipeline settings")
    await s.commit()
    return {"settings": recruiting_settings.clean_settings(integ.config)}


@router.post("/recruiting/seats")
async def create_recruiting_seat(body: dict, user: User = Depends(current_user),
                                 s: AsyncSession = Depends(get_session)):
    _require_admin(user)
    biz = await recruiting.default_business(s, user.tenant_id)
    if biz is None:
        raise HTTPException(404, "This workspace has no real-estate business to recruit for.")
    count = (await s.execute(select(func.count(RecruitingSeat.id)).where(
        RecruitingSeat.tenant_id == user.tenant_id))).scalar() or 0
    if count >= recruiting_settings.MAX_SEATS:
        raise HTTPException(422, f"At most {recruiting_settings.MAX_SEATS} seats.")
    try:
        clean = recruiting_settings.clean_seat(body)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    seat = RecruitingSeat(tenant_id=user.tenant_id, business_id=biz.id, **clean)
    # Optional, and decided by a person: linking a seat to a login is a choice, and the GHL
    # match offered beside it is only ever a suggestion (FUB-SPEC A7).
    if body.get("user_id"):
        seat.user_id = body["user_id"]
    s.add(seat)
    audit(s, user.tenant_id, user.id, "recruiting.seat.create", category="Recruiting",
          target_type="recruiting_seat", summary=f"Added {clean['display_name']} ({clean['role']})")
    await s.commit()
    return {"id": str(seat.id)}


@router.patch("/recruiting/seats/{seat_id}")
async def update_recruiting_seat(seat_id: str, body: dict, user: User = Depends(current_user),
                                 s: AsyncSession = Depends(get_session)):
    _require_admin(user)
    seat = (await s.execute(select(RecruitingSeat).where(
        RecruitingSeat.tenant_id == user.tenant_id,
        RecruitingSeat.id == seat_id))).scalars().first()
    if seat is None:
        raise HTTPException(404, "No such seat")
    try:
        clean = recruiting_settings.clean_seat({**{
            "role": seat.role, "display_name": seat.display_name, "title": seat.title,
            "ghl_user_id": seat.ghl_user_id, "calendar_id": seat.calendar_id,
            "from_number": seat.from_number, "writeback_enabled": seat.writeback_enabled,
            "active": seat.active}, **body})
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    for key, value in clean.items():
        setattr(seat, key, value)
    if "user_id" in body:
        seat.user_id = body["user_id"] or None
    audit(s, user.tenant_id, user.id, "recruiting.seat.update", category="Recruiting",
          target_type="recruiting_seat", target_id=str(seat.id),
          summary=f"Updated {seat.display_name}")
    await s.commit()
    return {"ok": True}


@router.delete("/recruiting/seats/{seat_id}")
async def deactivate_recruiting_seat(seat_id: str, user: User = Depends(current_user),
                                     s: AsyncSession = Depends(get_session)):
    """SOFT delete. A seat is referenced by every stage event and appointment it ever owned, and
    attribution has to survive somebody leaving -- a signing belongs to whoever closed it."""
    _require_admin(user)
    seat = (await s.execute(select(RecruitingSeat).where(
        RecruitingSeat.tenant_id == user.tenant_id,
        RecruitingSeat.id == seat_id))).scalars().first()
    if seat is None:
        raise HTTPException(404, "No such seat")
    seat.active = False
    seat.writeback_enabled = False      # a deactivated seat must not be able to send
    audit(s, user.tenant_id, user.id, "recruiting.seat.deactivate", category="Recruiting",
          target_type="recruiting_seat", target_id=str(seat.id),
          summary=f"Deactivated {seat.display_name}")
    await s.commit()
    return {"ok": True}


# ── the queue (RECRUITING-SPEC §9 Phase 3) ───────────────────────────────────────────────────────
# LOCAL ONLY. Done clears the item here; completing the matching GHL task is Phase 4's outbox, and
# the payload's `connection.writeback` already says the gate is shut. That split matters: a person
# can run their day off this list today, and the writes arrive under it later without the list
# changing shape.


async def _own_queue_item(s, user: User, item_id: str) -> RecruitingQueueItem:
    """The item, if this viewer may act on it. 404 rather than 403 for the same reason the
    candidate route does it: a 403 confirms the item exists on somebody else's list."""
    row = (await s.execute(select(RecruitingQueueItem).where(
        RecruitingQueueItem.tenant_id == user.tenant_id,
        RecruitingQueueItem.id == item_id))).scalars().first()
    if row is None:
        raise HTTPException(404, "No such item")
    if (user.role or "") in ("owner", "admin"):
        return row
    seat = (await s.execute(select(RecruitingSeat).where(
        RecruitingSeat.tenant_id == user.tenant_id, RecruitingSeat.user_id == user.id,
        RecruitingSeat.active.is_(True)))).scalars().first()
    if seat is None or str(row.owner_seat_id or "") != str(seat.id):
        raise HTTPException(404, "No such item")
    return row


@router.post("/recruiting/queue/{item_id}/done")
async def queue_done(item_id: str, user: User = Depends(current_user),
                     s: AsyncSession = Depends(get_session)):
    """Clear it, by hand.

    `cleared_by="user"` rather than a bare state, because the three ways an item leaves the list
    mean different things to somebody reading their own day back: they did it, a rule noticed it
    was done, or a write did it. Only this one can be undone.
    """
    row = await _own_queue_item(s, user, item_id)
    if row.state not in ("open", "snoozed"):
        raise HTTPException(409, "That item is no longer open.")
    row.state, row.cleared_by = "done", "user"
    row.cleared_at = dt.datetime.now(dt.timezone.utc)
    audit(s, user.tenant_id, user.id, "recruiting.queue.done", category="Recruiting",
          target_type="recruiting_queue_item", target_id=str(row.id),
          summary=f"Cleared {row.rule_key}")
    await s.commit()
    return {"ok": True, "state": row.state}


@router.post("/recruiting/queue/{item_id}/snooze")
async def queue_snooze(item_id: str, user: User = Depends(current_user),
                       s: AsyncSession = Depends(get_session)):
    """"Tomorrow" — the next BUSINESS morning at 06:00 local, when the morning build runs.
    Friday's snooze lands on Monday, because nobody is recruiting on Saturday."""
    row = await _own_queue_item(s, user, item_id)
    if row.state not in ("open", "snoozed"):
        raise HTTPException(409, "That item is no longer open.")
    tz = recruiting_rules.business_tz()
    row.state = "snoozed"
    row.snoozed_until = recruiting_rules.next_business_morning(
        dt.datetime.now(dt.timezone.utc), tz)
    audit(s, user.tenant_id, user.id, "recruiting.queue.snooze", category="Recruiting",
          target_type="recruiting_queue_item", target_id=str(row.id),
          summary=f"Snoozed {row.rule_key}")
    await s.commit()
    return {"ok": True, "state": row.state, "until": row.snoozed_until.isoformat()}


@router.post("/recruiting/queue/{item_id}/undo")
async def queue_undo(item_id: str, user: User = Depends(current_user),
                     s: AsyncSession = Depends(get_session)):
    """Put back something a PERSON cleared.

    Only theirs. An item the rules cleared is not a decision anybody made -- the work happened --
    and putting it back would re-assert a claim the data says is false. It would also come
    straight back off the next tick, which is worse than refusing.
    """
    row = await _own_queue_item(s, user, item_id)
    if row.cleared_by != "user" or row.state != "done":
        raise HTTPException(409, "Only something you cleared can be undone.")
    row.state, row.cleared_by, row.cleared_at = "open", None, None
    row.snoozed_until = None
    audit(s, user.tenant_id, user.id, "recruiting.queue.undo", category="Recruiting",
          target_type="recruiting_queue_item", target_id=str(row.id),
          summary=f"Restored {row.rule_key}")
    await s.commit()
    return {"ok": True, "state": row.state}


@router.post("/recruiting/queue/rebuild")
async def queue_rebuild(user: User = Depends(current_user),
                        s: AsyncSession = Depends(get_session)):
    """Run the rules now instead of waiting up to five minutes for the tick.

    Owner/admin only, and it is the same reconcile the tick performs -- not a second code path.
    It exists because somebody changing a threshold in Settings should be able to see what it did.
    """
    _require_admin(user)
    return await recruiting_rules.build_queue(s, user.tenant_id)


# ── writing back (RECRUITING-SPEC §5.3) ──────────────────────────────────────────────────────────


@router.post("/recruiting/actions")
async def recruiting_action(body: dict, user: User = Depends(current_user),
                            s: AsyncSession = Depends(get_session)):
    """The ONE way anything in this product writes to a customer's GoHighLevel.

    The service does authorisation, the four gates, compliance, the outbox row and the call, in
    that order. This function's only job is turning a refusal into the right status code: 409 for
    a gate a workspace could open, 422 for compliance it cannot and should not.

    An idempotency key is required rather than defaulted, so a client that forgets one is refused
    rather than quietly given at-least-once delivery of a text message.
    """
    await _assert_scope_view(user, s, "ulrg")
    try:
        return await recruiting_actions.submit(s, user.tenant_id, user, body)
    except recruiting_actions.WriteRefused as refusal:
        raise HTTPException(refusal.code, refusal.reason) from refusal


# ── goals and commitments (RECRUITING-SPEC §9 Phase 5) ───────────────────────────────────────────
# A goal is a MONTH and an owner sets it. A commitment is a WEEK and the person doing the work
# sets it. Keeping them apart is the point: one is a target somebody is given, the other is a
# number they chose, and a tool that blurs them turns a commitment into an assignment.


@router.get("/recruiting/goals")
async def get_recruiting_goals(period: str | None = Query(None),
                               user: User = Depends(current_user),
                               s: AsyncSession = Depends(get_session)):
    _require_admin(user)
    tz = recruiting_accountability_tz()
    per = recruiting.resolve_period(period, dt.datetime.now(tz).date())
    seats = list((await s.execute(select(RecruitingSeat).where(
        RecruitingSeat.tenant_id == user.tenant_id, RecruitingSeat.active.is_(True))
        .order_by(RecruitingSeat.role, RecruitingSeat.display_name))).scalars().all())
    goals = await recruiting_accountability.goals_for(s, user.tenant_id, per["key"])
    return {
        "period": {"key": per["key"], "label": per["label"]},
        "metrics": list(recruiting_accountability.GOAL_METRICS),
        "team": goals.get(None) or {},
        "seats": [{"seat_id": str(x.id), "name": x.display_name, "role": x.role,
                   "goals": goals.get(str(x.id)) or {}} for x in seats],
    }


@router.put("/recruiting/goals")
async def put_recruiting_goals(body: dict, user: User = Depends(current_user),
                               s: AsyncSession = Depends(get_session)):
    """Upsert goals for ONE period. Absent metrics are left alone; an explicit null clears one.

    Per period, on the ScorecardGoal pattern: setting October must not silently rewrite what
    September was judged against, because a verdict that changes after the fact is not a verdict.
    """
    _require_admin(user)
    period_key = (body.get("period_key") or "").strip()
    if not period_key:
        raise HTTPException(422, "Which period?")
    entries = body.get("entries")
    if not isinstance(entries, list):
        raise HTTPException(422, "entries must be a list")

    existing = {(str(g.seat_id) if g.seat_id else None, g.metric): g
                for g in (await s.execute(select(RecruitingGoal).where(
                    RecruitingGoal.tenant_id == user.tenant_id,
                    RecruitingGoal.period_key == period_key))).scalars().all()}
    for entry in entries[:200]:
        metric = (entry or {}).get("metric")
        if metric not in recruiting_accountability.GOAL_METRICS:
            raise HTTPException(422, f"Unknown metric {metric!r}")
        seat_id = entry.get("seat_id") or None
        row = existing.get((str(seat_id) if seat_id else None, metric))
        value = entry.get("goal")
        if value in (None, ""):
            if row is not None:
                await s.delete(row)
            continue
        try:
            value = float(value)
        except (TypeError, ValueError):
            raise HTTPException(422, f"{metric} must be a number") from None
        if value < 0 or value > 100000:
            raise HTTPException(422, f"{metric} is out of range")
        if row is None:
            s.add(RecruitingGoal(tenant_id=user.tenant_id, seat_id=seat_id,
                                 period_key=period_key, metric=metric, goal=value))
        else:
            row.goal = value
    audit(s, user.tenant_id, user.id, "recruiting.goals", category="Recruiting",
          summary=f"Set recruiting goals for {period_key}")
    await s.commit()
    return {"ok": True}


@router.put("/recruiting/commitments")
async def put_recruiting_commitment(body: dict, user: User = Depends(current_user),
                                    s: AsyncSession = Depends(get_session)):
    """One seat's number for this week.

    An owner may set anybody's; a seat may set its own and nobody else's. A commitment somebody
    else typed for you is a target, and the word for a target is goal.
    """
    await _assert_scope_view(user, s, "ulrg")
    metric = (body.get("metric") or "").strip()
    if metric not in recruiting_accountability.SEAT_METRICS:
        raise HTTPException(422, f"Unknown metric {metric!r}")
    seat = (await s.execute(select(RecruitingSeat).where(
        RecruitingSeat.tenant_id == user.tenant_id,
        RecruitingSeat.id == body.get("seat_id")))).scalars().first()
    if seat is None:
        raise HTTPException(404, "No such seat")
    if (user.role or "") not in ("owner", "admin") and str(seat.user_id or "") != str(user.id):
        raise HTTPException(403, "You can only set your own commitment.")

    try:
        value = int(body.get("commit"))
    except (TypeError, ValueError):
        raise HTTPException(422, "commit must be a whole number") from None
    if value < 0 or value > 999:
        raise HTTPException(422, "commit is out of range")

    tz = recruiting_accountability_tz()
    week = recruiting_accountability.monday_of(dt.datetime.now(tz).date())
    row = (await s.execute(select(RecruitingCommitment).where(
        RecruitingCommitment.tenant_id == user.tenant_id,
        RecruitingCommitment.seat_id == seat.id,
        RecruitingCommitment.week_start == week,
        RecruitingCommitment.metric == metric))).scalars().first()
    if row is None:
        s.add(RecruitingCommitment(tenant_id=user.tenant_id, seat_id=seat.id, week_start=week,
                                   metric=metric, commit=value))
    else:
        row.commit = value
    audit(s, user.tenant_id, user.id, "recruiting.commitment", category="Recruiting",
          target_type="recruiting_seat", target_id=str(seat.id),
          summary=f"{seat.display_name}: {metric} {value} for week of {week}")
    await s.commit()
    return {"ok": True, "week_start": week.isoformat()}


def recruiting_accountability_tz():
    from ..services.recruiting_rules import business_tz
    return business_tz()


# ── the optional Workflow webhook's secret (RECRUITING-SPEC §5.6, Phase 6b) ──────────────────────


@router.post("/recruiting/webhook-secret")
async def rotate_recruiting_webhook_secret(user: User = Depends(current_user),
                                           s: AsyncSession = Depends(get_session)):
    """Generate a new webhook secret and return it ONCE.

    Shown once and stored encrypted, like any credential: if it could be read back, the copy in
    our database would be as good as the one in GHL, and rotating it would stop meaning anything.
    Rotating invalidates the old one immediately -- which is the point, and is why the screen says
    so before you press it.
    """
    _require_admin(user)
    integ = await _recruiting_integration(s, user.tenant_id)
    if integ is None:
        raise HTTPException(404, "No recruiting location is connected.")
    secret = secrets.token_urlsafe(32)
    integ.config = {**(integ.config or {}), "webhook_secret_enc": enc(secret)}
    audit(s, user.tenant_id, user.id, "recruiting.webhook.rotate", category="Recruiting",
          target_type="integration", target_id=str(integ.id),
          summary="Rotated the recruiting webhook secret")
    await s.commit()
    return {"secret": secret,
            "header": "X-Axcion-Secret",
            "url": "/api/v1/webhooks/ghl-recruiting",
            "note": "Copy this now — it is stored encrypted and cannot be shown again."}


@router.delete("/recruiting/webhook-secret")
async def clear_recruiting_webhook_secret(user: User = Depends(current_user),
                                          s: AsyncSession = Depends(get_session)):
    """Turn the webhook off. The five-minute poll carries on regardless, which is why this is
    safe to do the moment a Workflow looks wrong."""
    _require_admin(user)
    integ = await _recruiting_integration(s, user.tenant_id)
    if integ is None:
        raise HTTPException(404, "No recruiting location is connected.")
    integ.config = {k: v for k, v in (integ.config or {}).items() if k != "webhook_secret_enc"}
    audit(s, user.tenant_id, user.id, "recruiting.webhook.clear", category="Recruiting",
          target_type="integration", target_id=str(integ.id),
          summary="Disabled the recruiting webhook")
    await s.commit()
    return {"ok": True}
