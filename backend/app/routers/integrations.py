import uuid
import json
import datetime as dt

import re

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Response
from fastapi.responses import RedirectResponse
from sqlalchemy import select, delete, func, update
from sqlalchemy.ext.asyncio import AsyncSession

from ..config import settings
from ..db import get_session
from .. import plans
from ..deps import current_user, require_role
from ..models import (User, Integration, Business, SyncRun, MetricRecord, Tenant,
                      PLSnapshot, PLLine, BookTxn, ICLink, ClosePeriod)
from ..services.audit import audit
from ..security import enc, dec, make_capability, read_capability
from ..tenancy import tenant_app_url
import httpx

from ..integrations import fub, qbo, skyslope, stripe_legacy
from ..services import legacy_export, roles, skyslope_purge, skyslope_sample, skyslope_sync, sync_jobs, tracking_tags
from ..services.integrations_view import build_integrations_view
from ..schemas import IntegrationsOut

router = APIRouter(tags=["integrations"])


@router.get("/settings/integrations", response_model=IntegrationsOut)
async def settings_integrations(user: User = Depends(require_role("owner", "admin")), s: AsyncSession = Depends(get_session)):
    """Grouped, status-aware source list for the Settings › Integrations page."""
    return await build_integrations_view(s, user.tenant_id)


@router.get("/settings/badges")
async def settings_badges(user: User = Depends(require_role("owner", "admin")),
                          s: AsyncSession = Depends(get_session)):
    """The counts the Settings nav wears beside Integrations and Businesses.

    `integrations` comes from build_integrations_view rather than a second query over the same
    rows. Two places computing "needs attention" is two numbers that drift, and a badge sitting
    next to the page it counts is exactly where somebody would notice them disagreeing.
    """
    view = await build_integrations_view(s, user.tenant_id)
    businesses = (await s.execute(select(func.count(Business.id)).where(
        Business.tenant_id == user.tenant_id))).scalar_one()
    return {"businesses": businesses, "integrations_attention": view.needs_attention}


@router.get("/integrations/qbo/connect")
async def qbo_connect(business_key: str, user: User = Depends(require_role("owner", "admin")),
                      s: AsyncSession = Depends(get_session)):
    # Pack tenant+business into signed state so the callback (no Host tenant) can resolve.
    # Return the URL as JSON (not a redirect): the SPA fetches this with the auth
    # header, then navigates the browser to Intuit.
    biz = (await s.execute(select(Business).where(
        Business.tenant_id == user.tenant_id, Business.key == business_key))).scalar_one_or_none()
    if not biz:
        raise HTTPException(404, "Unknown business")
    # A CAPABILITY, not a session token. This string goes to Intuit, sits in their logs, and
    # comes back as a URL query parameter — so it must not be usable as a credential here.
    # make_token produced exactly that: read_token asserts no purpose claim, and because the
    # 2-arg call defaults ver=0 while current_user reads a missing/zero ver as matching, the
    # state was a byte-for-byte valid Bearer token for 7 days for any user still on
    # token_version 0 — which includes the seeded owner. make_capability is purpose-scoped
    # ("qbo_oauth"), and current_user now REFUSES any token carrying a `cap` claim — which is
    # what actually closes this. The purpose claim alone did not: read_token is a bare
    # jwt.decode, so for a while this state stayed a working 30-minute session token.
    state = make_capability("qbo_oauth", minutes=30,
                            sub=str(user.id), tid=str(user.tenant_id), biz=str(biz.id))
    return {"url": qbo.authorize_url(state)}


@router.get("/integrations/qbo/callback")
async def qbo_callback(
    code: str = Query(...), realmId: str = Query(...),
    state: str = Query(...), s: AsyncSession = Depends(get_session),
):
    try:
        payload = read_capability(state, "qbo_oauth")     # validates sig, expiry AND purpose
    except Exception:
        raise HTTPException(400, "That connection link expired. Start the connect again.")
    tenant_id = uuid.UUID(payload["tid"])
    business_id = payload["biz"]
    tok = await qbo.exchange_code(code)
    expires = dt.datetime.now(dt.timezone.utc) + dt.timedelta(seconds=int(tok["expires_in"]))
    biz = (await s.execute(select(Business).where(
        Business.id == uuid.UUID(business_id), Business.tenant_id == tenant_id))).scalar_one()
    existing = (await s.execute(select(Integration).where(
        Integration.tenant_id == tenant_id, Integration.provider == "qbo",
        Integration.business_id == biz.id))).scalar_one_or_none()
    obj = existing or Integration(tenant_id=tenant_id, provider="qbo", business_id=biz.id)
    obj.realm_id = realmId
    obj.access_token_enc = enc(tok["access_token"])
    obj.refresh_token_enc = enc(tok["refresh_token"])
    obj.token_expires_at = expires
    obj.status = "connected"
    if not existing:
        s.add(obj)
    await s.commit()
    # Redirect back into the app — onto the tenant that started the flow. The callback has
    # no Host to resolve from (that is why tenant travels in `state`), so the return URL has
    # to be derived from that tenant rather than from a single platform-wide setting.
    return RedirectResponse(f"{await tenant_app_url(s, tenant_id)}/?qbo=connected")


