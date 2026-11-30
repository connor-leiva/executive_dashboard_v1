"""The name a member's browser saves a lesson handout under.

The portal was saving the handout title as typed. A title with no extension saved with none,
and a title that already ended in ``.pdf`` would become ``.pdf.pdf`` if the extension were
appended blindly. The download route and the portal use the same name.
"""
from __future__ import annotations

import re
from urllib.parse import quote

# Characters Windows and the Content-Disposition quoted string both refuse.
_INVALID = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_EXT = re.compile(r"\.([A-Za-z0-9]{1,8})$")

# Types a handout actually is. The subtype is not always the extension (jpeg, not jpg).
_TYPE_EXT = {
    "application/pdf": "pdf",
    "image/jpeg": "jpg",
    "image/jpg": "jpg",
    "image/png": "png",
    "image/webp": "webp",
    "image/gif": "gif",
    "text/plain": "txt",
    "text/csv": "csv",
    "application/zip": "zip",
    "application/msword": "doc",
    "application/vnd.ms-excel": "xls",
    "application/vnd.ms-powerpoint": "ppt",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": "docx",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": "xlsx",
    "application/vnd.openxmlformats-officedocument.presentationml.presentation": "pptx",
}


def _extension(filename: str | None, content_type: str | None) -> str:
    stored = (filename or "").replace("\\", "/").rsplit("/", 1)[-1]
    found = _EXT.search(stored)
    if found:
        return found.group(1).lower()
    kind = (content_type or "").split(";", 1)[0].strip().lower()
    return _TYPE_EXT.get(kind, "")


def download_filename(title: str | None, filename: str | None = None,
                      content_type: str | None = None) -> str:
    """Title, plus the file's extension when the title does not already end in it.

    Invalid filename characters are removed. An en dash is not one of them and stays,
    so the UTF-8 name and the ASCII fallback can disagree on purpose.
    """
    stored = (filename or "").replace("\\", "/").rsplit("/", 1)[-1].strip()
    base = _INVALID.sub("", (title or "").strip())
    base = re.sub(r"\s+", " ", base).strip(" .")
    if not base:
        base = _INVALID.sub("", stored).strip(" .") or "download"
    ext = _extension(filename, content_type)
    if ext and not base.lower().endswith("." + ext):
        base = f"{base}.{ext}"
    return base[:200]


def content_disposition(name: str) -> str:
    """attachment header: an ASCII filename plus RFC 5987 filename* for the real name."""
    ascii_name = "".join(
        ch if 32 <= ord(ch) < 127 and ch not in {'"', "\\"} else "-"
        for ch in name
    )
    ascii_name = re.sub(r"-{2,}", "-", ascii_name).strip(" -") or "download"
    encoded = quote(name, safe="")
    return f"attachment; filename=\"{ascii_name}\"; filename*=UTF-8''{encoded}"
