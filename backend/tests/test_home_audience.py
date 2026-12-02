"""Who sees the new-agent blocks on Home.

Past the workspace window, an unfinished Base Camp does not keep someone looking new. Inside the
window, finishing the checklist and the required course graduates them early. A member override
wins either way. Closed production is experienced even when the roster row is new. The checklist
keys are the portal's own list.
"""
import datetime as dt
import re
from pathlib import Path
from types import SimpleNamespace

from app.services.home_audience import (CHECKLIST_KEYS, disregarded_roster_days, resolve_anchor,
                                        show_new_agent)

TODAY = dt.date(2026, 12, 2)
# Utah Life's workspace opened this evening in Denver; the roster followed over the next weeks.
GO_LIVE = dt.date(2026, 9, 3)
JS = Path(__file__).resolve().parents[2] / "frontend" / "src" / "intranet" / "constants.js"


def _show(**kw):
    base = dict(override="auto", anchor=TODAY - dt.timedelta(days=10), today=TODAY, window=90,
                checklist_done={}, required_lesson_ids=[], lessons_done=set())
    base.update(kw)
    return show_new_agent(**base)


def _member(**kw):
    base = dict(started_on=None, activated_at=None, created_at=None)
    base.update(kw)
    return SimpleNamespace(**base)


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
    assert _show(override="show", has_production=True, production_known=True,
                 anchor=dt.date(2020, 1, 1)) is True
    assert _show(override="hide", anchor=TODAY) is False
    assert _show(window=0, anchor=TODAY) is False
    assert _show(anchor=None) is False


def test_kaestle_muir_is_experienced():
    """The roster row was created at launch, inside the 90-day window, and Sisu already had ten
    closed units this year plus a join date in 2023. Automatic home is the experienced one.

    Both facts are enough on their own. A recent start date does not outrank a closed sale, and
    the launch roster date is not a start date when the sale is what we can see.
    """
    launch = dt.datetime(2026, 9, 19, 1, 54, tzinfo=dt.timezone.utc)  # 18 Sept in Denver
    disregard = disregarded_roster_days([[GO_LIVE], [dt.date(2026, 9, 18)]], go_live=GO_LIVE)
    assert dt.date(2026, 9, 18) in disregard

    anchor, trusted = resolve_anchor(
        _member(created_at=launch), "America/Denver",
        sisu_start=dt.date(2023, 10, 24), disregard=disregard)
    assert (anchor, trusted) == (dt.date(2023, 10, 24), True)
    assert _show(anchor=anchor, anchor_trusted=trusted, has_production=True,
                 production_known=True) is False

    # The same person if Sisu had no join date on file: the launch stamp is dropped, and the
    # ten closings still decide it.
    anchor, trusted = resolve_anchor(
        _member(created_at=launch), "America/Denver", sisu_start=None, disregard=disregard)
    assert anchor is None
    assert _show(anchor=anchor, anchor_trusted=trusted, has_production=True,
                 production_known=True, go_live=GO_LIVE) is False

    # And if the only date we trusted were a recent one, the closings still win.
    assert _show(anchor=TODAY - dt.timedelta(days=10), has_production=True,
                 production_known=True) is False


def test_a_real_start_with_no_closings_is_new_and_an_old_one_is_not():
    assert _show(anchor=TODAY - dt.timedelta(days=10), production_known=True,
                 has_production=False) is True
    # Joined the team in 2019, nothing closed in the feed. Not a new agent.
    assert _show(anchor=dt.date(2019, 11, 18), production_known=True, has_production=False) is False


def test_no_evidence_is_not_new_and_a_confirmed_empty_book_is():
    """Launch import, nobody matched to Sisu: the roster date is not a start. Matched, with no
    closed sale and no start date, during the window from go-live: that empty book is the evidence.
    """
    assert _show(anchor=None, production_known=False, go_live=GO_LIVE) is False
    assert _show(anchor=dt.date(2026, 9, 18), anchor_trusted=False,
                 production_known=False, go_live=GO_LIVE) is False
    assert _show(anchor=None, production_known=True, has_production=False, go_live=GO_LIVE) is True
    assert _show(anchor=None, production_known=True, has_production=False,
                 go_live=dt.date(2020, 1, 1)) is False


def test_a_bulk_import_day_is_not_a_start_even_long_after_go_live():
    imported = dt.date(2027, 3, 1)
    days = [[imported] for _ in range(5)]
    days.append([dt.date(2027, 4, 2)])
    disregard = disregarded_roster_days(days, go_live=GO_LIVE)
    assert imported in disregard
    assert dt.date(2027, 4, 2) not in disregard
    lone = resolve_anchor(
        _member(created_at=dt.datetime(2027, 4, 2, 16, tzinfo=dt.timezone.utc)),
        "America/Denver", disregard=disregard)
    assert lone == (dt.date(2027, 4, 2), False)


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
