"""Phase 7 of the portal revamp: phones, edge states and accessibility (spec 7 and 10).

Held against the source, because the portal has no component runner. The behaviour itself was
checked in a browser for the PR (Playwright at 390, the six state boards from real rows, axe-core
for WCAG 2.1 A and AA); these keep it from quietly regressing.
"""
import re
from pathlib import Path

INTRANET = Path(__file__).resolve().parents[2] / "frontend" / "src" / "intranet"
LESSON = (INTRANET / "training" / "Lesson.jsx").read_text(encoding="utf-8")
COURSE = (INTRANET / "training" / "Course.jsx").read_text(encoding="utf-8")
PARTS = (INTRANET / "training" / "parts.jsx").read_text(encoding="utf-8")
RULES = (INTRANET / "training.js").read_text(encoding="utf-8")
CSS = (INTRANET / "training" / "training.css").read_text(encoding="utf-8")
SHELL = (INTRANET / "shell" / "Shell.jsx").read_text(encoding="utf-8")
SHELL_CSS = (INTRANET / "shell" / "shell.css").read_text(encoding="utf-8")
APP = (INTRANET / "IntranetApp.jsx").read_text(encoding="utf-8")


def _phone(css: str) -> str:
    """Every rule inside a max-width: 720px block, joined."""
    out = []
    for m in re.finditer(r"@media \(max-width: 720px\) \{", css):
        depth, i = 1, m.end()
        while depth and i < len(css):
            depth += {"{": 1, "}": -1}.get(css[i], 0)
            i += 1
        out.append(css[m.end():i])
    return "\n".join(out)


def test_a_walled_source_is_a_card_never_a_frame():
    # Board StateExternal: Skool, PLACE and eXp refuse to be framed and need their own sign-in.
    assert '&& player.mode !== "link";' in LESSON
    assert "externalCard(player)" in LESSON
    card = LESSON[LESSON.index("function ExternalCard"):LESSON.index("/* The outline")]
    assert 'target="_blank"' in card and 'rel="noopener noreferrer"' in card
    assert "has to be opened there" in RULES        # the server's own reason decides "walled"


def test_the_generated_cover_watermark_is_decoration_not_text():
    assert 'data-mark={text} aria-hidden="true" />' in PARTS
    assert ".ut-cover-mark::before { content: attr(data-mark); }" in CSS


def test_phones_keep_the_lesson_actions_at_the_bottom_and_never_scroll_sideways():
    phone = _phone(CSS)
    actions = phone[phone.index(".ut-les-actions {"):]
    actions = actions[:actions.index("}")]
    assert "position: sticky" in actions and "bottom: 0" in actions
    assert ".ut-les-nextline" in phone
    # Rows that do not fit scroll within themselves rather than the page.
    assert "overflow-x: auto" in phone
    for target in ("min-height: 44px", "height: 44px"):
        assert target in phone


def test_a_course_opened_for_the_first_time_shows_its_dates_straight_away():
    assert "postJSON(`/intranet/courses/${courseId}/start`, {}).then(() => onStarted?.())" in COURSE
    assert "onStarted={boot.reload}" in APP
    assert "const reload = useCallback(" in APP


def test_keyboard_users_can_skip_to_the_page_and_see_where_they_are():
    assert 'className="ut-skip" href="#ut-content"' in SHELL
    assert 'id="ut-content" tabIndex={-1}' in SHELL
    assert ".ut-skip:focus" in SHELL_CSS
    # The phone search opens from a real button that says what it does.
    assert 'aria-label={searchOpen ? "Close search" : "Search"}' in SHELL


def test_my_numbers_regions_are_named_and_reachable():
    assert 'className="ut-numbers-scroll" tabIndex={0} role="region"' in APP
    assert 'className="ut-goal-meter" role="img"' in APP
