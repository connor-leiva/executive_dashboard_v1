"""Phase 4 of the portal revamp (spec section 6): the additive schema and what reads it.

Course summary, cover and lead; `live` and `task` lessons with `meets`; the re-typing plan and its
staged apply, which waits for Publish; and migration 0111's own pieces. The migration was also run
up, down and up against Postgres 16 before shipping; that output is in the PR.
"""
import datetime as dt
import importlib.util
import uuid
from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app.db import SessionLocal
from app.main import app
from app.models import (Domain, IntranetCourse, IntranetLesson, IntranetMember,
                        IntranetPendingChange, IntranetRole, Tenant, User)
from app.security import hash_pw, make_token
from app.services import course_sections, lesson_media, lesson_video, retype

TRANSPORT = ASGITransport(app=app)
PNG = (b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00"
       b"\x1f\x15\xc4\x89\x00\x00\x00\rIDATx\x9cc\xf8\xff\xff?\x00\x05\xfe\x02\xfe\xa7\x35\x81\x84"
       b"\x00\x00\x00\x00IEND\xaeB`\x82")


def _client():
    return AsyncClient(transport=TRANSPORT, base_url="http://testserver")


def _item(response) -> dict:
    """Console writes answer {"item": ..., "pending_changes": n}."""
    body = response.json()
    return body.get("item", body)


def _H(ctx) -> dict:
    return {"Authorization": f"Bearer {ctx['token']}", "x-tenant-host": ctx["host"]}


@pytest.fixture(scope="module")
async def ctx():
    from app.seed import seed
    from scripts.seed_intranet import seed_intranet

    await seed()
    await seed_intranet("revamp-p4")
    async with SessionLocal() as s:
        tenant = (await s.execute(select(Tenant).where(Tenant.slug == "revamp-p4"))).scalar_one()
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
        others = (await s.execute(select(IntranetMember).where(
            IntranetMember.tenant_id == tenant.id, IntranetMember.id != member.id).limit(2))).scalars().all()
        gone = others[1]
        gone.status = "Removed"
        await s.commit()
        return {"host": host, "tenant_id": tenant.id, "member": member, "lead": others[0],
                "gone": gone, "token": make_token(user.id, tenant.id, int(user.token_version or 0))}


async def _published_course(ctx, titles, *, kind="video"):
    now = dt.datetime.now(dt.timezone.utc)
    async with SessionLocal() as s:
        course = IntranetCourse(tenant_id=ctx["tenant_id"], title=f"P4 {uuid.uuid4().hex[:6]}",
                                category="Test", state="Live", sort=900, published_at=now,
                                draft_dirty=False)
        s.add(course)
        await s.flush()
        lessons = []
        for i, title in enumerate(titles):
            le = IntranetLesson(tenant_id=ctx["tenant_id"], course_id=course.id, title=title,
                                kind=kind, source_type="PLACE", sort=i, published_at=now,
                                draft_dirty=False)
            s.add(le)
            lessons.append(le)
        await s.commit()
        return course.id, [le.id for le in lessons]


async def _portal_course(ctx, course_id):
    async with _client() as c:
        r = await c.get("/api/v1/intranet/config", headers=_H(ctx))
    assert r.status_code == 200, r.text
    return next(x for x in r.json()["config"]["content"]["courses"] if x["id"] == str(course_id))


# ── services ─────────────────────────────────────────────────────────────────────────────

def test_live_and_task_are_a_link_or_nothing_never_a_player_or_an_apology():
    assert lesson_media.resolve("PLACE", "https://zoom.us/j/1", kind="live")["mode"] == "link"
    assert lesson_media.resolve("PLACE", "", kind="live") is None
    assert lesson_media.resolve("LOOM", "https://www.loom.com/share/abc", kind="task")["mode"] == "link"
    assert lesson_media.resolve("PLACE", None, kind="task") is None
    from types import SimpleNamespace as NS
    filed = NS(id=uuid.uuid4(), kind="task", video_storage_key="videos/t/l/a.mp4",
               source_type="HERE", source_ref=None)
    assert lesson_video.player_payload(filed) is None


def test_a_task_has_no_length_and_a_live_session_uses_its_minutes():
    assert course_sections.duration_of("task", duration_minutes=30) is None
    assert course_sections.duration_of("live", duration_minutes=60)["long"] == "60 min"
    assert course_sections.lesson_minutes("task", 30, None) == 0


