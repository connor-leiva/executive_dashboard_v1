"""Phase 5 of the portal revamp (spec 5): a workspace's portal appearance.

One JSON column on the workspace row, validated on write by PATCH /console/workspace and served to
the portal inside `config.workspace`. Live on save: a write is in the portal's next payload, with
no publish. Sunburst on Home is opt-in. The registries agree with the portal's (constants.js).
"""
import re
import uuid
from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app.db import SessionLocal
from app.main import app
from app.models import (AuditLog, Domain, IntranetCourse, IntranetMember, IntranetPendingChange,
                        IntranetRole, IntranetWorkspace, Tenant, User)
from app.security import hash_pw, make_token
from app.services import portal_appearance as pa

TRANSPORT = ASGITransport(app=app)
FRONTEND = Path(__file__).resolve().parents[2] / "frontend" / "src"

# The example in spec 5.1, which is Utah Life's: Sunburst is in its Home order.
SPEC_EXAMPLE = {
    "type": {"heading": "DM Sans", "body": "DM Sans", "label": "mono-caps"},
    "shape": {"corners": "soft", "buttons": "pill"},
    "wording": {"nav.sops": "Playbooks", "intro.training": "Start here.", "assistant": "Ask Utah Life"},
    "nav": {"groups": [{"label": "Learn", "items": ["onboarding", "training", "sops"]}], "hidden": []},
    "home": {"order": ["continue", "first30", "numbers", "sunburst", "needs_you", "wtd", "quick_launch"],
             "hidden": []},
    "defaults": {"rail": "expanded", "landing": "home"},
    "library": {"featured_course_id": None, "category_order": [], "cover_style": "title",
                "card_fields": {"summary": True, "meta": True, "required": True, "led_by": False}},
}


def _client():
    return AsyncClient(transport=TRANSPORT, base_url="http://testserver")


def _H(ctx) -> dict:
    return {"Authorization": f"Bearer {ctx['token']}", "x-tenant-host": ctx["host"]}


def refused(raw, field, **kw):
    try:
        pa.clean(raw, **kw)
    except pa.AppearanceError as err:
        assert err.field == field, (err.field, err.message)
        return err.message
    raise AssertionError(f"{raw!r} was accepted")


@pytest.fixture(scope="module")
async def ctx():
    from app.seed import seed
    from scripts.seed_intranet import seed_intranet

    await seed()
    await seed_intranet("revamp-p5")
    async with SessionLocal() as s:
        tenant = (await s.execute(select(Tenant).where(Tenant.slug == "revamp-p5"))).scalar_one()
        host = (await s.execute(select(Domain.hostname).where(
            Domain.tenant_id == tenant.id).limit(1))).scalar_one()
        roles = {r.key: r for r in (await s.execute(select(IntranetRole).where(
            IntranetRole.tenant_id == tenant.id))).scalars().all()}
        member = (await s.execute(select(IntranetMember).where(
            IntranetMember.tenant_id == tenant.id,
            IntranetMember.role_id == roles["team_leader"].id).limit(1))).scalar_one()
        user = (await s.execute(select(User).where(
            User.tenant_id == tenant.id, User.email == member.email))).scalar_one_or_none()
        if user is None:
            user = User(tenant_id=tenant.id, email=member.email, name=member.full_name,
                        password_hash=hash_pw("password123"), role="admin", status="active",
                        token_version=0)
            s.add(user)
            await s.flush()
        member.user_id = user.id
        course = (await s.execute(select(IntranetCourse.id).where(
            IntranetCourse.tenant_id == tenant.id).limit(1))).scalar_one()
        # Somebody else's course, for the featured-course check.
        other = (await s.execute(select(Tenant).where(Tenant.id != tenant.id).limit(1))).scalar_one()
        foreign = IntranetCourse(tenant_id=other.id, title=f"Theirs {uuid.uuid4().hex[:6]}",
                                 category="Test", state="Draft", sort=999)
        s.add(foreign)
        await s.commit()
        return {"host": host, "tenant_id": tenant.id, "course_id": course, "foreign_id": foreign.id,
                "token": make_token(user.id, tenant.id, int(user.token_version or 0))}


# ── the rules ─────────────────────────────────────────────────────────────────────────────

def test_the_spec_example_is_valid_and_stored_as_sent():
    out = pa.clean(SPEC_EXAMPLE)
    assert out["type"] == SPEC_EXAMPLE["type"]
    assert out["home"]["order"][3] == "sunburst"
    assert out["wording"]["nav.sops"] == "Playbooks"
    assert out["library"]["featured_course_id"] is None


