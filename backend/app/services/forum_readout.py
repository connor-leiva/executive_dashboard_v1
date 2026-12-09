"""The Forum weekly read-out: last week and everything since the ads started, by ad set and ad.

Built ONLY from rows already stored here (Meta's daily insight rows, the GoHighLevel rows the
Forum funnel reads, the Event's settings). It calls no outside service and writes nothing,
except that the Monday job stores one copy per account and week in `ad_readout` and emails it.

Everything specific to one event, campaign or person is a setting:

  * which ads count, where the cumulative window starts, the seat price and the break-even
    assumptions come from the Event (`forum_event.ads_settings`, set in Event settings);
  * step names, the learning-phase end date, verdict thresholds and Meta action types come
    from the ad account's Forum funnel settings (Ads > Settings);
  * the read-out's own switches and thresholds are `weekly_readout` in those same settings.

OFF BY DEFAULT. The Monday job does nothing unless `weekly_readout.enabled` is true, and sends
only to `weekly_readout.recipients`. It never falls back to owners or admins.

READ-ONLY ADVICE. Recommendations are sentences for a person to weigh. Nothing here changes a
budget, an ad or an audience in Meta. While Meta is still learning every recommendation starts
"Hold until learning ends".
"""
from __future__ import annotations

import datetime as dt
import html as _html
import re

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from . import ads as A
from . import ads_rules as R
from . import meta_actions as M
from .ads_funnel_table import table_from
from .forum_people import step_labels

DEFAULT_READOUT: dict = {
    "enabled": False,               # the Monday email; off until someone switches it on
    "recipients": [],               # the ONLY addresses it goes to; empty sends nothing
    "learning_min_events": 50,      # optimization events per ad set in 7 days to leave learning
    "optimization_actions": [],     # Meta action types that are the optimization event;
                                    # empty = the action types set for the first funnel step
    "frequency_refresh_at": 4,      # times a day per person reached before a refresh is suggested
    "audience_contains": [],        # ad set names containing one of these are list audiences;
                                    # empty compares every ad set
    "form_open_actions": [],        # Meta action types for "opened the seat form"; empty leaves
                                    # the retargeting line out
    "member_direct_text": "",       # a note on the member-direct path, shown as written
}
HOLD = "Hold until learning ends: "
_EMAIL = re.compile(r"^[^@\s<>,;]+@[^@\s<>,;]+\.[^@\s<>,;]+$")


# ── settings ─────────────────────────────────────────────────────────────────────────────────
def _num(value, name: str, lo: float, hi: float, strict: bool, default):
    if value in (None, ""):
        return default
    try:
        n = float(value)
    except (TypeError, ValueError):
        if strict:
            raise ValueError(f"{name} must be a number") from None
        return default
    if n != n or not (lo <= n <= hi):
        if strict:
            raise ValueError(f"{name} must be between {lo:g} and {hi:g}")
        return default
    return n


def _lines(raw) -> list[str]:
    if raw is None:
        return []
    if isinstance(raw, str):
        raw = re.split(r"[\n,;]", raw)
    if not isinstance(raw, list):
        raise ValueError("Expected a list")
    out = []
    for item in raw:
        text = " ".join(str(item or "").split())
        if text and text not in out:
            out.append(text)
    return out


