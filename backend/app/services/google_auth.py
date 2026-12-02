"""Google sign-in for every workspace, through ONE Google app that Axcion owns.

WHY ONE APP (decided 2026-09-16, reversing the per-workspace design this file used to carry).
The earlier shape had each team register an OAuth client in their own Google Cloud project and
paste it into their console, so the consent screen carried their name. Nobody buying a team portal
should have to open Google Cloud before their agents can sign in, so the product owns the app: its
client id and secret are platform configuration, set on the API service like the Anthropic key,
and every workspace signs in through it. What a workspace still decides is whether the button is
offered at all, and which email domains may use it.

What that trades, stated once: the consent screen says Axcion, and if Google ever suspended
Axcion's app, Google sign-in would stop for every workspace together. Password sign-in does not
depend on it and keeps working.

WHAT KEEPS WORKSPACES APART is not the app, and never was. The callback is one URL for everyone,
so the tenant travels in the signed `state` -- the callback arrives from Google with no Host that
could identify a workspace -- and the account is then looked up inside that tenant only.

MATCHING, AND PROVISIONING ONLY WHERE A WORKSPACE ASKED FOR IT. A successful Google sign-in
finds a user somebody already invited, or it fails. The one exception is auto-join, and it is
off until that workspace turns it on and names the domains: a verified address whose host is
one of those domains exactly (not a subdomain) gets an account and is signed in. Every other
workspace, and every other address, is unchanged.

`hd` — Google's Workspace domain — is NOT required. Amplified does not require it, and the
rule here is the same: any verified address at the domain, including a Google account somebody
created on that address rather than a Workspace user. A Workspace account sends `hd` equal to
the host; a consumer account that proved the inbox sends none. `require_hd` is on the setting
for a workspace that wants the tighter rule, and it defaults off.
"""
from __future__ import annotations

import datetime as dt
import re
import uuid
from dataclasses import dataclass
from urllib.parse import urlencode

import httpx
from jose import jwt
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from ..config import settings

AUTHORIZE_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
SCOPE = "openid email profile"
ISSUERS = ("accounts.google.com", "https://accounts.google.com")

# A domain is a host: letters, digits, hyphens, dots. No wildcard, no scheme, no address.
# `mail.liveutah.com` is a different domain from `liveutah.com`, and the match later is
# equality, so listing one never admits the other.
_DOMAIN_RE = re.compile(
    r"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)+$"
)


class GoogleAuthError(Exception):
    """Anything that should end as 'we could not sign you in', with a reason for the log."""


def authorize_url(client_id: str, redirect_uri: str, state: str,
                  allowed_domains: list[str] | None = None) -> str:
    params = {
        "client_id": client_id,
        "response_type": "code",
        "scope": SCOPE,
        "redirect_uri": redirect_uri,
        "state": state,
        # Google will not return an account outside this domain. A UI hint, not a control --
        # `hd` is checked again on the claims below, because a parameter in a URL the user can
        # edit is a suggestion. This is the sign-in RESTRICTION only. Auto-join domains are not
        # sent here: hinting `liveutah.com` would hide every other Google account, including
        # people who already have one.
        **({"hd": allowed_domains[0]} if allowed_domains and len(allowed_domains) == 1 else {}),
        # Always show the chooser: a shared machine that silently reuses the last Google session
        # is how one agent ends up signed in as another.
        "prompt": "select_account",
    }
    return f"{AUTHORIZE_URL}?{urlencode(params)}"


async def exchange_code(client_id: str, client_secret: str, code: str, redirect_uri: str) -> dict:
    async with httpx.AsyncClient(timeout=30) as c:
        r = await c.post(TOKEN_URL, data={
            "grant_type": "authorization_code",
            "code": code,
            "client_id": client_id,
            "client_secret": client_secret,
            "redirect_uri": redirect_uri,
        }, headers={"Accept": "application/json"})
    if r.status_code >= 400:
        # Google's body names the actual fault (redirect_uri_mismatch, invalid_client). Kept for
        # the log because "sign-in failed" is unactionable for whoever set the app up.
        raise GoogleAuthError(f"token exchange failed: {r.status_code} {r.text[:300]}")
    return r.json()


