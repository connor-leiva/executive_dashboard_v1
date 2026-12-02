"""Utah Life AI Studio: one skill zip for the workspace, and each person's own profile block.

The skill file is the shared brain. Each agent keeps a Claude project and a profile
block of their own. This module does not invent a phone, a site, an Instagram handle,
a signature look, or a place the headshot was saved. A field the roster does not have
stays as the blank the skill's setup line already uses.

Only the utah-life workspace. Callers check the tenant before they get here.
"""
from __future__ import annotations

import io
import re
import uuid
import zipfile
from datetime import datetime, timezone

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..models import IntranetAiSkillDownload, IntranetAiSkillRelease, IntranetMember, User
from . import binder_storage

UTAH_LIFE_SLUG = "utah-life"
SKILL_KEY = "utah-life-agent-brand"
TRAINING_URL = "https://learn.amplifiedimpact.io"
MAX_ZIP_BYTES = 20 * 1024 * 1024
MAX_LABEL = 40
MAX_CHANGELOG = 500

# The skill's own setup line (SKILL.md, section 1). Missing roster fields keep these
# tokens so the agent can see what to fill. They are blanks, not guesses.
_BLANKS = {
    "name": "[name]",
    "title": "[title]",
    "office": "[office]",
    "phone": "[phone]",
    "email": "[email]",
    "site": "[site]",
    "instagram": "[instagram]",
    "look_1": "[look 1]",
    "look_2": "[look 2]",
    "headshot": "[where it's saved]",
}

PROJECT_INSTRUCTIONS = (
    "Use the utah-life-agent-brand skill for every post, carousel, Story, flier and postcard.\n"
    "\n"
    "The skill is the brand. Follow it. Do not invent a price, a stat, a review or a sale "
    "result. Do not put this agent's name, phone, email or headshot in these instructions.\n"
    "\n"
    "When I say \"set me up\", run the skill's first-time setup before making anything else. "
    "Read the profile block in my personal Claude memory and refill ula_kit/agent.json from it. "
    "If a field in that block is still in brackets, ask me for it in one message.\n"
    "\n"
    "My profile stays in my personal Claude memory, not in this project."
)

SETUP_LINE = "set me up"


class SkillFileError(ValueError):
    def __init__(self, field: str, message: str):
        super().__init__(message)
        self.field = field
        self.message = message


def _text(value) -> str | None:
    text = " ".join(str(value or "").split())
    return text or None


def profile_block(member: IntranetMember | None) -> str:
    """The skill's section 1 line, filled from the roster where the roster has a value."""
    def field(attr: str, key: str) -> str:
        if member is None:
            return _BLANKS[key]
        return _text(getattr(member, attr, None)) or _BLANKS[key]

    return (
        f"My Utah Life profile: {field('full_name', 'name')}, {field('title', 'title')}, "
        f"{field('office', 'office')}, {field('phone', 'phone')}, {field('email', 'email')}, "
        f"{_BLANKS['site']}, {_BLANKS['instagram']}. "
        f"Signature looks: {_BLANKS['look_1']} and {_BLANKS['look_2']}. "
        f"Headshot: {_BLANKS['headshot']}."
    )


# The same profile, a field per line, for the AI Studio page: what the roster has, and which
# fields are still the blanks the person fills after pasting. The copied text stays
# profile_block() above, because that sentence is the one the skill's setup reads.
_PROFILE_ROWS = (
    ("Name", "full_name", "name"),
    ("Title", "title", "title"),
    ("Office", "office", "office"),
    ("Phone", "phone", "phone"),
    ("Email", "email", "email"),
    ("Website", None, "site"),
    ("Instagram", None, "instagram"),
    ("Signature Look 1", None, "look_1"),
    ("Signature Look 2", None, "look_2"),
    ("Headshot", None, "headshot"),
)


def profile_fields(member: IntranetMember | None) -> list[dict]:
    """Each line of the profile: its label, its value, and whether that value is a blank.
    `on_roster` is false for a field the roster has no column for, so the page can tell
    "missing from your roster entry" from "always yours to fill"."""
    rows = []
    for label, attr, key in _PROFILE_ROWS:
        value = _text(getattr(member, attr, None)) if (member is not None and attr) else None
        rows.append({"label": label, "value": value or _BLANKS[key], "blank": value is None,
                     "on_roster": attr is not None})
    return rows


def project_name(member: IntranetMember | None) -> str:
    name = _text(getattr(member, "full_name", None)) if member is not None else None
    return f"Utah Life Content Studio — {name or '<Name>'}"


