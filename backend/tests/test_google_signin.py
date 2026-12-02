"""Google sign-in: one Axcion app for every workspace.

By default a verified Google address is not an invitation. Auto-join is the exception, and
only for a workspace that turned it on and named the exact email domain. Every other address,
and every workspace that has not turned it on, still matches an existing account or refuses.

ONE APP, NOTHING FOR A WORKSPACE TO SET UP. The client id and secret are Axcion's and live in the
deployment's settings, so a workspace is offered Google the moment the app exists. What a
workspace still decides is whether to keep it on, which domains may use it, and whether a
verified address on a named domain may join -- and turning it off must close the door, not
merely hide the button.
"""
import datetime as dt
import uuid

import pytest
from httpx import AsyncClient, ASGITransport
from jose import jwt
from sqlalchemy import select

from app.config import settings
from app.db import SessionLocal
from app.main import app
from app.models import (
    AuditLog, Domain, IntranetCapability, IntranetIntegration, IntranetMember,
    IntranetPermission, IntranetRole, Tenant, User,
)
from app.security import make_capability, read_token
from app.seed import seed
from app.services import google_auth

TRANSPORT = ASGITransport(app=app)
CLIENT_ID = "1234.apps.googleusercontent.com"
CLIENT_SECRET = "axcion-app-secret"


@pytest.fixture(scope="module", autouse=True)
async def _seeded():
    await seed()


@pytest.fixture(autouse=True)
def _platform_app(monkeypatch):
    """Axcion's Google app, configured on the deployment the way production has it."""
    monkeypatch.setattr(settings, "GOOGLE_CLIENT_ID", CLIENT_ID)
    monkeypatch.setattr(settings, "GOOGLE_CLIENT_SECRET", CLIENT_SECRET)


def _client():
    return AsyncClient(transport=TRANSPORT, base_url="http://testserver")


def _id_token(**over) -> str:
    claims = {"iss": "https://accounts.google.com", "aud": CLIENT_ID,
              "email": "agent@utahlife.com", "email_verified": True, "name": "A Agent",
              "exp": int((dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=1)).timestamp())}
    claims.update(over)
    # Signed with a throwaway key on purpose: read_id_token does not check the signature, and
    # its docstring explains why (provenance is TLS from Google's own token endpoint). If that
    # ever changes, this starts failing and the reasoning gets revisited rather than bypassed.
    return jwt.encode(claims, "irrelevant", algorithm="HS256")


async def _tenant_id() -> uuid.UUID:
    async with SessionLocal() as s:
        return (await s.execute(select(Tenant.id).where(Tenant.slug == "springb"))).scalar_one()


async def _choose(*, enabled=None, domains=None, nothing=False) -> uuid.UUID:
    """Record a workspace's choices -- or, with `nothing`, remove its row so it has made none."""
    tid = await _tenant_id()
    async with SessionLocal() as s:
        row = (await s.execute(select(IntranetIntegration).where(
            IntranetIntegration.tenant_id == tid,
            IntranetIntegration.provider_key == google_auth.PROVIDER_KEY))).scalar_one_or_none()
        if nothing:
            if row is not None:
                await s.delete(row)
            await s.commit()
            return tid
        if row is None:
            row = IntranetIntegration(tenant_id=tid, provider_key=google_auth.PROVIDER_KEY,
                                      display_name="Google Workspace", role_label="Sign-in",
                                      status="Not Connected", config={})
            s.add(row)
        config = {}
        if enabled is not None:
            config["enabled"] = enabled
        if domains is not None:
            config["allowed_domains"] = domains
        row.config = config
        await s.commit()
    return tid


# -- the claim checks, which is where a forged or misdirected token is caught ---------------
def test_an_id_token_for_a_different_google_app_is_refused():
    """The confused-deputy case: a token Google really did mint, for somebody else's client."""
    with pytest.raises(google_auth.GoogleAuthError, match="audience"):
        google_auth.read_id_token(_id_token(aud="someone-elses-client"), CLIENT_ID)


def test_an_unverified_address_is_refused():
    """An unverified address is one somebody typed, not one they proved they hold -- accepting
    it would let any Google account claim any invited address."""
    with pytest.raises(google_auth.GoogleAuthError, match="verified"):
        google_auth.read_id_token(_id_token(email_verified=False), CLIENT_ID)


