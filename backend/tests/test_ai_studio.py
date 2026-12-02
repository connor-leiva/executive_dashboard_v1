"""AI Studio: the Utah Life skill file, the profile block, and the Home notice.

The zip is uploaded from the console. Nothing here seeds a file, and a second
upload does not remove the first row.
"""
import io
import zipfile
from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select

from app.db import SessionLocal
from app.main import app
from app.models import (
    Domain,
    IntranetAiSkillDownload,
    IntranetAiSkillRelease,
    IntranetMember,
    Tenant,
    User,
)
from app.security import hash_pw, make_token
from app.services import ai_studio, binder_storage
from app.services.intranet_bootstrap import bootstrap_intranet

TRANSPORT = ASGITransport(app=app)
MIGRATION = Path(__file__).resolve().parents[1] / "alembic" / "versions" / "0117_ai_skill.py"


@pytest.fixture(scope="module", autouse=True)
async def _schema():
    from app.seed import seed
    await seed()


def _client():
    return AsyncClient(transport=TRANSPORT, base_url="http://testserver")


def _H(token, host):
    return {"Authorization": f"Bearer {token}", "x-tenant-host": host}


def _zip(name="utah-life-agent-brand/SKILL.md", body=b"skill") -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as archive:
        archive.writestr(name, body)
    return buf.getvalue()


async def _workspace(slug: str):
    host = f"{slug}.localhost"
    async with SessionLocal() as s:
        existing = (await s.execute(select(Tenant).where(Tenant.slug == slug))).scalar_one_or_none()
        if existing is not None:
            users = (await s.execute(select(User).where(User.tenant_id == existing.id))).scalars().all()
            return host, existing, {u.email.split("@")[0]: make_token(u.id, existing.id, 0) for u in users}
        tenant = Tenant(slug=slug, name=slug, status="active",
                        config={"features": {"intranet": True}})
        s.add(tenant)
        await s.flush()
        s.add(Domain(tenant_id=tenant.id, hostname=host, is_primary=True))
        owner = User(tenant_id=tenant.id, email=f"owner@{slug}.test", name="Owner",
                     password_hash=hash_pw("password123"), role="owner", status="active",
                     token_version=0)
        member = User(tenant_id=tenant.id, email=f"member@{slug}.test", name="Member",
                      password_hash=hash_pw("password123"), role="member", status="active",
                      token_version=0)
        s.add_all([owner, member])
        await s.flush()
        await bootstrap_intranet(s, tenant.id, workspace_name=slug, subdomain=slug,
                                 owner_email=owner.email)
        await s.commit()
        tokens = {
            "owner": make_token(owner.id, tenant.id, 0),
            "member": make_token(member.id, tenant.id, 0),
        }
        return host, tenant, tokens


async def _agent(slug: str, *, title="Real estate agent", office="Salt Lake County",
                 phone="801-555-0100", photo=True):
    """A roster row for the member account, with only the fields the test sets."""
    from app.models import IntranetRole
    async with SessionLocal() as s:
        tenant = (await s.execute(select(Tenant).where(Tenant.slug == slug))).scalar_one()
        user = (await s.execute(select(User).where(User.email == f"member@{slug}.test"))).scalar_one()
        member_role = (await s.execute(select(IntranetRole).where(
            IntranetRole.tenant_id == tenant.id, IntranetRole.key == "member",
        ))).scalar_one()
        row = IntranetMember(
            tenant_id=tenant.id, user_id=user.id, role_id=member_role.id,
            full_name="Ada Lovelace", email=user.email, title=title, office=office,
            phone=phone, status="Active", auth_source="Manual",
        )
        if photo:
            row.photo_key = f"intranet/{tenant.id}/people/ada.jpg"
            binder_storage.put(row.photo_key, b"headshot-bytes", "image/jpeg")
        s.add(row)
        await s.commit()


def test_the_profile_is_also_listed_a_field_per_line_with_its_blanks_marked():
    """The AI Studio page shows the profile a line at a time and says which blanks are the
    roster's to fill. The values are the same ones the copied block carries."""
    from types import SimpleNamespace
    member = SimpleNamespace(full_name="Ada Lovelace", title="Agent", office=None, phone="  ",
                             email="ada@example.test")
    rows = {row["label"]: row for row in ai_studio.profile_fields(member)}
    assert rows["Name"] == {"label": "Name", "value": "Ada Lovelace", "blank": False, "on_roster": True}
    assert rows["Office"]["value"] == "[office]" and rows["Office"]["blank"] is True
    assert rows["Phone"]["blank"] is True and rows["Phone"]["on_roster"] is True
    # The roster has no column for these, so they are always the person's own to fill.
    for label in ("Website", "Instagram", "Signature Look 1", "Signature Look 2", "Headshot"):
        assert rows[label]["blank"] is True and rows[label]["on_roster"] is False
    block = ai_studio.profile_block(member)
    for row in rows.values():
        assert row["value"] in block
    assert all(row["blank"] for row in ai_studio.profile_fields(None))


