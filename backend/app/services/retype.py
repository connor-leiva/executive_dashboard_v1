"""Re-typing existing lessons to `live` and `task` (spec 6.1), as a plan and an apply.

THE RULES ARE A TABLE, matched on a title prefix, case-insensitively. Nothing infers a kind at
runtime: after this runs once, a lesson's kind is whatever its author sets. No match means no
change, and nothing here touches a title, a body or a source.

APPLY STAGES, IT DOES NOT PUBLISH. A published lesson's columns are what members see, so a
published lesson gets `draft_kind`, which the console's next Publish copies into `kind` and
Discard drops (routers/console._stage_lesson_kinds). An unpublished lesson is not visible to
anyone, so it gets `kind` directly. Either way `draft_dirty` is set and a pending change is
recorded, so the console's publish list shows it. Running apply twice changes nothing the
second time.

The starting table is the spec's, "for review, not final": edit RULES and re-run the dry run.
"""
from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import select

from ..models import (IntranetCourse, IntranetCourseSection, IntranetLesson, IntranetMember,
                      IntranetPendingChange)
from . import course_sections, lesson_media

# (title prefix, proposed kind or None for "leave it as it is"). First match wins, so a longer,
# more specific prefix must come before a shorter one that would also match.
RULES: tuple[tuple[str, str | None], ...] = (
    ("Attend:", "live"),
    ("Participate:", "live"),
    ("Login to", "task"),
    ("Add ", "task"),
    ("Complete:", "task"),
    ("Bookmark:", "task"),
    ("Register", "task"),
    ("Assignment:", "task"),
    ("Activity:", "task"),
    ("Read:", "task"),
    ("Watch:", None),
)

CSV_COLUMNS = (
    "course", "course_status", "section", "position", "lesson_id", "title", "published",
    "current_kind", "staged_kind", "proposed_kind", "rule", "action",
    "has_video_file", "has_source_url", "has_body",
)


def propose(title: str | None) -> tuple[str | None, str]:
    """(proposed kind, the rule that matched) for a title. (None, "") when no rule matches."""
    text = (title or "").strip().lower()
    for prefix, kind in RULES:
        if text.startswith(prefix.lower()):
            return kind, prefix
    return None, ""


@dataclass
class Row:
    course: str
    course_status: str     # Live | Draft | Needs Review | archived
    section: str
    position: int
    lesson_id: str
    title: str
    published: bool
    current_kind: str
    staged_kind: str
    proposed_kind: str
    rule: str
    action: str            # change | already | unchanged | no rule
    has_video_file: bool
    has_source_url: bool
    has_body: bool

    def csv(self) -> dict:
        out = {k: getattr(self, k) for k in CSV_COLUMNS}
        for key in ("published", "has_video_file", "has_source_url", "has_body"):
            out[key] = "yes" if out[key] else "no"
        return out


async def plan(s, tenant_id) -> list[Row]:
    """Every lesson in the workspace, in course and section order, with what would happen to it."""
    courses = (await s.execute(select(IntranetCourse).where(
        IntranetCourse.tenant_id == tenant_id).order_by(IntranetCourse.sort, IntranetCourse.title)
    )).scalars().all()
    rows: list[Row] = []
    for course in courses:
        sections = (await s.execute(select(IntranetCourseSection).where(
            IntranetCourseSection.tenant_id == tenant_id,
            IntranetCourseSection.course_id == course.id,
        ).order_by(IntranetCourseSection.sort))).scalars().all()
        labels = {sec.id: " · ".join(x for x in (
            course_sections.label_for(course.grouping_scheme, i), sec.name or "") if x)
            for i, sec in enumerate(sections)}
        lessons = (await s.execute(select(IntranetLesson).where(
            IntranetLesson.tenant_id == tenant_id, IntranetLesson.course_id == course.id,
        ))).scalars().all()
        for position, lesson in enumerate(course_sections.order_lessons(lessons, sections), 1):
            kind, rule = propose(lesson.title)
            current = lesson.kind or "video"
            if not rule:
                action = "no rule"
            elif kind is None:
                action = "unchanged"
            elif (lesson.draft_kind or current) == kind:
                action = "already"
            else:
                action = "change"
            rows.append(Row(
                course=course.title,
                course_status="archived" if course.archived_at else (course.state or ""),
                section=labels.get(lesson.section_id, ""), position=position,
                lesson_id=str(lesson.id), title=lesson.title, published=lesson.published_at is not None,
                current_kind=current, staged_kind=lesson.draft_kind or "",
                proposed_kind=kind or "", rule=rule, action=action,
                has_video_file=bool(lesson.video_storage_key),
                has_source_url=bool((lesson.source_ref or "").strip()),
                has_body=lesson_media.body_present(lesson),
            ))
    return rows


async def apply(s, tenant_id, rows: list[Row], actor: IntranetMember) -> int:
    """Stage every `change` row. Returns how many lessons were written."""
    wanted = {r.lesson_id: r.proposed_kind for r in rows if r.action == "change"}
    if not wanted:
        return 0
    lessons = (await s.execute(select(IntranetLesson).where(
        IntranetLesson.tenant_id == tenant_id))).scalars().all()
    written = 0
    for lesson in lessons:
        kind = wanted.get(str(lesson.id))
        if not kind or (lesson.draft_kind or lesson.kind) == kind:
            continue
        before = lesson.kind
        if lesson.published_at is not None:
            lesson.draft_kind = kind          # members see it with the next Publish
        else:
            lesson.kind = kind                # not visible to anyone yet
        lesson.draft_dirty = True
        s.add(IntranetPendingChange(
            tenant_id=tenant_id, entity_type="lesson", entity_id=lesson.id,
            change_kind="updated", actor_member_id=actor.id,
            summary=f"Re-typed lesson {lesson.title}: {before} to {kind}"))
        written += 1
    return written