def test_a_stale_or_foreign_token_is_refused():
    past = int((dt.datetime.now(dt.timezone.utc) - dt.timedelta(minutes=1)).timestamp())
    with pytest.raises(google_auth.GoogleAuthError, match="expired"):
        google_auth.read_id_token(_id_token(exp=past), CLIENT_ID)
    with pytest.raises(google_auth.GoogleAuthError, match="issuer"):
        google_auth.read_id_token(_id_token(iss="https://evil.example"), CLIENT_ID)


def test_the_domain_restriction_prefers_googles_own_assertion():
    allowed = ["utahlife.com"]
    assert google_auth.domain_allowed({"email": "a@utahlife.com"}, allowed)
    assert google_auth.domain_allowed({"email": "a@x.com", "hd": "utahlife.com"}, allowed)
    assert not google_auth.domain_allowed({"email": "a@utahlife.com.evil.com"}, allowed)
    assert not google_auth.domain_allowed({"email": "a@x.com"}, allowed)
    # No list means no restriction, which is what a team on ordinary gmail accounts has.
    assert google_auth.domain_allowed({"email": "a@anything.com"}, [])


# -- the state token, and the trap QuickBooks fell into ------------------------------------
async def test_the_oauth_state_is_not_usable_as_a_session_token():
    """This string goes to Google, sits in their logs and comes back in a URL, so it must not be
    a credential here.

    Asserted against the API rather than against read_token: read_token is a bare jwt.decode and
    happily decodes a capability, which is exactly how the QuickBooks state stayed a working
    session token for so long. The guard that matters is in current_user -- see
    test_auth_hardening.test_an_oauth_state_cannot_be_used_as_a_session_token."""
    tid = await _tenant_id()
    state = make_capability("google_signin", minutes=15, tid=str(tid))
    assert read_token(state)["cap"] == "google_signin", "decodes -- which is the point"
    async with _client() as c:
        r = await c.get("/api/v1/me", headers={"Authorization": f"Bearer {state}"})
    assert r.status_code == 401


# -- who is offered the button -------------------------------------------------------------
async def test_a_workspace_that_chose_nothing_is_offered_google_once_the_app_exists():
    """The point of one shared app: there is nothing for a workspace to set up first."""
    await _choose(nothing=True)
    async with _client() as c:
        assert (await c.get("/api/v1/auth/google/config")).json() == {"enabled": True}


async def test_without_axcions_app_nobody_is_offered_the_button(monkeypatch):
    """Half an app is no app: an id without its secret would get as far as Google's consent screen
    and fail on the way back, so a workspace that wants Google still gets no button."""
    await _choose(enabled=True)
    monkeypatch.setattr(settings, "GOOGLE_CLIENT_SECRET", "")
    async with _client() as c:
        assert (await c.get("/api/v1/auth/google/config")).json() == {"enabled": False}
        assert (await c.get("/api/v1/auth/google/start")).status_code == 404


async def test_a_workspace_that_turned_google_off_offers_no_button():
    await _choose(enabled=False)
    async with _client() as c:
        r = await c.get("/api/v1/auth/google/config")
        assert r.status_code == 200 and r.json() == {"enabled": False}
        # And starting the flow is not merely hidden in the UI -- it is refused.
        assert (await c.get("/api/v1/auth/google/start")).status_code == 404


async def test_start_hands_back_googles_url_carrying_axcions_client_id():
    await _choose(domains=["utahlife.com"])
    async with _client() as c:
        assert (await c.get("/api/v1/auth/google/config")).json() == {"enabled": True}
        r = await c.get("/api/v1/auth/google/start")
    assert r.status_code == 200
    url = r.json()["url"]
    assert url.startswith("https://accounts.google.com/o/oauth2/v2/auth?")
    assert CLIENT_ID in url and "prompt=select_account" in url


# -- the callback --------------------------------------------------------------------------
async def _callback(monkeypatch, *, email, tid):
    async def fake_exchange(client_id, client_secret, code, redirect_uri):
        assert (client_id, client_secret) == (CLIENT_ID, CLIENT_SECRET), \
            "the code must be exchanged with Axcion's own app"
        return {"id_token": _id_token(email=email)}
    monkeypatch.setattr(google_auth, "exchange_code", fake_exchange)
    state = make_capability("google_signin", minutes=15, tid=str(tid))
    async with _client() as c:
        return await c.get(f"/api/v1/auth/google/callback?code=x&state={state}",
                           follow_redirects=False)