def test_the_profile_block_uses_roster_fields_and_leaves_the_rest_blank():
    member = IntranetMember(
        full_name="Ada Lovelace", title="Real estate agent", office="Salt Lake County",
        phone="801-555-0100", email="ada@liveutah.com",
    )
    block = ai_studio.profile_block(member)
    assert block == (
        "My Utah Life profile: Ada Lovelace, Real estate agent, Salt Lake County, "
        "801-555-0100, ada@liveutah.com, [site], [instagram]. "
        "Signature looks: [look 1] and [look 2]. Headshot: [where it's saved]."
    )
    assert "instagram.com" not in block
    assert ai_studio.profile_block(None).startswith("My Utah Life profile: [name], [title]")
    bare = IntranetMember(full_name="Ada Lovelace", email="ada@liveutah.com")
    missing = ai_studio.profile_block(bare)
    assert "[title]" in missing and "[office]" in missing and "[phone]" in missing
    assert ai_studio.project_name(member) == "Utah Life Content Studio — Ada Lovelace"
    assert ai_studio.project_name(None) == "Utah Life Content Studio — <Name>"


def test_a_notice_shows_until_this_person_has_the_current_file():
    assert ai_studio.notice_due(None, None) is False
    assert ai_studio.notice_due("new", None) is True
    assert ai_studio.notice_due("new", "old") is True
    assert ai_studio.notice_due("new", "new") is False


def test_the_zip_must_be_a_skill_package():
    ai_studio.validate_skill_zip(_zip(), "utah-life-agent-brand.zip")
    with pytest.raises(ai_studio.SkillFileError) as empty:
        ai_studio.validate_skill_zip(b"", "skill.zip")
    assert empty.value.field == "file"
    with pytest.raises(ai_studio.SkillFileError):
        ai_studio.validate_skill_zip(b"not a zip", "notes.zip")
    with pytest.raises(ai_studio.SkillFileError) as missing:
        ai_studio.validate_skill_zip(_zip("readme.txt"), "skill.zip")
    assert "SKILL.md" in missing.value.message
    with pytest.raises(ai_studio.SkillFileError):
        ai_studio.validate_skill_zip(_zip(), "skill.txt")


def test_the_migration_only_adds_tables():
    text = MIGRATION.read_text(encoding="utf-8")
    upgrade = text.split("def upgrade")[1].split("def downgrade")[0]
    assert "op.drop" not in upgrade
    assert "delete from" not in upgrade.lower()
    assert "op.delete" not in upgrade.lower()
    assert "intranet_ai_skill_release" in upgrade
    assert "intranet_ai_skill_download" in upgrade
    assert 'down_revision: Union[str, None] = "0116_clear_who_quotes"' in text
    assert 'revision: str = "0117_ai_skill"' in text


