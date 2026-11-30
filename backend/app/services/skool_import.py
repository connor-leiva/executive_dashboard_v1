"""Turn a Skool classroom inventory into Axcion courses, sections and lessons.

The inventory is the markdown capture (classroom.md) plus one markdown file of lesson text per
course. This module only plans and writes rows. It does not download Skool's videos — those are
signed Mux URLs that expire — and it does not delete anything. A second run updates the same
rows, matched on course title, section name, and lesson title.

Empty lessons titled "New page" are stored as unpublished drafts with no body. Every other
lesson is published. Loom, Vimeo and YouTube URLs use the embed types the player already
understands. A native Skool video becomes a hosted lesson with no file yet; the manifest lists
those lesson ids so a later ``--attach-videos`` can fill them.
"""
from __future__ import annotations

import csv
import datetime as dt
import json
import re
import uuid
from dataclasses import dataclass, field
from html import escape
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..models import IntranetCourse, IntranetCourseSection, IntranetLesson
from . import lesson_richtext
from .lesson_video import EXTENSIONS, sniff

TOP_LEVEL = {"", "(top level)", "(top level, no module)", "top level"}
PLACEHOLDER_TITLES = {"new page"}
COURSE_SORT_BASE = 200
CATEGORY = "Training"

# Text files are not a slug of the course title in every case (the FUB course, Sales Relevancy).
TEXT_FILES = {
    "welcome to utah life": "welcome-to-utah-life.md",
    "join exp": "join-exp.md",
    "base camp": "base-camp.md",
    "onboarding": "onboarding.md",
    "sales relevancy (script + conversion)": "sales-relevancy.md",
    "lead flow + crm mastery": "lead-flow-crm-mastery.md",
    "buyer process": "buyer-process.md",
    "listing process": "listing-process.md",
    "marketing + personal brand": "marketing-personal-brand.md",
    "transaction + contract training": "transaction-contract-training.md",
    "(fub) follow up boss": "fub-follow-up-boss.md",
    "zillow": "zillow.md",
    "sisu": "sisu.md",
    "the edge replays": "the-edge-replays.md",
    "justintime replay": "justintime-replay.md",
    "training replays": "training-replays.md",
    "utah life ambassador": "utah-life-ambassador.md",
}

_HEADING = re.compile(r"^(#{1,6})\s+(.*)$")
_UL = re.compile(r"^(\s*)[-*]\s+(.*)$")
_OL = re.compile(r"^(\s*)\d+[.)]\s+(.*)$")
_INLINE = re.compile(
    r"!\[([^\]]*)\]\(([^)\s]+)\)"
    r"|\[([^\]]+)\]\(([^)\s]+)\)"
    r"|\*\*([^*]+)\*\*"
    r"|(?<!\*)\*([^*]+)\*(?!\*)"
)
_EMPH = re.compile(r"\*\*([^*]+)\*\*|(?<!\*)\*([^*]+)\*(?!\*)")


@dataclass
class LessonDraft:
    title: str
    module_key: str
    section_name: str | None
    sort: int
    kind: str
    source_type: str
    source_ref: str | None
    body_html: str | None
    word_count: int | None
    read_minutes: int | None
    publish: bool
    needs_video: bool
    filename: str
    skool_url: str | None
    lesson_id: str | None = None
    attached: bool = False


@dataclass
class SectionDraft:
    name: str
    sort: int
    lessons: list[LessonDraft] = field(default_factory=list)


@dataclass
class CourseDraft:
    title: str
    sort: int
    description: str | None
    grouping_scheme: str
    sections: list[SectionDraft] = field(default_factory=list)
    loose: list[LessonDraft] = field(default_factory=list)
    skipped: str | None = None


@dataclass
class ImportPlan:
    courses: list[CourseDraft]
    warnings: list[str] = field(default_factory=list)

    def lessons(self) -> list[LessonDraft]:
        out = []
        for course in self.courses:
            out.extend(course.loose)
            for section in course.sections:
                out.extend(section.lessons)
        return out