async def test_a_verified_google_account_with_no_invitation_is_refused(monkeypatch):
    """The property that matters most: sign-in matches, it never provisions."""
    tid = await _choose(domains=["utahlife.com"])
    r = await _callback(monkeypatch, email="stranger@utahlife.com", tid=tid)
    assert r.status_code in (302, 307)
    assert "google_error=no_account" in r.headers["location"]
    async with SessionLocal() as s:
        assert (await s.execute(select(User).where(
            User.tenant_id == tid,
            User.email == "stranger@utahlife.com"))).scalar_one_or_none() is None, \
            "sign-in created a user"


async def test_an_address_outside_the_allowed_domains_is_refused(monkeypatch):
    tid = await _choose(domains=["utahlife.com"])
    async with SessionLocal() as s:
        s.add(User(tenant_id=tid, email="outsider@elsewhere.com", name="O",
                   password_hash=None, role="member", status="active", token_version=0))
        await s.commit()
    r = await _callback(monkeypatch, email="outsider@elsewhere.com", tid=tid)
    assert "google_error=domain" in r.headers["location"]


async def test_turning_google_off_closes_the_callback_too(monkeypatch):
    """A state minted while sign-in was on must not complete after an admin turned it off."""
    tid = await _choose(enabled=False)
    async with SessionLocal() as s:
        s.add(User(tenant_id=tid, email="late@utahlife.com", name="L", password_hash=None,
                   role="member", status="active", token_version=0))
        await s.commit()
    r = await _callback(monkeypatch, email="late@utahlife.com", tid=tid)
    assert "google_error=unavailable" in r.headers["location"]


async def test_an_invited_member_is_signed_in_and_their_invite_burned(monkeypatch):
    """Proving control of the invited address IS accepting the invite -- and the emailed link
    must not survive it, or it could be replayed later."""
    tid = await _choose(domains=["utahlife.com"])
    async with SessionLocal() as s:
        s.add(User(tenant_id=tid, email="invited@utahlife.com", name="", password_hash=None,
                   role="member", status="invited", token_version=0,
                   action_token_hash="deadbeef", action_token_purpose="invite",
                   action_token_expires=dt.datetime.now(dt.timezone.utc) + dt.timedelta(days=7)))
        await s.commit()
    r = await _callback(monkeypatch, email="invited@utahlife.com", tid=tid)
    assert "#google_token=" in r.headers["location"], r.headers["location"]
    async with SessionLocal() as s:
        u = (await s.execute(select(User).where(
            User.tenant_id == tid, User.email == "invited@utahlife.com"))).scalar_one()
        assert u.status == "active"
        assert u.action_token_hash is None, "the emailed invite link is still live"
        assert u.name == "A Agent", "the name Google supplied was not taken"


async def test_a_disabled_account_cannot_come_back_in_through_google(monkeypatch):
    tid = await _choose(domains=["utahlife.com"])
    async with SessionLocal() as s:
        s.add(User(tenant_id=tid, email="gone@utahlife.com", name="G", password_hash=None,
                   role="member", status="disabled", token_version=1))
        await s.commit()
    r = await _callback(monkeypatch, email="gone@utahlife.com", tid=tid)
    assert "google_error=no_account" in r.headers["location"]


async def test_the_session_comes_back_in_the_fragment_not_the_query(monkeypatch):
    """A query string lands in access logs and Referer headers; a fragment is never sent to a
    server at all."""
    tid = await _choose(domains=["utahlife.com"])
    async with SessionLocal() as s:
        s.add(User(tenant_id=tid, email="ok@utahlife.com", name="OK", password_hash=None,
                   role="member", status="active", token_version=0))
        await s.commit()
    r = await _callback(monkeypatch, email="ok@utahlife.com", tid=tid)
    location = r.headers["location"]
    assert "#google_token=" in location
    assert "?google_token=" not in location and "&google_token=" not in location