# ── manual refresh (async via BackgroundTasks) ────────────────────
# The jobs live in services/sync_jobs.py, because the operator console's Sync buttons run them too.
FROZEN = ("Syncing is paused for this workspace by Axcion support, so nothing can be pulled right "
          "now. Contact Axcion support to resume it.")


async def _refuse_if_frozen(s: AsyncSession, tenant_id) -> None:
    """An operator froze this workspace's syncs, usually because a credential may be compromised.
    The Sync buttons here would otherwise use that credential anyway."""
    tenant = await s.get(Tenant, tenant_id)
    if tenant is not None and sync_jobs.syncs_frozen(tenant.config):
        raise HTTPException(409, FROZEN)


@router.post("/sync/all")
async def sync_all(bg: BackgroundTasks, period: str = Query("mtd"),
                   user: User = Depends(require_role("owner", "admin")), s: AsyncSession = Depends(get_session)):
    """Refresh every source. Returns immediately; poll GET /sync/status/{job_id}."""
    await _refuse_if_frozen(s, user.tenant_id)
    run = SyncRun(tenant_id=user.tenant_id, provider="all", status="running")
    s.add(run)
    await s.commit()
    bg.add_task(sync_jobs.run_all_job, user.tenant_id, run.id, period, requested=True)
    return {"job_id": str(run.id)}


@router.get("/sync/status/{job_id}")
async def sync_status(job_id: uuid.UUID, user: User = Depends(require_role("owner", "admin")),
                      s: AsyncSession = Depends(get_session)):
    run = (await s.execute(select(SyncRun).where(
        SyncRun.id == job_id, SyncRun.tenant_id == user.tenant_id))).scalar_one_or_none()
    if not run:
        raise HTTPException(404, "Unknown job")
    return {"status": run.status,
            "finished_at": run.finished_at.isoformat() if run.finished_at else None,
            "detail": run.detail}


@router.post("/integrations/{integ_id}/sync")
async def sync_one(integ_id: uuid.UUID, bg: BackgroundTasks, period: str = Query("mtd"),
                   user: User = Depends(require_role("owner", "admin")), s: AsyncSession = Depends(get_session)):
    integ = (await s.execute(select(Integration).where(
        Integration.id == integ_id, Integration.tenant_id == user.tenant_id))).scalar_one_or_none()
    if not integ:
        raise HTTPException(404, "Unknown integration")
    await _refuse_if_frozen(s, user.tenant_id)
    bg.add_task(sync_jobs.run_one_job, user.tenant_id, integ_id, period)
    return {"ok": True}


async def _check_fub_key(key: str, base_url: str = "") -> str | None:
    """Ask Follow Up Boss whether this key works, before it is stored.

    A wrong key used to be accepted without a word and surface half an hour later as a failed
    sync. Refused outright now (401/403). FUB being unreachable, or answering oddly, is not the
    key's fault: the key is kept and the sync, which retries, says more.

    Returns a warning when the key belongs to an AGENT rather than an owner or admin: FUB shows an
    agent only their own leads, so everybody else's follow-ups would be missing without any error
    to explain it. ("Broker" is FUB's word for an owner or an admin.)
    """
    creds = fub.FubCreds(api_key=key, base_url=base_url or "")
    try:
        async with fub.client(creds) as c:
            ident = await fub.get(c, "/identity")
            who = ident.get("user") or {}
            role, owner = None, False
            if who.get("id") is not None:
                try:
                    u = await fub.get(c, f"/users/{who['id']}")
                    role, owner = u.get("role"), bool(u.get("isOwner"))
                except httpx.HTTPError:
                    role = None
    except httpx.HTTPStatusError as e:
        if e.response.status_code in (401, 403):
            raise HTTPException(400, "Follow Up Boss rejected that API key. Copy it again from "
                                     "Follow Up Boss under Admin, API, and paste the whole key.")
        return None
    except httpx.HTTPError:
        return None
    if role and str(role).lower() != "broker" and not owner:
        name = who.get("name") or "this user"
        return (f"This key belongs to {name}, who is an {role} in Follow Up Boss. FUB shows an "
                f"agent only their own leads, so only their follow-ups will appear. For the whole "
                f"team, use an API key from an owner or admin.")
    return None


# The key that says WHICH account a config describes. When it changes, the stored mapping points
# at ids that do not exist in the new account and must not be carried over.
_ACCOUNT_KEY = {"ghl": "location_id", "ghl_bc": "location_id", "ghl_legacy": "location_id",
                "ghl_recruiting": "location_id"}


