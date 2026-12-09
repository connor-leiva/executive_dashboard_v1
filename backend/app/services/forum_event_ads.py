"""Ad spend against an Event's seat goal: the tiles beside "N of 50 paid seats".

Everything specific to one event lives on the event (`forum_event.ads_settings`): which brand
group's Meta spend belongs to it, the day the ads started, and the membership assumptions behind
the break-even line. Nothing here names an event, a campaign, a calendar or a price, so another
event (another city, another brand) gets the same tiles by changing its own settings.

Read-only. Spend comes from the stored daily insight rows, seats from the Event's own paid-seat
count, and the "tied to an ad" split from the Forum people list. Nothing is written anywhere.

ONE SEAT IS NOT A TREND. Below `min_paid_seats_for_trend` paid seats a cost per seat is noise,
so the tile says "Too early" instead of a number, and still shows the raw spend and the count.
"""
from __future__ import annotations

import datetime as dt

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

DEFAULT_ADS_SETTINGS: dict = {
    "ads_brand_group": None,          # the Ads brand group whose spend counts; empty hides the tiles
    "ads_start_on": None,             # first day of spend counted; empty = the selling window start
    "member_conversion_rate": None,   # 0-1: share of paid guests expected to become members
    "member_annual_value": None,      # dollars one member is worth in a year
    "seat_margin_pct": 100,           # 0-100: share of the money kept
    "min_paid_seats_for_trend": 5,    # below this many paid seats, cost per seat reads "Too early"
    # Which people the Ads funnel counts for this event. GoHighLevel stage names are shared by
    # every event ("VIP: Call Booked"), so with this on, an opportunity counts only when its
    # opportunity source is one of `opportunity_sources` or the contact carries one of this
    # event's tags. Off by default: counts stay exactly as they were.
    "scope_to_event": False,
    "opportunity_sources": [],
}
ADS_SETTING_KEYS = tuple(DEFAULT_ADS_SETTINGS)


def _number(value, name: str, lo: float, hi: float, strict: bool):
    if value in (None, ""):
        return None
    try:
        n = float(value)
    except (TypeError, ValueError):
        if strict:
            raise ValueError(f"{name} must be a number")
        return None
    if n != n or not (lo <= n <= hi):
        if strict:
            raise ValueError(f"{name} must be between {lo:g} and {hi:g}")
        return None
    return n


def _day(value):
    if isinstance(value, dt.date):
        return value
    try:
        return dt.date.fromisoformat(str(value)[:10]) if value else None
    except ValueError:
        return None


def clean_ads_settings(raw, *, strict: bool = False) -> dict:
    """The event's ads settings over the defaults. `strict` raises ValueError on a bad value
    (the settings drawer's save); reading a stored block never raises, it drops what is bad."""
    out = dict(DEFAULT_ADS_SETTINGS)
    if raw in (None, ""):
        return out
    if not isinstance(raw, dict):
        if strict:
            raise ValueError("Ads settings must be an object")
        return out
    unknown = set(raw) - set(ADS_SETTING_KEYS)
    if unknown and strict:
        raise ValueError(f"Unknown ads setting: {sorted(unknown)[0]}")
    if "ads_brand_group" in raw:
        group = " ".join(str(raw.get("ads_brand_group") or "").split())
        if len(group) > 80:
            if strict:
                raise ValueError("The brand group name is too long")
            group = ""
        out["ads_brand_group"] = group or None
    if "ads_start_on" in raw:
        val = raw.get("ads_start_on")
        day = _day(val)
        if val not in (None, "") and day is None and strict:
            raise ValueError(f"Bad date: {val!r}")
        out["ads_start_on"] = day.isoformat() if day else None
    if "member_conversion_rate" in raw:
        out["member_conversion_rate"] = _number(raw.get("member_conversion_rate"),
                                                "Member conversion rate", 0, 1, strict)
    if "member_annual_value" in raw:
        out["member_annual_value"] = _number(raw.get("member_annual_value"),
                                             "Member annual value", 0, 10_000_000, strict)
    if "seat_margin_pct" in raw:
        margin = _number(raw.get("seat_margin_pct"), "Seat margin", 0, 100, strict)
        out["seat_margin_pct"] = DEFAULT_ADS_SETTINGS["seat_margin_pct"] if margin is None else margin
    if "min_paid_seats_for_trend" in raw:
        n = _number(raw.get("min_paid_seats_for_trend"), "Minimum paid seats", 1, 10_000, strict)
        out["min_paid_seats_for_trend"] = (DEFAULT_ADS_SETTINGS["min_paid_seats_for_trend"]
                                           if n is None else int(n))
    if "scope_to_event" in raw:
        val = raw.get("scope_to_event")
        if strict and val not in (None, True, False):
            raise ValueError("Scope to this event must be on or off")
        out["scope_to_event"] = val is True
    if "opportunity_sources" in raw:
        out["opportunity_sources"] = _sources(raw.get("opportunity_sources"), strict)
    return out


