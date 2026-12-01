"""Native lesson video: where the file lives, who may watch it, and how it is uploaded.

Playback is never a stable public URL. A member who is allowed the lesson receives a grant:

* a short-lived signed GET against the bucket, when object storage is configured — the video
  element then requests byte ranges directly from storage, which is what makes seeking work
  for a multi-gigabyte file without proxying it through the API;
* otherwise a ticket on our own stream route, which answers Range itself. That is the dev and
  test path. The ticket is HMAC'd with the app secret and bound to one lesson, so a URL copied
  out of the player expires and cannot be pointed at a different lesson.

The storage key stays on the row. It is not a URL and it is not put in the member payload.
"""
from __future__ import annotations

import hashlib
import hmac
import math
import os
import re
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException
from fastapi.responses import Response, StreamingResponse

from ..config import settings
from ..services import binder_storage, object_store

# What a browser will actually play in <video>. Checked from the bytes, not the filename.
VIDEO_TYPES = {
    "video/mp4": ".mp4",
    "video/webm": ".webm",
    "video/quicktime": ".mov",
    "video/ogg": ".ogv",
}
EXTENSIONS = {ext: ctype for ctype, ext in VIDEO_TYPES.items()}
EXTENSIONS[".m4v"] = "video/mp4"

_RANGE = re.compile(r"^bytes=(\d*)-(\d*)$")
_CHUNK = 256 * 1024


def max_bytes() -> int:
    return max(1, int(settings.VIDEO_MAX_BYTES or 0))


def part_bytes() -> int:
    return max(5 * 1024 * 1024, int(settings.VIDEO_PART_BYTES or 0))


def ttl_seconds() -> int:
    return max(60, int(settings.VIDEO_URL_TTL_SECONDS or 0))


def sniff(header: bytes) -> str | None:
    """The content type this header can be, or None.

    ``ftyp`` at offset 4 is an ISO BMFF file: MP4, M4V and QuickTime. WebM/Matroska starts
    with the EBML magic. Ogg starts with ``OggS``. Anything else is refused — a renamed HTML
    file must not be stored as a video and served back inline.
    """
    if len(header) >= 12 and header[4:8] == b"ftyp":
        if header[8:12] == b"qt  ":
            return "video/quicktime"
        return "video/mp4"
    if header.startswith(b"\x1a\x45\xdf\xa3"):
        return "video/webm"
    if header.startswith(b"OggS"):
        return "video/ogg"
    return None


def sniff_key(key: str) -> str | None:
    try:
        return sniff(object_store.read_prefix(key, 32))
    except Exception:
        return None


def storage_key(tenant_id, lesson_id, filename: str) -> str:
    """``videos/{tenant}/{lesson}/{uuid}-{name}``. The uuid makes a replaced file a new object."""
    safe = binder_storage.safe_filename(filename)
    stem, dot, ext = safe.rpartition(".")
    ext = f".{ext.lower()}" if dot else ""
    if ext not in EXTENSIONS:
        ext = ".mp4"
        stem = safe
    stem = (stem or "video")[:80]
    return f"videos/{tenant_id}/{lesson_id}/{uuid.uuid4().hex}-{stem}{ext}"


def key_owned(key: str | None, tenant_id, lesson_id) -> bool:
    """The key is one this lesson is allowed to point at. A poisoned row cannot read an arbitrary object."""
    if not key or ".." in key:
        return False
    prefix = f"videos/{tenant_id}/{lesson_id}/"
    rest = key[len(prefix):] if key.startswith(prefix) else ""
    return bool(rest) and "/" not in rest


def _secret() -> bytes:
    return (settings.APP_SECRET or "").encode()


def issue_ticket(tenant_id, lesson_id, *, ttl: int | None = None) -> tuple[str, datetime]:
    expires = datetime.now(timezone.utc) + timedelta(seconds=ttl_seconds() if ttl is None else ttl)
    exp = int(expires.timestamp())
    msg = f"{tenant_id}|{lesson_id}|{exp}".encode()
    sig = hmac.new(_secret(), msg, hashlib.sha256).hexdigest()
    return f"{exp}.{sig}", expires


def ticket_ok(ticket: str | None, tenant_id, lesson_id, *, now: datetime | None = None) -> bool:
    if not ticket or "." not in ticket:
        return False
    exp_s, sig = ticket.split(".", 1)
    try:
        exp = int(exp_s)
    except ValueError:
        return False
    current = now or datetime.now(timezone.utc)
    if exp < int(current.timestamp()):
        return False
    msg = f"{tenant_id}|{lesson_id}|{exp}".encode()
    expected = hmac.new(_secret(), msg, hashlib.sha256).hexdigest()
    return hmac.compare_digest(sig, expected)