def test_a_join_link_is_not_a_video_on_the_course_badge():
    from types import SimpleNamespace as NS
    live = NS(kind="live", video_storage_key=None, source_ref="https://zoom.us/j/1",
              source_type="PLACE", body_html="<p>Join us.</p>", duration_minutes=60)
    assert lesson_media.content_badge([live]) == "Reading"
    assert lesson_media.known_video_minutes([live]) is None
    assert lesson_media.counts_toward_progress(live) is True


def test_the_rules_table_matches_title_prefixes_and_nothing_else():
    assert retype.propose("Attend: Morning Huddle") == ("live", "Attend:")
    assert retype.propose("participate: Team Call") == ("live", "Participate:")
    assert retype.propose("Login to Skool") == ("task", "Login to")
    assert retype.propose("Add 25 SOI to your database") == ("task", "Add ")
    assert retype.propose("Addendum basics") == (None, "")
    assert retype.propose("Read: Compound Effect Chapter 4") == ("task", "Read:")
    assert retype.propose("Watch: Welcome") == (None, "Watch:")
    assert retype.propose("Base Camp Standard: Confirming Accountability") == (None, "")


# ── re-typing: plan, staged apply, publish and discard ───────────────────────────────────

async def test_apply_stages_published_lessons_until_publish_and_is_idempotent(ctx):
    from app.routers.console import _stage_lesson_kinds

    course_id, ids = await _published_course(
        ctx, ["Attend: Morning Huddle", "Login to Skool", "Watch: Welcome", "Base Camp Standard"])
    async with SessionLocal() as s:
        rows = [r for r in await retype.plan(s, ctx["tenant_id"]) if r.lesson_id in {str(i) for i in ids}]
        assert [(r.title, r.current_kind, r.proposed_kind, r.action) for r in rows] == [
            ("Attend: Morning Huddle", "video", "live", "change"),
            ("Login to Skool", "video", "task", "change"),
            ("Watch: Welcome", "video", "", "unchanged"),
            ("Base Camp Standard", "video", "", "no rule"),
        ]
        assert list(rows[0].csv()) == list(retype.CSV_COLUMNS)
        actor = await s.get(IntranetMember, ctx["member"].id)
        assert await retype.apply(s, ctx["tenant_id"], rows, actor) == 2
        await s.commit()
        # Twice changes nothing.
        again = [r for r in await retype.plan(s, ctx["tenant_id"]) if r.lesson_id in {str(i) for i in ids}]
        assert [r.action for r in again[:2]] == ["already", "already"]
        assert await retype.apply(s, ctx["tenant_id"], again, actor) == 0
        pending = (await s.execute(select(IntranetPendingChange).where(
            IntranetPendingChange.entity_id.in_(ids)))).scalars().all()
        assert len(pending) == 2

    # Members still see video: a published lesson's kind waits for Publish.
    before = await _portal_course(ctx, course_id)
    assert [le["kind"] for le in before["lessons"][:2]] == ["video", "video"]
    assert all("draft_kind" not in le for le in before["lessons"])

    async with SessionLocal() as s:
        await _stage_lesson_kinds(s, ctx["tenant_id"], revert=False)
        await s.commit()
    after = await _portal_course(ctx, course_id)
    assert [le["kind"] for le in after["lessons"]] == ["live", "task", "video", "video"]


async def test_discard_drops_a_staged_kind(ctx):
    from app.routers.console import _stage_lesson_kinds

    course_id, ids = await _published_course(ctx, ["Attend: Friday Huddle"])
    async with SessionLocal() as s:
        rows = [r for r in await retype.plan(s, ctx["tenant_id"]) if r.lesson_id == str(ids[0])]
        await retype.apply(s, ctx["tenant_id"], rows, await s.get(IntranetMember, ctx["member"].id))
        await s.commit()
        await _stage_lesson_kinds(s, ctx["tenant_id"], revert=True)
        await s.commit()
        lesson = await s.get(IntranetLesson, ids[0])
        assert (lesson.kind, lesson.draft_kind) == ("video", None)


# ── the console: course fields, cover, lead, kinds, meets ────────────────────────────────