def _sources(raw, strict: bool) -> list[str]:
    """GoHighLevel opportunity sources as typed, spacing collapsed, duplicates (any case) dropped."""
    if raw in (None, ""):
        return []
    if isinstance(raw, str):
        raw = raw.splitlines()
    if not isinstance(raw, list):
        if strict:
            raise ValueError("Opportunity sources must be a list")
        return []
    out: list[str] = []
    for item in raw:
        text = " ".join(str(item or "").split())
        if not text:
            continue
        if len(text) > 120:
            if strict:
                raise ValueError("Opportunity sources must be 120 characters or fewer")
            continue
        if text.lower() not in (o.lower() for o in out):
            out.append(text)
    if len(out) > 30:
        if strict:
            raise ValueError("Opportunity sources has too many entries")
        out = out[:30]
    return out


# ── which people count for an event ──────────────────────────────────────────────────────────
def event_scope(ev) -> dict | None:
    """The people scope for one event, or None when its scope is off (count everyone).

    In scope: an opportunity whose GoHighLevel source is one of the event's
    `opportunity_sources`, or a contact carrying one of the event's own tags (guest tags as
    substrings, member and paid tags exactly, as the Event tab matches them)."""
    cfg = clean_ads_settings(getattr(ev, "ads_settings", None))
    if not cfg.get("scope_to_event"):
        return None
    from .forum_event import _norm_tags, effective_paid_tags
    from .forum_people import make_scope
    return make_scope(sources=cfg.get("opportunity_sources") or [],
                      guest_tags=_norm_tags(getattr(ev, "guest_tags", None)),
                      exact_tags=[*_norm_tags(getattr(ev, "member_tags", None)), *effective_paid_tags(ev)],
                      events=[getattr(ev, "name", None)])


async def scope_for(s: AsyncSession, tenant_id, business_id, brand: str | None = None) -> dict | None:
    """The scope an Ads view counts people by.

    A brand group that active events with their scope on are linked to (`ads_brand_group`)
    uses those events' scope. Any other view uses every active event whose scope is on,
    together. None when no active event has its scope on: everyone counts, as before."""
    if not business_id:
        return None
    from ..models import ForumEvent
    from .forum_people import _norm, merge_scopes
    events = (await s.execute(select(ForumEvent).where(
        ForumEvent.tenant_id == tenant_id, ForumEvent.business_id == business_id,
        ForumEvent.is_active.is_(True)))).scalars().all()
    scoped = [(ev, sc) for ev in events if (sc := event_scope(ev))]
    if not scoped:
        return None
    if brand:
        want = _norm(brand)
        linked = [sc for ev, sc in scoped
                  if _norm(clean_ads_settings(ev.ads_settings).get("ads_brand_group")) == want]
        if linked:
            return merge_scopes(linked)
    return merge_scopes([sc for _, sc in scoped])


async def linked_brand_groups(s: AsyncSession, tenant_id, business_id) -> set[str]:
    """The brand groups (lower case, spacing collapsed) that an active event names as its
    `ads_brand_group`."""
    if not business_id:
        return set()
    from ..models import ForumEvent
    events = (await s.execute(select(ForumEvent).where(
        ForumEvent.tenant_id == tenant_id, ForumEvent.business_id == business_id,
        ForumEvent.is_active.is_(True)))).scalars().all()
    out = set()
    for ev in events:
        group = clean_ads_settings(getattr(ev, "ads_settings", None)).get("ads_brand_group")
        if group:
            out.add(" ".join(group.lower().split()))
    return out


async def sources_seen(s: AsyncSession, tenant_id, business_id, limit: int = 40) -> list[dict]:
    """The GoHighLevel opportunity sources on the synced Forum opportunities, most common first,
    for the settings drawer's suggestions. Stored rows only: no GoHighLevel call."""
    if not business_id:
        return []
    from ..models import MetricRecord
    rows = (await s.execute(select(MetricRecord.external_id, MetricRecord.meta).where(
        MetricRecord.tenant_id == tenant_id, MetricRecord.business_id == business_id,
        MetricRecord.source == "ghl",
        MetricRecord.kind.in_(("recruiting", "forum_stage_event"))))).all()
    opps: dict[str, set] = {}
    shown: dict[str, str] = {}
    for ext, meta in rows:
        meta = meta or {}
        text = " ".join(str(meta.get("opp_source") or "").split())
        if not text:
            continue
        key = text.lower()
        shown.setdefault(key, text)
        opps.setdefault(key, set()).add(str(meta.get("opp_id") or ext))
    ranked = sorted(opps, key=lambda k: (-len(opps[k]), k))[:limit]
    return [{"source": shown[k], "opportunities": len(opps[k])} for k in ranked]