async def test_an_account_whose_invite_is_held_is_refused(monkeypatch):
    """Added to the roster, not invited yet (console People & Roster). Signing in with Google
    would be how they found out, so until an admin sends the invite it is as if there were no
    account -- the same refusal, and nothing created or activated."""
    tid = await _choose(domains=["utahlife.com"])
    async with SessionLocal() as s:
        s.add(User(tenant_id=tid, email="held@utahlife.com", name="Held", password_hash=None,
                   role="member", status="invited", token_version=0, invite_held=True))
        await s.commit()
    r = await _callback(monkeypatch, email="held@utahlife.com", tid=tid)
    assert "google_error=no_account" in r.headers["location"], r.headers["location"]
    async with SessionLocal() as s:
        u = (await s.execute(select(User).where(
            User.tenant_id == tid, User.email == "held@utahlife.com"))).scalar_one()
    assert u.status == "invited" and u.invite_held is True


# -- where a round trip comes back to -------------------------------------------------------
#
# The admin console got its own "Continue with Google", and the callback always returned to the
# dashboard root -- so an admin who signed in from /console landed somewhere else. The surface
# travels in the state capability, and the whole point of these is that it travels as a KEY.
#
# AN AUTH CALLBACK THAT REDIRECTS WHEREVER IT IS TOLD IS AN OPEN REDIRECT, and this one carries a
# session in its fragment: a crafted `app` that reached the Location header would hand somebody's
# token to another origin. The server owns the mapping, so there is nothing to craft.

async def _callback_from(monkeypatch, *, email, tid, state):
    async def fake_exchange(client_id, client_secret, code, redirect_uri):
        return {"id_token": _id_token(email=email)}
    monkeypatch.setattr(google_auth, "exchange_code", fake_exchange)
    async with _client() as c:
        return await c.get(f"/api/v1/auth/google/callback?code=x&state={state}",
                           follow_redirects=False)


@pytest.mark.parametrize("bad", [
    "https://evil.example/steal",
    "//evil.example",
    "/console/../../etc",
    "javascript:alert(1)",
    "dashboard",
])
async def test_the_return_surface_cannot_be_an_address(bad):
    """`app` is a key into a table the server owns, so nothing here is even a candidate."""
    await _choose(domains=["utahlife.com"])
    async with _client() as c:
        r = await c.get("/api/v1/auth/google/start", params={"app": bad})
    assert r.status_code == 422, f"{bad!r} was accepted as a return surface"


async def test_signing_in_from_the_console_comes_back_to_the_console(monkeypatch):
    tid = await _choose(domains=["utahlife.com"])
    async with SessionLocal() as s:
        s.add(User(tenant_id=tid, email="admin@utahlife.com", name="Admin", role="admin",
                   status="active", tab_access=[], token_version=0))
        await s.commit()

    state = make_capability("google_signin", minutes=15, tid=str(tid), app="console")
    r = await _callback_from(monkeypatch, email="admin@utahlife.com", tid=tid, state=state)

    assert r.status_code in (302, 307)
    where = r.headers["location"]
    assert "/console/#google_token=" in where, where
    # Still a fragment, and still a real session: the surface must not have changed either.
    assert read_token(where.split("#google_token=")[1])["sub"]


async def test_a_state_from_before_this_existed_still_lands_on_the_dashboard(monkeypatch):
    """Minted without `app`, because it was issued by the previous deploy. It must not 500, and
    it must not land nowhere -- the dashboard is the surface every account can open."""
    tid = await _choose(domains=["utahlife.com"])
    async with SessionLocal() as s:
        s.add(User(tenant_id=tid, email="old@utahlife.com", name="Old", role="admin",
                   status="active", tab_access=[], token_version=0))
        await s.commit()

    state = make_capability("google_signin", minutes=15, tid=str(tid))     # no app claim
    r = await _callback_from(monkeypatch, email="old@utahlife.com", tid=tid, state=state)

    where = r.headers["location"]
    assert "/#google_token=" in where and "/console/" not in where, where


async def test_a_failure_from_the_console_is_shown_on_the_console(monkeypatch):
    """Sending somebody to a screen that cannot show the error is how a refusal reads as a crash."""
    tid = await _choose(domains=["utahlife.com"])
    state = make_capability("google_signin", minutes=15, tid=str(tid), app="console")
    r = await _callback_from(monkeypatch, email="stranger@utahlife.com", tid=tid, state=state)

    where = r.headers["location"]
    assert "/console/?google_error=no_account" in where, where


