"""The Skool classroom importer: order, embeds, placeholders, idempotency, video manifest."""
import pytest
from sqlalchemy import func, select

from app.db import SessionLocal
from app.models import IntranetCourse, IntranetLesson, Tenant
from app.services import object_store
from app.services.skool_import import (
    apply_plan,
    attach_videos,
    build_plan,
    classify_video,
    clear_unpersisted_ids,
    existing_lesson_ids,
    manifest_rows,
    markdown_to_html,
    write_manifest,
)

CLASSROOM = """
# Inventory

## Flat Course
- URL: https://www.skool.com/example/classroom/flat
- Description: The flat course.
- Access: open (privacy=0)
- Lessons: 3

### Module: (top level, no module)

- **Read this** — https://www.skool.com/example/classroom/flat?md=1
  - video: none
  - links: https://example.com/handbook
  - files: none
  - body length: 20

- **Watch the loom** — https://www.skool.com/example/classroom/flat?md=2
  - video: https://www.loom.com/share/abc123def
  - links: none
  - files: none
  - body length: 26

- **New page** — https://www.skool.com/example/classroom/flat?md=3
  - video: none
  - links: none
  - files: none
  - body length: 0

## Ordered Course
- URL: https://www.skool.com/example/classroom/ord
- Description: (none)
- Access: privacy=4 + drip enabled (every 5 days)
- Lessons: 3

### Module: Day 2

- **Second day** — https://www.skool.com/example/classroom/ord?md=1
  - video: native Skool video
  - links: none
  - files: none
  - body length: 26

### Module: (top level, no module)

- **After the day** — https://www.skool.com/example/classroom/ord?md=2
  - video: https://vimeo.com/655087980?fl=pl
  - links: none
  - files: none
  - body length: 26

- **On youtube** — https://www.skool.com/example/classroom/ord?md=3
  - video: https://www.youtube.com/watch?v=abcdef12345
  - links: none
  - files: none
  - body length: 26

## Summary
- Totals: not a course
"""

TEXT = """## (top level) / Read this

Hello **team**.

- Show up
- Stay

https://example.com/already-in-body
"""


@pytest.fixture(scope="module", autouse=True)
async def _schema():
    from app.seed import seed
    await seed()


def test_video_lines_map_onto_the_player_the_portal_already_has():
    assert classify_video("none") == ("HERE", None, False)
    assert classify_video("native Skool video") == ("HERE", None, True)
    kind, ref, upload = classify_video("https://www.loom.com/share/abc123def")
    assert (kind, upload) == ("LOOM", False) and "loom.com/share/abc123def" in ref
    assert classify_video("https://vimeo.com/655087980?fl=pl")[0] == "HERE"
    assert classify_video("https://www.youtube.com/watch?v=abcdef12345")[0] == "HERE"
    assert not classify_video("https://vimeo.com/655087980?fl=pl")[2]


def test_markdown_keeps_the_tags_a_lesson_body_is_allowed_to_store():
    html = markdown_to_html("Hello **team**.\n\n- Show up\n- Stay\n")
    assert "<strong>team</strong>" in html
    assert "<ul>" in html and "<li>Show up</li>" in html
    assert "<h4>" not in markdown_to_html("#### Deep\n")
    assert "<h3>" in markdown_to_html("#### Deep\n")


def test_a_rule_and_a_list_never_reach_the_member_as_characters():
    """Spec 8, fix 4: Base Camp lesson 1 showed a literal `---` and `- item`. The converter
    is what turns them into a rule and a list, so it is tested here directly, not only through
    lesson_richtext.present()."""
    html = markdown_to_html("Standards below.\n\n---\n\n- On time\n- In person\n---\n")
    assert html.count("<hr>") == 2
    assert "<ul>" in html and "<li>On time</li>" in html and "<li>In person</li>" in html
    assert "---" not in html and "- On" not in html
    # Tight to the paragraph above it, as Skool exports it.
    tight = markdown_to_html("Standards below.\n- On time\n---")
    assert "<li>On time</li>" in tight and "<hr>" in tight and "---" not in tight


