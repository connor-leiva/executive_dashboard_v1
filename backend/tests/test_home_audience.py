"""Who sees the new-agent blocks on Home.

Past the workspace window, an unfinished Base Camp does not keep someone looking new. Inside the
window, finishing the checklist and the required course graduates them early. A member override
wins either way. The checklist keys are the portal's own list.
"""
import datetime as dt
import re
from pathlib import Path

from app.services.home_audience import CHECKLIST_KEYS, show_new_agent

TODAY = dt.date(2026, 12, 2)
JS = Path(__file__).resolve().parents[2] / "frontend" / "src" / "intranet" / "constants.js"


def _show(**kw):
    base = dict(override="auto", anchor=TODAY - dt.timedelta(days=10), today=TODAY, window=90,
                checklist_done={}, required_lesson_ids=[], lessons_done=set())
    base.update(kw)
    return show_new_agent(**base)


def test_the_checklist_keys_are_the_portals_list():
    block = JS.read_text(encoding="utf-8").split("export const ONBOARDING = [", 1)[1].split("];", 1)[0]
    assert tuple(re.findall(r'key: "([^"]+)"', block)) == CHECKLIST_KEYS


def test_past_the_window_is_experienced_even_with_base_camp_open():
    assert _show(anchor=dt.date(2026, 1, 1), required_lesson_ids=["lesson"]) is False


def test_inside_the_window_and_unfinished_is_new():
    assert _show(required_lesson_ids=["lesson"]) is True
    assert _show() is True


def test_finishing_onboarding_graduates_them_early():
    done = {key: True for key in CHECKLIST_KEYS}
    assert _show(checklist_done=done, required_lesson_ids=["lesson"], lessons_done={"lesson"}) is False
    assert _show(checklist_done=done, required_lesson_ids=["lesson"], lessons_done=set()) is True


def test_an_override_wins_and_a_zero_window_turns_automatic_off():
    assert _show(override="show", anchor=dt.date(2020, 1, 1)) is True
    assert _show(override="hide", anchor=TODAY) is False
    assert _show(window=0, anchor=TODAY) is False
    assert _show(anchor=None) is False


def test_sunburst_has_a_grouped_starter_pack():
    text = JS.read_text(encoding="utf-8")
    titles = re.findall(r'title: "([^"]+)"', text.split("export const SUNBURST_GROUPS", 1)[1].split(
        "export const SUNBURST_PROMPTS", 1)[0])
    assert 15 <= len(titles) <= 25
    for label in ("Weekly check-in", "Pipeline", "Lead follow-up", "Listing prep",
                  "Goal planning", "Accountability"):
        assert label in text
    assert "Walk me through last week" in titles
    assert "Where am I leaking deals?" in titles