# ── auto-join: a verified address at a named domain, and nobody else ─────────────────────
#
# Off unless the workspace saved it. The domain is the address's own host, exactly.
# `hd` is not required unless the workspace asks. An account that already exists is
# signed in and not rewritten. A disabled one stays disabled.


def test_the_domain_match_is_the_host_exactly():
    settings_on = {"enabled": True, "domains": ["liveutah.com"], "require_hd": False, "role_id": None}
    verified = {"email": "A@LiveUtah.com", "email_verified": True}
    assert google_auth.email_domain("A@LiveUtah.com") == "liveutah.com"
    assert google_auth.email_domain("a@mail.liveutah.com") == "mail.liveutah.com"
    assert google_auth.email_domain("a@liveutah.com.evil.com") == "liveutah.com.evil.com"
    assert google_auth.email_domain("a@notliveutah.com") == "notliveutah.com"
    assert google_auth.email_domain("a@@liveutah.com") is None
    assert google_auth.auto_join_domain(verified, settings_on) == ("liveutah.com", "ok")
    assert google_auth.auto_join_domain(
        {**verified, "email": "a@mail.liveutah.com"}, settings_on)[1] == "domain"
    assert google_auth.auto_join_domain({**verified, "email_verified": False}, settings_on)[1] == "unverified"
    asked = {**settings_on, "require_hd": True}
    assert google_auth.auto_join_domain(verified, asked)[1] == "hd"
    assert google_auth.auto_join_domain({**verified, "hd": "liveutah.com"}, asked) == ("liveutah.com", "ok")
    assert google_auth.auto_join_domain({**verified, "hd": "gmail.com"}, asked)[1] == "hd"
    assert google_auth.auto_join_domain(verified, {**settings_on, "enabled": False})[1] == "off"


async def _join_tenant(slug, *, plan="portfolio", domains=("liveutah.com",), require_hd=False,
                       leadership=False, console=None):
    """A workspace with auto-join on, and one agent role to put new people in."""
    async with SessionLocal() as s:
        tenant = Tenant(slug=slug, name=slug, status="active", plan=plan)
        s.add(tenant)
        await s.flush()
        s.add(Domain(tenant_id=tenant.id, hostname=f"{slug}.test", is_primary=True))
        role = IntranetRole(tenant_id=tenant.id, key="buyer_agent", name="Buyer Agent",
                            sort=1, is_leadership=leadership)
        s.add(role)
        await s.flush()
        if console is not None:
            cap = IntranetCapability(tenant_id=tenant.id, key="console_access", name="Console",
                                     description="", sort=1)
            s.add(cap)
            await s.flush()
            s.add(IntranetPermission(tenant_id=tenant.id, capability_id=cap.id, role_id=role.id,
                                     level=console))
        s.add(IntranetIntegration(
            tenant_id=tenant.id, provider_key=google_auth.PROVIDER_KEY,
            display_name="Google Workspace", role_label="Sign-in", status="Connected",
            config={"enabled": True, "auto_join": {
                "enabled": True, "domains": list(domains), "role_id": str(role.id),
                "require_hd": require_hd,
            }}))
        await s.commit()
        return tenant.id, role.id


async def _users(tid, email):
    async with SessionLocal() as s:
        rows = (await s.execute(select(User).where(
            User.tenant_id == tid, User.email == email))).scalars().all()
        members = (await s.execute(select(IntranetMember).where(
            IntranetMember.tenant_id == tid, IntranetMember.email == email))).scalars().all()
        return rows, members


async def _callback_claims(monkeypatch, *, tid, **claims):
    async def fake_exchange(client_id, client_secret, code, redirect_uri):
        return {"id_token": _id_token(**claims)}
    monkeypatch.setattr(google_auth, "exchange_code", fake_exchange)
    state = make_capability("google_signin", minutes=15, tid=str(tid))
    async with _client() as c:
        return await c.get(f"/api/v1/auth/google/callback?code=x&state={state}",
                           follow_redirects=False)