async def test_course_summary_lead_and_cover_reach_the_portal(ctx):
    course_id, _ = await _published_course(ctx, ["Watch: Welcome"])
    async with _client() as c:
        r = await c.patch(f"/api/console/courses/{course_id}", headers=_H(ctx), json={
            "summary": "Your first week, start here.", "led_by_member_id": str(ctx["lead"].id)})
        assert r.status_code == 200, r.text
        assert _item(r)["summary"] == "Your first week, start here."
        cover = await c.post(f"/api/console/courses/{course_id}/cover", headers=_H(ctx),
                             files={"file": ("cover.png", PNG, "image/png")})
        assert cover.status_code == 200, cover.text
        assert _item(cover)["has_cover"] is True
        back = await c.get(f"/api/console/courses/{course_id}/cover", headers=_H(ctx))
        assert back.status_code == 200 and back.content == PNG
    course = await _portal_course(ctx, course_id)
    assert course["summary"] == "Your first week, start here."
    assert course["led_by"]["name"] == ctx["lead"].full_name
    assert course["led_by"]["member_id"] == str(ctx["lead"].id)
    assert course["cover_url"].startswith(f"/intranet/courses/{course_id}/cover?v=")
    async with _client() as c:
        img = await c.get("/api/v1" + course["cover_url"], headers=_H(ctx))
    assert img.status_code == 200 and img.content == PNG
    async with _client() as c:
        gone = await c.delete(f"/api/console/courses/{course_id}/cover", headers=_H(ctx))
    assert _item(gone)["has_cover"] is False
    assert (await _portal_course(ctx, course_id))["cover_url"] is None


async def test_a_lead_must_be_an_active_member_of_this_workspace(ctx):
    course_id, _ = await _published_course(ctx, ["Watch: Welcome"])
    async with _client() as c:
        removed = await c.patch(f"/api/console/courses/{course_id}", headers=_H(ctx),
                                json={"led_by_member_id": str(ctx["gone"].id)})
        stranger = await c.patch(f"/api/console/courses/{course_id}", headers=_H(ctx),
                                 json={"led_by_member_id": str(uuid.uuid4())})
        cleared = await c.patch(f"/api/console/courses/{course_id}", headers=_H(ctx),
                                json={"led_by_member_id": None})
    assert removed.status_code == 422 and stranger.status_code == 422
    assert cleared.status_code == 200 and _item(cleared)["led_by_member_id"] is None


async def test_a_lead_who_leaves_is_not_shown(ctx):
    course_id, _ = await _published_course(ctx, ["Watch: Welcome"])
    async with SessionLocal() as s:
        course = await s.get(IntranetCourse, course_id)
        course.led_by_member_id = ctx["gone"].id          # left after being made lead
        await s.commit()
    assert (await _portal_course(ctx, course_id))["led_by"] is None


async def test_a_cover_must_be_an_image(ctx):
    course_id, _ = await _published_course(ctx, ["Watch: Welcome"])
    async with _client() as c:
        r = await c.post(f"/api/console/courses/{course_id}/cover", headers=_H(ctx),
                         files={"file": ("notes.txt", b"not an image", "text/plain")})
    assert r.status_code == 422


async def test_live_and_task_lessons_with_meets(ctx):
    course_id, _ = await _published_course(ctx, [])
    async with _client() as c:
        live = await c.post(f"/api/console/courses/{course_id}/lessons", headers=_H(ctx), json={
            "title": "Sales training", "kind": "live", "meets": "Tuesdays and Thursdays, 9am",
            "source_ref": "https://zoom.us/j/1", "duration_minutes": 60})
        assert live.status_code == 200, live.text
        task = await c.post(f"/api/console/courses/{course_id}/lessons", headers=_H(ctx), json={
            "title": "Add 25 people to Follow Up Boss", "kind": "task"})
        assert task.status_code == 200, task.text
        bad = await c.post(f"/api/console/courses/{course_id}/lessons", headers=_H(ctx), json={
            "title": "Nope", "kind": "webinar"})
        assert bad.status_code == 422
        for le in (_item(live), _item(task)):
            await c.patch(f"/api/console/courses/{course_id}/lessons/{le['id']}", headers=_H(ctx),
                          json={"published": True})
    lessons = {le["title"]: le for le in (await _portal_course(ctx, course_id))["lessons"]}
    assert lessons["Sales training"]["kind"] == "live"
    assert lessons["Sales training"]["meets"] == "Tuesdays and Thursdays, 9am"
    assert lessons["Sales training"]["player"]["mode"] == "link"
    assert lessons["Sales training"]["duration"]["long"] == "60 min"
    assert lessons["Add 25 people to Follow Up Boss"]["player"] is None
    assert lessons["Add 25 people to Follow Up Boss"]["duration"] is None