def player_payload(lesson) -> dict | None:
    """What the portal and the console both put on ``lesson.player``.

    An uploaded file wins over a pasted URL: the file is the copy Axcion holds, and the URL is
    the old host. A reading lesson still has no player. ``stream`` is the authenticated grant
    the page fetches when the lesson opens — not a URL that was signed when the library loaded,
    which would expire while somebody was still choosing a lesson.
    """
    from . import lesson_media

    kind = (getattr(lesson, "kind", None) or "video").strip().lower()
    if kind == "reading":
        return None
    key = getattr(lesson, "video_storage_key", None)
    # A live session or a task is a link or nothing (lesson_media.resolve), even if a file was
    # uploaded while it was still a video; re-typing it back to video brings the file back.
    if key and kind not in lesson_media.NOT_VIDEO:
        return {
            "mode": "video",
            "url": None,
            "label": lesson_media.source_name("HERE"),
            "reason": None,
            "stream": f"/intranet/lessons/{lesson.id}/video",
        }
    return lesson_media.resolve(
        getattr(lesson, "source_type", None), getattr(lesson, "source_ref", None), kind=kind)


def lesson_is_open(lesson, resolved_sections: list[dict], scope: list, done: set[str], *,
                   sequential: bool) -> bool:
    """Whether this member may open the file, given the section rules and sequential order.

    A lesson filed under a section that is not in ``resolved_sections`` is closed: that section
    is unpublished or not part of the course. ``sequential`` only looks at the lessons in the
    same section (or the ungrouped lessons, when this one has no section) — the same boundary
    the portal uses, so Day 2's first video is not locked on Day 1.
    """
    if getattr(lesson, "section_id", None):
        info = next((s for s in resolved_sections
                     if s.get("id") == str(lesson.section_id)), None)
        if info is None or not info.get("released"):
            return False
    if not sequential:
        return True
    ids = [str(getattr(item, "id", item)) for item in scope]
    try:
        index = ids.index(str(lesson.id))
    except ValueError:
        return False
    return all(earlier in done for earlier in ids[:index])


def playback_grant(lesson) -> dict:
    """The JSON a signed-in caller is given. Caller has already decided they may watch."""
    key = lesson.video_storage_key
    content_type = lesson.video_content_type or "video/mp4"
    filename = binder_storage.safe_filename(lesson.video_filename or "lesson.mp4")
    expires = datetime.now(timezone.utc) + timedelta(seconds=ttl_seconds())
    if object_store.using_s3():
        url = object_store.presign_get(
            key, expires=ttl_seconds(), content_type=content_type, filename=filename)
    else:
        ticket, expires = issue_ticket(lesson.tenant_id, lesson.id)
        url = f"/intranet/lessons/{lesson.id}/video/file?ticket={ticket}"
    return {
        "url": url,
        "expires_at": expires.isoformat(),
        "content_type": content_type,
    }


def _parse_range(header: str | None, size: int) -> tuple[int, int] | None:
    """``None`` means the whole object. ValueError means the range cannot be satisfied."""
    if not header:
        return None
    header = header.strip()
    if "," in header:
        raise ValueError("multiple ranges are not supported")
    match = _RANGE.match(header)
    if not match:
        raise ValueError("unsatisfiable")
    start_s, end_s = match.group(1), match.group(2)
    if start_s == "" and end_s == "":
        raise ValueError("unsatisfiable")
    if start_s == "":
        length = int(end_s)
        if length <= 0:
            raise ValueError("unsatisfiable")
        start = max(0, size - length)
        end = size - 1
    else:
        start = int(start_s)
        end = int(end_s) if end_s else size - 1
    if start >= size or start < 0 or end < start:
        raise ValueError("unsatisfiable")
    return start, min(end, size - 1)


def _headers(content_type: str, filename: str, size: int, span: tuple[int, int] | None) -> dict:
    headers = {
        "Accept-Ranges": "bytes",
        "Content-Disposition": f'inline; filename="{filename}"',
        "X-Content-Type-Options": "nosniff",
        "Cache-Control": "private, max-age=300",
        "Referrer-Policy": "no-referrer",
    }
    if span is None:
        headers["Content-Length"] = str(size)
        return headers
    start, end = span
    headers["Content-Length"] = str(end - start + 1)
    headers["Content-Range"] = f"bytes {start}-{end}/{size}"
    return headers


def file_response(key: str, *, range_header: str | None, content_type: str, filename: str,
                  head: bool = False) -> Response:
    """Serve a filesystem object with Range. Object storage is signed instead of proxied."""
    info = object_store.head(key)
    if info is None:
        raise HTTPException(404, "Not found")
    size = int(info["size"])
    if size <= 0:
        raise HTTPException(404, "Not found")
    try:
        span = _parse_range(range_header, size)
    except ValueError:
        return Response(status_code=416, headers={"Content-Range": f"bytes */{size}"})
    headers = _headers(content_type, filename, size, span)
    if head:
        # A metadata probe. The whole length, so a player can decide whether to range.
        return Response(status_code=200, media_type=content_type,
                        headers=_headers(content_type, filename, size, None))

    def chunks():
        start, end = (0, size - 1) if span is None else span
        remaining = end - start + 1
        with object_store.open_local(key) as fh:
            fh.seek(start)
            while remaining > 0:
                blob = fh.read(min(_CHUNK, remaining))
                if not blob:
                    break
                remaining -= len(blob)
                yield blob

    return StreamingResponse(
        chunks(), status_code=206 if span is not None else 200,
        media_type=content_type, headers=headers)