def _norm(value: str | None) -> str:
    """Case-fold and collapse space. A pipe in a captured heading is the same comma the
    classroom title uses (``Money Time| Opportunity`` vs ``Money Time, Opportunity``)."""
    text = (value or "").replace("|", ",")
    return re.sub(r"\s+", " ", text.strip()).casefold()


def module_key(name: str | None) -> str:
    """'' for Skool's unnamed group, so text files and the inventory agree on it."""
    key = _norm(name)
    return "" if key in TOP_LEVEL else key


def slugify(value: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", (value or "").casefold()).strip("-")
    return slug or "lesson"


def _emphasis(text: str) -> str:
    """Bold and italic only, so a link label can be formatted without re-matching links."""
    parts: list[str] = []
    pos = 0
    for match in _EMPH.finditer(text or ""):
        parts.append(escape(text[pos:match.start()]))
        if match.group(1) is not None:
            parts.append(f"<strong>{escape(match.group(1))}</strong>")
        else:
            parts.append(f"<em>{escape(match.group(2))}</em>")
        pos = match.end()
    parts.append(escape((text or "")[pos:]))
    return "".join(parts)


def _inline(text: str) -> str:
    parts: list[str] = []
    pos = 0
    for match in _INLINE.finditer(text):
        parts.append(escape(text[pos:match.start()]))
        if match.group(2) is not None:
            alt, url = match.group(1) or "", match.group(2)
            if url.startswith("https://"):
                parts.append(f'<img src="{escape(url)}" alt="{escape(alt)}">')
            else:
                parts.append(escape(alt or url))
        elif match.group(4) is not None:
            label, url = match.group(3), match.group(4)
            if url.startswith(("https://", "http://", "mailto:", "tel:")):
                # The label is markdown too: [**fee**](url) is a link whose text is bold,
                # not a link whose text is the characters star-star.
                parts.append(f'<a href="{escape(url)}">{_emphasis(label)}</a>')
            else:
                parts.append(_emphasis(label))
        elif match.group(5) is not None:
            parts.append(f"<strong>{escape(match.group(5))}</strong>")
        elif match.group(6) is not None:
            parts.append(f"<em>{escape(match.group(6))}</em>")
        pos = match.end()
    parts.append(escape(text[pos:]))
    return "".join(parts)


def markdown_to_html(markdown: str) -> str:
    """The subset the lesson text actually uses, mapped onto the tags the sanitizer keeps.

    Headings deeper than h3 become h3, because h4 and below are unwrapped on the way in and
    the heading would survive only as a run-on paragraph.
    """
    html: list[str] = []
    paragraph: list[str] = []
    list_tag: str | None = None

    def flush_paragraph() -> None:
        nonlocal paragraph
        if paragraph:
            html.append("<p>" + _inline(" ".join(paragraph)) + "</p>")
            paragraph = []

    def close_list() -> None:
        nonlocal list_tag
        if list_tag:
            html.append(f"</{list_tag}>")
            list_tag = None

    for raw in (markdown or "").replace("\r\n", "\n").split("\n"):
        line = raw.rstrip()
        if not line.strip():
            flush_paragraph()
            close_list()
            continue
        # Three or more -, * or _ on their own line. A rule of four dashes, or one
        # with trailing spaces, is the same rule -- not a paragraph of hyphens.
        if re.match(r"^(\s*)([-*_])\2{2,}\s*$", line):
            flush_paragraph()
            close_list()
            html.append("<hr>")
            continue
        heading = _HEADING.match(line.strip())
        if heading:
            flush_paragraph()
            close_list()
            tag = "h2" if len(heading.group(1)) <= 2 else "h3"
            html.append(f"<{tag}>{_inline(heading.group(2).strip())}</{tag}>")
            continue
        if line.lstrip().startswith(">"):
            flush_paragraph()
            close_list()
            quote = _inline(line.lstrip()[1:].strip())
            # Consecutive quote lines are one block, not a stack of one-line quotes.
            if html and html[-1].startswith("<blockquote>"):
                html[-1] = html[-1][:-len("</p></blockquote>")] + " " + quote + "</p></blockquote>"
            else:
                html.append(f"<blockquote><p>{quote}</p></blockquote>")
            continue
        bullets = _UL.match(line)
        numbers = _OL.match(line)
        if bullets or numbers:
            flush_paragraph()
            tag = "ul" if bullets else "ol"
            item = (bullets or numbers).group(2)
            if list_tag != tag:
                close_list()
                html.append(f"<{tag}>")
                list_tag = tag
            html.append(f"<li>{_inline(item.strip())}</li>")
            continue
        paragraph.append(line.strip())
    flush_paragraph()
    close_list()
    return "\n".join(html)


def classify_video(raw: str | None) -> tuple[str, str | None, bool]:
    """(source_type, source_ref, needs_upload) for one inventory video line."""
    value = (raw or "").strip()
    if not value or value.lower() == "none":
        return "HERE", None, False
    if value.lower() == "native skool video":
        return "HERE", None, True
    lower = value.lower()
    if "loom.com/" in lower:
        return "LOOM", value, False
    if "vimeo.com/" in lower or "youtube.com/" in lower or "youtu.be/" in lower:
        return "HERE", value, False
    return "HERE", value, False


def _field(line: str, name: str) -> str | None:
    """``- video: ...`` under a lesson. The leading dash is the list marker, not the value."""
    prefix = f"{name}:"
    stripped = re.sub(r"^-\s+", "", line.strip())
    if stripped.lower().startswith(prefix):
        return stripped[len(prefix):].strip()
    return None


def parse_classroom(markdown: str) -> list[dict]:
    """Courses in file order. The trailing Summary section is not a course."""
    courses: list[dict] = []
    current: dict | None = None
    module: dict | None = None
    lesson: dict | None = None

    def close_lesson() -> None:
        nonlocal lesson
        if lesson and module is not None:
            module["lessons"].append(lesson)
        lesson = None

    def close_module() -> None:
        nonlocal module
        close_lesson()
        if module and current is not None:
            current["modules"].append(module)
        module = None

    for line in (markdown or "").replace("\r\n", "\n").split("\n"):
        if line.startswith("## "):
            close_module()
            title = line[3:].strip()
            if _norm(title) == "summary":
                current = None
                continue
            current = {"title": title, "description": None, "access": "", "url": None,
                       "modules": []}
            courses.append(current)
            continue
        if current is None:
            continue
        if line.startswith("### Module:"):
            close_module()
            module = {"name": line.split(":", 1)[1].strip(), "lessons": []}
            continue
        lesson_match = re.match(r"^- \*\*(.+?)\*\*\s+—\s+(\S+)", line)
        if lesson_match and module is not None:
            close_lesson()
            lesson = {
                "title": lesson_match.group(1).strip(),
                "url": lesson_match.group(2).strip(),
                "video": "none",
                "links": "",
                "files": "",
            }
            continue
        if lesson is None:
            if line.startswith("- Description:"):
                current["description"] = line.split(":", 1)[1].strip()
            elif line.startswith("- Access:"):
                current["access"] = line.split(":", 1)[1].strip()
            elif line.startswith("- URL:"):
                current["url"] = line.split(":", 1)[1].strip()
            continue
        for name in ("video", "links", "files"):
            found = _field(line, name)
            if found is not None:
                lesson[name] = found
                break
    close_module()
    return courses


def load_lesson_text(text_dir: Path | None, course_title: str) -> dict[tuple[str, str], str]:
    """(module_key, normalised title) -> markdown body. Missing file is an empty map."""
    if text_dir is None:
        return {}
    name = TEXT_FILES.get(_norm(course_title)) or f"{slugify(course_title)}.md"
    path = text_dir / name
    if not path.is_file():
        return {}
    chunks = re.split(r"(?m)^## ", path.read_text(encoding="utf-8"))
    out: dict[tuple[str, str], str] = {}
    for chunk in chunks:
        chunk = chunk.strip()
        if not chunk or " / " not in chunk.split("\n", 1)[0]:
            continue
        heading, _, body = chunk.partition("\n")
        module, _, title = heading.partition(" / ")
        out[(module_key(module), _norm(title))] = body.strip()
    return out


def _notable_access(access: str) -> str | None:
    text = (access or "").strip()
    if not text or text.lower().startswith("open"):
        return None
    return text


def _suggest_name(course_i: int, module_i: int, lesson_i: int, course: str, title: str) -> str:
    return (f"{course_i:02d}-{module_i:02d}-{lesson_i:02d}-"
            f"{slugify(course)[:32]}--{slugify(title)[:48]}.mp4")


def _compose_body(markdown: str, links: str, files: str, tenant_id) -> str | None:
    extra: list[str] = []
    link_text = (links or "").strip()
    if link_text and link_text.lower() != "none":
        missing = [url for url in link_text.split() if url not in (markdown or "")]
        if missing:
            items = "\n".join(f"- [{url}]({url})" if "://" in url or url.startswith("mailto:")
                              else f"- {url}" for url in missing)
            extra.append("Links\n\n" + items)
    file_text = (files or "").strip()
    if file_text and file_text.lower() != "none":
        extra.append(f"This lesson had a file on Skool that was not copied: {file_text}")
    whole = "\n\n".join(part for part in [markdown.strip(), *extra] if part)
    if not whole:
        return None
    clean = lesson_richtext.sanitize(markdown_to_html(whole), tenant_id=tenant_id)
    return clean or None


def build_plan(markdown: str, text_dir: Path | None, tenant_id) -> ImportPlan:
    warnings: list[str] = []
    courses: list[CourseDraft] = []
    for course_i, raw in enumerate(parse_classroom(markdown), start=1):
        texts = load_lesson_text(text_dir, raw["title"])
        used_text: set[tuple[str, str]] = set()
        groups = []
        for module in raw["modules"]:
            key = module_key(module["name"])
            lessons = []
            for lesson_i, item in enumerate(module["lessons"], start=1):
                source_type, source_ref, needs_video = classify_video(item.get("video"))
                text_key = (key, _norm(item["title"]))
                body_md = texts.get(text_key) or ""
                if text_key in texts:
                    used_text.add(text_key)
                body = _compose_body(body_md, item.get("links") or "", item.get("files") or "",
                                     tenant_id)
                placeholder = (_norm(item["title"]) in PLACEHOLDER_TITLES and not needs_video
                               and not source_ref and not body)
                if needs_video or source_ref:
                    kind = "video"
                else:
                    kind = "reading"
                if placeholder:
                    kind = "reading"
                    body = None
                words = lesson_richtext.word_count(body) or None if body else None
                minutes = lesson_richtext.read_minutes(body) if body and kind == "reading" else None
                lessons.append({
                    "title": item["title"],
                    "module_key": key,
                    "sort": lesson_i - 1,
                    "kind": kind,
                    "source_type": source_type,
                    "source_ref": source_ref,
                    "body_html": body,
                    "word_count": words,
                    "read_minutes": minutes,
                    "publish": not placeholder,
                    "needs_video": needs_video,
                    "skool_url": item.get("url"),
                    "lesson_index": lesson_i,
                })
            groups.append({"key": key, "name": module["name"], "lessons": lessons})
        for key, title in sorted(set(texts) - used_text):
            warnings.append(
                f"{raw['title']}: lesson text had no matching lesson "
                f"({key or 'top level'} / {title})")

        named = any(group["key"] for group in groups)
        sections: list[SectionDraft] = []
        loose: list[LessonDraft] = []
        if not named:
            running = 0
            for group in groups:
                for item in group["lessons"]:
                    item["sort"] = running
                    running += 1
                    loose.append(_lesson_draft(item, None, course_i, 0, raw["title"]))
        else:
            unnamed = 0
            for module_i, group in enumerate(groups, start=1):
                if group["key"]:
                    name = group["name"].strip()
                else:
                    unnamed += 1
                    name = "Overview" if unnamed == 1 and module_i == 1 else (
                        "More" if unnamed == 1 else f"More {unnamed - 1}")
                    if any(group["key"] and _norm(group["name"]) == _norm(name) for group in groups):
                        name = f"{name} (continued)"
                section = SectionDraft(name=name, sort=module_i - 1)
                for item in group["lessons"]:
                    section.lessons.append(
                        _lesson_draft(item, name, course_i, module_i, raw["title"]))
                sections.append(section)

        description = (raw.get("description") or "").strip()
        if _norm(description) in {"", "(none)"}:
            description = ""
        access = _notable_access(raw.get("access") or "")
        if access:
            description = (description + "\n\nSkool access: " + access).strip()
        courses.append(CourseDraft(
            title=raw["title"],
            sort=COURSE_SORT_BASE + course_i,
            description=description or None,
            grouping_scheme="custom" if sections else "none",
            sections=sections,
            loose=loose,
        ))
    return ImportPlan(courses=courses, warnings=warnings)


def _lesson_draft(item: dict, section_name: str | None, course_i: int, module_i: int,
                  course_title: str) -> LessonDraft:
    return LessonDraft(
        title=item["title"],
        module_key=item["module_key"],
        section_name=section_name,
        sort=item["sort"],
        kind=item["kind"],
        source_type=item["source_type"],
        source_ref=item["source_ref"],
        body_html=item["body_html"],
        word_count=item["word_count"],
        read_minutes=item["read_minutes"],
        publish=item["publish"],
        needs_video=item["needs_video"],
        filename=_suggest_name(course_i, module_i, item["lesson_index"], course_title, item["title"]),
        skool_url=item.get("skool_url"),
    )


def manifest_rows(plan: ImportPlan) -> list[dict]:
    rows = []
    for course in plan.courses:
        if course.skipped:
            continue
        for lesson in ([*course.loose] + [le for section in course.sections for le in section.lessons]):
            if not lesson.needs_video or lesson.attached:
                continue
            rows.append({
                "lesson_id": lesson.lesson_id,
                "course": course.title,
                "module": lesson.section_name or "",
                "title": lesson.title,
                "filename": lesson.filename,
                "skool_url": lesson.skool_url or "",
            })
    return rows


def write_manifest(path: Path, workspace: str, rows: list[dict]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "workspace": workspace,
        "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        "needs_video": rows,
    }
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    csv_path = path.with_suffix(".csv")
    with csv_path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=["lesson_id", "course", "module", "title",
                                                "filename", "skool_url"])
        writer.writeheader()
        writer.writerows(rows)
    return path


