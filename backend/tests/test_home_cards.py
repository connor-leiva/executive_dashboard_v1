"""Launchpad copy and leadership posts reach Home only once they are published.

A new tile's description and sign-in tag, and a new leadership post, stay out of the
live portal until Publish. An inactive post is absent. An empty workspace has no
leadership posts, so Home has nothing to invent.
"""
import httpx
import pytest
from sqlalchemy import select

from app.db import SessionLocal
from app.main import app
from app.models import Business, Domain, Tenant, User
from app.security import hash_pw, make_token
from app.services.intranet_bootstrap import bootstrap_intranet

ASGI = httpx.ASGITransport(app=app)


@pytest.fixture(scope="module", autouse=True)
async def _schema():
    from app.seed import seed
    await seed()


def _client():
    return httpx.AsyncClient(transport=ASGI, base_url="http://testserver")


def _H(token, host):
    return {"Authorization": f"Bearer {token}", "x-tenant-host": host}


async def _workspace(slug: str) -> dict:
    async with SessionLocal() as s:
        t = Tenant(slug=slug, name=slug.title(), status="active", plan="portfolio",
                   config={"features": {"intranet": True}})
        s.add(t)
        await s.flush()
        s.add(Domain(tenant_id=t.id, hostname=f"{slug}.localhost", is_primary=True))
        s.add(Business(tenant_id=t.id, key="main", name="Main", tag="Business", sort_order=0))
        owner = User(tenant_id=t.id, email=f"owner@{slug}.test", name="Owner",
                     password_hash=hash_pw("pw"), role="owner", status="active", tab_access=[],
                     token_version=0)
        s.add(owner)
        await s.flush()
        await bootstrap_intranet(s, t.id, workspace_name=slug.title(), subdomain=slug,
                                 owner_email=owner.email)
        await s.commit()
        return {"host": f"{slug}.localhost", "owner": make_token(owner.id, t.id, 0)}


async def _content(c, ws):
    r = await c.get("/api/v1/intranet/config", headers=_H(ws["owner"], ws["host"]))
    assert r.status_code == 200, r.text
    return r.json()["config"]["content"]


async def test_a_tile_and_a_leadership_post_go_live_together_on_publish():
    ws = await _workspace("homecards")
    async with _client() as c:
        headers = _H(ws["owner"], ws["host"])
        created = await c.post("/api/console/tiles", headers=headers, json={
            "name": "Slack",
            "url": "https://ulrg.slack.com",
            "auth_type": "SSO",
            "description": "Team chat.",
        })
        assert created.status_code == 200, created.text
        tile = created.json()["item"]
        assert tile["description"] == "Team chat."
        assert tile["sign_in_tag"] == "SSO"
        assert tile["sign_in_label"] is None

        labeled = await c.patch(f"/api/console/tiles/{tile['id']}", headers=headers, json={
            "sign_in_label": "Google sign-in",
        })
        assert labeled.status_code == 200, labeled.text
        assert labeled.json()["item"]["sign_in_tag"] == "Google sign-in"

        cleared = await c.patch(f"/api/console/tiles/{tile['id']}", headers=headers, json={
            "sign_in_label": "",
        })
        assert cleared.json()["item"]["sign_in_label"] is None
        assert cleared.json()["item"]["sign_in_tag"] == "SSO"

        post = await c.post("/api/console/leadership-posts", headers=headers, json={
            "title": "Thursday's meeting moved",
            "body": "Farmington office and Zoom.",
            "author": "Spring Bengtzen",
            "posted_on": "2026-08-20",
            "link_url": "https://example.test/notes",
        })
        assert post.status_code == 200, post.text
        post_id = post.json()["item"]["id"]

        before = await _content(c, ws)
        names = [t["name"] for g in before["tool_groups"] for t in g["tools"]]
        assert "Slack" not in names
        assert before["leadership_posts"] == []

        published = await c.post("/api/console/publish", headers=headers, json={})
        assert published.status_code == 200, published.text

        after = await _content(c, ws)
        tools = [t for g in after["tool_groups"] for t in g["tools"]]
        slack = next(t for t in tools if t["name"] == "Slack")
        assert slack["description"] == "Team chat."
        assert slack["sign_in_tag"] == "SSO"
        assert after["leadership_posts"] == [{
            "id": post_id,
            "title": "Thursday's meeting moved",
            "body": "Farmington office and Zoom.",
            "author": "Spring Bengtzen",
            "posted_on": "2026-08-20",
            "url": "https://example.test/notes",
        }]

        hidden = await c.patch(f"/api/console/leadership-posts/{post_id}", headers=headers,
                               json={"active": False})
        assert hidden.status_code == 200, hidden.text
        gone = await _content(c, ws)
        assert gone["leadership_posts"] == []

    async with SessionLocal() as s:
        from app.models import IntranetLeadershipPost
        row = (await s.execute(select(IntranetLeadershipPost).where(
            IntranetLeadershipPost.id == post_id))).scalar_one()
        assert row.active is False