def test_sunburst_on_home_is_opt_in():
    assert pa.home_shows({}, "sunburst") is False
    assert pa.home_shows({}, "numbers") is True
    assert pa.home_shows(SPEC_EXAMPLE, "sunburst") is True
    hidden = {"home": {"order": SPEC_EXAMPLE["home"]["order"], "hidden": ["sunburst"]}}
    assert pa.home_shows(hidden, "sunburst") is False
    assert pa.home_shows({"home": {"order": ["numbers"]}}, "sunburst") is False
    assert "sunburst" not in pa.DEFAULT_HOME_ORDER


def test_fonts_and_shapes_come_from_the_curated_lists():
    assert "DM Sans" in refused({"type": {"heading": "Comic Sans"}}, "type.heading")
    refused({"type": {"label": "fancy"}}, "type.label")
    refused({"shape": {"corners": "blob"}}, "shape.corners")
    refused({"shape": {"buttons": "oval"}}, "shape.buttons")
    for font in pa.FONTS:
        assert pa.clean({"type": {"heading": font, "body": font}})["type"]["body"] == font


def test_wording_is_a_fixed_key_set_with_limits():
    refused({"wording": {"nav.nope": "x"}}, "wording.nav.nope")
    refused({"wording": {"tagline": "x"}}, "wording.tagline")
    assert "60" in refused({"wording": {"nav.home": "x" * 61}}, "wording.nav.home")
    assert "200" in refused({"wording": {"intro.home": "x" * 201}}, "wording.intro.home")
    out = pa.clean({"wording": {"nav.sops": "  Play   books ", "nav.home": "", "intro.home": ""}})
    assert out["wording"] == {"nav.sops": "Play books", "intro.home": ""}   # "" label = default


def test_menu_and_home_only_take_registry_keys_and_home_stays_in_the_menu():
    refused({"nav": {"groups": [{"label": "X", "items": ["home", "billing"]}]}}, "nav.groups.0.items.1")
    refused({"nav": {"groups": [{"label": "A", "items": ["sops"]}, {"label": "B", "items": ["sops"]}]}},
            "nav.groups.1.items.0")
    refused({"nav": {"groups": [{"label": "A", "items": ["sops"]}, {"label": "a", "items": ["wtd"]}]}},
            "nav.groups.1.label")
    assert "Home" in refused({"nav": {"hidden": ["home"]}}, "nav.hidden.0")
    refused({"home": {"order": ["continue", "leaderboard"]}}, "home.order.1")
    refused({"home": {"hidden": ["wtd", "wtd"]}}, "home.hidden.1")
    out = pa.clean({"nav": {"groups": [{"label": "", "items": []}, {"label": "Grow", "items": ["sops"]}]}})
    assert out["nav"]["groups"] == [{"label": "Grow", "items": ["sops"]}]       # empty group dropped


def test_defaults_and_library():
    refused({"defaults": {"rail": "hidden"}}, "defaults.rail")
    refused({"defaults": {"onboarding_days": -1}}, "defaults.onboarding_days")
    refused({"defaults": {"onboarding_days": "soon"}}, "defaults.onboarding_days")
    assert pa.clean({"defaults": {"onboarding_days": 60}})["defaults"]["onboarding_days"] == 60
    assert pa.clean({"defaults": {"onboarding_days": 0}})["defaults"]["onboarding_days"] == 0
    refused({"defaults": {"landing": "numbers"}}, "defaults.landing")
    refused({"library": {"cover_style": "photo"}}, "library.cover_style")
    refused({"library": {"card_fields": {"price": True}}}, "library.card_fields.price")
    refused({"library": {"card_fields": {"summary": "yes"}}}, "library.card_fields.summary")
    cid = str(uuid.uuid4())
    refused({"library": {"featured_course_id": cid}}, "library.featured_course_id")
    assert pa.clean({"library": {"featured_course_id": cid}},
                    course_ids={cid})["library"]["featured_course_id"] == cid
    refused({"library": {"featured_course_id": "not-a-uuid"}}, "library.featured_course_id")
    out = pa.clean({"library": {"category_order": ["Training", " Hello  Week ", "Training"]}})
    assert out["library"]["category_order"] == ["Training", "Hello Week"]


def test_unknown_sections_are_refused_and_sections_merge():
    refused({"colours": {}}, "appearance.colours")
    refused({"home": []}, "home")
    stored = pa.clean(SPEC_EXAMPLE)
    # Sending only Home keeps the workspace's wording; null puts a section back to the default.
    out = pa.clean({"home": {"order": ["numbers"], "hidden": []}}, stored=stored)
    assert out["wording"] == stored["wording"] and out["home"]["order"] == ["numbers"]
    out = pa.clean({"wording": None, "type": {}}, stored=stored)
    assert "wording" not in out and "type" not in out