def _merge_config(integ, provider: str, incoming: dict) -> dict:
    """Config after a connect-form save: the form owns the keys it SENDS, and nothing else.

    This used to run the other way round. The form replaced config wholesale, keeping one
    hardcoded key -- `fub_state` -- added after FUB was bitten by exactly this. Every feature
    built since inherited the bug silently, because an allow-list of keys to preserve is only
    ever as current as the last person who remembered to add to it.

    What that cost: re-saving a connection to clear an error wiped the workspace's entire
    configuration for that source, and said "connected" afterwards. On 2026-09-24 one such click
    took ULRG Recruiting's pipeline and stage mapping; the same click on the GHL row would have
    taken the Forum's tags, the beCollective mapping and the Edge with it, and on Sisu the
    flywheel's vendor lists.

    Keeping everything and letting the form overwrite what it owns cannot rot the same way: a
    feature that adds a config key needs no change here. FUB keeps working because `fub_state`
    is simply part of "everything else" -- and a key for a different FUB account still resets it
    in services/fub_sync, which is where that decision belongs.
    """
    current = dict(integ.config or {}) if integ is not None else {}
    key = _ACCOUNT_KEY.get(provider)
    if key and current.get(key) and incoming.get(key) and current[key] != incoming[key]:
        return dict(incoming)       # a different account: start clean
    return {**current, **incoming}


def _skyslope_blob(integ: Integration) -> dict:
    if not integ.access_token_enc:
        return {}
    try:
        return json.loads(dec(integ.access_token_enc))
    except Exception:  # noqa: BLE001 -- an unreadable blob is treated as no credentials
        return {}


async def _connect_skyslope(s: AsyncSession, user, tenant, biz, body: dict, bg: BackgroundTasks) -> dict:
    """Connect or edit one SkySlope access key. A workspace can hold several, because a key sees only
    what its owner sees.

    The application's Client ID and Secret are not on the form: they belong to this deployment. Which
    row a save lands on, in order: the row being edited; the row already holding this key, so pasting
    a broken key's replacement cannot leave a duplicate of it; a disconnected row on this business, so
    disconnecting and reconnecting does not pile up dead rows; otherwise a new one.
    """
    if not skyslope.configured():
        raise HTTPException(409, "SkySlope is not available on this deployment yet.")
    access_key = (body.get("access_key") or "").strip()
    access_secret = (body.get("access_secret") or "").strip()
    rows = (await s.execute(select(Integration).where(
        Integration.tenant_id == user.tenant_id, Integration.provider == "skyslope"))).scalars().all()

    sample_rows = [r for r in rows if skyslope_sample.is_sample(r)]
    integ = None
    if body.get("integration_id"):
        integ = next((r for r in rows if str(r.id) == str(body["integration_id"])), None)
        if integ is None:
            raise HTTPException(404, "Unknown integration")
        if skyslope_sample.is_sample(integ):
            raise HTTPException(400, "That connection is sample data and has no key to edit. "
                                     "Connect a real key instead, and the sample is removed.")
    elif access_key:
        integ = next((r for r in rows if _skyslope_blob(r).get("access_key") == access_key), None)
    if integ is None:
        integ = next((r for r in rows if r.business_id == biz.id and r.status == "disconnected"), None)

    stored = _skyslope_blob(integ) if integ else {}
    key = access_key or stored.get("access_key")          # blank on edit = keep the current value
    secret = access_secret or stored.get("access_secret")
    if not (key and secret):
        raise HTTPException(400, "SkySlope needs an Access Key and an Access Secret.")

    new_credentials = bool(access_key or access_secret)
    if new_credentials:
        # A wrong key should fail here, in front of the person who pasted it, and not half an hour
        # later as a failed sync. SkySlope being unreachable is not the key's fault, so that keeps
        # the key and lets the sync say more.
        try:
            await skyslope.check_credentials(skyslope.make_creds(key, secret))
        except skyslope.SkySlopeAuthError:
            raise HTTPException(400, "SkySlope refused that key. Check the Access Key and Access Secret "
                                     "under My Account, Integrations in SkySlope.")
        except (skyslope.SkySlopeError, httpx.HTTPError):
            pass

    if sample_rows:
        # Sample and real data never share a workspace: a real key arriving clears the invented one,
        # every row of it, and the audit log records that it happened. Only now, after the key has
        # been checked, so a mistyped key does not cost the demo its data.
        await skyslope_purge.purge_tenant(s, user.tenant_id, actor="connecting a real SkySlope key")
        await s.flush()
        integ, stored = None, {}

    if integ is None:
        integ = Integration(tenant_id=user.tenant_id, provider="skyslope", business_id=biz.id)
        s.add(integ)
    config = dict(integ.config or {})
    # A different key sees different files, so the old key's watermark must not carry over: it would
    # skip the backfill and the new key's history would never arrive.
    if key != stored.get("access_key"):
        config.pop(skyslope_sync.STATE_KEY, None)
    config["key_hint"] = key[-4:]
    if "label" in body:
        config["label"] = (body.get("label") or "").strip()[:80]
    integ.config = config
    integ.access_token_enc = enc(json.dumps({"access_key": key, "access_secret": secret}))
    integ.status, integ.last_error = "connected", None
    await s.flush()
    audit(s, user.tenant_id, user.id, "integration.connected", "integration", integ.id,
          {"provider": "skyslope", "business": biz.key})
    await s.commit()
    if new_credentials and tenant.status != "suspended" and not sync_jobs.syncs_frozen(tenant.config):
        # The admin who just connected is the person asking, so this is allowed with polling off, and
        # the first numbers arrive without a second click.
        bg.add_task(sync_jobs.run_one_job, user.tenant_id, integ.id, "mtd")
    return {"id": str(integ.id)}