def notice_due(current_id, downloaded_id) -> bool:
    """True when a skill file exists and this person has not downloaded that file."""
    if current_id is None:
        return False
    return str(downloaded_id or "") != str(current_id)


def headshot_filename(member: IntranetMember | None) -> str | None:
    if member is None or not member.photo_key:
        return None
    ext = member.photo_key.rsplit(".", 1)[-1].lower()
    if ext not in {"png", "jpg", "jpeg", "webp"}:
        ext = "jpg"
    if ext == "jpeg":
        ext = "jpg"
    stem = re.sub(r"[^A-Za-z0-9]+", "-", _text(member.full_name) or "headshot").strip("-").lower()
    return f"{stem or 'headshot'}-headshot.{ext}"


def _media(key: str) -> str:
    return {"png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg",
            "webp": "image/webp"}.get(key.rsplit(".", 1)[-1].lower(), "image/jpeg")


def clean_label(value) -> str:
    label = _text(value)
    if not label:
        raise SkillFileError("version_label", "Enter a version label.")
    if len(label) > MAX_LABEL:
        raise SkillFileError("version_label", f"At most {MAX_LABEL} characters.")
    return label


def clean_changelog(value) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    text = " ".join(text.split())
    if len(text) > MAX_CHANGELOG:
        raise SkillFileError("changelog", f"At most {MAX_CHANGELOG} characters.")
    return text


def validate_skill_zip(data: bytes, filename: str) -> str:
    """A zip that contains a SKILL.md. Returns a safe filename."""
    name = binder_storage.safe_filename(filename or "skill.zip")
    if not name.lower().endswith(".zip"):
        raise SkillFileError("file", "Upload a .zip file.")
    if not data:
        raise SkillFileError("file", "That file is empty.")
    if len(data) > MAX_ZIP_BYTES:
        raise SkillFileError("file", "The zip must be 20 MB or smaller.")
    if not data.startswith(b"PK"):
        raise SkillFileError("file", "That file is not a zip.")
    try:
        archive = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile:
        raise SkillFileError("file", "That file is not a zip.")
    names = [item for item in archive.namelist() if item and not item.endswith("/")]
    if any(part == ".." or item.startswith("/") for item in names for part in item.split("/")):
        raise SkillFileError("file", "That zip is not a skill package.")
    if not any(item.rsplit("/", 1)[-1] == "SKILL.md" for item in names):
        raise SkillFileError("file", "The zip needs a SKILL.md file.")
    return name


def _iso(value) -> str | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.isoformat()
    return str(value)


def _release_out(row: IntranetAiSkillRelease) -> dict:
    return {
        "id": str(row.id),
        "version_label": row.version_label,
        "changelog": row.changelog,
        "filename": row.filename,
        "byte_size": int(row.byte_size or 0),
        "updated_at": _iso(row.created_at),
    }


async def _member_for(s: AsyncSession, user: User) -> IntranetMember | None:
    """The roster row this session is. A support view names that row (the same rule as
    the rest of the portal), so the profile block is theirs and not the viewer's."""
    viewing = getattr(user, "view_as_member_id", None)
    if viewing is not None:
        return (await s.execute(select(IntranetMember).where(
            IntranetMember.tenant_id == user.tenant_id,
            IntranetMember.id == viewing,
            IntranetMember.status != "Removed",
        ))).scalars().first()
    email = (user.email or "").strip().lower()
    return (await s.execute(select(IntranetMember).where(
        IntranetMember.tenant_id == user.tenant_id,
        IntranetMember.status != "Removed",
        or_(IntranetMember.user_id == user.id, IntranetMember.email == email),
    ))).scalars().first()


async def current_release(s: AsyncSession, tenant_id) -> IntranetAiSkillRelease | None:
    return (await s.execute(select(IntranetAiSkillRelease).where(
        IntranetAiSkillRelease.tenant_id == tenant_id,
    ).order_by(IntranetAiSkillRelease.created_at.desc(),
               IntranetAiSkillRelease.id.desc()))).scalars().first()


async def _download_row(s: AsyncSession, tenant_id, user_id) -> IntranetAiSkillDownload | None:
    return (await s.execute(select(IntranetAiSkillDownload).where(
        IntranetAiSkillDownload.tenant_id == tenant_id,
        IntranetAiSkillDownload.user_id == user_id,
    ))).scalars().first()