def test_markdown_renders_images_links_quotes_and_bold_inside_links():
    html = markdown_to_html(
        "See [**the fee**](https://example.com/fee).\n\n"
        "![](https://cdn.example.com/board.png)\n\n"
        "> Bring the contract\n"
        "> and a pen\n"
    )
    assert '<a href="https://example.com/fee"><strong>the fee</strong></a>' in html
    assert '<img src="https://cdn.example.com/board.png"' in html
    assert html.count("<blockquote>") == 1
    assert "Bring the contract" in html and "and a pen" in html


def test_the_plan_preserves_order_embeds_and_leaves_native_slots_empty():
    plan = build_plan(CLASSROOM, None, tenant_id="00000000-0000-0000-0000-000000000001")
    assert [course.title for course in plan.courses] == ["Flat Course", "Ordered Course"]
    flat, ordered = plan.courses
    assert flat.grouping_scheme == "none" and flat.sections == []
    assert [lesson.title for lesson in flat.loose] == ["Read this", "Watch the loom", "New page"]
    loom = flat.loose[1]
    assert loom.source_type == "LOOM" and loom.kind == "video" and not loom.needs_video
    placeholder = flat.loose[2]
    assert placeholder.publish is False and placeholder.body_html is None
    # The unnamed group comes AFTER Day 2 in the file, so it cannot be filed as loose lessons:
    # those render above every section, which would put the last lessons first.
    assert [section.name for section in ordered.sections] == ["Day 2", "More"]
    assert [lesson.title for lesson in ordered.sections[0].lessons] == ["Second day"]
    native = ordered.sections[0].lessons[0]
    assert native.needs_video and native.source_ref is None and native.source_type == "HERE"
    assert ordered.sections[1].lessons[0].source_ref.startswith("https://vimeo.com/")
    assert "youtube.com" in ordered.sections[1].lessons[1].source_ref
    assert "drip enabled" in (ordered.description or "")
    assert "Skool access" not in (flat.description or "")
    names = [row["filename"] for row in manifest_rows(plan)]
    assert len(names) == 1 and names[0].endswith(".mp4")
    assert "loom" not in names[0]


def test_lesson_text_is_joined_on_module_and_title(tmp_path):
    text = tmp_path / "text"
    text.mkdir()
    (text / "flat-course.md").write_text(TEXT, encoding="utf-8")
    plan = build_plan(CLASSROOM, text, tenant_id="00000000-0000-0000-0000-000000000001")
    body = plan.courses[0].loose[0].body_html
    assert body and "team" in body and "Show up" in body
    assert plan.courses[0].loose[0].kind == "reading"
    # The link was already in the text, so it is not appended a second time.
    assert body.count("example.com/already-in-body") == 1
    assert "handbook" in body


async def _tenant(slug: str):
    async with SessionLocal() as session:
        row = Tenant(slug=slug, name=slug, status="active", plan="portfolio",
                     config={"features": {"intranet": True}})
        session.add(row)
        await session.commit()
        return row.id


