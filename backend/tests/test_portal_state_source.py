"""The portal's per-member state hook: nothing is saved that was never read.

Production, after #37: every library card read "Not started" while Base Camp's course page read
"23/53". The hook that loads a member's training ticks treated a FAILED read as loaded, so the
empty starting value was saved straight back over the member's real progress (reproduced against
c996d1f: one 503 on GET /intranet/state/training, then PUT {"done": {}}). It also never re-read,
so a tab opened earlier kept showing progress from before.

The intranet has no component test runner, so these read the hook out of IntranetApp.jsx, as
test_frontend_api_imports.py does, and hold the three rules in place. courseStatus() itself is
unit-tested in frontend/src/intranet/training.test.js.
"""
import re
from pathlib import Path

APP = Path(__file__).resolve().parents[2] / "frontend" / "src" / "intranet" / "IntranetApp.jsx"


def _hook() -> str:
    source = APP.read_text(encoding="utf-8")
    start = source.index("function useScopedState(")
    end = source.index("\nfunction ", start + 1)
    return source[start:end]


def test_a_failed_read_is_never_treated_as_loaded():
    hook = _hook()
    failure = hook[hook.index(".catch(() => {", hook.index("getJSON(")):]
    failure = failure[:failure.index("});")]
    assert "setLoaded(true)" not in failure
    assert "STATE_READ_RETRIES" in failure


def test_saving_waits_for_a_successful_read():
    hook = _hook()
    save = hook[hook.index("putJSON(") - 600:hook.index("putJSON(")]
    assert re.search(r"if \(!ready \|\| !loaded\) return undefined;", save)


def test_a_tab_that_comes_back_reads_again_unless_a_save_is_pending():
    hook = _hook()
    assert 'addEventListener("visibilitychange"' in hook
    assert "!saving.current" in hook


def test_the_library_waits_for_progress_before_saying_not_started():
    source = APP.read_text(encoding="utf-8")
    assert "<Library state={training} loaded={trainingLoaded}" in source
    # Moved to intranet/training/ in phase 3.
    library = (APP.parent / "training" / "Library.jsx").read_text(encoding="utf-8")
    assert "courseStatus(p, loaded)" in library
    # The label comes from courseStatus(), never a literal in the card (comments aside).
    assert not re.search(r'[?:]\s*"Not started"', library)