async def portal_payload(s: AsyncSession, user: User) -> dict:
    member = await _member_for(s, user)
    current = await current_release(s, user.tenant_id)
    downloaded = await _download_row(s, user.tenant_id, user.id)
    downloaded_release = None
    if downloaded is not None:
        downloaded_release = await s.get(IntranetAiSkillRelease, downloaded.release_id)
        if downloaded_release is not None and downloaded_release.tenant_id != user.tenant_id:
            downloaded_release = None
    filename = headshot_filename(member)
    earlier = (await s.execute(select(IntranetAiSkillRelease).where(
        IntranetAiSkillRelease.tenant_id == user.tenant_id,
    ).order_by(IntranetAiSkillRelease.created_at.desc(),
               IntranetAiSkillRelease.id.desc()).limit(11))).scalars().all()
    return {
        # What changed before the current file, newest first, for "Earlier Versions".
        "earlier_versions": [
            {"version_label": row.version_label, "changelog": row.changelog,
             "updated_at": _iso(row.created_at)}
            for row in earlier if current is None or row.id != current.id][:10],
        "downloaded_at": _iso(downloaded.downloaded_at) if downloaded is not None else None,
        "profile_fields": profile_fields(member),
        "skill_key": SKILL_KEY,
        "training_url": TRAINING_URL,
        "current": _release_out(current) if current is not None else None,
        "downloaded_version_label": (
            downloaded_release.version_label if downloaded_release is not None else None),
        "notice": notice_due(
            current.id if current is not None else None,
            downloaded.release_id if downloaded is not None else None),
        "profile_block": profile_block(member),
        "project_instructions": PROJECT_INSTRUCTIONS,
        "setup_line": SETUP_LINE,
        "project_name": project_name(member),
        "on_roster": member is not None,
        "headshot": (
            {"url": "/intranet/ai-studio/headshot", "filename": filename}
            if filename else None),
    }


async def mark_downloaded(s: AsyncSession, user: User, release: IntranetAiSkillRelease) -> None:
    row = await _download_row(s, user.tenant_id, user.id)
    now = datetime.now(timezone.utc)
    if row is None:
        s.add(IntranetAiSkillDownload(
            tenant_id=user.tenant_id, user_id=user.id, release_id=release.id, downloaded_at=now))
    else:
        row.release_id = release.id
        row.downloaded_at = now
    await s.commit()


async def skill_bytes(s: AsyncSession, user: User) -> tuple[bytes, IntranetAiSkillRelease]:
    release = await current_release(s, user.tenant_id)
    if release is None or not binder_storage.exists(release.storage_key):
        raise SkillFileError("file", "No skill file has been uploaded yet.")
    return binder_storage.read(release.storage_key), release


async def headshot_bytes(s: AsyncSession, user: User) -> tuple[bytes, str, str]:
    member = await _member_for(s, user)
    filename = headshot_filename(member)
    if member is None or not filename or not member.photo_key or not binder_storage.exists(member.photo_key):
        raise SkillFileError("headshot", "No headshot is saved on your roster entry.")
    return binder_storage.read(member.photo_key), filename, _media(member.photo_key)


async def console_payload(s: AsyncSession, tenant_id) -> dict:
    rows = (await s.execute(select(IntranetAiSkillRelease).where(
        IntranetAiSkillRelease.tenant_id == tenant_id,
    ).order_by(IntranetAiSkillRelease.created_at.desc(),
               IntranetAiSkillRelease.id.desc()))).scalars().all()
    return {
        "skill_key": SKILL_KEY,
        "current": _release_out(rows[0]) if rows else None,
        "versions": [_release_out(row) for row in rows],
    }


async def add_release(s: AsyncSession, *, tenant_id, user_id, data: bytes, filename: str,
                      version_label: str, changelog: str | None) -> IntranetAiSkillRelease:
    label = clean_label(version_label)
    note = clean_changelog(changelog)
    safe = validate_skill_zip(data, filename)
    release_id = uuid.uuid4()
    key = f"intranet/{tenant_id}/ai-skill/{release_id}/{safe}"
    binder_storage.put(key, data, "application/zip")
    row = IntranetAiSkillRelease(
        id=release_id,
        tenant_id=tenant_id,
        version_label=label,
        changelog=note,
        storage_key=key,
        filename=safe,
        content_type="application/zip",
        byte_size=len(data),
        uploaded_by_user_id=user_id,
        # Set here, not by the database clock. SQLite's now() is whole seconds, so two
        # uploads in the same second would not have a newest one.
        created_at=datetime.now(timezone.utc),
    )
    s.add(row)
    await s.flush()
    return row