async def test_apply_is_idempotent_and_a_dry_run_writes_nothing(tmp_path):
    tenant_id = await _tenant("skool-import")
    text = tmp_path / "text"
    text.mkdir()
    (text / "flat-course.md").write_text(TEXT, encoding="utf-8")

    async with SessionLocal() as session:
        before = await existing_lesson_ids(session, tenant_id)
        plan = build_plan(CLASSROOM, text, tenant_id)
        await apply_plan(session, tenant_id, plan)
        clear_unpersisted_ids(plan, before)
        await session.rollback()
    async with SessionLocal() as session:
        count = (await session.execute(select(func.count()).select_from(IntranetCourse).where(
            IntranetCourse.tenant_id == tenant_id))).scalar_one()
        assert count == 0
        assert all(lesson.lesson_id is None for lesson in plan.lessons())

    async with SessionLocal() as session:
        plan = build_plan(CLASSROOM, text, tenant_id)
        first = await apply_plan(session, tenant_id, plan)
        await session.commit()
    assert first.courses_created == 2 and first.lessons_created == 6

    async with SessionLocal() as session:
        plan = build_plan(CLASSROOM, text, tenant_id)
        second = await apply_plan(session, tenant_id, plan)
        await session.commit()
        courses = (await session.execute(select(func.count()).select_from(IntranetCourse).where(
            IntranetCourse.tenant_id == tenant_id))).scalar_one()
        lessons = (await session.execute(select(IntranetLesson).where(
            IntranetLesson.tenant_id == tenant_id))).scalars().all()
    assert second.courses_created == 0 and second.lessons_created == 0
    assert courses == 2 and len(lessons) == 6
    draft = next(lesson for lesson in lessons if lesson.title == "New page")
    assert draft.published_at is None and draft.draft_dirty is True
    live = next(lesson for lesson in lessons if lesson.title == "Read this")
    assert live.published_at is not None and "team" in (live.body_html or "")
    native = next(lesson for lesson in lessons if lesson.title == "Second day")
    assert native.video_storage_key is None and native.published_at is not None
    rows = manifest_rows(plan)
    assert {row["title"] for row in rows} == {"Second day"}
    assert rows[0]["lesson_id"] == str(native.id)


async def test_attach_videos_matches_the_manifest_filename_and_does_not_duplicate(tmp_path, monkeypatch):
    monkeypatch.setattr(object_store.settings, "VIDEO_STORAGE_DIR", str(tmp_path / "store"))
    monkeypatch.setattr(object_store.settings, "VIDEO_S3_BUCKET", "")
    monkeypatch.setattr(object_store.settings, "R2_BUCKET", "")
    tenant_id = await _tenant("skool-attach")
    async with SessionLocal() as session:
        plan = build_plan(CLASSROOM, None, tenant_id)
        await apply_plan(session, tenant_id, plan)
        await session.commit()
        rows = manifest_rows(plan)
    videos = tmp_path / "videos"
    videos.mkdir()
    payload = b"\x00\x00\x00\x18ftypisom" + b"\x00" * 8
    (videos / rows[0]["filename"]).write_bytes(payload)
    # A decoy named for a lesson that does not need a file must not attach to anything.
    (videos / "not-a-lesson.mp4").write_bytes(payload)

    async with SessionLocal() as session:
        stats = await attach_videos(session, tenant_id, videos, rows)
        await session.commit()
    assert stats.videos_attached == 1 and stats.videos_skipped == 0

    async with SessionLocal() as session:
        lesson = (await session.execute(select(IntranetLesson).where(
            IntranetLesson.tenant_id == tenant_id,
            IntranetLesson.title == "Second day"))).scalars().one()
        assert lesson.video_storage_key and lesson.video_storage_key.startswith(f"videos/{tenant_id}/")
        assert lesson.video_content_type == "video/mp4"
        key = lesson.video_storage_key
        again = await attach_videos(session, tenant_id, videos, rows)
        await session.commit()
        lesson = (await session.execute(select(IntranetLesson).where(
            IntranetLesson.id == lesson.id))).scalars().one()
    assert again.videos_attached == 0 and again.videos_skipped == 1
    assert lesson.video_storage_key == key

    manifest = tmp_path / "manifest.json"
    write_manifest(manifest, "skool-attach", rows)
    assert manifest.with_suffix(".csv").is_file()
    # The timestamp is not asserted; the row is.
    assert "Second day" in manifest.read_text(encoding="utf-8")


def test_a_renamed_document_is_not_a_video():
    from app.services.lesson_video import sniff
    assert sniff(b"<html>not a video</html>") is None
    assert sniff(b"\x00\x00\x00\x18ftypisom\x00\x00") == "video/mp4"