@dataclass
class ApplyStats:
    courses_created: int = 0
    courses_updated: int = 0
    courses_skipped: int = 0
    sections_created: int = 0
    lessons_created: int = 0
    lessons_updated: int = 0
    lessons_unpublished: int = 0
    videos_needed: int = 0
    videos_attached: int = 0
    videos_skipped: int = 0


async def apply_plan(session: AsyncSession, tenant_id, plan: ImportPlan, *,
                     now: dt.datetime | None = None) -> ApplyStats:
    """Upsert the plan. The caller commits. Archived courses with the same title are left alone."""
    now = now or dt.datetime.now(dt.timezone.utc)
    stats = ApplyStats()
    existing_courses = (await session.execute(select(IntranetCourse).where(
        IntranetCourse.tenant_id == tenant_id))).scalars().all()
    by_title: dict[str, IntranetCourse] = {}
    for course in existing_courses:
        by_title.setdefault(_norm(course.title), course)

    for draft in plan.courses:
        row = by_title.get(_norm(draft.title))
        if row is not None and row.archived_at is not None:
            draft.skipped = "archived"
            stats.courses_skipped += 1
            continue
        if row is None:
            row = IntranetCourse(
                tenant_id=tenant_id, title=draft.title, category=CATEGORY,
                description=draft.description, state="Live", sort=draft.sort,
                grouping_scheme=draft.grouping_scheme, track_progress=True,
                published_at=now, draft_dirty=False,
            )
            session.add(row)
            await session.flush()
            by_title[_norm(draft.title)] = row
            stats.courses_created += 1
        else:
            row.description = draft.description
            row.sort = draft.sort
            row.grouping_scheme = draft.grouping_scheme
            row.state = "Live"
            if row.published_at is None:
                row.published_at = now
            row.draft_dirty = False
            stats.courses_updated += 1

        sections = (await session.execute(select(IntranetCourseSection).where(
            IntranetCourseSection.tenant_id == tenant_id,
            IntranetCourseSection.course_id == row.id,
        ))).scalars().all()
        by_section = {_norm(section.name): section for section in sections}
        section_ids: dict[str, uuid.UUID] = {}
        for section_draft in draft.sections:
            section = by_section.get(_norm(section_draft.name))
            if section is None:
                section = IntranetCourseSection(
                    tenant_id=tenant_id, course_id=row.id, name=section_draft.name,
                    sort=section_draft.sort, release_rule="immediate", due_rule="none",
                    published_at=None, draft_dirty=True,
                )
                session.add(section)
                await session.flush()
                by_section[_norm(section_draft.name)] = section
                stats.sections_created += 1
            else:
                section.sort = section_draft.sort
            section_ids[section_draft.name] = section.id
            await _upsert_lessons(session, tenant_id, row, section.id, section_draft.lessons,
                                  now, stats)

        await _upsert_lessons(session, tenant_id, row, None, draft.loose, now, stats)

        # A section whose every lesson is an unpublished placeholder stays unpublished, so the
        # portal does not show an empty card. One live lesson publishes the section.
        live_sections = {lesson.section_name for lesson in
                         [le for section in draft.sections for le in section.lessons]
                         if lesson.publish}
        for section_draft in draft.sections:
            section = by_section[_norm(section_draft.name)]
            if section_draft.name in live_sections:
                if section.published_at is None:
                    section.published_at = now
                section.draft_dirty = False
            elif section.published_at is None:
                section.draft_dirty = True
    stats.videos_needed = sum(1 for lesson in plan.lessons() if lesson.needs_video and not lesson.attached)
    return stats