def part_plan(byte_size: int) -> list[dict]:
    """Inclusive-exclusive slices. Part size grows if 10,000 parts would not cover the file."""
    size = part_bytes()
    count = max(1, math.ceil(byte_size / size))
    if count > 10_000:
        size = math.ceil(byte_size / 10_000)
        count = math.ceil(byte_size / size)
    parts = []
    for number in range(1, count + 1):
        start = (number - 1) * size
        end = min(byte_size, start + size)
        parts.append({"number": number, "start": start, "end": end})
    return parts


def _declared_type(content_type: str | None, filename: str) -> str:
    raw = (content_type or "").split(";")[0].strip().lower()
    if raw in VIDEO_TYPES:
        return raw
    ext = os.path.splitext(filename or "")[1].lower()
    if ext in EXTENSIONS:
        return EXTENSIONS[ext]
    raise HTTPException(422, {"errors": [{
        "field": "file",
        "message": "Upload an MP4, MOV, WebM or Ogg video.",
    }]})


def begin_upload(*, tenant_id, lesson_id, filename: str, content_type: str | None,
                 byte_size: int, resume: dict | None = None) -> dict:
    """The console's first call. Direct-to-bucket when a bucket is configured, else proxy."""
    if byte_size <= 0:
        raise HTTPException(422, {"errors": [{"field": "file", "message": "That file is empty."}]})
    if byte_size > max_bytes():
        limit = max(1, max_bytes() // (1024 * 1024))
        raise HTTPException(422, {"errors": [{
            "field": "file",
            "message": f"Larger than {limit} MB.",
        }]})
    ctype = _declared_type(content_type, filename)
    safe = binder_storage.safe_filename(filename)
    if not object_store.using_s3():
        return {"mode": "proxy", "max_bytes": max_bytes(), "content_type": ctype}

    expires = 60 * 60
    parts = part_plan(byte_size)
    resumed = False
    key = None
    upload_id = None
    if resume and resume.get("key") and resume.get("upload_id"):
        if key_owned(resume["key"], tenant_id, lesson_id) and object_store.multipart_open(
                resume["key"], resume["upload_id"]):
            key = resume["key"]
            upload_id = resume["upload_id"]
            resumed = True
        else:
            raise HTTPException(409, "That upload has expired. Start it again.")
    if key is None:
        # A single PUT for a small file. Past one part, multipart so a dropped connection can resume.
        if len(parts) == 1:
            key = storage_key(tenant_id, lesson_id, safe)
            return {
                "mode": "put",
                "key": key,
                "url": object_store.presign_put(key, expires=expires, content_type=ctype),
                "headers": {"Content-Type": ctype},
                "content_type": ctype,
                "max_bytes": max_bytes(),
            }
        key = storage_key(tenant_id, lesson_id, safe)
        upload_id = object_store.create_multipart(key, ctype)
    signed = []
    for part in parts:
        signed.append({
            **part,
            "url": object_store.presign_part(key, upload_id, part["number"], expires=expires),
        })
    return {
        "mode": "multipart",
        "key": key,
        "upload_id": upload_id,
        "content_type": ctype,
        "part_size": parts[0]["end"] - parts[0]["start"] if parts else part_bytes(),
        "parts": signed,
        "resumed": resumed,
        "max_bytes": max_bytes(),
    }


def finish_upload(*, tenant_id, lesson_id, key: str, upload_id: str | None,
                  parts: list[dict] | None) -> dict:
    """Complete a direct-to-bucket upload and return the sniffed type and size. Caller stores them."""
    if not key_owned(key, tenant_id, lesson_id):
        raise HTTPException(422, {"errors": [{
            "field": "key", "message": "That upload does not belong to this lesson.",
        }]})
    if upload_id:
        if not parts:
            raise HTTPException(422, {"errors": [{
                "field": "parts", "message": "The upload has no completed parts.",
            }]})
        object_store.complete_multipart(key, upload_id, parts)
    info = object_store.head(key)
    if info is None or info["size"] <= 0:
        raise HTTPException(422, {"errors": [{
            "field": "file", "message": "The upload did not arrive.",
        }]})
    if info["size"] > max_bytes():
        object_store.delete(key)
        limit = max(1, max_bytes() // (1024 * 1024))
        raise HTTPException(422, {"errors": [{
            "field": "file", "message": f"Larger than {limit} MB.",
        }]})
    sniffed = sniff_key(key)
    if sniffed is None:
        object_store.delete(key)
        if upload_id:
            pass  # already completed; the object itself is removed
        raise HTTPException(422, {"errors": [{
            "field": "file",
            "message": "That file is not an MP4, MOV, WebM or Ogg video.",
        }]})
    return {"content_type": sniffed, "byte_size": info["size"]}
