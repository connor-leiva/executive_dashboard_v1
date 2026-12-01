"""Spec 8 fixes 2, 3 and 5, held in place on the lesson page's source.

All three were fixed in #34/#35 without a guard. The intranet has no component test runner, so
these read the lesson player out of IntranetApp.jsx the way test_frontend_api_imports.py reads
the file, and check the three things a later refactor could quietly undo:

  2. Next is a filled button. `.ut-button.outline-dark` is white on transparent and vanished on
     the light lesson page.
  3. No player frame unless there is something to play, and the "no source" note only for a
     lesson that is truly empty, with the console link for owners and admins only.
  5. The lesson title appears once: the page's H1, and no second heading under the player.
"""
import re
from pathlib import Path

APP = Path(__file__).resolve().parents[2] / "frontend" / "src" / "intranet" / "IntranetApp.jsx"


def _player() -> str:
    source = APP.read_text(encoding="utf-8")
    start = source.index("function LessonPlayer(")
    end = source.index("\nfunction ", start + 1)
    return source[start:end]


def test_next_is_a_filled_button_and_nothing_on_the_lesson_page_is_outline_dark():
    player = _player()
    assert "outline-dark" not in player
    pager = player[player.index('className="ut-lesson-pager"'):]
    next_link = pager[pager.index("{nextOpens ?"):pager.index("Next: {next.title}")]
    assert 'className="ut-button primary"' in next_link


def test_the_player_frame_is_drawn_only_when_there_is_something_to_play():
    player = _player()
    assert re.search(r"\{showPlayer \? \(\s*<div className=\"ut-player\">", player)
    assert "const showPlayer = hasSource && lesson.kind !== \"reading\";" in player


def test_the_empty_note_is_only_for_an_empty_lesson_and_its_link_only_for_owners():
    player = _player()
    note = player[player.index("{!hasSource && !hasBody ? ("):]
    note = note[:note.index(") : null}")]
    assert "ut-note-empty" in note
    assert "{canConfigure ? (" in note and 'href="/console/training"' in note


def test_the_lesson_title_renders_once_as_the_page_heading():
    player = _player()
    assert "<Page title={lesson.title}" in player
    assert not re.search(r"<h[1-6][^>]*>\s*\{lesson\.title\}", player)