def read_id_token(id_token: str, client_id: str) -> dict:
    """The verified claims of an ID token THIS SERVER just received from Google's token endpoint.

    The signature is not re-checked, and that is a decision rather than an omission. Provenance
    here comes from TLS: we posted our own client secret to oauth2.googleapis.com and read the
    token off that authenticated response, so a forged token would require forging Google's
    certificate -- at which point checking a signature against keys fetched over the same TLS
    proves nothing. Google documents this exact case as not needing local verification.

    The condition that makes it safe is narrow: the token must have come from our own
    `exchange_code` call. An ID token that arrived any other way -- posted by a browser, passed
    in a query string -- has no such provenance and must never reach this function. There is
    deliberately no endpoint that accepts one.

    Everything that does NOT follow from transport is still checked here, because TLS says the
    token is Google's and says nothing about who it is for.
    """
    try:
        claims = jwt.get_unverified_claims(id_token)
    except Exception as exc:                                    # noqa: BLE001
        raise GoogleAuthError(f"unreadable id_token: {exc}") from exc

    if claims.get("aud") != client_id:
        # Without this, a token minted for a DIFFERENT Google app would be accepted -- the
        # classic confused-deputy in OAuth sign-in.
        raise GoogleAuthError("id_token audience is not Axcion's client id")
    if claims.get("iss") not in ISSUERS:
        raise GoogleAuthError(f"unexpected issuer {claims.get('iss')!r}")
    exp = claims.get("exp")
    if not exp or dt.datetime.now(dt.timezone.utc).timestamp() > float(exp):
        raise GoogleAuthError("id_token has expired")
    if not claims.get("email"):
        raise GoogleAuthError("id_token carries no email")
    # An unverified address is one somebody typed, not one they proved they hold. Matching on it
    # would let a Google account claim any invited address.
    if claims.get("email_verified") not in (True, "true"):
        raise GoogleAuthError("google has not verified that address")
    return claims


def domain_allowed(claims: dict, allowed_domains: list[str]) -> bool:
    """Whether these claims satisfy the workspace's domain restriction.

    Empty list means no restriction. `hd` is preferred where Google supplies it (it is the
    Workspace domain Google itself asserts); otherwise the address's own domain is used, which
    is what a workspace using ordinary gmail accounts will have.
    """
    if not allowed_domains:
        return True
    wanted = {d.strip().lower().lstrip("@") for d in allowed_domains if d and d.strip()}
    if not wanted:
        return True
    hd = (claims.get("hd") or "").strip().lower()
    email_domain = (claims.get("email") or "").rsplit("@", 1)[-1].strip().lower()
    return hd in wanted or email_domain in wanted


# ── what a workspace decides ──────────────────────────────────────────────────────────────
# The portal's integration row for this provider holds a WORKSPACE's choices -- whether the button
# is offered, and which domains may use it. The app's credentials are not on it: they belong to the
# deployment, not to any one customer.
PROVIDER_KEY = "google_workspace"


def platform_configured() -> bool:
    """Whether this deployment has Axcion's Google app configured at all. Both halves, or neither:
    an id without its secret gets as far as Google's consent screen and fails on the way back."""
    return bool((settings.GOOGLE_CLIENT_ID or "").strip()
                and (settings.GOOGLE_CLIENT_SECRET or "").strip())


def workspace_choices(row) -> dict:
    """What a workspace has chosen, with the defaults for one that has chosen nothing.

    ON UNLESS TURNED OFF. The point of one shared app is that a workspace has nothing to set up,
    and the button only ever lets in somebody who was invited -- so offering it by default costs
    nothing, and waiting for an admin to find a toggle would leave every team on passwords.
    """
    cfg = (row.config if row is not None else None) or {}
    domains = cfg.get("allowed_domains") or []
    return {
        "enabled": bool(cfg.get("enabled", True)),
        "allowed_domains": [str(d) for d in domains if str(d).strip()],
        # Off unless this workspace saved it. A missing key is the state every workspace was
        # in before auto-join existed, and it has to stay that way.
        "auto_join": auto_join_settings(cfg),
    }


async def workspace_config(s, tenant_id) -> dict | None:
    """Everything sign-in needs for this workspace, or None when the deployment cannot offer it.

    Carries the app's SECRET, so callers must not hand the result to a serializer. The two
    public-facing readers (`/auth/google/config` and the console) each pick their own fields.
    """
    from sqlalchemy import select

    from ..models import IntranetIntegration

    if not platform_configured():
        return None
    row = (await s.execute(select(IntranetIntegration).where(
        IntranetIntegration.tenant_id == tenant_id,
        IntranetIntegration.provider_key == PROVIDER_KEY))).scalar_one_or_none()
    return {
        "client_id": settings.GOOGLE_CLIENT_ID.strip(),
        "client_secret": settings.GOOGLE_CLIENT_SECRET.strip(),
        **workspace_choices(row),
    }


def _flag(value, default: bool = False) -> bool:
    """A stored boolean. Anything that is not a real boolean keeps the default.

    `bool("false")` is True, and a hand-edited config must not turn a rule on by accident.
    """
    return value if isinstance(value, bool) else default


def listed_domains(raw) -> list[str]:
    """Domains worth comparing, in order, skipping anything that is not a host."""
    if not isinstance(raw, list):
        return []
    out: list[str] = []
    for item in raw:
        d = str(item or "").strip().lower().lstrip("@")
        if d and _DOMAIN_RE.fullmatch(d) and d not in out:
            out.append(d)
    return out