async def _upsert_lessons(session, tenant_id, course, section_id, lessons, now, stats) -> None:
    if not lessons:
        return
    existing = (await session.execute(select(IntranetLesson).where(
        IntranetLesson.tenant_id == tenant_id,
        IntranetLesson.course_id == course.id,
    ))).scalars().all()
    # Title is unique per section in this inventory, not per course. Match both.
    by_key = {(item.section_id, _norm(item.title)): item for item in existing}
    for draft in lessons:
        row = by_key.get((section_id, _norm(draft.title)))
        if row is None:
            row = IntranetLesson(
                tenant_id=tenant_id, course_id=course.id, section_id=section_id,
                title=draft.title, kind=draft.kind, source_type=draft.source_type,
                source_ref=draft.source_ref, body_html=draft.body_html,
                word_count=draft.word_count, read_minutes=draft.read_minutes,
                sort=draft.sort, required=False,
                published_at=now if draft.publish else None,
                draft_dirty=not draft.publish,
            )
            session.add(row)
            await session.flush()
            by_key[(section_id, _norm(draft.title))] = row
            stats.lessons_created += 1
        else:
            row.section_id = section_id
            row.sort = draft.sort
            row.kind = draft.kind
            row.source_type = draft.source_type
            row.source_ref = draft.source_ref
            if draft.body_html is not None or not draft.publish:
                row.body_html = draft.body_html
                row.word_count = draft.word_count
                row.read_minutes = draft.read_minutes
            if draft.publish:
                if row.published_at is None:
                    row.published_at = now
                row.draft_dirty = False
            else:
                row.published_at = None
                row.draft_dirty = True
                stats.lessons_unpublished += 1
            stats.lessons_updated += 1
        draft.lesson_id = str(row.id)
        draft.attached = bool(row.video_storage_key)


