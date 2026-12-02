"""Phase 6 of the portal revamp: Home and First 30 days (boards Home and First30, spec 7).

The screen contracts, held against the source because the portal has no component runner:
- Home renders its sections in the workspace's order, and a section that is switched off is never
  mounted, so it makes no request (Needs you today is the one that asks a server).
- Sunburst appears only through that order, never unconditionally.
- First 30 days singles out the current step, and required courses link into the library.
The ordering and layout rules themselves are tested in frontend/src/intranet/home/home.test.js.
"""
import re
from pathlib import Path

INTRANET = Path(__file__).resolve().parents[2] / "frontend" / "src" / "intranet"
HOME = (INTRANET / "home" / "Home.jsx").read_text(encoding="utf-8")
FIRST30 = (INTRANET / "home" / "First30.jsx").read_text(encoding="utf-8")
RULES = (INTRANET / "home" / "home.js").read_text(encoding="utf-8")
APP = (INTRANET / "IntranetApp.jsx").read_text(encoding="utf-8")


def test_home_draws_only_the_sections_the_workspace_shows_in_its_order():
    assert "homeRows(homeSections(appearance).filter(" in HOME
    assert "homeSectionVisible" in HOME
    # Each section is reached only through the render map, keyed by the order's ids.
    for key, component in (("needs_you", "NeedsYouCard"), ("sunburst", "SunburstBanner"),
                           ("numbers", "NumbersSection"), ("wtd", "WtdCard"),
                           ("quick_launch", "QuickLaunchCard"),
                           ("leadership", "LeadershipCard"), ("this_week", "ThisWeekCard")):
        assert re.search(rf"{key}: \(\) => <{component}\b", HOME), key
        assert len(re.findall(rf"<{component}\b", HOME)) == 1, component
    # Continue learning and Your first 30 days stay in the same slots. A new agent sees them;
    # an experienced agent sees this week's plan and a course they have actually started.
    assert "viewer?.new_agent === false" in HOME
    assert "<ContinueCard" in HOME and "<First30Card" in HOME
    assert "<ExperiencedLearn" in HOME and "<TodayCard" in HOME


def test_a_hidden_needs_you_today_asks_follow_up_boss_nothing():
    # The request lives inside the card, so an unmounted card makes none.
    card = HOME[HOME.index("function NeedsYouCard"):HOME.index("function WtdCard")]
    assert "useFollowUps(null)" in card
    assert HOME.count("useFollowUps(") == 1


def test_home_and_first_30_days_name_no_workspace():
    for text in (HOME, FIRST30, RULES):
        assert not re.search(r"utah|sympli", text, re.I)


def test_first_30_days_singles_out_the_current_step_and_links_required_courses():
    assert "onboardingSteps(items, done, loaded)" in FIRST30
    assert 'step.current ? "primary" : "secondary"' in FIRST30
    assert "to={`/training/${course.id}`}" in FIRST30
    assert "requiredTraining(courses" in FIRST30
    # Nothing is singled out before the member's progress has loaded.
    assert "const current = loaded ? list.findIndex" in RULES


def test_the_app_routes_to_the_new_screens_and_the_old_ones_are_gone():
    assert 'import Home from "./home/Home.jsx";' in APP
    assert 'import First30 from "./home/First30.jsx";' in APP
    assert '<Route path="/onboarding" element={<First30 ' in APP
    for gone in ("function Home(", "function Onboarding(", "function NeedsYouToday(",
                 "function QuickLaunch(", "function ProgressPanel(", "function ProductionCards("):
        assert gone not in APP, gone
