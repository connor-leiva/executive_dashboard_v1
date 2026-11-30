"""Who may watch an uploaded lesson video, and that the stream can be seeked.

The member payload names a grant route. The grant is checked the same way a handout is: session,
roster, training library, published lesson and course, role audience, and a section that has
actually opened. The URL it returns is either a signed bucket URL or a ticket. The ticket is
what a <video> element can request — it sends no Authorization header — and it is bound to one
lesson.
"""
import datetime as dt
import uuid

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app.config import settings
from app.db import SessionLocal
from app.main import app
from app.models import (Business, Domain, IntranetCapability, IntranetCourse, IntranetCourseRole,
                        IntranetCourseSection, IntranetLesson, IntranetMember, IntranetPermission,
                        IntranetRole, IntranetUserState, Tenant, User)
from app.security import hash_pw, make_token
from app.services import binder_storage, lesson_video, object_store

TRANSPORT = ASGITransport(app=app)
MP4 = b"\x00\x00\x00\x18ftypisom" + b"\x00" * 8 + b"0123456789abcdef"


@pytest.fixture(scope="module", autouse=True)
async def _schema():
    from app.seed import seed
    await seed()


@pytest.fixture(autouse=True)
def _filesystem(tmp_path, monkeypatch):
    """Tests must not touch a bucket even if the environment has one configured."""
    monkeypatch.setattr(settings, "VIDEO_STORAGE_DIR", str(tmp_path / "videos"))
    monkeypatch.setattr(settings, "VIDEO_S3_ENDPOINT", "")
    monkeypatch.setattr(settings, "VIDEO_S3_BUCKET", "")
    monkeypatch.setattr(settings, "VIDEO_S3_ACCESS_KEY_ID", "")
    monkeypatch.setattr(settings, "VIDEO_S3_SECRET_ACCESS_KEY", "")
    monkeypatch.setattr(settings, "R2_ACCOUNT_ID", "")
    monkeypatch.setattr(settings, "R2_BUCKET", "")
    monkeypatch.setattr(settings, "R2_ACCESS_KEY_ID", "")
    monkeypatch.setattr(settings, "R2_SECRET_ACCESS_KEY", "")
    object_store.reset()
    yield
    object_store.reset()


def _client():
    return AsyncClient(transport=TRANSPORT, base_url="http://testserver")


def _H(token, host):
    return {"Authorization": f"Bearer {token}", "x-tenant-host": host}