def break_even(seat_price, cfg: dict) -> float | None:
    """What one paid seat is worth: the seat price, plus the share of guests who become members
    times a member's yearly value, kept at the margin. None unless every input is set, because a
    break-even line built on a guessed assumption is worse than no line."""
    rate, value = cfg.get("member_conversion_rate"), cfg.get("member_annual_value")
    if seat_price is None or rate is None or value is None:
        return None
    margin = float(cfg.get("seat_margin_pct") if cfg.get("seat_margin_pct") is not None else 100) / 100.0
    return round(float(seat_price) + float(rate) * float(value) * margin, 2)


def _per(spend: float, n: int) -> float | None:
    return round(spend / n, 2) if n else None


def ads_tiles(cfg: dict, *, spend: float, paid_all: int, paid_tied: int, goal: int | None,
              toward_goal: int, recent_paid: int, today: dt.date, sales_close: dt.date | None,
              seat_price=None, start_on: dt.date | None = None, accounts: int = 0) -> dict:
    """The tiles, from numbers already counted. Pure, so every branch is testable."""
    floor = int(cfg.get("min_paid_seats_for_trend") or DEFAULT_ADS_SETTINGS["min_paid_seats_for_trend"])
    spend = round(float(spend or 0), 2)
    tied_cost, all_cost = _per(spend, paid_tied), _per(spend, paid_all)
    too_early = paid_all < floor
    early_note = None
    if too_early:
        early_note = (f"Too early: {paid_all} paid seat{'' if paid_all == 1 else 's'} so far. "
                      f"A cost per seat starts to mean something at {floor}.")
    elif not paid_tied:
        early_note = "No paid seat is tied to an ad yet, so there is no cost per seat from ads."

    needed = max(int(goal) - int(toward_goal), 0) if goal else None
    # Projected spend uses the tied cost: what it has cost, per seat an ad can be credited with,
    # to sell a seat so far. Never projected from a "too early" number, never divided by zero.
    projected, projected_note = None, None
    if needed is None:
        projected_note = "Set a seat goal to project spend."
    elif needed == 0:
        projected, projected_note = 0.0, "The goal is reached."
    elif too_early or tied_cost is None:
        projected_note = "Too early to project: not enough paid seats tied to an ad yet."
    else:
        projected = round(needed * tied_cost, 2)
        projected_note = f"{needed} seat{'' if needed == 1 else 's'} × ${tied_cost:,.0f} per tied seat."

    pace = {"close_on": sales_close.isoformat() if sales_close else None, "days_left": None,
            "needed_per_day": None, "last7": int(recent_paid), "last7_per_day": round(recent_paid / 7.0, 2),
            "state": None}
    if sales_close is not None:
        days_left = (sales_close - today).days + 1
        pace["days_left"] = max(days_left, 0)
        if days_left <= 0:
            pace["state"] = "closed"
        elif needed is not None:
            pace["needed_per_day"] = round(needed / days_left, 2)
            pace["state"] = "on_pace" if pace["last7_per_day"] >= pace["needed_per_day"] else "behind"

    be = break_even(seat_price, cfg)
    over = None
    if be is not None and tied_cost is not None and not too_early:
        over = tied_cost > be
    return {
        "enabled": True,
        "settings": cfg,
        "brand_group": cfg.get("ads_brand_group"),
        "start_on": start_on.isoformat() if start_on else None,
        "accounts": accounts,
        "spend": spend,
        "paid": {"all": int(paid_all), "tied": int(paid_tied), "untied": max(int(paid_all) - int(paid_tied), 0)},
        "too_early": too_early,
        "too_early_note": early_note,
        # Both costs are always returned; the screen shows "Too early" in their place while
        # too_early is set. The all-seats cost is the smaller one: it divides by members too.
        "cost_per_paid": {"tied": tied_cost, "all": all_cost},
        "seats_needed": needed,
        "projected_spend": projected,
        "projected_note": projected_note,
        "pace": pace,
        "break_even": be,
        "over_break_even": over,
        "break_even_note": (None if be is None else
                            "Seat price + member conversion rate × member annual value × margin."),
    }


