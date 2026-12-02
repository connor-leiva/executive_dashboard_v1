"""The portal shell (phase 2), held in place on its source.

There is no component test runner for the intranet, so these read the shell and stylesheets the
way test_frontend_api_imports.py reads modules. The menu itself is unit-tested under node in
frontend/src/intranet/shell/nav.test.js and the tokens in frontend/src/intranet/tokens.test.js.
"""
import re
from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "frontend" / "src" / "intranet"
SHELL = (SRC / "shell" / "Shell.jsx").read_text(encoding="utf-8")
APP = (SRC / "IntranetApp.jsx").read_text(encoding="utf-8")
CSS = "\n".join((SRC / name).read_text(encoding="utf-8")
                for name in ("tokens.css", "ui.css", "shell/shell.css"))


def test_ctrl_k_opens_ask():
    """Spec 1: Ctrl K opens Ask. Before this there was a <kbd>Ctrl K</kbd> label and no handler."""
    assert 'addEventListener("keydown"' in SHELL
    assert "event.ctrlKey || event.metaKey" in SHELL and 'navigate("/ask")' in SHELL


def test_ask_is_in_the_top_bar_only_and_settings_in_the_account_menu():
    assert 'className="ut-ask-top"' in SHELL
    assert "ut-floating-ask" not in SHELL + APP
    menu = SHELL[SHELL.index("function AccountMenu("):SHELL.index("function SearchBox(")]
    assert 'to="/settings"' in menu


def test_the_portal_has_no_viewing_as_role_switcher():
    """The pill was a mockup. It did not change what a member could open, and it showed inside
    a support view of somebody else. The console keeps its own role preview."""
    assert 'className="ut-viewing"' not in SHELL
    assert "Viewing as" not in SHELL
    assert "photoUrl={config?.viewer?.photo_url}" in SHELL


def test_the_rail_collapses_per_person_and_stays_reachable():
    assert '"/intranet/state/shell"' in SHELL
    rail = SHELL[SHELL.index("function Rail("):SHELL.index("function AccountMenu(")]
    assert "aria-label={collapsed ? item.label : undefined}" in rail
    assert 'role="tooltip"' in rail


def test_rail_and_top_bar_are_pinned_and_the_rail_scrolls_inside_itself():
    rail = re.search(r"\.ut-rail \{(.*?)\}", CSS, re.S).group(1)
    assert "position: sticky" in rail and "height: 100vh" in rail and "overflow-y: auto" in rail
    bar = re.search(r"\.ut-topbar \{(.*?)\}", CSS, re.S).group(1)
    assert "position: sticky" in bar and "top: 0" in bar


def test_no_tenant_name_is_compiled_into_the_shell():
    for text in (SHELL, (SRC / "shell" / "nav.js").read_text(encoding="utf-8"),
                 (SRC / "constants.js").read_text(encoding="utf-8").split("export const ONBOARDING")[0]):
        assert "Utah" not in text and "Sympli" not in text


def test_accent_never_colours_text():
    """Spec 4.3: accent fills bars and markers only. A workspace's accent can be 3.4:1 on white."""
    assert not re.search(r"(?m)^\s*color:\s*var\(--accent\)", CSS)


def test_primary_buttons_take_their_text_colour_from_onbrand():
    primary = re.search(r"\.ut-button\.primary \{(.*?)\}", CSS, re.S).group(1)
    assert "var(--brand)" in primary and "var(--onbrand)" in primary
    assert re.search(r"\.ut-button\.secondary \{", CSS)