@router.post("/integrations")
async def create_integration(body: dict, bg: BackgroundTasks,
                             user: User = Depends(require_role("owner", "admin")),
                             s: AsyncSession = Depends(get_session)):
    """Create/update a token-based integration (Go High Level, Arive). Body:
    {provider, business_key, token, config}. Token is encrypted at rest."""
    provider = (body.get("provider") or "").strip()
    if provider not in ("ghl", "ghl_bc", "ghl_recruiting", "arive", "stripe_legacy", "stripe_bc",
                        "ghl_legacy", "sisu", "fub", "meta_ads", "skyslope"):
        raise HTTPException(400, "Unsupported provider")
    tenant = await s.get(Tenant, user.tenant_id)
    if not plans.allows_source(tenant, provider):
        lim = plans.limits(tenant)
        raise HTTPException(402, f"{provider} is not included in the {lim['name']} plan.")
    wanted = body.get("business_key")
    biz = (await s.execute(select(Business).where(
        Business.tenant_id == user.tenant_id, Business.key == wanted))).scalar_one_or_none()
    if not biz:
        # Say WHICH business and whose. This read "Unknown business" and was reached by every
        # tenant except the first, because the frontend sent one customer's hardcoded business
        # key. Both Stripe forms then reported "Stripe rejected that key" — after Stripe had
        # accepted it — sending whoever was connecting off to re-check a credential that was
        # fine. An error that names the real cause is the difference between a five-minute fix
        # and an afternoon.
        have = (await s.execute(select(Business.key).where(
            Business.tenant_id == user.tenant_id).order_by(Business.sort_order))).scalars().all()
        raise HTTPException(404, f"This workspace has no business '{wanted}'. "
                                 f"It has: {', '.join(have) or 'none'}.")
    # Before the lookup below, which assumes one row per provider and business and would raise on a
    # workspace's second access key.
    if provider == "skyslope":
        return await _connect_skyslope(s, user, tenant, biz, body, bg)
    integ = (await s.execute(select(Integration).where(
        Integration.tenant_id == user.tenant_id, Integration.provider == provider,
        Integration.business_id == biz.id))).scalar_one_or_none()

    # Arive uses three credentials (Client ID + Secret Key + API Key) stored as one
    # encrypted blob. On edit, blank fields keep the current value.
    if provider == "arive":
        existing = {}
        if integ and integ.access_token_enc:
            try:
                existing = json.loads(dec(integ.access_token_enc))
            except Exception:  # noqa: BLE001
                existing = {}
        creds = {
            "client_id": (body.get("client_id") or existing.get("client_id") or "").strip(),
            "secret": (body.get("secret") or existing.get("secret") or "").strip(),
            "api_key": (body.get("api_key") or existing.get("api_key") or "").strip(),
        }
        if not all(creds.values()):
            raise HTTPException(400, "Arive needs a Client ID, Secret Key, and API Key.")
        if integ is None:
            integ = Integration(tenant_id=user.tenant_id, provider="arive", business_id=biz.id)
        integ.access_token_enc = enc(json.dumps(creds))
        if body.get("config") is not None:
            integ.config = _merge_config(integ, "arive", body["config"])
        integ.status, integ.last_error = "connected", None
        if integ.id is None:
            s.add(integ)
        await s.commit()
        return {"id": str(integ.id)}

    # Sisu needs a username + API token. Same encrypted-JSON shape as Arive, and the same
    # edit rule: a blank field keeps the stored value so the UI never has to re-show a secret.
    # Until this existed, Sisu was reachable ONLY through server env vars — which meant every
    # tenant would have shared one real-estate account.
    if provider == "sisu":
        existing = {}
        if integ and integ.access_token_enc:
            try:
                existing = json.loads(dec(integ.access_token_enc))
            except Exception:  # noqa: BLE001
                existing = {}
        creds = {
            "username": (body.get("username") or existing.get("username") or "").strip(),
            "token": (body.get("token") or existing.get("token") or "").strip(),
        }
        if not all(creds.values()):
            raise HTTPException(400, "Sisu needs a username and an API token.")
        if integ is None:
            integ = Integration(tenant_id=user.tenant_id, provider="sisu", business_id=biz.id)
        integ.access_token_enc = enc(json.dumps(creds))
        if body.get("config") is not None:
            integ.config = _merge_config(integ, "sisu", body["config"])
        integ.status, integ.last_error = "connected", None
        if integ.id is None:
            s.add(integ)
        await s.flush()
        audit(s, user.tenant_id, user.id, "integration.connected", "integration", integ.id,
              {"provider": provider, "business": biz.key})
        await s.commit()
        return {"id": str(integ.id)}

    # Stripe (legacy Forum + beCollective): validate the read-only key up front (a bad/
    # mis-scoped key should fail the connect, not silently no-op at the next sync). Both use
    # the same generic Stripe reader.
    if provider in ("stripe_legacy", "stripe_bc") and body.get("token"):
        try:
            await stripe_legacy.ping(body["token"].strip())
        except Exception:  # noqa: BLE001 — surface as a clean 400
            raise HTTPException(400, "Stripe rejected that key. Use a read-only restricted "
                                     "key (Charges: read, Customers: read, Subscriptions: read).")

    fub_warning = None
    if provider == "fub" and body.get("token"):
        fub_warning = await _check_fub_key(
            body["token"].strip(), ((integ.config or {}).get("base_url") if integ else "") or "")

    new = integ is None or not integ.access_token_enc
    if new and not body.get("token"):
        raise HTTPException(400, "A token is required to connect.")
    if integ is None:
        integ = Integration(tenant_id=user.tenant_id, provider=provider, business_id=biz.id)
    if body.get("token"):                       # blank on edit = keep the current token
        integ.access_token_enc = enc(body["token"])
    if body.get("config") is not None:
        integ.config = _merge_config(integ, provider, body["config"])
    integ.status = "connected"
    integ.last_error = None
    if integ.id is None:
        s.add(integ)
    await s.flush()
    if provider == "meta_ads" and body.get("token"):
        from ..models import AdAccount
        await s.execute(update(AdAccount).where(
            AdAccount.integration_id == integ.id).values(
            write_scope=None,
            write_scope_detail="Token replaced. The next sync checks ads_management."))
    audit(s, user.tenant_id, user.id, "integration.connected", "integration", integ.id,
          {"provider": provider, "business": biz.key})
    await s.commit()
    if (provider == "fub" and body.get("token") and tenant.status != "suspended"
            and not sync_jobs.syncs_frozen(tenant.config)):
        # Start the first sync now rather than at the next half-hourly tick, so the portal's
        # follow-ups appear minutes after connecting instead of up to half an hour later. Not for
        # a workspace an operator has paused: nothing pulls from its sources, requested or not.
        bg.add_task(sync_jobs.run_one_job, user.tenant_id, integ.id, "mtd")
    out = {"id": str(integ.id)}
    if fub_warning:
        out["warning"] = fub_warning
    return out


