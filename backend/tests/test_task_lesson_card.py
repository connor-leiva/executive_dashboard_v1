"""The task lesson's card (board LessonTask), filled from fields a lesson already has.

No migration: the headline is the first line of `description`, the grey note its second line, and
the button is `source_ref` labelled from `source_label`. So what matters on the server is that the
console stores all three as written, line break included, and that the portal is sent them. The
card's own rules are tested in frontend/src/intranet/training.test.js (taskCard).
"""
import re
import uuid
from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app.db import SessionLocal
from app.main import app
from app.models import Domain, IntranetLesson, IntranetMember, IntranetRole, Tenant, User
from app.security import hash_pw, make_token

TRANSPORT = ASGITransport(app=app)
FRONTEND = Path(__file__).resolve().parents[2] / "frontend" / "src"


def _client():
    return AsyncClient(transport=TRANSPORT, base_url="http://testserver")


def _H(ctx) -> dict:
    return {"Authorization": f"Bearer {ctx['token']}", "x-tenant-host": ctx["host"]}


def _item(response) -> dict:
    body = response.json()
    return body.get("item", body)


@pytest.fixture(scope="module")
async def ctx():
    from app.seed import seed
    from scripts.seed_intranet import seed_intranet

    await seed()
    await seed_intranet("revamp-task")
    async with SessionLocal() as s:
        tenant = (await s.execute(select(Tenant).where(Tenant.slug == "revamp-task"))).scalar_one()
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
        await s.commit()
        return {"host": host, "tenant_id": tenant.id,
                "token": make_token(user.id, tenant.id, int(user.token_version or 0))}


async def test_a_task_lessons_text_link_and_label_reach_the_portal_as_written(ctx):
    description = ("Add 25 people from your sphere to Follow Up Boss\n"
                   "Counts toward the Hello Week standard of 100 SOI added.")
    async with _client() as c:
        course = _item(await c.post("/api/console/courses", headers=_H(ctx), json={
            "title": f"Task card {uuid.uuid4().hex[:6]}", "category": "Test", "state": "Live"}))
        lesson = _item(await c.post(f"/api/console/courses/{course['id']}/lessons", headers=_H(ctx),
                                    json={"title": "Add 25 SOI to Follow Up Boss"}))
        r = await c.patch(f"/api/console/courses/{course['id']}/lessons/{lesson['id']}", headers=_H(ctx), json={
            "kind": "task", "description": description, "source_type": "PLACE",
            "source_ref": "https://app.followupboss.com", "source_label": "Follow Up Boss", "published": True})
        assert r.status_code == 200, r.text
        saved = _item(r)
        assert saved["description"] == description            # the line break survives the save
        assert saved["source_label"] == "Follow Up Boss"
        assert (await c.post("/api/console/publish", headers=_H(ctx), json={})).status_code == 200
        config = (await c.get("/api/v1/intranet/config", headers=_H(ctx))).json()["config"]
    portal = next(x for x in config["content"]["courses"] if x["id"] == course["id"])
    sent = next(x for x in portal["lessons"] if x["id"] == lesson["id"])
    assert sent["kind"] == "task"
    assert sent["description"] == description
    assert sent["source_label"] == "Follow Up Boss"
    assert sent["player"] == {"mode": "link", "url": "https://app.followupboss.com", "label": "PLACE",
                              "reason": "This opens in a new tab."}
    async with SessionLocal() as s:
        row = await s.get(IntranetLesson, uuid.UUID(lesson["id"]))
        assert row.description.split("\n")[1].startswith("Counts toward")


async def test_a_task_with_nothing_filled_in_sends_no_link(ctx):
    async with _client() as c:
        course = _item(await c.post("/api/console/courses", headers=_H(ctx), json={
            "title": f"Bare task {uuid.uuid4().hex[:6]}", "category": "Test", "state": "Live"}))
        lesson = _item(await c.post(f"/api/console/courses/{course['id']}/lessons", headers=_H(ctx),
                                    json={"title": "Read the handbook"}))
        await c.patch(f"/api/console/courses/{course['id']}/lessons/{lesson['id']}", headers=_H(ctx),
                      json={"kind": "task", "published": True})
        await c.post("/api/console/publish", headers=_H(ctx), json={})
        config = (await c.get("/api/v1/intranet/config", headers=_H(ctx))).json()["config"]
    portal = next(x for x in config["content"]["courses"] if x["id"] == course["id"])
    sent = next(x for x in portal["lessons"] if x["id"] == lesson["id"])
    assert sent["player"] is None and not sent["description"] and not sent["source_label"]


def test_the_card_is_built_from_those_fields_and_opens_the_link_in_a_new_tab():
    src = (FRONTEND / "intranet" / "training" / "Lesson.jsx").read_text()
    card = src[src.index("function TaskCard"):src.index("/* The outline")]
    assert "taskCard(lesson, player)" in card
    assert 'target="_blank"' in card and 'rel="noopener noreferrer"' in card
    assert 'className="ut-button secondary"' in card          # outlined, as on the board
    assert "ut-les-task-note" in card
    helper = (FRONTEND / "intranet" / "training.js").read_text()
    assert 'TASK_FALLBACK = "Do this, then mark it done."' in helper
    # The body still follows the card, and a task's description is not printed a second time.
    page = src[src.index("{task ? <TaskCard"):]
    assert page.index("<TaskCard") < page.index("LessonArticle")
    assert "lesson.description && !task" in src


def test_the_builder_edits_a_tasks_text_link_and_label():
    src = (FRONTEND / "console" / "pages" / "Training.jsx").read_text()
    assert re.search(r'source_label: \(values\.source_label \|\| ""\)\.trim\(\) \|\| null', src)
    assert 'source_label: lesson.source_label || ""' in src
    block = src[src.index(") : task ? ("):src.index('label={document_ ? "Document URL')]
    assert 'label="Link"' in block and 'label="Button label"' in block
    assert "update({ source_ref:" in block and "update({ source_label:" in block
    assert 'task ? "The task"' in src