def clean_readout_settings(raw, *, strict: bool = True) -> dict:
    """The weekly_readout block to store, over the defaults. `strict` raises ValueError on a bad
    value (a settings save); reading a stored block never raises, it drops what is bad."""
    out = {k: (list(v) if isinstance(v, list) else v) for k, v in DEFAULT_READOUT.items()}
    if raw is None:
        return out
    if not isinstance(raw, dict):
        if strict:
            raise ValueError("Weekly read-out settings must be an object")
        return out
    for key in raw:
        if key not in DEFAULT_READOUT and strict:
            raise ValueError(f"'{key}' is not a weekly read-out setting")
    if "enabled" in raw:
        out["enabled"] = raw.get("enabled") is True
    if "recipients" in raw:
        try:
            emails = [e.lower() for e in _lines(raw.get("recipients"))]
        except ValueError:
            if strict:
                raise ValueError("Recipients must be a list of email addresses") from None
            emails = []
        bad = [e for e in emails if not _EMAIL.match(e) or len(e) > 254]
        if bad and strict:
            raise ValueError(f"{bad[0]!r} is not an email address")
        emails = [e for e in emails if e not in bad]
        if len(emails) > 20:
            if strict:
                raise ValueError("At most 20 recipients")
            emails = emails[:20]
        out["recipients"] = emails
    if "learning_min_events" in raw:
        n = _num(raw.get("learning_min_events"), "Learning events", 1, 100_000, strict,
                 DEFAULT_READOUT["learning_min_events"])
        out["learning_min_events"] = int(n)
    if "frequency_refresh_at" in raw:
        out["frequency_refresh_at"] = round(_num(
            raw.get("frequency_refresh_at"), "Refresh frequency", 0.1, 100, strict,
            DEFAULT_READOUT["frequency_refresh_at"]), 2)
    for key in ("optimization_actions", "form_open_actions"):
        if key in raw:
            try:
                out[key] = M.clean_meta_actions({"requests": raw.get(key)})["requests"]
            except ValueError:
                if strict:
                    raise
                out[key] = []
    if "audience_contains" in raw:
        try:
            parts = _lines(raw.get("audience_contains"))
        except ValueError:
            if strict:
                raise ValueError("List audience names must be a list") from None
            parts = []
        if strict and (len(parts) > 20 or any(len(p) > 80 for p in parts)):
            raise ValueError("At most 20 list audience names, each 80 characters or fewer")
        out["audience_contains"] = [p for p in parts if len(p) <= 80][:20]
    if "member_direct_text" in raw:
        text = " ".join(str(raw.get("member_direct_text") or "").split())
        if len(text) > 500:
            if strict:
                raise ValueError("The member-direct note must be 500 characters or fewer")
            text = text[:500]
        out["member_direct_text"] = text
    return out


def readout_settings(cfg: dict | None) -> dict:
    """The read-out settings in force for a Forum funnel config. Never raises."""
    return clean_readout_settings((cfg or {}).get("weekly_readout"), strict=False)


# ── weeks ────────────────────────────────────────────────────────────────────────────────────
def week_of(day: dt.date) -> tuple[dt.date, dt.date]:
    """Monday to Sunday around `day`."""
    start = day - dt.timedelta(days=day.weekday())
    return start, start + dt.timedelta(days=6)


def last_full_week(today: dt.date) -> tuple[dt.date, dt.date]:
    """The most recent Monday-to-Sunday week that has ended before `today`."""
    return week_of(today - dt.timedelta(days=today.weekday() + 1))


def _day(value):
    if isinstance(value, dt.date):
        return value
    try:
        return dt.date.fromisoformat(str(value)[:10]) if value else None
    except ValueError:
        return None


# ── one event's section, from rows already loaded (pure) ─────────────────────────────────────
def _vs(cost, n: int, be, min_paid: int):
    """Where a cost per paid seat sits against break-even. None when break-even is not set."""
    if be is None or cost is None:
        return None
    if n < min_paid:
        return "too_early"
    return "under" if cost <= be else "over"


def _freq(impressions, reach):
    return round(impressions / reach, 2) if reach else None


def _row_out(r: dict, be, min_paid: int) -> dict:
    counts, cost = r["counts"], r["cost_per"]
    spend = r.get("spend")
    return {
        "name": r.get("name"), "adset": r.get("adset"), "campaign": r.get("campaign"),
        "untied": bool(r.get("untied")), "partial": bool(r.get("partial")),
        "note": r.get("note") if (r.get("untied") or r.get("partial")) else None,
        "spend": None if spend is None else round(spend, 2),
        "reach": r.get("reach"), "impressions": r.get("impressions"),
        "frequency": _freq(r.get("impressions") or 0, r.get("reach")),
        "leads": r.get("leads"), "cpl": r.get("cpl"),
        "requests": counts["requests"], "cost_per_request": cost["requests"],
        "booked": counts["booked"], "cost_per_booked": cost["booked"],
        "paid": counts["paid"], "cost_per_paid": cost["paid"],
        "vs_break_even": _vs(cost["paid"], counts["paid"], be, min_paid),
        "verdict": (r.get("verdict") or {}).get("label"),
    }