async def test_only_utah_life_admins_can_publish_a_skill_and_agents_download_it():
    host, tenant, tokens = await _workspace("utah-life")
    other_host, _, other = await _workspace("other-life")
    await _agent("utah-life")

    async with _client() as c:
        refused = await c.get("/api/console/ai-skill", headers=_H(tokens["member"], host))
        assert refused.status_code == 403
        hidden = await c.get("/api/console/ai-skill", headers=_H(other["owner"], other_host))
        assert hidden.status_code == 404
        portal_hidden = await c.get("/api/v1/intranet/ai-studio", headers=_H(other["owner"], other_host))
        assert portal_hidden.status_code == 404

        bad = await c.post(
            "/api/console/ai-skill", headers=_H(tokens["owner"], host),
            data={"version_label": "", "changelog": ""},
            files={"file": ("skill.zip", _zip(), "application/zip")})
        assert bad.status_code == 422

        first_bytes = _zip(body=b"v1")
        first = await c.post(
            "/api/console/ai-skill", headers=_H(tokens["owner"], host),
            data={"version_label": "v1", "changelog": "First skill file."},
            files={"file": ("utah-life-agent-brand.zip", first_bytes, "application/zip")})
        assert first.status_code == 200, first.text
        assert first.json()["current"]["version_label"] == "v1"
        assert first.json()["current"]["changelog"] == "First skill file."

        page = await c.get("/api/v1/intranet/ai-studio", headers=_H(tokens["member"], host))
        assert page.status_code == 200, page.text
        body = page.json()
        assert body["notice"] is True
        assert body["current"]["version_label"] == "v1"
        assert body["profile_block"] == (
            "My Utah Life profile: Ada Lovelace, Real estate agent, Salt Lake County, "
            "801-555-0100, member@utah-life.test, [site], [instagram]. "
            "Signature looks: [look 1] and [look 2]. Headshot: [where it's saved]."
        )
        assert "utah-life-agent-brand" in body["project_instructions"]
        assert body["setup_line"] == "set me up"
        assert body["project_name"] == "Utah Life Content Studio — Ada Lovelace"
        assert body["training_url"] == "https://learn.amplifiedimpact.io"
        assert body["headshot"]["filename"] == "ada-lovelace-headshot.jpg"
        assert body["on_roster"] is True

        download = await c.get("/api/v1/intranet/ai-studio/skill", headers=_H(tokens["member"], host))
        assert download.status_code == 200
        assert download.content == first_bytes
        assert "attachment" in download.headers["content-disposition"]
        quiet = await c.get("/api/v1/intranet/ai-studio", headers=_H(tokens["member"], host))
        assert quiet.json()["notice"] is False
        assert quiet.json()["downloaded_version_label"] == "v1"

        photo = await c.get("/api/v1/intranet/ai-studio/headshot", headers=_H(tokens["member"], host))
        assert photo.status_code == 200
        assert photo.content == b"headshot-bytes"
        assert "attachment" in photo.headers["content-disposition"]
        assert photo.headers["content-disposition"].endswith('filename="ada-lovelace-headshot.jpg"')

        second = await c.post(
            "/api/console/ai-skill", headers=_H(tokens["owner"], host),
            data={"version_label": "v2", "changelog": "Updated the skill."},
            files={"file": ("utah-life-agent-brand.zip", _zip(body=b"v2"), "application/zip")})
        assert second.status_code == 200, second.text
        assert [item["version_label"] for item in second.json()["versions"]] == ["v2", "v1"]

        again = await c.get("/api/v1/intranet/ai-studio", headers=_H(tokens["member"], host))
        assert again.json()["notice"] is True
        assert again.json()["current"]["version_label"] == "v2"
        assert again.json()["downloaded_version_label"] == "v1"
        # The page's own additions: when they downloaded, what came before, the profile by line.
        assert again.json()["downloaded_at"]
        assert again.json()["earlier_versions"] == [{
            "version_label": "v1", "changelog": "First skill file.",
            "updated_at": again.json()["earlier_versions"][0]["updated_at"]}]
        assert [row["label"] for row in again.json()["profile_fields"]][:5] == [
            "Name", "Title", "Office", "Phone", "Email"]
        assert first.json()["current"]["id"] != again.json()["current"]["id"]

        # Which setup steps this person has ticked is kept with their other portal state.
        saved = await c.put("/api/v1/intranet/state/ai_studio", headers=_H(tokens["member"], host),
                            json={"state_key": "global",
                                  "value": {"skill": again.json()["current"]["id"], "project": True}})
        assert saved.status_code == 200, saved.text
        read = await c.get("/api/v1/intranet/state/ai_studio", headers=_H(tokens["member"], host))
        assert read.json()["value"] == {"skill": again.json()["current"]["id"], "project": True}

    async with SessionLocal() as s:
        count = (await s.execute(select(func.count()).select_from(IntranetAiSkillRelease).where(
            IntranetAiSkillRelease.tenant_id == tenant.id))).scalar_one()
        assert count == 2
        downloads = (await s.execute(select(func.count()).select_from(IntranetAiSkillDownload).where(
            IntranetAiSkillDownload.tenant_id == tenant.id))).scalar_one()
        assert downloads == 1


async def test_a_person_with_no_roster_photo_is_told_rather_than_given_a_file():
    host, _, tokens = await _workspace("utah-life")
    async with _client() as c:
        missing = await c.get("/api/v1/intranet/ai-studio/headshot",
                              headers=_H(tokens["owner"], host))
        # The owner is on the roster from bootstrap, and has no photo.
        assert missing.status_code == 404
        page = await c.get("/api/v1/intranet/ai-studio", headers=_H(tokens["owner"], host))
        assert page.json()["headshot"] is None
        assert page.json()["on_roster"] is True
        assert "[phone]" in page.json()["profile_block"]