async def test_a_verified_address_at_the_domain_is_created_once_and_signed_in(monkeypatch):
    tid, role_id = await _join_tenant("join-once")
    email = "casey.agent@liveutah.com"
    first = await _callback_claims(monkeypatch, tid=tid, email="Casey.Agent@LiveUtah.com",
                                   name="Casey Agent")
    assert "#google_token=" in first.headers["location"], first.headers["location"]
    second = await _callback_claims(monkeypatch, tid=tid, email=email, name="Someone Else")
    assert "#google_token=" in second.headers["location"]

    users, members = await _users(tid, email)
    assert len(users) == 1 and len(members) == 1
    user, member = users[0], members[0]
    assert user.status == "active" and user.role == "member"
    assert user.invite_held is False and user.password_hash is None
    assert user.tab_access == []
    assert user.name == "Casey Agent"
    assert member.role_id == role_id and member.status == "Active"
    assert member.auth_source == "SSO" and member.user_id == user.id
    assert member.agent_email is None and member.agent_links is None
    from app.services.member_identity import addresses
    assert addresses(member) == [email]
    async with SessionLocal() as s:
        role = await s.get(IntranetRole, role_id)
        audits = (await s.execute(select(AuditLog).where(
            AuditLog.tenant_id == tid, AuditLog.action == "user.auto_provisioned"))).scalars().all()
    assert role.key == "buyer_agent" and role.is_leadership is False
    assert len(audits) == 1


async def test_the_wrong_domain_a_subdomain_and_an_unverified_address_are_refused(monkeypatch):
    tid, _ = await _join_tenant("join-refuse")
    for claims in (
        {"email": "a@gmail.com"},
        {"email": "a@mail.liveutah.com"},
        {"email": "a@liveutah.com.evil.com"},
        {"email": "a@notliveutah.com"},
        {"email": "a@liveutah.com", "email_verified": False},
    ):
        r = await _callback_claims(monkeypatch, tid=tid, **claims)
        assert "google_error=" in r.headers["location"], claims
        assert "google_token=" not in r.headers["location"]
        email = claims["email"].lower()
        users, members = await _users(tid, email)
        assert users == [] and members == [], claims


async def test_require_hd_refuses_a_missing_or_different_workspace_domain(monkeypatch):
    tid, _ = await _join_tenant("join-hd", require_hd=True)
    missing = await _callback_claims(monkeypatch, tid=tid, email="a@liveutah.com")
    other = await _callback_claims(monkeypatch, tid=tid, email="b@liveutah.com", hd="gmail.com")
    assert "google_error=no_account" in missing.headers["location"]
    assert "google_error=no_account" in other.headers["location"]
    assert (await _users(tid, "a@liveutah.com"))[0] == []
    assert (await _users(tid, "b@liveutah.com"))[0] == []
    ok = await _callback_claims(monkeypatch, tid=tid, email="c@liveutah.com", hd="liveutah.com")
    assert "#google_token=" in ok.headers["location"]
    users, _ = await _users(tid, "c@liveutah.com")
    assert len(users) == 1