def _window(set_table: dict, ad_table: dict, be, min_paid: int) -> dict:
    t = set_table["totals"]
    spent = [r for r in set_table["rows"] if not r.get("untied")]
    reach = sum(r.get("reach") or 0 for r in spent)
    steps = {}
    for step in ("requests", "booked", "paid"):
        steps[step] = {"all": t["counts"][step], "tied": t["tied"][step],
                       "cost_per": t["cost_per"][step], "cost_per_tied": t["cost_per_tied"][step]}
    return {
        "totals": {
            "spend": round(t["spend"], 2), "reach": reach, "impressions": t["impressions"],
            "frequency": _freq(t["impressions"], reach), "leads": t["leads"], "cpl": t["cpl"],
            **steps,
            "vs_break_even": _vs(t["cost_per_tied"]["paid"], t["tied"]["paid"], be, min_paid),
            "tied_note": t.get("tied_note"),
        },
        "adsets": [_row_out(r, be, min_paid) for r in set_table["rows"]],
        "ads": [_row_out(r, be, min_paid) for r in ad_table["rows"] if not r.get("untied")],
        "meta_lines": [line for line in (t.get("meta_lines") or {}).values() if line],
    }


def _group_ads(campaigns, ads, rules, group: str) -> dict:
    camps = {c.id: c for c in campaigns}
    out = {}
    for a in ads:
        camp = camps.get(a.campaign_id)
        if camp is not None and R.classify_campaign(camp.name or "", rules) == group:
            out[a.id] = a
    return out


def _learning(cfg: dict, ro: dict, week_ins: list, mine: dict, today: dt.date) -> dict:
    """Is Meta still learning? A date set in Ads settings, or an ad set below the weekly count of
    optimization events Meta wants (learning_min_events in 7 days)."""
    types = ro["optimization_actions"] or M.meta_actions_in_force(cfg.get("meta_actions"))["requests"]
    min_events = ro["learning_min_events"]
    per_set: dict[str, dict] = {}
    for ins in week_ins:
        ad = mine.get(ins.ad_id)
        if ad is None:
            continue
        key = str(ad.adset_external_id or "") or "name:" + (ad.adset_name or "").strip().lower()
        slot = per_set.setdefault(key, {"name": ad.adset_name or "(ad set without a name)",
                                        "spend": 0.0, "events": 0})
        slot["spend"] += float(ins.spend or 0)
        if types:
            slot["events"] += M.step_counts(ins.actions, {"requests": types})["requests"]
    under = sorted((x for x in per_set.values() if x["spend"] > 0 and types and x["events"] < min_events),
                   key=lambda x: x["name"].lower())
    ends_on = cfg.get("learning_ends_on")
    by_date = R.in_learning(ends_on, today)
    reasons = []
    if by_date:
        reasons.append(f"Meta's learning phase runs until {_day(ends_on).isoformat()} (set in Ads settings).")
    for x in under:
        reasons.append(f"{x['name']}: {x['events']} optimization event{'' if x['events'] == 1 else 's'} "
                       f"last week; Meta needs about {min_events} in 7 days to leave learning.")
    return {"active": bool(by_date or under), "reasons": reasons, "ends_on": ends_on,
            "min_events": min_events, "optimization_actions": types}


def _n(count: int, word: str) -> str:
    return f"{count:,} {word}{'' if count == 1 else 's'}"


def _usd(n) -> str:
    n = float(n)
    return f"${n:,.2f}" if n < 100 else f"${n:,.0f}"