def clear_unpersisted_ids(plan: ImportPlan, existed: set[str]) -> None:
    """Drop ids that belong to rows a dry run will roll back."""
    for lesson in plan.lessons():
        if lesson.lesson_id and lesson.lesson_id not in existed:
            lesson.lesson_id = None


async def existing_lesson_ids(session: AsyncSession, tenant_id) -> set[str]:
    rows = (await session.execute(select(IntranetLesson.id).where(
        IntranetLesson.tenant_id == tenant_id))).all()
    return {str(row[0]) for row in rows}


def read_manifest(path: Path) -> list[dict]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    rows = payload.get("needs_video") if isinstance(payload, dict) else payload
    if not isinstance(rows, list):
        raise ValueError(f"{path} has no needs_video list")
    return rows


def match_video_file(directory: Path, row: dict) -> Path | None:
    """``{lesson_id}.mp4`` wins, then the manifest's suggested filename."""
    lesson_id = (row.get("lesson_id") or "").strip()
    names = []
    if lesson_id:
        names.append(lesson_id)
    filename = (row.get("filename") or "").strip()
    if filename:
        names.append(Path(filename).stem)
    exts = tuple(EXTENSIONS)
    for name in names:
        for ext in exts:
            candidate = directory / f"{name}{ext}"
            if candidate.is_file():
                return candidate
    return None


