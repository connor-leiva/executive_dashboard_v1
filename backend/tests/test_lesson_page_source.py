"""Spec 8 fixes 2, 3 and 5, held in place on the lesson page's source (training/Lesson.jsx).

Fixed in #34/#35 and moved with the lesson page into intranet/training/ in phase 3. There is no
component test runner for the intranet, so these read the source the way
test_frontend_api_imports.py does, and check what a later refactor could quietly undo:

  2. The lesson's buttons are visible on a light page. Phase 3 follows the prototype (Connor's
     call): Mark complete is the filled primary button, Next is the outlined secondary beside it.
     `.ut-button.outline-dark` is white on transparent and must never come back here.
  3. No player frame unless there is something to play, and the "no source" note only for a
     lesson that is truly empty, with the console link for owners and admins only.
  5. The lesson title appears once: the page's only H1.
"""
import re
from pathlib import Path

LESSON = (Path(__file__).resolve().parents[2] / "frontend" / "src" / "intranet" / "training"
          / "Lesson.jsx")


def _page() -> str:
    source = LESSON.read_text(encoding="utf-8")
    return source[source.index("export default function Lesson("):]


def test_mark_complete_is_primary_and_next_is_secondary():
    page = _page()
    assert "outline-dark" not in page
    actions = page[page.index('className="ut-les-actions"'):]
    # Phase 7: the bar names the next lesson first on a phone; the buttons follow, in this order.
    button = actions.index("{opens(next) ? (")
    mark = actions[:button]
    assert '`ut-button ${isDone ? "marked" : "primary"}`' in mark
    nxt = actions[button:actions.index("Next: {next.title}")]
    assert 'className="ut-button secondary"' in nxt


def test_the_player_frame_is_drawn_only_when_there_is_something_to_play():
    page = _page()
    # Phase 4: a live session or a task is never a player either; it is a link on its own card.
    # Phase 7: nor is a source that must be opened where it lives (a link); it gets its own card.
    assert re.search(r'const showPlayer = source && lesson\.kind !== "reading" '
                     r'&& !\["live", "task"\]\.includes\(lesson\.kind\)\s*&& player\.mode !== "link";', page)
    assert re.search(r"showPlayer \? \(\s*<div className=\"ut-player\">", page)


def test_the_empty_note_is_only_for_an_empty_lesson_and_its_link_only_for_owners():
    page = _page()
    # Phase 4: a live session or a task needs no source, so it never gets the note. Phase 7 (board
    # StateNoMedia): a lesson with a written body but no file says the written version is below.
    assert "const missing = noMediaNote(lesson, body);" in page
    note = page[page.index('{missing || (lesson.kind === "reading" && !body) ? ('):]
    note = note[:note.index(") : null}")]
    assert "ut-note-empty" in note
    assert "{canConfigure ? (" in note and 'href="/console/training"' in note
    rules = (LESSON.parent.parent / "training.js").read_text(encoding="utf-8")
    helper = rules[rules.index("export function noMediaNote"):]
    assert 'if (kind === "reading" || kind === "live" || kind === "task" || hasVideo(lesson)) return null;' in helper


def test_the_lesson_title_renders_once_as_the_only_h1():
    source = LESSON.read_text(encoding="utf-8")
    page = _page()
    assert page.count("<h1>{lesson.title}</h1>") == 1
    assert len(re.findall(r"<h[1-6][^>]*>\s*\{lesson\.title\}", source)) == 1
    # The not-found state has its own H1 and returns early, so the two never render together.
    assert "<Page " not in source


def test_optional_is_still_marked_on_a_mixed_course_after_the_course_page_moved():
    """Spec 8 fix 7 (#37) moved with the course rows into training/Course.jsx in phase 3."""
    course = (LESSON.parent / "Course.jsx").read_text(encoding="utf-8")
    row = course[course.index("function LessonRow("):course.index("function SectionCard(")]
    assert "requirementMixed(course) && !lesson.required" in row
    assert ">Optional</span>" in row
    assert ">Required</span>" not in row