def _recommendations(*, learning: bool, since: dict, week: dict, ro: dict, labels: dict,
                     verdict: dict, start_on: dt.date, opens: int | None) -> tuple[list[str], list[str]]:
    """(recommendations, notes). Plain sentences, never actions."""
    prefix = HOLD if learning else ""
    recs: list[str] = []
    notes: list[str] = []
    req, paid = labels["requests"].lower(), labels["paid"].lower()
    since_txt = start_on.isoformat()

    # 1. Shift toward the audiences that cost least per request and per paid seat, judged on
    #    everything since the ads started (a week is thin) and only past the verdict minimums.
    contains = [c.lower() for c in ro["audience_contains"]]
    pool = [r for r in since["adsets"] if not r["untied"] and not r["partial"] and (r["spend"] or 0) > 0]
    noun = "ad set"
    if contains:
        pool = [r for r in pool if any(c in str(r["name"] or "").lower() for c in contains)]
        noun = "list audience"
    min_req, min_paid = int(verdict["min_requests"]), int(verdict["min_paid"])
    if len(pool) < 2:
        if contains:
            notes.append(f"Fewer than two ad sets match the list audience names, so there is nothing "
                         "to compare.")
    else:
        by_req = [r for r in pool if r["requests"] >= min_req and r["cost_per_request"] is not None]
        by_paid = [r for r in pool if r["paid"] >= min_paid and r["cost_per_paid"] is not None]
        best_req = min(by_req, key=lambda r: r["cost_per_request"]) if by_req else None
        best_paid = min(by_paid, key=lambda r: r["cost_per_paid"]) if by_paid else None
        if best_req and best_paid and best_req["name"] == best_paid["name"]:
            recs.append(f"{prefix}Shift budget toward the {noun} “{best_req['name']}”: lowest cost per "
                        f"{req} ({_usd(best_req['cost_per_request'])}) and per {paid} "
                        f"({_usd(best_paid['cost_per_paid'])}) since {since_txt}.")
        else:
            if best_req:
                recs.append(f"{prefix}Shift budget toward the {noun} “{best_req['name']}”: lowest cost per "
                            f"{req} since {since_txt} ({_usd(best_req['cost_per_request'])}, "
                            f"{_n(best_req['requests'], req)}).")
            if best_paid:
                recs.append(f"{prefix}Shift budget toward the {noun} “{best_paid['name']}”: lowest cost per "
                            f"{paid} since {since_txt} ({_usd(best_paid['cost_per_paid'])}, "
                            f"{_n(best_paid['paid'], paid)}).")
        if not best_req:
            notes.append(f"Too early to compare {noun}s on cost per {req}: none has {_n(min_req, req)} "
                         f"since {since_txt}.")
        if not best_paid:
            notes.append(f"Too early to compare {noun}s on cost per {paid}: none has {_n(min_paid, paid)} "
                         f"since {since_txt}.")

    # 2. Creative refresh: an ad shown too often to the same people last week.
    limit = float(ro["frequency_refresh_at"])
    for ad in week["ads"]:
        f = ad.get("frequency")
        if f is not None and f > limit:
            where = f" in {ad['adset']}" if ad.get("adset") else ""
            recs.append(f"{prefix}Refresh the creative on “{ad['name']}”{where}: each person it reached "
                        f"saw it {f:.1f} times a day last week, above {limit:g}.")

    # 3. Retargeting the people who opened the seat form and did not submit it. Only once the
    #    pixel reports those opens (the action types are a setting).
    if opens is not None:
        n_req = week["totals"]["requests"]["all"]
        if opens > 0:
            recs.append(f"{prefix}Build a retargeting audience from people who opened the seat form and "
                        f"did not submit it: Meta saw {opens:,} form open{'' if opens == 1 else 's'} last "
                        f"week and GoHighLevel has {_n(n_req, req)}.")
        else:
            notes.append("Meta reported no seat-form opens last week, so there is no retargeting "
                         "audience to build yet.")
    return recs, notes


def section_from(event: dict, *, campaigns: list, ads: list, insights: list, people_week: list,
                 people_since: list, cfg: dict, ro: dict, week_start: dt.date, week_end: dt.date,
                 today: dt.date, rules=None, lead_actions=None, thresholds=None) -> dict:
    """One event's part of the read-out, from rows already loaded. Pure, so tests can drive it.

    `event`: name, brand_group, start_on (date), break_even (float or None), min_paid (int)."""
    group = event["brand_group"]
    start_on = event["start_on"]
    be, min_paid = event.get("break_even"), int(event.get("min_paid") or 1)
    labels = step_labels(cfg)
    week_ins = [i for i in insights if week_start <= i.occurred_on <= week_end]
    since_ins = [i for i in insights if start_on <= i.occurred_on <= week_end]
    # include_untied: the people are this account's Forum funnel, so a paid seat nobody can tie
    # to an ad (a member buying directly) still counts in "all" whatever the group is called.
    common = dict(campaigns=campaigns, ads=ads, camp_insights=[], rules=rules,
                  lead_actions=lead_actions, brand=group, cfg=cfg, thresholds=thresholds, today=today,
                  include_untied=True)

    def window(rows, people):
        sets = table_from("adset", ad_insights=rows, people=people, **common)
        each = table_from("ad", ad_insights=rows, people=people, **common)
        return _window(sets, each, be, min_paid)

    week = window(week_ins, people_week)
    since = window(since_ins, people_since)
    mine = _group_ads(campaigns, ads, rules, group)
    learning = _learning(cfg, ro, week_ins, mine, today)
    opens = None
    if ro["form_open_actions"]:
        opens = sum(M.step_counts(i.actions, {"requests": ro["form_open_actions"]})["requests"]
                    for i in week_ins if i.ad_id in mine)
    recs, notes = _recommendations(
        learning=learning["active"], since=since, week=week, ro=ro, labels=labels,
        verdict=R.verdict_settings(cfg.get("verdict")), start_on=start_on, opens=opens)
    return {
        "event": event["name"], "brand_group": group, "start_on": start_on.isoformat(),
        "break_even": be, "min_paid": min_paid,
        "labels": {k: labels[k] for k in ("requests", "booked", "paid")},
        "learning": learning,
        "week": week, "since_start": since,
        "recommendations": recs, "notes": notes,
        "member_direct": ro["member_direct_text"] or None,
    }