async def attach_videos(session: AsyncSession, tenant_id, directory: Path, rows: list[dict], *,
                        replace: bool = False) -> ApplyStats:
    """Copy matched files into lesson storage. Skips a lesson that already has a file unless replace."""
    from . import object_store

    stats = ApplyStats()
    for row in rows:
        lesson_id = (row.get("lesson_id") or "").strip()
        if not lesson_id:
            stats.videos_skipped += 1
            continue
        try:
            lid = uuid.UUID(lesson_id)
        except ValueError:
            stats.videos_skipped += 1
            continue
        lesson = (await session.execute(select(IntranetLesson).where(
            IntranetLesson.tenant_id == tenant_id,
            IntranetLesson.id == lid,
        ))).scalars().first()
        if lesson is None:
            stats.videos_skipped += 1
            continue
        path = match_video_file(directory, row)
        if path is None:
            stats.videos_needed += 1
            continue
        if lesson.video_storage_key and not replace:
            stats.videos_skipped += 1
            continue
        with path.open("rb") as handle:
            header = handle.read(32)
        content_type = sniff(header)
        if content_type is None:
            stats.videos_skipped += 1
            continue
        key = storage_key_for(tenant_id, lesson.id, path.name)
        object_store.put_file(key, str(path), content_type)
        lesson.video_storage_key = key
        lesson.video_filename = path.name[:200]
        lesson.video_content_type = content_type
        lesson.video_byte_size = path.stat().st_size
        lesson.kind = "video"
        if lesson.source_type in ("SKOOL", "PLACE", "EXP"):
            lesson.source_type = "HERE"
        stats.videos_attached += 1
    return stats


def storage_key_for(tenant_id, lesson_id, filename: str) -> str:
    from .lesson_video import storage_key
    return storage_key(tenant_id, lesson_id, filename)