async def test_a_disabled_account_and_a_removed_roster_entry_are_left_alone(monkeypatch):
    tid, role_id = await _join_tenant("join-existing")
    async with SessionLocal() as s:
        other = IntranetRole(tenant_id=tid, key="listing_agent", name="Listing Agent",
                             sort=2, is_leadership=False)
        s.add(other)
        await s.flush()
        kept = User(tenant_id=tid, email="kept@liveutah.com", name="Kept", password_hash=None,
                    role="member", status="active", tab_access=["books"], token_version=3)
        s.add(kept)
        await s.flush()
        s.add(IntranetMember(tenant_id=tid, user_id=kept.id, role_id=other.id,
                             full_name="Kept", email="kept@liveutah.com",
                             auth_source="Manual", status="Active"))
        s.add(User(tenant_id=tid, email="gone@liveutah.com", name="Gone", password_hash="x",
                   role="member", status="disabled", tab_access=[], token_version=4))
        s.add(IntranetMember(tenant_id=tid, role_id=role_id, full_name="Removed",
                             email="removed@liveutah.com", auth_source="SSO", status="Removed"))
        held = User(tenant_id=tid, email="held@liveutah.com", name="Held", password_hash=None,
                    role="member", status="invited", tab_access=[], token_version=0,
                    invite_held=True)
        s.add(held)
        await s.commit()
        kept_id, other_id = kept.id, other.id

    signed = await _callback_claims(monkeypatch, tid=tid, email="kept@liveutah.com", name="New Name")
    assert "#google_token=" in signed.headers["location"]
    refused = await _callback_claims(monkeypatch, tid=tid, email="gone@liveutah.com")
    removed = await _callback_claims(monkeypatch, tid=tid, email="removed@liveutah.com")
    held_r = await _callback_claims(monkeypatch, tid=tid, email="held@liveutah.com")
    assert "google_error=no_account" in refused.headers["location"]
    assert "google_error=no_account" in removed.headers["location"]
    assert "google_error=no_account" in held_r.headers["location"]

    async with SessionLocal() as s:
        kept = await s.get(User, kept_id)
        member = (await s.execute(select(IntranetMember).where(
            IntranetMember.tenant_id == tid,
            IntranetMember.email == "kept@liveutah.com"))).scalar_one()
        gone = (await s.execute(select(User).where(
            User.tenant_id == tid, User.email == "gone@liveutah.com"))).scalar_one()
        roster = (await s.execute(select(IntranetMember).where(
            IntranetMember.tenant_id == tid,
            IntranetMember.email == "removed@liveutah.com"))).scalar_one()
        held_user = (await s.execute(select(User).where(
            User.tenant_id == tid, User.email == "held@liveutah.com"))).scalar_one()
        made = (await s.execute(select(User).where(
            User.tenant_id == tid, User.email == "removed@liveutah.com"))).scalar_one_or_none()
    assert kept.name == "Kept" and kept.tab_access == ["books"] and kept.token_version == 3
    assert member.role_id == other_id and member.auth_source == "Manual"
    assert gone.status == "disabled" and gone.token_version == 4 and gone.password_hash == "x"
    assert roster.status == "Removed" and roster.role_id == role_id and made is None
    assert held_user.status == "invited" and held_user.invite_held is True


async def test_another_workspace_does_not_auto_join_and_a_full_plan_refuses(monkeypatch):
    tid, _ = await _join_tenant("join-here")
    other = await _choose(domains=[])  # springb, auto-join off
    email = "only-here@liveutah.com"
    there = await _callback_claims(monkeypatch, tid=other, email=email)
    assert "google_error=no_account" in there.headers["location"]
    assert (await _users(other, email))[0] == []
    here = await _callback_claims(monkeypatch, tid=tid, email=email, name="Only Here")
    assert "#google_token=" in here.headers["location"]
    assert len((await _users(tid, email))[0]) == 1
    assert (await _users(other, email))[0] == []

    full, _ = await _join_tenant("join-full", plan="team")
    async with SessionLocal() as s:
        for i in range(5):
            s.add(User(tenant_id=full, email=f"seat{i}@join-full.test", name="Seat",
                       role="member", status="active", tab_access=[], token_version=0))
        await s.commit()
    refused = await _callback_claims(monkeypatch, tid=full, email="sixth@liveutah.com")
    assert "google_error=seats" in refused.headers["location"], refused.headers["location"]
    assert (await _users(full, "sixth@liveutah.com"))[0] == []


async def test_a_leadership_or_admin_role_does_not_receive_new_people(monkeypatch):
    lead, _ = await _join_tenant("join-lead", leadership=True)
    admin, _ = await _join_tenant("join-admin", console="Full")
    for tid, email in ((lead, "a@liveutah.com"), (admin, "b@liveutah.com")):
        r = await _callback_claims(monkeypatch, tid=tid, email=email)
        assert "google_error=no_account" in r.headers["location"], email
        assert (await _users(tid, email))[0] == []


async def test_two_first_logins_at_once_create_one_account(monkeypatch):
    import asyncio

    tid, _ = await _join_tenant("join-race")
    email = "race@liveutah.com"

    async def once():
        return await _callback_claims(monkeypatch, tid=tid, email=email, name="Race")

    results = await asyncio.gather(once(), once())
    assert all("#google_token=" in r.headers["location"] for r in results), \
        [r.headers["location"] for r in results]
    users, members = await _users(tid, email)
    assert len(users) == 1 and len(members) == 1
    subs = {read_token(r.headers["location"].split("#google_token=")[1])["sub"] for r in results}
    assert subs == {str(users[0].id)}