async def _cleanup_books_for_business(s: AsyncSession, tenant_id, business_id, purge: bool):
    """When a QBO entity is disconnected/removed, clear its OPEN (non-tied) intercompany
    links so they stop counting as blocking the close. With purge=True, also delete its
    ledger / P&L / close rows (history is otherwise retained, matching the UI copy)."""
    await s.execute(delete(ICLink).where(
        ICLink.tenant_id == tenant_id, ICLink.status != "tied",
        (ICLink.from_business_id == business_id) | (ICLink.to_business_id == business_id)))
    if purge:
        for model in (BookTxn, PLLine, PLSnapshot, ClosePeriod):
            await s.execute(delete(model).where(
                model.tenant_id == tenant_id, model.business_id == business_id))
        await s.execute(delete(ICLink).where(
            ICLink.tenant_id == tenant_id,
            (ICLink.from_business_id == business_id) | (ICLink.to_business_id == business_id)))


@router.post("/integrations/{integ_id}/disconnect")
async def disconnect(integ_id: uuid.UUID, bg: BackgroundTasks, purge: bool = Query(False),
                     user: User = Depends(require_role("owner", "admin")),
                     s: AsyncSession = Depends(get_session)):
    integ = (await s.execute(select(Integration).where(
        Integration.id == integ_id, Integration.tenant_id == user.tenant_id))).scalar_one_or_none()
    if not integ:
        raise HTTPException(404, "Unknown integration")
    if integ.provider == "skyslope" and skyslope_sample.is_sample(integ):
        # Disconnecting invented data means not wanting it, and leaving it behind would keep showing
        # invented numbers. Removed outright; the purge writes its own audit record.
        await skyslope_purge.purge_tenant(s, user.tenant_id, actor="disconnecting sample data")
        await s.commit()
        await _hand_back_to_sisu(s, user.tenant_id, bg)
        return {"ok": True, "purged": True}
    # TODO: for qbo, also call Intuit's token-revocation endpoint before clearing.
    integ.status = "disconnected"
    integ.access_token_enc = None
    integ.refresh_token_enc = None
    integ.last_error = None
    if integ.provider == "qbo":
        await _cleanup_books_for_business(s, user.tenant_id, integ.business_id, purge)
    audit(s, user.tenant_id, user.id, "integration.disconnected", "integration", integ.id,
          {"provider": integ.provider, "purged": purge})
    await s.commit()
    if integ.provider == "skyslope":
        await _hand_back_to_sisu(s, user.tenant_id, bg)
    return {"ok": True, "purged": purge}