# ── the registries agree with the portal's ───────────────────────────────────────────────

def test_menu_registry_matches_the_portals_nav_groups():
    src = (FRONTEND / "intranet" / "constants.js").read_text()
    block = src[src.index("export const NAV_GROUPS"):src.index("export const ROUTE_ONLY")]
    groups = re.findall(r'label: "([^"]*)",\s*items: \[(.*?)\]', block, re.S)
    portal = [(label, tuple(re.findall(r'id: "([^"]+)"', items))) for label, items in groups]
    assert portal == [(label, items) for label, items in pa.DEFAULT_NAV_GROUPS]


def test_home_fonts_and_choices_match_the_portals_lists():
    src = (FRONTEND / "intranet" / "constants.js").read_text()

    def keys(name):
        block = src[src.index(f"export const {name}"):]
        block = block[:block.index("];")]
        return tuple(re.findall(r'key: "([^"]+)"', block))

    assert keys("HOME_SECTIONS") == pa.HOME_SECTIONS
    home = src[src.index("export const HOME_SECTIONS"):]
    home = home[:home.index("];")]
    opt_in = {k for k, rest in re.findall(r'key: "([^"]+)"([^\n]*)', home) if "optIn: true" in rest}
    assert opt_in == pa.OPT_IN_HOME == {"sunburst"}
    assert keys("LABEL_STYLES") == pa.LABEL_STYLES
    assert keys("CORNER_OPTIONS") == pa.CORNERS
    assert keys("BUTTON_OPTIONS") == pa.BUTTONS
    assert keys("COVER_STYLES") == pa.COVER_STYLES
    assert keys("CARD_FIELDS") == pa.CARD_FIELDS
    assert keys("RAIL_DEFAULTS") == pa.RAIL_DEFAULTS
    fonts = re.search(r"export const APPEARANCE_FONTS = \[(.*?)\];", src).group(1)
    assert tuple(re.findall(r'"([^"]+)"', fonts)) == pa.FONTS
    landing = re.search(r"export const LANDING_OPTIONS = \[(.*?)\];", src).group(1)
    assert tuple(re.findall(r'"([^"]+)"', landing)) == pa.LANDINGS
    intros = src[src.index("export const INTRO_DEFAULTS"):]
    intros = intros[:intros.index("};")]
    assert set(re.findall(r'"(intro\.[a-z]+)"', intros)) == set(pa.INTRO_KEYS)


def test_no_workspace_is_named_in_the_appearance_code():
    for path in (FRONTEND / "intranet" / "appearance.js", FRONTEND / "intranet" / "useAppearance.js",
                 FRONTEND / "console" / "pages" / "BrandIdentity.jsx"):
        text = path.read_text()
        assert not re.search(r"utah|sympli", text, re.I), path


def test_the_hard_coded_font_block_is_gone():
    from app.routers.intranet import _default_config

    assert _default_config()["brand"] == {"mark_url": ""}
    src = (FRONTEND / "intranet" / "IntranetApp.jsx").read_text()
    assert "Playfair Display" not in src and "display_font" not in src


# ── the endpoints: live on save ──────────────────────────────────────────────────────────

async def _portal_appearance(ctx):
    async with _client() as c:
        r = await c.get("/api/v1/intranet/config", headers=_H(ctx))
    assert r.status_code == 200, r.text
    return r.json()["config"]["workspace"]["appearance"]