def normalize_domains(raw) -> tuple[list[str], str | None]:
    """The domains a console save asked for, or the reason the list cannot be stored.

    An empty list is valid: it means "no restriction" for allowed domains, and "nothing to
    join on" for auto-join. A wildcard, an address, or a URL is not a domain.
    """
    if raw is None:
        return [], None
    if not isinstance(raw, list):
        return [], "Expected a list of domains."
    out: list[str] = []
    for item in raw:
        d = str(item or "").strip().lower().lstrip("@")
        if not d:
            continue
        if not _DOMAIN_RE.fullmatch(d):
            return [], f"{d!r} is not a domain name."
        if d not in out:
            out.append(d)
    return out, None


def email_domain(email: str) -> str | None:
    """The host after the one `@`, lowercased.

    Exact host. `a@liveutah.com` is `liveutah.com`. `a@mail.liveutah.com` is
    `mail.liveutah.com`, which does not match a list that says `liveutah.com`.
    Two `@`s, a missing host, or a host that is not a domain is no domain at all.
    """
    e = (email or "").strip().lower()
    at = e.find("@")
    if at <= 0 or at != e.rfind("@") or at == len(e) - 1:
        return None
    domain = e[at + 1:]
    if not _DOMAIN_RE.fullmatch(domain):
        return None
    return domain


def auto_join_settings(cfg: dict | None) -> dict:
    """The auto-join choice, with the defaults for a workspace that has never set it."""
    raw = cfg.get("auto_join") if isinstance(cfg, dict) else None
    raw = raw if isinstance(raw, dict) else {}
    role_id = str(raw.get("role_id") or "").strip() or None
    return {
        "enabled": _flag(raw.get("enabled"), False),
        "domains": listed_domains(raw.get("domains") or []),
        "role_id": role_id,
        "require_hd": _flag(raw.get("require_hd"), False),
    }


def hd_note(claims: dict, domain: str) -> str:
    """Whether Google's Workspace domain matches the address. Logged, not a gate by itself."""
    hd = (claims.get("hd") or "").strip().lower()
    if not hd:
        return "none"
    return "match" if hd == domain else "other"


def auto_join_domain(claims: dict, settings: dict) -> tuple[str | None, str]:
    """The domain this address may join on, and why it may not.

    `ok` carries the domain. `off`, `unverified` and `domain` mean this sign-in is not an
    auto-join at all. `hd` means the address matched but the workspace asked for a Workspace
    account and Google did not assert that host.
    """
    if not settings.get("enabled"):
        return None, "off"
    if claims.get("email_verified") not in (True, "true"):
        return None, "unverified"
    domain = email_domain(claims.get("email") or "")
    if domain is None or domain not in set(settings.get("domains") or []):
        return None, "domain"
    if settings.get("require_hd") and hd_note(claims, domain) != "match":
        return domain, "hd"
    return domain, "ok"


async def acceptable_join_role(s: AsyncSession, tenant_id, role_id):
    """The role new people may receive, or None when it is missing, leadership, or admin.

    Leadership is the roster's own flag (`is_leadership`): Team Leader and Ops / Admin in
    Utah Life, Owner and Manager in a bootstrapped workspace. Admin is `console_access` at
    Full, which is the only level that opens the console. JV Partner is neither, so it is
    not rejected here; it is also not the default. The caller names the role.
    """
    from ..models import IntranetCapability, IntranetPermission, IntranetRole

    if not role_id:
        return None
    try:
        role_uuid = uuid.UUID(str(role_id))
    except (TypeError, ValueError):
        return None
    role = (await s.execute(select(IntranetRole).where(
        IntranetRole.tenant_id == tenant_id,
        IntranetRole.id == role_uuid,
    ))).scalar_one_or_none()
    if role is None or role.is_leadership:
        return None
    level = (await s.execute(
        select(IntranetPermission.level)
        .join(IntranetCapability, IntranetCapability.id == IntranetPermission.capability_id)
        .where(
            IntranetPermission.tenant_id == tenant_id,
            IntranetPermission.role_id == role.id,
            IntranetCapability.tenant_id == tenant_id,
            IntranetCapability.key == "console_access",
        )
    )).scalar_one_or_none()
    if level == "Full":
        return None
    return role


async def join_role_choices(s: AsyncSession, tenant_id) -> list[dict]:
    """Roles the console may offer for auto-join, in roster order."""
    from ..models import IntranetCapability, IntranetPermission, IntranetRole

    roles = (await s.execute(select(IntranetRole).where(
        IntranetRole.tenant_id == tenant_id,
    ).order_by(IntranetRole.sort, IntranetRole.name))).scalars().all()
    full = set((await s.execute(
        select(IntranetPermission.role_id)
        .join(IntranetCapability, IntranetCapability.id == IntranetPermission.capability_id)
        .where(
            IntranetPermission.tenant_id == tenant_id,
            IntranetCapability.tenant_id == tenant_id,
            IntranetCapability.key == "console_access",
            IntranetPermission.level == "Full",
        )
    )).scalars().all())
    return [
        {"id": str(role.id), "key": role.key, "name": role.name}
        for role in roles
        if not role.is_leadership and role.id not in full
    ]