async def _hand_back_to_sisu(s: AsyncSession, tenant_id, bg: BackgroundTasks) -> None:
    """SkySlope just left (a key disconnected, or the sample). A business it no longer owns loses
    its SkySlope rows now, and its Sisu connection syncs at once: until then Sisu's rows there are
    activity-only, so the deals would be missing rather than counted (services/skyslope_project.py)."""
    from ..services.skyslope_project import settle
    for sisu_id in await settle(s, tenant_id):
        bg.add_task(sync_jobs.run_one_job, tenant_id, sisu_id, "mtd")
    await s.commit()


# ── QBO entity lifecycle (self-service: create / re-route / remove) ──────────
_KINDS = roles.KINDS      # one vocabulary; roles.py owns it and the compute layer dispatches on it


def _slugify(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", (name or "").lower()).strip("_")
    return (slug or "entity")[:28]


async def _unique_key(s: AsyncSession, tenant_id, base: str) -> str:
    key, i = base, 1
    while (await s.execute(select(Business.id).where(
            Business.tenant_id == tenant_id, Business.key == key))).scalar_one_or_none():
        key, i = f"{base}_{i}"[:32], i + 1
    return key


@router.post("/integrations/qbo/entities")
async def create_qbo_entity(body: dict, user: User = Depends(require_role("owner", "admin")),
                            s: AsyncSession = Depends(get_session)):
    """Create a routable QBO entity (a Business row) so the user can then connect its
    QuickBooks company and pick which page its P&L renders on. Returns the new
    business_key; the SPA follows with GET /integrations/qbo/connect?business_key=."""
    name = (body.get("name") or "").strip()
    if not name:
        raise HTTPException(400, "A name is required.")
    kind = body.get("kind") or "membership"
    if kind not in _KINDS:
        raise HTTPException(400, "Unknown entity kind.")
    key = await _unique_key(s, user.tenant_id, _slugify(name))
    destination = (body.get("display_tab") or "").strip() or key   # route to a page; default = own page
    tenant = await s.get(Tenant, user.tenant_id)
    have = (await s.execute(select(func.count()).select_from(Business).where(
        Business.tenant_id == user.tenant_id))).scalar_one()
    if plans.over_limit(tenant, "max_businesses", have):
        lim = plans.limits(tenant)
        raise HTTPException(402, f"The {lim['name']} plan includes {lim['max_businesses']} "
                                 f"business{'' if lim['max_businesses'] == 1 else 'es'} and this "
                                 f"workspace has {have}. Upgrade to add another.")
    max_so = (await s.execute(select(func.coalesce(func.max(Business.sort_order), 0)).where(
        Business.tenant_id == user.tenant_id))).scalar() or 0
    cfg = {"books_enabled": bool(body.get("books_enabled", True)), "books_onboarding": True}
    if body.get("books_backfill_start"):
        cfg["books_backfill_start"] = str(body["books_backfill_start"])
    biz = Business(
        tenant_id=user.tenant_id, key=key, name=name, tag=(body.get("tag") or "QuickBooks entity"),
        kind=kind, display_tab=destination, include_in_portfolio=bool(body.get("include_in_portfolio", True)),
        accent=(body.get("accent") or "#227175"), ink=(body.get("ink") or "#227175"),
        sort_order=max_so + 1, config=cfg)
    s.add(biz)
    await s.flush()
    audit(s, user.tenant_id, user.id, "qbo_entity.created", "business", biz.id,
          {"key": key, "display_tab": destination, "kind": kind})
    await s.commit()
    return {"business_key": key, "display_tab": destination}


@router.patch("/integrations/qbo/entities/{business_key}")
async def update_qbo_entity(business_key: str, body: dict,
                            user: User = Depends(require_role("owner", "admin")),
                            s: AsyncSession = Depends(get_session)):
    """Edit / re-route a QBO entity. Changes ONLY presentation + routing (display_tab,
    portfolio inclusion, brand, Books toggle) — never business_id/realm, so its already-
    synced ledger rows stay correctly keyed (a business_id move would strand BookTxns)."""
    biz = (await s.execute(select(Business).where(
        Business.tenant_id == user.tenant_id, Business.key == business_key))).scalar_one_or_none()
    if not biz:
        raise HTTPException(404, "Unknown entity")
    if body.get("name"):
        biz.name = body["name"].strip()
    if body.get("tag"):
        biz.tag = body["tag"].strip()
    for c in ("accent", "ink"):
        if body.get(c):
            setattr(biz, c, body[c])
    if "display_tab" in body:
        biz.display_tab = (body["display_tab"] or "").strip() or biz.key
    if "include_in_portfolio" in body:
        biz.include_in_portfolio = bool(body["include_in_portfolio"])
    if "kind" in body:
        if body["kind"] not in _KINDS:
            raise HTTPException(400, "Unknown entity kind.")
        biz.kind = body["kind"]
    if any(k in body for k in ("books_enabled", "books_onboarding", "books_backfill_start")):
        cfg = dict(biz.config or {})
        for k in ("books_enabled", "books_onboarding"):
            if k in body:
                cfg[k] = bool(body[k])
        if "books_backfill_start" in body:
            cfg["books_backfill_start"] = str(body["books_backfill_start"]) or None
        biz.config = cfg
    audit(s, user.tenant_id, user.id, "qbo_entity.updated", "business", biz.id,
          {"key": biz.key, "display_tab": biz.display_tab, "include_in_portfolio": biz.include_in_portfolio})
    await s.commit()
    return {"ok": True}


@router.delete("/integrations/qbo/entities/{business_key}")
async def delete_qbo_entity(business_key: str, user: User = Depends(require_role("owner", "admin")),
                            s: AsyncSession = Depends(get_session)):
    """Remove a QBO entity entirely: its Business row, its QBO Integration, and all of its
    ledger / P&L / intercompany rows.

    Two things are protected, and the list used to be neither: it was the first customer's three
    business keys, spelled out. That protected her and nobody else — a second workspace is
    provisioned with a single business, so their whole dashboard was one confirm dialog away
    while the same dialog refused to touch hers.

      1. The workspace's LAST business. Nothing is left to render, and no screen exists to
         create one outside this flow.
      2. A business an OPERATIONAL source is attached to — Sisu, GHL, Arive, Stripe. Deleting
         one of those orphans a live sync rather than removing an unused entity. QBO does not
         count: this endpoint removes the QBO connection as part of the job, which is the point.

    That reproduces the first customer's three exactly (each carries a non-QBO source) without
    over-reaching onto a QBO-only entity somebody added by mistake and wants to remove.
    """
    biz = (await s.execute(select(Business).where(
        Business.tenant_id == user.tenant_id, Business.key == business_key))).scalar_one_or_none()
    if not biz:
        raise HTTPException(404, "Unknown entity")
    total = (await s.execute(select(func.count()).select_from(Business).where(
        Business.tenant_id == user.tenant_id))).scalar_one()
    if total <= 1:
        raise HTTPException(400, f"'{biz.name}' is this workspace's only business. Removing it "
                                 f"would leave the dashboard with nothing to show. Add another "
                                 f"first.")
    attached = (await s.execute(select(Integration.provider).where(
        Integration.tenant_id == user.tenant_id, Integration.business_id == biz.id,
        Integration.provider != "qbo"))).scalars().all()
    if attached:
        raise HTTPException(400, f"'{biz.name}' still has {', '.join(sorted(set(attached)))} "
                                 f"attached. Disconnect those first - removing it now would "
                                 f"leave a live sync pointing at nothing.")
    bid = biz.id
    integ = (await s.execute(select(Integration).where(
        Integration.tenant_id == user.tenant_id, Integration.provider == "qbo",
        Integration.business_id == bid))).scalar_one_or_none()
    await _cleanup_books_for_business(s, user.tenant_id, bid, purge=True)
    if integ:
        await s.delete(integ)
    await s.delete(biz)
    audit(s, user.tenant_id, user.id, "qbo_entity.deleted", "business", bid, {"key": business_key})
    await s.commit()
    return {"ok": True}


# ── Legacy Stripe → GHL delta CSV (generate-only; GHL has no transaction-write API) ──
async def _stripe_legacy_integ(s: AsyncSession, tenant_id):
    return (await s.execute(select(Integration).where(
        Integration.tenant_id == tenant_id, Integration.provider == "stripe_legacy"))).scalar_one_or_none()


def _legacy_watermark(integ: Integration) -> dt.date | None:
    v = (integ.config or {}).get("delta_through")
    try:
        return dt.date.fromisoformat(v) if v else None
    except (ValueError, TypeError):
        return None


async def _legacy_payments(s: AsyncSession, integ: Integration):
    return (await s.execute(select(MetricRecord).where(
        MetricRecord.tenant_id == integ.tenant_id, MetricRecord.business_id == integ.business_id,
        MetricRecord.source == "stripe_legacy", MetricRecord.kind == "payment"))).scalars().all()


@router.get("/integrations/stripe_legacy/delta")
async def legacy_delta_status(user: User = Depends(require_role("owner", "admin")),
                              s: AsyncSession = Depends(get_session)):
    """How many net-new legacy Forum charges are waiting to be imported into GHL —
    powers the Settings reminder."""
    integ = await _stripe_legacy_integ(s, user.tenant_id)
    if not integ:
        raise HTTPException(404, "Legacy Stripe is not connected.")
    recs = await _legacy_payments(s, integ)
    through = _legacy_watermark(integ)
    pend = legacy_export.pending(recs, through)
    return {"connected": integ.status == "connected",
            "total_forum_charges": len(recs),
            "through": through.isoformat() if through else None,
            "pending_count": len(pend),
            "pending_through": (max(r.occurred_on for r in pend).isoformat() if pend else None),
            "last_synced_at": integ.last_synced_at.isoformat() if integ.last_synced_at else None}


@router.get("/integrations/stripe_legacy/delta.csv")
async def legacy_delta_csv(user: User = Depends(require_role("owner", "admin")),
                           s: AsyncSession = Depends(get_session)):
    """Download the ready-to-import GHL CSV of net-new legacy Forum charges. Idempotent
    (does not advance the watermark) — import it in GHL, then POST …/delta/mark-imported."""
    integ = await _stripe_legacy_integ(s, user.tenant_id)
    if not integ:
        raise HTTPException(404, "Legacy Stripe is not connected.")
    recs = await _legacy_payments(s, integ)
    text, n, _ = legacy_export.build_csv(recs, _legacy_watermark(integ))
    fname = f"forum_legacy_delta_{dt.date.today().isoformat()}.csv"
    return Response(content=text, media_type="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="{fname}"', "X-Row-Count": str(n)})


@router.post("/integrations/stripe_legacy/delta/mark-imported")
async def legacy_mark_imported(user: User = Depends(require_role("owner", "admin")),
                               s: AsyncSession = Depends(get_session)):
    """Advance the watermark past the charges just downloaded, so the next delta is
    only what's new after them. Call this only after the GHL upload succeeds."""
    integ = await _stripe_legacy_integ(s, user.tenant_id)
    if not integ:
        raise HTTPException(404, "Legacy Stripe is not connected.")
    recs = await _legacy_payments(s, integ)
    through = _legacy_watermark(integ)
    _, n, new_wm = legacy_export.build_csv(recs, through)
    if new_wm:
        cfg = dict(integ.config or {})
        cfg["delta_through"] = new_wm.isoformat()
        integ.config = cfg
        audit(s, user.tenant_id, user.id, "integration.legacy_delta_imported", "integration", integ.id,
              {"through": new_wm.isoformat(), "rows": n})
        await s.commit()
    return {"ok": True, "marked": n,
            "through": new_wm.isoformat() if new_wm else (through.isoformat() if through else None)}


# ── Follow Up Boss tracking tags (docs/specs/axcion_fub_tags_spec.md §4, §6.1) ──────────────────
# Which FUB tag marks a ZHL lead and which marks a Sympli introduction. Owner/admin only. The tag
# text is the workspace's own, entered here once Connor and Sara confirm it: nothing is defaulted.
# Axcion only reads tags from Follow Up Boss; nothing here writes to it.

def _tracking_view(integ: Integration | None) -> dict:
    cfg = tracking_tags.config_of(integ)
    status = tracking_tags.key_status(integ)
    st = tracking_tags.state_of(integ)
    return {
        "connected": bool(integ and integ.status == "connected"),
        "enabled": cfg["enabled"],
        "match": cfg["match"],
        "filter": st.get("filter"),
        "team_lead_sources": cfg["team_lead_sources"],
        "zillow_sources": cfg["zillow_sources"],
        "tags": [{"key": k, "label": cfg["tags"][k]["label"], "fub_tag": cfg["tags"][k]["fub_tag"],
                  **{f: status[k][f] for f in ("status", "ready", "count", "read_at")}}
                 for k in tracking_tags.KEYS],
    }


@router.get("/settings/integrations/fub/tracking-tags")
async def get_tracking_tags(user: User = Depends(require_role("owner", "admin")),
                            s: AsyncSession = Depends(get_session)):
    return _tracking_view(await tracking_tags.fub_integration(s, user.tenant_id))


@router.put("/settings/integrations/fub/tracking-tags")
async def put_tracking_tags(body: dict, user: User = Depends(require_role("owner", "admin")),
                            s: AsyncSession = Depends(get_session)):
    integ = await tracking_tags.fub_integration(s, user.tenant_id)
    if integ is None:
        raise HTTPException(409, "Connect Follow Up Boss first: tracking tags are read from it.")
    old = tracking_tags.config_of(integ)
    # A save from the card sends the switch and the two tags. The source lists it doesn't send are
    # kept as they were, so saving a tag never wipes a definition set elsewhere.
    body = dict(body or {})
    for field in ("team_lead_sources", "zillow_sources"):
        body.setdefault(field, old[field])
    try:
        new = tracking_tags.validate(body)
    except tracking_tags.TagConfigError as e:
        raise HTTPException(422, {"message": str(e), "field": e.field})
    changed = tracking_tags.changed_keys(old, new)
    stored = tracking_tags.with_revisions(old, new)
    # A renamed, cleared or switched-off tag forgets the people found under the old one now, and the
    # next sync reads the new one from the start (its revision moved).
    cleared = await tracking_tags.clear_flags(s, user.tenant_id, changed)
    integ.config = {**(integ.config or {}), tracking_tags.CONFIG_KEY: stored}
    # Keys and counts only: a tag is free text the workspace chose, so it stays out of the log.
    audit(s, user.tenant_id, user.id, "integration.tracking_tags_updated", "integration", integ.id,
          {"enabled": stored["enabled"], "set": [k for k in tracking_tags.KEYS if stored["tags"][k]["fub_tag"]],
           "changed": sorted(changed), "flags_cleared": cleared},
          category="Integrations", summary="Follow Up Boss tracking tags updated")
    await s.commit()
    return _tracking_view(integ)