# ── from the database ────────────────────────────────────────────────────────────────────────
async def _events_for(s: AsyncSession, account, week_start: dt.date) -> list[dict]:
    """The events whose ads this account carries: active, an ads brand group set, the account
    among the event's accounts, and sales not closed before the week began."""
    from ..models import ForumEvent
    from .forum_event_ads import _accounts, break_even, clean_ads_settings, event_scope
    out = []
    rows = (await s.execute(select(ForumEvent).where(
        ForumEvent.tenant_id == account.tenant_id, ForumEvent.is_active.is_(True)))).scalars()
    for ev in rows:
        ads_cfg = clean_ads_settings(ev.ads_settings)
        group = ads_cfg.get("ads_brand_group")
        if not group:
            continue
        close = ev.window_end or ev.starts_on
        if close and close < week_start:
            continue
        if account.id not in {a.id for a in await _accounts(s, account.tenant_id, ev.business_id)}:
            continue
        out.append({
            "name": ev.name, "brand_group": group,
            "start_on": _day(ads_cfg.get("ads_start_on")) or ev.window_start or week_start,
            "break_even": break_even(ev.vip_price, ads_cfg),
            "min_paid": int(ads_cfg.get("min_paid_seats_for_trend") or 1),
            # Whose people count for this event (Event settings). None counts everyone.
            "scope": event_scope(ev),
        })
    return sorted(out, key=lambda e: (e["start_on"], e["name"].lower()))


async def compose(s: AsyncSession, account, week_start: dt.date, today: dt.date | None = None) -> dict:
    """The read-out for the week holding `week_start`. Reads stored rows; writes nothing."""
    from ..models import Ad, AdCampaign, AdInsightDaily
    from .forum_people import (build_people, catalog_from, forum_funnel_config, ghl_location_id,
                               load_sources)
    today = today or A.account_today(account.timezone_name)
    week_start, week_end = week_of(week_start)
    cfg = forum_funnel_config(account.funnel_override)
    ro = readout_settings(cfg)
    events = await _events_for(s, account, week_start)
    body = {
        "kind": "forum_weekly_readout",
        "account": account.name,
        "week": {"start": week_start.isoformat(), "end": week_end.isoformat(),
                 "partial": week_end >= today, "through": min(week_end, today).isoformat()},
        "generated_on": today.isoformat(),
        "connected_crm": bool(account.business_id),
        "settings": {"enabled": ro["enabled"], "recipients": len(ro["recipients"]),
                     "learning_min_events": ro["learning_min_events"],
                     "frequency_refresh_at": ro["frequency_refresh_at"]},
        "sections": [],
        "hidden": 0,
    }
    if not events:
        body["empty_note"] = ("No active event names an ads brand group for this ad account "
                              "(Event settings), so there is nothing to read out.")
        return body
    tid = account.tenant_id
    campaigns = list((await s.execute(select(AdCampaign).where(
        AdCampaign.tenant_id == tid, AdCampaign.ad_account_id == account.id))).scalars())
    ads = list((await s.execute(select(Ad).where(
        Ad.tenant_id == tid, Ad.ad_account_id == account.id))).scalars())
    first = min(min(e["start_on"] for e in events), week_start)
    insights = list((await s.execute(select(AdInsightDaily).where(
        AdInsightDaily.tenant_id == tid, AdInsightDaily.ad_account_id == account.id,
        AdInsightDaily.level == "ad",
        AdInsightDaily.occurred_on >= first, AdInsightDaily.occurred_on <= week_end))).scalars())
    src, catalog, location = None, catalog_from(ads, campaigns), None
    if account.business_id:
        src = await load_sources(s, tid, account.business_id)
        location = await ghl_location_id(s, tid, account.business_id)
    hidden = 0
    for ev in events:
        people_week, people_since, stats = [], [], {"hidden": 0, "hidden_reasons": {}}
        if src is not None:
            people_week = build_people(src, cfg, week_start, week_end, catalog, location,
                                       scope=ev.get("scope"))
            people_since = build_people(src, cfg, ev["start_on"], week_end, catalog, location, stats,
                                        scope=ev.get("scope"))
        hidden = max(hidden, stats["hidden"])
        body["sections"].append(section_from(
            ev, campaigns=campaigns, ads=ads, insights=insights, people_week=people_week,
            people_since=people_since, cfg=cfg, ro=ro, week_start=week_start, week_end=week_end,
            today=today, rules=account.group_rules or None, lead_actions=account.lead_actions,
            thresholds=account.thresholds or None))
    body["hidden"] = hidden
    return body