async def _workspace(slug: str, *, published=True, sequential=False, audience=False,
                     lock_training=False, section_opens=None):
    host = f"{slug}.localhost"
    now = dt.datetime.now(dt.timezone.utc)
    published_at = now if published else None
    async with SessionLocal() as session:
        tenant = Tenant(slug=slug, name=slug, status="active", plan="portfolio",
                        config={"features": {"intranet": True}})
        session.add(tenant)
        await session.flush()
        session.add(Domain(tenant_id=tenant.id, hostname=host, is_primary=True))
        session.add(Business(tenant_id=tenant.id, key="main", name="Main", tag="Business",
                             sort_order=0))
        member_user = User(tenant_id=tenant.id, email=f"agent@{slug}.test", name="Agent",
                           password_hash=hash_pw("password123"), role="member", status="active",
                           token_version=0)
        owner = User(tenant_id=tenant.id, email=f"owner@{slug}.test", name="Owner",
                     password_hash=hash_pw("password123"), role="owner", status="active",
                     token_version=0)
        session.add_all([member_user, owner])
        await session.flush()
        agent = IntranetRole(tenant_id=tenant.id, key="agent", name="Agent", sort=1,
                             published_at=now)
        lead = IntranetRole(tenant_id=tenant.id, key="lead", name="Lead", sort=0,
                            is_leadership=True, published_at=now)
        session.add_all([agent, lead])
        await session.flush()
        session.add_all([
            IntranetMember(tenant_id=tenant.id, full_name="Ada", email=member_user.email,
                           role_id=agent.id, status="Active", auth_source="Manual",
                           user_id=member_user.id),
            IntranetMember(tenant_id=tenant.id, full_name="Owner", email=owner.email,
                           role_id=lead.id, status="Active", auth_source="Manual",
                           user_id=owner.id),
        ])
        console = IntranetCapability(tenant_id=tenant.id, key="console_access", name="Console",
                                     description="", sort=0, published_at=now)
        session.add(console)
        await session.flush()
        session.add(IntranetPermission(tenant_id=tenant.id, capability_id=console.id,
                                       role_id=lead.id, level="Full", published_at=now))
        if lock_training:
            training = IntranetCapability(tenant_id=tenant.id, key="training_library",
                                          name="Training", description="", sort=1, published_at=now)
            session.add(training)
            await session.flush()
            session.add(IntranetPermission(tenant_id=tenant.id, capability_id=training.id,
                                           role_id=agent.id, level="None", published_at=now))
        course = IntranetCourse(tenant_id=tenant.id, title="Listing Mastery", category="Sales",
                                state="Live", sort=1, sequential=sequential, published_at=now,
                                grouping_scheme="custom" if section_opens else "none")
        session.add(course)
        await session.flush()
        section_id = None
        if section_opens is not None:
            section = IntranetCourseSection(
                tenant_id=tenant.id, course_id=course.id, name="Day 2", sort=0,
                release_rule="fixed_date", release_date=section_opens, due_rule="none",
                published_at=now)
            session.add(section)
            await session.flush()
            section_id = section.id
        if audience:
            session.add(IntranetCourseRole(tenant_id=tenant.id, course_id=course.id,
                                           role_id=lead.id, published_at=now))
        lesson = IntranetLesson(
            tenant_id=tenant.id, course_id=course.id, section_id=section_id,
            title="The commission conversation", source_type="HERE", source_ref=None,
            kind="video", sort=0, published_at=published_at, draft_dirty=not published)
        session.add(lesson)
        await session.flush()
        second = None
        if sequential:
            second = IntranetLesson(
                tenant_id=tenant.id, course_id=course.id, title="The second conversation",
                source_type="HERE", kind="video", sort=1, published_at=now)
            session.add(second)
            await session.flush()
        key = lesson_video.storage_key(tenant.id, lesson.id, "lesson.mp4")
        object_store.put_bytes(key, MP4, "video/mp4")
        lesson.video_storage_key = key
        lesson.video_filename = "lesson.mp4"
        lesson.video_content_type = "video/mp4"
        lesson.video_byte_size = len(MP4)
        if second is not None:
            second_key = lesson_video.storage_key(tenant.id, second.id, "two.mp4")
            object_store.put_bytes(second_key, MP4, "video/mp4")
            second.video_storage_key = second_key
            second.video_filename = "two.mp4"
            second.video_content_type = "video/mp4"
            second.video_byte_size = len(MP4)
        await session.commit()
        return {
            "host": host, "tenant_id": tenant.id, "course_id": course.id,
            "lesson_id": lesson.id, "second_id": second.id if second else None,
            "member": make_token(member_user.id, tenant.id, 0),
            "owner": make_token(owner.id, tenant.id, 0),
            "member_user": member_user.id, "key": key,
        }


async def test_a_member_gets_a_ticket_and_can_seek_without_sending_a_session():
    ws = await _workspace("vid-seek")
    async with _client() as client:
        granted = await client.get(f"/api/v1/intranet/lessons/{ws['lesson_id']}/video",
                                   headers=_H(ws["member"], ws["host"]))
        assert granted.status_code == 200, granted.text
        body = granted.json()
        assert body["content_type"] == "video/mp4"
        assert body["url"].startswith(f"/intranet/lessons/{ws['lesson_id']}/video/file?ticket=")
        assert ws["key"] not in granted.text
        # The video element will not send Authorization or the tenant host.
        streamed = await client.get("/api/v1" + body["url"], headers={"Range": "bytes=0-3"})
    assert streamed.status_code == 206, streamed.text
    assert streamed.content == MP4[:4]
    assert streamed.headers["content-range"] == f"bytes 0-3/{len(MP4)}"
    assert streamed.headers["accept-ranges"] == "bytes"