async def test_a_save_is_in_the_portals_next_payload_with_no_publish(ctx):
    assert await _portal_appearance(ctx) == {}
    body = {**SPEC_EXAMPLE, "library": {**SPEC_EXAMPLE["library"],
                                        "featured_course_id": str(ctx["course_id"])}}
    async with _client() as c:
        r = await c.patch("/api/console/workspace", json={"appearance": body}, headers=_H(ctx))
        assert r.status_code == 200, r.text
        saved = r.json().get("item", r.json())["appearance"]
        got = (await c.get("/api/console/workspace", headers=_H(ctx))).json()
    assert saved["home"]["order"][3] == "sunburst"
    assert got["appearance"] == saved
    portal = await _portal_appearance(ctx)
    assert portal["wording"]["nav.sops"] == "Playbooks"
    assert portal["library"]["featured_course_id"] == str(ctx["course_id"])
    async with SessionLocal() as s:
        row = (await s.execute(select(IntranetWorkspace).where(
            IntranetWorkspace.tenant_id == ctx["tenant_id"]))).scalar_one()
        assert row.appearance["shape"] == {"corners": "soft", "buttons": "pill"}
        # The audit entry is written. Looked up by what it says, not as "the newest": timestamps are
        # to the second, so the newest of two same-second writes is not defined.
        entries = (await s.execute(select(AuditLog).where(
            AuditLog.tenant_id == ctx["tenant_id"], AuditLog.action == "config.brand.updated",
            AuditLog.summary.like("%portal appearance%")))).scalars().all()
        assert entries
    # Reverted in the same test, the way a production check reverts in the same session.
    async with _client() as c:
        r = await c.patch("/api/console/workspace",
                          json={"appearance": {k: None for k in pa.SECTIONS}}, headers=_H(ctx))
        assert r.status_code == 200, r.text
    assert await _portal_appearance(ctx) == {}


async def test_a_bad_value_is_a_422_naming_the_field_and_nothing_is_stored(ctx):
    async with _client() as c:
        r = await c.patch("/api/console/workspace",
                          json={"appearance": {"type": {"heading": "Papyrus"}}}, headers=_H(ctx))
        assert r.status_code == 422
        assert r.json()["detail"]["errors"][0]["field"] == "appearance.type.heading"
        r = await c.patch("/api/console/workspace", json={"appearance": {
            "library": {"featured_course_id": str(ctx["foreign_id"])}}}, headers=_H(ctx))
        assert r.status_code == 422
        assert r.json()["detail"]["errors"][0]["field"] == "appearance.library.featured_course_id"
        r = await c.patch("/api/console/workspace", json={"appearance": []}, headers=_H(ctx))
        assert r.status_code == 422
    assert await _portal_appearance(ctx) == {}


async def test_the_other_workspace_fields_still_save_beside_appearance(ctx):
    async with _client() as c:
        r = await c.patch("/api/console/workspace", json={
            "tagline": "Phase five", "appearance": {"defaults": {"rail": "collapsed"}}}, headers=_H(ctx))
        assert r.status_code == 200, r.text
        item = r.json().get("item", r.json())
        assert item["tagline"] == "Phase five"
        assert item["appearance"] == {"defaults": {"rail": "collapsed"}}
        r = await c.patch("/api/console/workspace",
                          json={"tagline": None, "appearance": {"defaults": None}}, headers=_H(ctx))
        assert r.status_code == 200, r.text
    assert await _portal_appearance(ctx) == {}


async def _pending_rows(ctx) -> int:
    async with SessionLocal() as s:
        return len((await s.execute(select(IntranetPendingChange).where(
            IntranetPendingChange.tenant_id == ctx["tenant_id"],
            IntranetPendingChange.publish_batch_id.is_(None)))).scalars().all())


async def test_an_appearance_only_save_waits_for_no_publish(ctx):
    """Live on save, so nothing for the publish strip: no pending change, the row not marked
    dirty, and the audit entry still written. A save that also changes another field keeps the
    old path."""
    async def audits() -> int:
        # Counted, not "the newest": the audit's timestamp is to the second, so two writes in the
        # same second have no order to pick the newest by.
        async with SessionLocal() as s:
            return len((await s.execute(select(AuditLog).where(
                AuditLog.tenant_id == ctx["tenant_id"], AuditLog.action == "config.brand.updated",
                AuditLog.summary.like("%portal appearance%")))).scalars().all())

    async with _client() as c:
        await c.post("/api/console/publish", headers=_H(ctx), json={})
        before = await _pending_rows(ctx)
        logged = await audits()
        r = await c.patch("/api/console/workspace", headers=_H(ctx),
                          json={"appearance": {"shape": {"corners": "round"}}})
        assert r.status_code == 200, r.text
        assert r.json()["pending_changes"] == before
        assert await _pending_rows(ctx) == before
        assert await audits() == logged + 1
        async with SessionLocal() as s:
            row = (await s.execute(select(IntranetWorkspace).where(
                IntranetWorkspace.tenant_id == ctx["tenant_id"]))).scalar_one()
            assert row.draft_dirty is False
        r = await c.patch("/api/console/workspace", headers=_H(ctx),
                          json={"tagline": "Mixed", "appearance": {"shape": None}})
        assert r.status_code == 200, r.text
        assert await _pending_rows(ctx) == before + 1
        await c.patch("/api/console/workspace", headers=_H(ctx), json={"tagline": None})
    assert await _portal_appearance(ctx) == {}
