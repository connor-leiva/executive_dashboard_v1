"""Who sees the new-agent blocks on Home.

The Start learning / Base Camp card and Your first 30 days are an onboarding home. An agent who
has already been selling should not land on them. The rule, in order:

1. A member override wins. `show` keeps the onboarding home, `hide` takes it off, `auto` decides.
2. Automatic shows the onboarding home only with positive evidence the person is new, and only
   while onboarding is unfinished:
   - an explicit on-ramp start (`started_on`), or the day Sisu says they joined the team, inside
     the workspace window (default 90 days), and no closed production; or
   - a confirmed empty production record (matched to Sisu, and no closed sale), during that same
     window measured from the workspace's own go-live when they have no start date of their own.
3. Closed production is experienced. A Sisu deal that closed with a price, volume or GCI — the
   same idea of a real closing the numbers use, which leaves out a $0 referral — takes the
   onboarding home off, even when a start date is inside the window. Always show still overrides.
4. A portal activation or roster-creation timestamp is not a start date when it falls on the
   workspace's go-live (the first three weeks) or on a day a bulk of the roster appeared. Importing
   the team the week the portal opened made every existing agent look new. A later, individual
   roster date counts only together with a confirmed empty book.
5. No roster row, no date, and no look at production is not "new". An owner who never joined the
   roster does not get a new-agent home. A window of 0 turns the automatic home off.

The checklist keys are the portal's compiled list (frontend/src/intranet/constants.js ONBOARDING).
A test reads that file so the two cannot drift. A workspace does not author a different list.
"""
from __future__ import annotations

import datetime as dt
from collections import Counter
from zoneinfo import ZoneInfo

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..models import IntranetMember, Transaction
from . import member_identity

# The portal's first-30 checklist, in order. See constants.js ONBOARDING.
CHECKLIST_KEYS = ("profile", "tools", "calendar", "brand", "crm", "training", "numbers", "mentor")

OVERRIDES = ("auto", "show", "hide")
DEFAULT_WINDOW_DAYS = 90

# A roster row dated in the first three weeks of the workspace is the launch import, not the day
# somebody joined the team. Utah Life's roster landed in that stretch: the workspace opened on
# 3 September 2026 (Denver) and existing agents were added over the following weeks.
NEAR_GO_LIVE_DAYS = 21
# Five people appearing on the roster the same day is an import, including one long after go-live.
BULK_ROSTER_COUNT = 5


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


def as_date(stamp, timezone_name: str | None) -> dt.date | None:
    """A timestamp as a calendar day in the workspace, or a date left as itself."""
    if stamp is None:
        return None
    if isinstance(stamp, dt.datetime):
        if stamp.tzinfo is None:
            stamp = stamp.replace(tzinfo=dt.timezone.utc)
        return stamp.astimezone(_zone(timezone_name)).date()
    if isinstance(stamp, dt.date):
        return stamp
    return None


def disregarded_roster_days(person_days: list[list[dt.date]], *,
                            go_live: dt.date | None) -> set[dt.date]:
    """Portal dates that are the launch or a bulk import, not a person's first day.

    `person_days` is one list per roster row, of the days that row was created or activated.
    A person counts once toward a day even when both stamps land on it.
    """
    counts: Counter[dt.date] = Counter()
    for days in person_days:
        for day in {d for d in days if d is not None}:
            counts[day] += 1
    out = {day for day, n in counts.items() if n >= BULK_ROSTER_COUNT}
    if go_live is not None:
        for day in counts:
            if abs((day - go_live).days) <= NEAR_GO_LIVE_DAYS:
                out.add(day)
    return out


def resolve_anchor(member, timezone_name: str | None, *,
                   sisu_start: dt.date | None = None,
                   disregard: set[dt.date] | None = None) -> tuple[dt.date | None, bool]:
    """(anchor, trusted).

    Trusted dates are ones somebody chose or Sisu recorded as the join: the on-ramp start, else
    `agent.start_date`. A portal activation or roster-creation day is untrusted, and one in
    `disregard` is not a date at all.
    """
    if member is None:
        return None, True
    started = getattr(member, "started_on", None)
    if isinstance(started, dt.datetime):
        started = started.date()
    if isinstance(started, dt.date):
        return started, True
    if isinstance(sisu_start, dt.datetime):
        sisu_start = sisu_start.date()
    if isinstance(sisu_start, dt.date):
        return sisu_start, True
    day = as_date(getattr(member, "activated_at", None), timezone_name)
    if day is None:
        day = as_date(getattr(member, "created_at", None), timezone_name)
    if day is None or (disregard and day in disregard):
        return None, True
    return day, False