async def test_the_stream_refuses_a_missing_expired_or_borrowed_ticket():
    ws = await _workspace("vid-ticket")
    other = await _workspace("vid-ticket-b")
    async with _client() as client:
        missing = await client.get(f"/api/v1/intranet/lessons/{ws['lesson_id']}/video/file")
        assert missing.status_code == 401
        borrowed = lesson_video.issue_ticket(other["tenant_id"], other["lesson_id"])[0]
        wrong = await client.get(
            f"/api/v1/intranet/lessons/{ws['lesson_id']}/video/file?ticket={borrowed}")
        assert wrong.status_code == 401
        expired = lesson_video.issue_ticket(ws["tenant_id"], ws["lesson_id"], ttl=-30)[0]
        stale = await client.get(
            f"/api/v1/intranet/lessons/{ws['lesson_id']}/video/file?ticket={expired}")
        assert stale.status_code == 401


async def test_another_workspace_cannot_take_a_grant():
    owner = await _workspace("vid-owner")
    stranger = await _workspace("vid-stranger")
    async with _client() as client:
        response = await client.get(
            f"/api/v1/intranet/lessons/{owner['lesson_id']}/video",
            headers=_H(stranger["member"], stranger["host"]))
    assert response.status_code == 404


async def test_a_grant_needs_a_session():
    ws = await _workspace("vid-anon")
    async with _client() as client:
        response = await client.get(f"/api/v1/intranet/lessons/{ws['lesson_id']}/video",
                                    headers={"x-tenant-host": ws["host"]})
    assert response.status_code == 401


async def test_training_set_to_none_cannot_watch():
    ws = await _workspace("vid-none", lock_training=True)
    async with _client() as client:
        response = await client.get(f"/api/v1/intranet/lessons/{ws['lesson_id']}/video",
                                    headers=_H(ws["member"], ws["host"]))
    assert response.status_code == 404


async def test_a_course_limited_to_another_role_is_not_watchable():
    ws = await _workspace("vid-role", audience=True)
    async with _client() as client:
        response = await client.get(f"/api/v1/intranet/lessons/{ws['lesson_id']}/video",
                                    headers=_H(ws["member"], ws["host"]))
    assert response.status_code == 404


async def test_an_unpublished_lesson_is_not_watchable():
    ws = await _workspace("vid-draft", published=False)
    async with _client() as client:
        response = await client.get(f"/api/v1/intranet/lessons/{ws['lesson_id']}/video",
                                    headers=_H(ws["member"], ws["host"]))
    assert response.status_code == 404


async def test_a_section_that_has_not_opened_keeps_its_video():
    opens = dt.date.today() + dt.timedelta(days=3)
    ws = await _workspace("vid-drip", section_opens=opens)
    async with _client() as client:
        response = await client.get(f"/api/v1/intranet/lessons/{ws['lesson_id']}/video",
                                    headers=_H(ws["member"], ws["host"]))
    assert response.status_code == 404


async def test_a_sequential_course_will_not_play_ahead():
    ws = await _workspace("vid-seq", sequential=True)
    async with _client() as client:
        ahead = await client.get(f"/api/v1/intranet/lessons/{ws['second_id']}/video",
                                 headers=_H(ws["member"], ws["host"]))
        assert ahead.status_code == 404
        first = await client.get(f"/api/v1/intranet/lessons/{ws['lesson_id']}/video",
                                 headers=_H(ws["member"], ws["host"]))
        assert first.status_code == 200
    async with SessionLocal() as session:
        session.add(IntranetUserState(
            tenant_id=ws["tenant_id"], user_id=ws["member_user"], scope="training",
            state_key="global", value={"done": {str(ws["lesson_id"]): True}}))
        await session.commit()
    async with _client() as client:
        opened = await client.get(f"/api/v1/intranet/lessons/{ws['second_id']}/video",
                                  headers=_H(ws["member"], ws["host"]))
    assert opened.status_code == 200