# ── rendering ────────────────────────────────────────────────────────────────────────────────
def _money(n) -> str:
    return "—" if n is None else _usd(n)


def _when(day: str) -> str:
    d = dt.date.fromisoformat(day)
    return f"{d.strftime('%a %b')} {d.day}, {d.year}"


_VS = {"under": "under break-even", "over": "over break-even", "too_early": "too early to judge"}


def _step_line(name: str, step: dict) -> str:
    n, tied = step["all"], step["tied"]
    text = f"{name}s: {n}"
    if n:
        text += f" at {_money(step['cost_per'])} each"
    if n != tied:
        text += f" ({tied} tied to an ad, {_money(step['cost_per_tied'])} each)"
    return text


def _totals_lines(t: dict, sec: dict) -> list[str]:
    lb = sec["labels"]
    reach = f"{t['reach']:,}" if t.get("reach") else "—"
    freq = "—" if t.get("frequency") is None else f"{t['frequency']:.2f} a day"
    out = [f"Spend {_money(t['spend'])} · daily reach added up {reach} · frequency {freq}",
           f"Meta leads: {t['leads']:,} at {_money(t['cpl'])} each",
           _step_line(lb["requests"], t["requests"]),
           _step_line(lb["booked"], t["booked"])]
    paid = t["paid"]
    line = (f"{lb['paid']}s: {paid['tied']} tied to an ad / {paid['all']} in all · "
            f"{_money(paid['cost_per_tied'])} per tied {lb['paid'].lower()}")
    if sec.get("break_even") is not None:
        line += f" · break-even {_money(sec['break_even'])}"
        if t.get("vs_break_even"):
            line += f": {_VS[t['vs_break_even']]}"
            if t["vs_break_even"] == "too_early":
                line += f" (needs {sec['min_paid']} paid)"
    out.append(line)
    if t.get("tied_note"):
        out.append(t["tied_note"])
    return out


def _row_line(r: dict, labels: dict) -> str:
    if r["untied"]:
        bits = [f"{r[k]} {labels[k].lower()}{'' if r[k] == 1 else 's'}"
                for k in ("requests", "booked", "paid") if r[k]]
        return f"Not tied to an ad: {', '.join(bits) or 'nobody'}. {r.get('note') or ''}".strip()
    freq = "—" if r.get("frequency") is None else f"{r['frequency']:.2f}/day"
    parts = [f"{_money(r['spend'])}", f"reach {r['reach'] or 0:,}", f"freq {freq}",
             f"{r['leads'] or 0} leads ({_money(r['cpl'])})"]
    for k, cost in (("requests", "cost_per_request"), ("booked", "cost_per_booked"),
                    ("paid", "cost_per_paid")):
        parts.append(f"{r[k]} {labels[k].lower()}{'' if r[k] == 1 else 's'} ({_money(r[cost])})")
    text = f"{r['name']}: " + " · ".join(parts)
    if r.get("vs_break_even") in ("under", "over"):
        text += f" · {_VS[r['vs_break_even']]}"
    if r.get("verdict"):
        text += f" [{r['verdict']}]"
    if r.get("partial") and r.get("note"):
        text += f" — {r['note']}"
    return text


def _window_lines(title: str, w: dict, sec: dict) -> list[str]:
    out = [title]
    out += [f"  {line}" for line in _totals_lines(w["totals"], sec)]
    out += [f"  {line}" for line in w["meta_lines"]]
    if w["adsets"]:
        out.append("  By ad set")
        out += [f"    {_row_line(r, sec['labels'])}" for r in w["adsets"]]
    if w["ads"]:
        out.append("  By ad")
        out += [f"    {_row_line(r, sec['labels'])}" for r in w["ads"]]
    if not w["adsets"] and not w["ads"]:
        out.append("  No spend and nobody reached a step.")
    return out


