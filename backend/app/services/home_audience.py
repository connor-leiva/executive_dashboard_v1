"""Who sees the new-agent blocks on Home.

The Start learning / Base Camp card and Your first 30 days are an onboarding home. An agent who
has already been here for a season should not land on them. The rule, in order:

1. A member override wins. `show` keeps the onboarding home, `hide` takes it off, `auto` decides.
2. Automatic: the onboarding home shows while their anchor date is inside the workspace's window
   (default 90 days) AND they have not finished both the first-30 checklist and every course
   marked required for onboarding. Past the window they are treated as experienced even if Base
   Camp is unfinished -- an unfinished course from a year ago is not a reason to greet them as new.
3. A window of 0 turns the automatic home off. Overrides still apply.
4. No roster row, or no date at all, is not "new". An owner who never joined the roster does not
   get a new-agent home.

The anchor is the on-ramp start when somebody set one, otherwise the day they activated, otherwise
the day the roster row was created, in the workspace's own timezone.

The checklist keys are the portal's compiled list (frontend/src/intranet/constants.js ONBOARDING).
A test reads that file so the two cannot drift. A workspace does not author a different list.
"""
from __future__ import annotations

import datetime as dt
from zoneinfo import ZoneInfo

# The portal's first-30 checklist, in order. See constants.js ONBOARDING.
CHECKLIST_KEYS = ("profile", "tools", "calendar", "brand", "crm", "training", "numbers", "mentor")

OVERRIDES = ("auto", "show", "hide")
DEFAULT_WINDOW_DAYS = 90


def window_days(stored: int | None) -> int:
    if stored is None:
        return DEFAULT_WINDOW_DAYS
    try:
        days = int(stored)
    except (TypeError, ValueError):
        return DEFAULT_WINDOW_DAYS
    if days < 0 or days > 365:
        return DEFAULT_WINDOW_DAYS
    return days


def _zone(timezone_name: str | None):
    if timezone_name:
        try:
            return ZoneInfo(timezone_name)
        except Exception:
            pass
    return dt.timezone.utc


def anchor_on(member, timezone_name: str | None) -> dt.date | None:
    """The day this person counts as having joined, in the workspace's timezone."""
    if member is None:
        return None
    started = getattr(member, "started_on", None)
    if started is not None:
        return started
    stamp = getattr(member, "activated_at", None) or getattr(member, "created_at", None)
    if stamp is None:
        return None
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=dt.timezone.utc)
    return stamp.astimezone(_zone(timezone_name)).date()


def _open(keys, done) -> bool:
    marked = done or {}
    return any(not marked.get(key) for key in keys)


def show_new_agent(*, override: str | None, anchor: dt.date | None, today: dt.date,
                   window: int, checklist_done: dict | None,
                   required_lesson_ids: list, lessons_done: set) -> bool:
    """Whether Home should draw the onboarding blocks for this person."""
    choice = override if override in OVERRIDES else "auto"
    if choice == "show":
        return True
    if choice == "hide":
        return False
    days = window_days(window)
    if days <= 0 or anchor is None or today is None:
        return False
    if (today - anchor).days > days:
        return False
    lessons = [str(i) for i in required_lesson_ids or []]
    if not CHECKLIST_KEYS and not lessons:
        return True
    steps_open = _open(CHECKLIST_KEYS, checklist_done)
    done = {str(i) for i in (lessons_done or set())}
    lessons_open = any(i not in done for i in lessons)
    return steps_open or lessons_open