async def test_the_library_payload_streams_the_file_and_does_not_embed_the_storage_key():
    ws = await _workspace("vid-payload")
    async with SessionLocal() as session:
        lesson = (await session.execute(select(IntranetLesson).where(
            IntranetLesson.id == ws["lesson_id"]))).scalars().one()
        # A pasted Loom link must not beat the file Axcion holds.
        lesson.source_type = "LOOM"
        lesson.source_ref = "https://www.loom.com/share/abc123"
        await session.commit()
    async with _client() as client:
        response = await client.get("/api/v1/intranet/config", headers=_H(ws["member"], ws["host"]))
    assert response.status_code == 200, response.text
    assert ws["key"] not in response.text
    lesson = response.json()["config"]["content"]["courses"][0]["lessons"][0]
    assert lesson["player"]["mode"] == "video"
    assert lesson["player"]["url"] is None
    assert lesson["player"]["stream"] == f"/intranet/lessons/{ws['lesson_id']}/video"


async def test_the_console_can_upload_a_video_the_member_can_then_play():
    ws = await _workspace("vid-upload")
    # Start from a lesson with no file, the way the console meets one.
    async with SessionLocal() as session:
        lesson = (await session.execute(select(IntranetLesson).where(
            IntranetLesson.id == ws["lesson_id"]))).scalars().one()
        lesson.video_storage_key = None
        await session.commit()
    async with _client() as client:
        uploaded = await client.post(
            f"/api/console/courses/{ws['course_id']}/lessons/{ws['lesson_id']}/video/file",
            headers=_H(ws["owner"], ws["host"]),
            files={"file": ("talk.mp4", MP4, "video/mp4")})
        assert uploaded.status_code == 200, uploaded.text
        item = uploaded.json()["item"]
        assert item["video_file"]["filename"] == "talk.mp4"
        assert item["video_file"]["content_type"] == "video/mp4"
        assert "video_storage_key" not in item
        refused = await client.post(
            f"/api/console/courses/{ws['course_id']}/lessons/{ws['lesson_id']}/video/file",
            headers=_H(ws["member"], ws["host"]),
            files={"file": ("talk.mp4", MP4, "video/mp4")})
        assert refused.status_code == 403
        html = await client.post(
            f"/api/console/courses/{ws['course_id']}/lessons/{ws['lesson_id']}/video/file",
            headers=_H(ws["owner"], ws["host"]),
            files={"file": ("notes.html", b"<html>no</html>", "text/html")})
        assert html.status_code == 422
        granted = await client.get(f"/api/v1/intranet/lessons/{ws['lesson_id']}/video",
                                   headers=_H(ws["member"], ws["host"]))
    assert granted.status_code == 200
    assert "ticket=" in granted.json()["url"]


def test_an_uploaded_file_is_named_as_hosted_and_a_loom_link_still_embeds():
    from types import SimpleNamespace
    hosted = SimpleNamespace(id=uuid.uuid4(), kind="video", source_type="LOOM",
                             source_ref="https://www.loom.com/share/abc",
                             video_storage_key="videos/t/l/file.mp4")
    player = lesson_video.player_payload(hosted)
    assert player["mode"] == "video" and player["stream"].endswith("/video")
    assert "file.mp4" not in player["stream"]
    loom = SimpleNamespace(id=uuid.uuid4(), kind="video", source_type="LOOM",
                           source_ref="https://www.loom.com/share/abc", video_storage_key=None)
    assert lesson_video.player_payload(loom)["mode"] == "iframe"
    reading = SimpleNamespace(id=uuid.uuid4(), kind="reading", source_type="HERE",
                              source_ref=None, video_storage_key="videos/t/l/file.mp4")
    assert lesson_video.player_payload(reading) is None


def test_the_course_payload_does_not_presign_videos(monkeypatch):
    """Signing every video while the course list is built is what made a course page
    wait on the bucket. The library names the grant route. The signature is minted
    when that one lesson is opened."""
    from types import SimpleNamespace

    def boom(*_args, **_kwargs):
        raise AssertionError("presigned a video while describing a lesson")

    monkeypatch.setattr("app.services.object_store.presign_get", boom)
    hosted = SimpleNamespace(id=uuid.uuid4(), kind="video", source_type="HERE",
                             source_ref=None, video_storage_key="videos/t/l/file.mp4")
    player = lesson_video.player_payload(hosted)
    assert player["mode"] == "video"
    assert player.get("url") in (None, "")
    assert "X-Amz-" not in str(player)
    # binder_storage is what names the download; keep the import used so a rename is noticed.
    assert binder_storage.safe_filename("../etc/passwd") == "passwd"