def _open(keys, done) -> bool:
    marked = done or {}
    return any(not marked.get(key) for key in keys)


def _still_onboarding(checklist_done, required_lesson_ids, lessons_done) -> bool:
    lessons = [str(i) for i in required_lesson_ids or []]
    if not CHECKLIST_KEYS and not lessons:
        return True
    steps_open = _open(CHECKLIST_KEYS, checklist_done)
    done = {str(i) for i in (lessons_done or set())}
    lessons_open = any(i not in done for i in lessons)
    return steps_open or lessons_open


def show_new_agent(*, override: str | None, anchor: dt.date | None, today: dt.date,
                   window: int, checklist_done: dict | None,
                   required_lesson_ids: list, lessons_done: set,
                   has_production: bool = False, production_known: bool = False,
                   anchor_trusted: bool = True, go_live: dt.date | None = None) -> bool:
    """Whether Home should draw the onboarding blocks for this person."""
    choice = override if override in OVERRIDES else "auto"
    if choice == "show":
        return True
    if choice == "hide":
        return False
    days = window_days(window)
    if days <= 0 or today is None:
        return False
    # A closed sale is a career, whatever the roster row's timestamp says.
    if has_production:
        return False
    if anchor is not None and (today - anchor).days > days:
        return False
    # A portal timestamp nobody confirmed against Sisu is not evidence of being new.
    if anchor is not None and not anchor_trusted and not production_known:
        return False
    if anchor is None:
        # Confirmed empty book, and no start date we trust. The window then runs from go-live,
        # so the launch cohort graduates with everyone else. No look at production is not "new".
        if not production_known:
            return False
        if go_live is not None and (today - go_live).days > days:
            return False
    return _still_onboarding(checklist_done, required_lesson_ids, lessons_done)


def _roster_days(created, activated, timezone_name: str | None) -> list[dt.date]:
    days = []
    for stamp in (created, activated):
        day = as_date(stamp, timezone_name)
        if day is not None:
            days.append(day)
    return days


async def _closed_production(s: AsyncSession, tenant_id, agent_id) -> bool:
    """True when this Sisu agent has a real closed sale, not a $0 referral.

    Any close, not only this year's: an agent who sold last year and not yet this year is
    experienced. Price, volume or GCI — a closed row with none of those is the referral the
    numbers cards already leave out.
    """
    found = (await s.execute(select(Transaction.id).where(
        Transaction.tenant_id == tenant_id,
        Transaction.agent_id == agent_id,
        Transaction.status == "closed",
        or_(Transaction.sale_price > 0,
            Transaction.closed_volume > 0,
            Transaction.gci > 0),
    ).limit(1))).first()
    return found is not None


async def for_viewer(s: AsyncSession, *, tenant_id, member, workspace, today: dt.date,
                     window: int, checklist_done: dict | None,
                     required_lesson_ids: list, lessons_done: set) -> dict:
    """The viewer's onboarding-home decision, and the anchor Home reports."""
    zone = workspace.timezone if workspace is not None else None
    go_live = as_date(getattr(workspace, "created_at", None), zone) if workspace is not None else None
    stamps = (await s.execute(select(IntranetMember.created_at, IntranetMember.activated_at).where(
        IntranetMember.tenant_id == tenant_id))).all()
    disregard = disregarded_roster_days(
        [_roster_days(created, activated, zone) for created, activated in stamps],
        go_live=go_live)
    sisu_start = None
    has_production = False
    production_known = False
    if member is not None:
        agent = (await member_identity.agents_for(s, tenant_id, member)).get("sisu")
        if agent is not None:
            production_known = True
            sisu_start = agent.start_date
            has_production = await _closed_production(s, tenant_id, agent.id)
    anchor, trusted = resolve_anchor(member, zone, sisu_start=sisu_start, disregard=disregard)
    override = getattr(member, "home_onboarding", None) or "auto"
    new = show_new_agent(
        override=override, anchor=anchor, today=today, window=window,
        checklist_done=checklist_done, required_lesson_ids=required_lesson_ids,
        lessons_done=lessons_done, has_production=has_production,
        production_known=production_known, anchor_trusted=trusted, go_live=go_live)
    return {"new_agent": new, "anchor": anchor, "override": override}