async def _accounts(s: AsyncSession, tenant_id, business_id) -> list:
    """The ad accounts whose spend can belong to this event: those on the event's business, else
    every account the tenant has (an account not yet attached to a business still has spend)."""
    from ..models import AdAccount
    rows = list((await s.execute(select(AdAccount).where(AdAccount.tenant_id == tenant_id))).scalars())
    mine = [a for a in rows if a.business_id == business_id]
    return mine or rows


def _paid_day(contact_id: str, payments: dict, guest) -> dt.date | None:
    paid = payments.get(contact_id) or []
    days = [d for d, _ in paid if d]
    if days:
        return min(days)
    return getattr(guest, "registered_on", None)


async def event_ads(s: AsyncSession, tenant_id, ev, guests: list, paid_map: dict, payments: dict,
                    registration: dict, today: dt.date) -> dict:
    """The Event's ads block. Hidden ({"enabled": False}) until the event names a brand group."""
    from ..models import Ad, AdCampaign, AdInsightDaily
    from .ads_rules import classify_campaign

    cfg = clean_ads_settings(getattr(ev, "ads_settings", None))
    accounts = await _accounts(s, tenant_id, ev.business_id)
    ids = [a.id for a in accounts]
    campaigns = list((await s.execute(select(AdCampaign).where(
        AdCampaign.tenant_id == tenant_id, AdCampaign.ad_account_id.in_(ids or [None]))))
        .scalars()) if ids else []
    rules = {a.id: a.group_rules for a in accounts}
    group_of = {c.id: classify_campaign(c.name or "", rules.get(c.ad_account_id)) for c in campaigns}
    groups = sorted(set(group_of.values()))
    group = cfg.get("ads_brand_group")
    sources = await sources_seen(s, tenant_id, ev.business_id)
    if not group:
        return {"enabled": False, "settings": cfg, "groups": groups, "sources": sources}

    start = _day(cfg.get("ads_start_on")) or ev.window_start
    q = select(AdInsightDaily).where(
        AdInsightDaily.tenant_id == tenant_id, AdInsightDaily.ad_account_id.in_(ids or [None]),
        AdInsightDaily.level == "campaign", AdInsightDaily.occurred_on <= today)
    if start:
        q = q.where(AdInsightDaily.occurred_on >= start)
    mine = {cid for cid, g in group_of.items() if g == group}
    spend = sum(float(r.spend or 0) for r in (await s.execute(q)).scalars() if r.campaign_id in mine)

    # Which paid seats an ad can be credited with: the Forum people list ties each person to the
    # campaign, ad set or ad their link names. A paid seat nobody can tie (a member buying a guest
    # seat, someone who never clicked) still counts in "all", never in "tied".
    from .forum_people import build_people, catalog_from, forum_funnel_config, ghl_location_id, load_sources
    tied_contacts: set = set()
    if paid_map:
        ads = list((await s.execute(select(Ad).where(
            Ad.tenant_id == tenant_id, Ad.ad_account_id.in_(ids or [None])))).scalars()) if ids else []
        override = next((a.funnel_override for a in accounts if a.funnel_override), None)
        src = await load_sources(s, tenant_id, ev.business_id)
        window_start = start or (today - dt.timedelta(days=365))
        people = build_people(src, forum_funnel_config(override), window_start, today,
                              catalog_from(ads, campaigns), await ghl_location_id(s, tenant_id, ev.business_id),
                              scope=event_scope(ev))
        tied_contacts = {str(p.get("contact_id") or "").strip().lower() for p in people
                         if p.get("contact_id") and (p.get("ad") or p.get("adset") or p.get("campaign"))}
    paid_ids = [str(c) for c in paid_map]
    paid_tied = sum(1 for c in paid_ids if c.strip().lower() in tied_contacts)
    by_contact = {g.contact_id: g for g in guests}
    week_ago = today - dt.timedelta(days=6)
    recent = 0
    for c in paid_ids:
        day = _paid_day(c, payments, by_contact.get(c))
        if day and week_ago <= day <= today:
            recent += 1

    out = ads_tiles(cfg, spend=spend, paid_all=len(paid_ids), paid_tied=paid_tied,
                    goal=registration.get("goal"), toward_goal=int(registration.get("toward_goal") or 0),
                    recent_paid=recent, today=today, sales_close=ev.window_end or ev.starts_on,
                    seat_price=ev.vip_price, start_on=start, accounts=len(accounts))
    out["groups"] = groups
    out["sources"] = sources
    return out