async def test_an_authors_kind_replaces_a_staged_one(ctx):
    course_id, ids = await _published_course(ctx, ["Attend: Huddle"])
    async with SessionLocal() as s:
        lesson = await s.get(IntranetLesson, ids[0])
        lesson.draft_kind = "live"
        await s.commit()
    async with _client() as c:
        r = await c.patch(f"/api/console/courses/{course_id}/lessons/{ids[0]}", headers=_H(ctx),
                          json={"kind": "task"})
    assert (_item(r)["kind"], _item(r)["draft_kind"]) == ("task", None)


async def test_an_edit_that_keeps_the_kind_keeps_the_staged_one(ctx):
    """The builder sends `kind` with every save. Fixing a title must not drop a staged kind."""
    course_id, ids = await _published_course(ctx, ["Attend: Huddle"])
    async with SessionLocal() as s:
        lesson = await s.get(IntranetLesson, ids[0])
        lesson.draft_kind = "live"
        await s.commit()
    async with _client() as c:
        r = await c.patch(f"/api/console/courses/{course_id}/lessons/{ids[0]}", headers=_H(ctx),
                          json={"title": "Attend: Morning Huddle", "kind": "video"})
    assert (_item(r)["kind"], _item(r)["draft_kind"]) == ("video", "live")


# ── migration 0111 ───────────────────────────────────────────────────────────────────────

def _migration():
    path = Path(__file__).resolve().parents[1] / "alembic" / "versions" / "0111_portal_revamp.py"
    spec = importlib.util.spec_from_file_location("mig0111", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_the_revision_id_fits_the_column_alembic_stamps_it_into():
    """0046 reached production broken by a revision id longer than alembic_version's 32."""
    mod = _migration()
    assert len(mod.revision) <= 32 and mod.down_revision == "0110_lesson_video"
    from alembic.config import Config
    from alembic.script import ScriptDirectory
    root = Path(__file__).resolve().parents[1]
    assert ScriptDirectory.from_config(Config(str(root / "alembic.ini"))).get_heads() == [mod.revision]


def test_the_migration_strips_only_gold_from_a_palette():
    mod = _migration()
    assert mod.strip_retired({"ink": "#171E22", "gold": "#C9A227"}) == {"ink": "#171E22"}
    assert mod.strip_retired('{"brand": "#395262", "gold": "#C9A227"}') == {"brand": "#395262"}
    assert mod.strip_retired({"ink": "#171E22"}) is None        # nothing to write
    assert mod.strip_retired(None) is None
    assert mod.kind_check(mod.LESSON_KINDS) == \
        "kind IN ('video', 'reading', 'document', 'live', 'task')"


async def test_the_console_publish_button_ships_a_staged_kind_and_discard_drops_it(ctx):
    """The same as above, through the endpoints the console's Publish and Discard buttons call."""
    course_id, ids = await _published_course(ctx, ["Attend: Weekly Kickoff", "Login to Sisu"])
    async with SessionLocal() as s:
        first = await s.get(IntranetLesson, ids[0])
        first.draft_kind = "live"
        await s.commit()
    async with _client() as c:
        r = await c.post("/api/console/publish", headers=_H(ctx), json={})
        assert r.status_code == 200, r.text
    assert (await _portal_course(ctx, course_id))["lessons"][0]["kind"] == "live"

    async with SessionLocal() as s:
        second = await s.get(IntranetLesson, ids[1])
        second.draft_kind = "task"
        await s.commit()
    async with _client() as c:
        r = await c.post("/api/console/publish/discard", headers=_H(ctx))
        assert r.status_code == 200, r.text
    async with SessionLocal() as s:
        second = await s.get(IntranetLesson, ids[1])
        assert (second.kind, second.draft_kind) == ("video", None)