def subject(body: dict) -> str:
    return f"Weekly ads read-out, week of {_when(body['week']['start'])}"


def render_text(body: dict) -> str:
    wk = body["week"]
    lines = [f"Weekly ads read-out: {body.get('account')}",
             f"Week of {_when(wk['start'])} to {_when(wk['end'])}"]
    if wk.get("partial"):
        lines.append(f"This week is not over: numbers run through {wk['through']}.")
    lines.append("Built from stored Meta and GoHighLevel rows. Read-only: nothing was changed in Meta.")
    if body.get("hidden"):
        n = body["hidden"]
        lines.append(f"{n} test contact{'' if n == 1 else 's'} hidden.")
    if not body.get("connected_crm"):
        lines.append("This ad account is not connected to a GoHighLevel business, so no people are counted.")
    if body.get("empty_note"):
        lines += ["", body["empty_note"]]
    for sec in body.get("sections") or []:
        lines += ["", f"{sec['event']} — ads in “{sec['brand_group']}” since {sec['start_on']}"]
        if sec["learning"]["active"]:
            lines.append("Hold until learning ends. Meta is still learning:")
            lines += [f"  {r}" for r in sec["learning"]["reasons"]]
        lines.append("")
        lines += _window_lines("Last week", sec["week"], sec)
        lines.append("")
        lines += _window_lines(f"Since {sec['start_on']}", sec["since_start"], sec)
        lines += ["", "Recommendations (read-only; nothing is changed in Meta)"]
        lines += [f"  - {r}" for r in sec["recommendations"]] or ["  - None this week."]
        lines += [f"  Note: {n}" for n in sec["notes"]]
        if sec.get("member_direct"):
            lines += ["", "Member-direct path", f"  {sec['member_direct']}"]
    return "\n".join(lines) + "\n"


def _e(value) -> str:
    return _html.escape(str(value if value is not None else ""), quote=True)


def _html_table(w: dict, labels: dict) -> str:
    head = ["", "Spend", "Reach (daily, added)", "Freq / day", "Meta leads", "Cost / lead",
            f"{labels['requests']}s", "Cost", f"{labels['booked']}s", "Cost", f"{labels['paid']}s",
            "Cost", "Break-even"]
    th = "".join(f'<th style="text-align:{"left" if i == 0 else "right"};padding:4px 8px;'
                 f'border-bottom:1px solid #ccc;font-weight:600">{_e(h)}</th>' for i, h in enumerate(head))
    body = []
    for kind, rows in (("Ad set", w["adsets"]), ("Ad", w["ads"])):
        if not rows:
            continue
        body.append(f'<tr><td colspan="{len(head)}" style="padding:8px 8px 2px;color:#555;'
                    f'font-weight:600">By {kind.lower()}</td></tr>')
        for r in rows:
            if r["untied"]:
                cells = [f"Not tied to an ad — {r.get('note') or ''}"] + [""] * 5 + [
                    r["requests"], "", r["booked"], "", r["paid"], "", ""]
            else:
                name = r["name"] + (f" ({r['adset']})" if kind == "Ad" and r.get("adset") else "")
                cells = [name, _money(r["spend"]), f"{r['reach'] or 0:,}",
                         "—" if r["frequency"] is None else f"{r['frequency']:.2f}",
                         r["leads"] or 0, _money(r["cpl"]), r["requests"], _money(r["cost_per_request"]),
                         r["booked"], _money(r["cost_per_booked"]), r["paid"], _money(r["cost_per_paid"]),
                         _VS.get(r.get("vs_break_even"), "")]
            body.append("<tr>" + "".join(
                f'<td style="text-align:{"left" if i == 0 else "right"};padding:4px 8px;'
                f'border-bottom:1px solid #eee">{_e(c)}</td>' for i, c in enumerate(cells)) + "</tr>")
    return (f'<table style="border-collapse:collapse;font-size:13px;margin:6px 0 12px">'
            f'<thead><tr>{th}</tr></thead><tbody>{"".join(body)}</tbody></table>')