@dataclass(frozen=True)
class ProvisionResult:
    """What auto-join did for an address the callback could not find.

    `applicable` is false when this sign-in is not an auto-join (the feature is off, or the
    address is a different domain). The caller then does exactly what it did before.

    When `user` is set, sign that person in. `created` is true only for the request that
    inserted the row. A concurrent first login finds that row and does not change it.

    When applicable and `user` is None, `redirect` is the code the browser is sent and
    `detail` is the reason written to the audit.
    """
    applicable: bool
    user: object | None = None
    created: bool = False
    redirect: str = "no_account"
    detail: str = "no_account"
    role_key: str | None = None
    hd: str | None = None


def _may_sign_in(user) -> bool:
    return user is not None and user.status != "disabled" and not user.invite_held


async def provision_auto_join(s: AsyncSession, tenant, settings: dict, claims: dict,
                              email: str) -> ProvisionResult:
    """Create this workspace's account for a verified address, or find the one a race made.

    Never updates a row that already existed: a disabled account stays disabled, a held
    invite stays held, a removed roster entry stays removed, and an account that is already
    active is signed in by the caller without a new role. Two first logins at once insert
    one user and one member; the unique (tenant, email) constraints decide, and the loser
    signs in as the winner.
    """
    from .. import plans
    from ..models import IntranetMember, User
    from .audit import audit

    domain, why = auto_join_domain(claims, settings)
    if why in ("off", "unverified", "domain"):
        return ProvisionResult(applicable=False)
    note = hd_note(claims, domain or "")
    if why == "hd":
        return ProvisionResult(applicable=True, redirect="no_account", detail="hd", hd=note)

    existing = (await s.execute(select(User).where(
        User.tenant_id == tenant.id, User.email == email))).scalar_one_or_none()
    if existing is not None:
        if _may_sign_in(existing):
            return ProvisionResult(applicable=True, user=existing, created=False, hd=note)
        detail = "disabled" if existing.status == "disabled" else "held"
        return ProvisionResult(applicable=True, redirect="no_account", detail=detail, hd=note)

    member = (await s.execute(select(IntranetMember).where(
        IntranetMember.tenant_id == tenant.id,
        IntranetMember.email == email,
    ))).scalar_one_or_none()
    if member is not None:
        # A roster entry without an account is somebody an admin already added. Joining
        # would give them a second seat, or put a removed person back. Leave the row alone.
        return ProvisionResult(applicable=True, redirect="no_account", detail="roster", hd=note)

    role = await acceptable_join_role(s, tenant.id, settings.get("role_id"))
    if role is None:
        return ProvisionResult(applicable=True, redirect="no_account", detail="role", hd=note)

    have = (await s.execute(select(func.count()).select_from(User).where(
        User.tenant_id == tenant.id, User.status != "disabled"))).scalar_one()
    if plans.over_limit(tenant, "max_users", int(have)):
        return ProvisionResult(applicable=True, redirect="seats", detail="seats", hd=note)

    local = email.split("@", 1)[0]
    name = (str(claims.get("name") or "").strip() or local)[:200]
    now = dt.datetime.now(dt.timezone.utc)
    try:
        async with s.begin_nested():
            account = User(
                tenant_id=tenant.id, email=email, name=name, password_hash=None,
                role="member", status="active", tab_access=[], token_version=0,
                invite_held=False,
            )
            s.add(account)
            await s.flush()
            s.add(IntranetMember(
                tenant_id=tenant.id, user_id=account.id, role_id=role.id,
                full_name=name, email=email, auth_source="SSO", status="Active",
                activated_at=now,
            ))
            await s.flush()
            audit(s, tenant.id, account.id, "user.auto_provisioned", "user", account.id,
                  {"via": "google", "role_key": role.key, "hd": note, "email": email[:160]},
                  category="People", summary=f"{name} joined from Google",
                  actor_label=name)
    except IntegrityError:
        winner = (await s.execute(select(User).where(
            User.tenant_id == tenant.id, User.email == email))).scalar_one_or_none()
        if _may_sign_in(winner):
            return ProvisionResult(applicable=True, user=winner, created=False, hd=note,
                                   role_key=role.key)
        return ProvisionResult(applicable=True, redirect="no_account", detail="conflict",
                               hd=note)
    return ProvisionResult(applicable=True, user=account, created=True, hd=note,
                           role_key=role.key)