def render_html(body: dict) -> str:
    wk = body["week"]
    p = 'style="margin:4px 0"'
    out = ['<div style="font-family:-apple-system,Segoe UI,Helvetica,Arial,sans-serif;color:#111;'
           'max-width:980px">',
           f'<h2 style="margin:0 0 4px">Weekly ads read-out: {_e(body.get("account"))}</h2>',
           f'<p {p}>Week of {_e(_when(wk["start"]))} to {_e(_when(wk["end"]))}</p>']
    if wk.get("partial"):
        out.append(f'<p {p}>This week is not over: numbers run through {_e(wk["through"])}.</p>')
    out.append(f'<p style="margin:4px 0;color:#555">Built from stored Meta and GoHighLevel rows. Read-only: '
               'nothing was changed in Meta.</p>')
    if body.get("hidden"):
        n = body["hidden"]
        out.append(f'<p {p}>{n} test contact{"" if n == 1 else "s"} hidden.</p>')
    if not body.get("connected_crm"):
        out.append(f'<p {p}>This ad account is not connected to a GoHighLevel business, so no people '
                   'are counted.</p>')
    if body.get("empty_note"):
        out.append(f"<p>{_e(body['empty_note'])}</p>")
    for sec in body.get("sections") or []:
        out.append(f'<h3 style="margin:18px 0 4px">{_e(sec["event"])} — ads in '
                   f'“{_e(sec["brand_group"])}” since {_e(sec["start_on"])}</h3>')
        if sec["learning"]["active"]:
            items = "".join(f"<li>{_e(r)}</li>" for r in sec["learning"]["reasons"])
            out.append('<div style="background:#fff4d6;border:1px solid #e8c770;padding:8px 12px;'
                       f'margin:6px 0"><strong>Hold until learning ends.</strong> Meta is still '
                       f'learning:<ul style="margin:4px 0">{items}</ul></div>')
        for title, w in (("Last week", sec["week"]), (f"Since {sec['start_on']}", sec["since_start"])):
            out.append(f'<h4 style="margin:12px 0 2px">{_e(title)}</h4>')
            out += [f"<p {p}>{_e(line)}</p>" for line in _totals_lines(w["totals"], sec)]
            out += [f'<p style="margin:4px 0;color:#555">{_e(line)}</p>' for line in w["meta_lines"]]
            if w["adsets"] or w["ads"]:
                out.append(_html_table(w, sec["labels"]))
        recs = "".join(f"<li>{_e(r)}</li>" for r in sec["recommendations"]) or "<li>None this week.</li>"
        notes = "".join(f'<li style="color:#555">{_e(n)}</li>' for n in sec["notes"])
        out.append('<h4 style="margin:12px 0 2px">Recommendations (read-only; nothing is changed in '
                   f'Meta)</h4><ul style="margin:4px 0">{recs}{notes}</ul>')
        if sec.get("member_direct"):
            out.append(f'<h4 style="margin:12px 0 2px">Member-direct path</h4><p {p}>'
                       f'{_e(sec["member_direct"])}</p>')
    out.append("</div>")
    return "".join(out)


# ── the Monday job ───────────────────────────────────────────────────────────────────────────
async def deliver(s: AsyncSession, account, today: dt.date | None = None) -> dict:
    """Store and email last week's read-out for one account, at most once per week.

    Does NOTHING (no row, no email) unless the account's weekly_readout is enabled AND names
    recipients. Sends only to those recipients."""
    from ..models import AdReadout
    from .forum_people import forum_funnel_config
    ro = readout_settings(forum_funnel_config(account.funnel_override))
    if not ro["enabled"]:
        return {"status": "off"}
    if not ro["recipients"]:
        return {"status": "no_recipients"}
    today = today or A.account_today(account.timezone_name)
    week_start, _ = last_full_week(today)
    existing = (await s.execute(select(AdReadout).where(
        AdReadout.ad_account_id == account.id, AdReadout.week_start == week_start))).scalar_one_or_none()
    if existing is not None:
        return {"status": "exists", "week_start": week_start.isoformat()}
    body = await compose(s, account, week_start, today)
    if not body["sections"]:
        return {"status": "nothing_to_read", "week_start": week_start.isoformat()}
    from .mailer import send
    emailed = await send(list(ro["recipients"]), subject(body), render_html(body), render_text(body),
                         idempotency_key=f"forum-readout-{account.id}-{week_start.isoformat()}")
    s.add(AdReadout(tenant_id=account.tenant_id, ad_account_id=account.id, week_start=week_start,
                    body=body, emailed=bool(emailed)))
    await s.flush()
    return {"status": "sent" if emailed else "stored", "week_start": week_start.isoformat()}
