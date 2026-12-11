"""Forum VIP and Edge ladders beside the Shift chain.

The Shift ladder is an ad cohort. These two are the people already in the CRM and in Stripe
for the same dates. A source that has never been written is missing, not zero: a zero would
read as a leak in a step nobody records.
"""
from __future__ import annotations

import datetime as dt

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..models import Integration, MetricRecord
from .ads import conversion, cost_per
from .ads_rules import is_forum_group
from .sync import contact_utms, match_ad

_ATTENDED = frozenset({"attended", "showed", "held"})


def _person(row: MetricRecord, detail: str | None) -> dict:
    card = as_person(row, "")
    if not card["stage"]:
        card["stage"] = str(detail or "").split(" · ad ")[0]
    card["detail"] = detail or card["stage"] or ""
    if not card.get("utm_content"):
        card["detail"] = f"{card['detail']}. Not tied to an ad.".strip()
    return card


def _dated(row: MetricRecord, start: dt.date, end: dt.date) -> bool | None:
    """True in the window, False outside it, None when the row has no date."""
    if row.occurred_on is None:
        return None
    return start <= row.occurred_on <= end


def assemble(title: str, spend: float, note: str, steps: list[dict]) -> dict:
    """steps: key, label, zone, n (None = not recorded), people, diagnostic, note."""
    rungs = []
    prev = None
    for step in steps:
        n = step.get("n")
        missing = n is None
        people = step.get("people") or []
        rungs.append({
            "key": step["key"],
            "label": step["label"],
            "zone": step["zone"],
            "diagnostic": bool(step.get("diagnostic")),
            "missing": missing,
            "note": step.get("note"),
            "n": None if missing else int(n),
            "people": people,
            "prev": prev,
            "conversion": None if missing or prev is None else conversion(n, prev),
            "cost_per": None if missing or not n else cost_per(spend, n),
            "dated": step.get("dated", 0 if missing else int(n)),
            "undated": step.get("undated", 0),
        })
        if not missing:
            prev = int(n)
    return {"title": title, "spend": spend, "note": note, "rungs": rungs}


def _window_people(rows, start, end, detail_of) -> tuple[list[dict], int, int, bool]:
    """People in the window. Returns people, dated, undated, and whether the source exists.

    Undated rows are the current snapshot. They count, and they are marked undated, because
    dropping them would show a recorded list as zero.
    """
    if not rows:
        return [], 0, 0, False
    people, dated, undated = [], 0, 0
    seen = set()
    for row in rows:
        flag = _dated(row, start, end)
        if flag is False:
            continue
        key = row.external_id or row.name
        if key in seen:
            continue
        seen.add(key)
        people.append(_person(row, detail_of(row)))
        if flag is None:
            undated += 1
        else:
            dated += 1
    return people, dated, undated, True


async def _kind(s: AsyncSession, tenant_id, business_id, kind: str, source: str | None = None):
    q = select(MetricRecord).where(
        MetricRecord.tenant_id == tenant_id,
        MetricRecord.business_id == business_id,
        MetricRecord.kind == kind)
    if source:
        q = q.where(MetricRecord.source == source)
    return list((await s.execute(q)).scalars())


def _step(key, label, zone, people, dated, undated, exists, *, diagnostic=False, empty_note=None):
    if not exists:
        return {"key": key, "label": label, "zone": zone, "n": None, "diagnostic": diagnostic,
                "note": empty_note or "Not recorded.", "people": []}
    return {"key": key, "label": label, "zone": zone, "n": len(people), "people": people,
            "dated": dated, "undated": undated, "diagnostic": diagnostic}


# The Forum's steps, their settings and the per-person list live in forum_people. These names
# stay importable from here for the router, the settings PATCH and older callers.
from .forum_people import (  # noqa: E402
    DEFAULT_FORUM_FUNNEL,
    apply_forum_override,
    build_people,
    catalog_from,
    clean_forum_block,
    forum_funnel_config,
    forum_funnel_view,
    booking_sync_status,
    ghl_location_id,
    has_paid_tag,
    load_catalog,
    load_sources,
    person_card,
    STAGE_KEYS,
    stage_hit,
    step_labels,
    step_stage_hit,
)

__all__ = ["DEFAULT_FORUM_FUNNEL", "apply_forum_override", "clean_forum_block",
           "forum_funnel_config", "forum_funnel_view"]

_catalog_from = catalog_from          # the name ads_write and the creatives route import


def _list_words(items) -> str:
    items = [str(i) for i in (items or []) if str(i or "").strip()]
    if not items:
        return ""
    quoted = [f"“{i}”" for i in items[:3]]
    if len(items) > 3:
        quoted.append(f"{len(items) - 3} more")
    return quoted[0] if len(quoted) == 1 else ", ".join(quoted[:-1]) + " or " + quoted[-1]


def forum_sources_exist(src: dict, cfg: dict) -> dict:
    """Whether each step has a source at all. Missing is shown as blank, never as zero."""
    events, recruiting = src.get("events") or [], src.get("recruiting") or []

    def ever(step) -> bool:
        id_key, name_key = STAGE_KEYS[step]
        if not (cfg.get(id_key) or cfg.get(name_key)):
            return False
        return any(step_stage_hit(r, cfg, step) for r in [*events, *recruiting])

    tagged = any(has_paid_tag((r.meta or {}).get("forum_tags") or (r.meta or {}).get("tags"), cfg)
                 for r in [*recruiting, *(src.get("guests") or [])])
    return {
        "requests": bool(events or recruiting),
        "booked": bool(src.get("appts") or src.get("bookings")) or ever("booked"),
        "paid": bool(src.get("payments")) or tagged or ever("paid"),
        "seats": bool(events),
    }


def ladder_card(p: dict, step: str) -> dict:
    """A person on a Performance ladder rung: the drill card, with the ad named in the detail."""
    card = person_card(p, step)
    content = str((p.get("utm") or {}).get("content") or "")
    tag = p.get("ad_name") or p.get("ad") or (content if content.isdigit() else None)
    if tag:
        card["detail"] = f"{card['detail']} · ad {tag}"
    return card


def _with_untied(step: dict, people: list) -> dict:
    """Name the people a brand list cannot hang on an ad, and the commonest reason."""
    untied = [p for p in people if not p.get("ad_id")]
    if not untied:
        return step
    n, total = len(untied), len(people)
    reasons: dict = {}
    for p in untied:
        why = str(p.get("why") or "").strip()
        if why:
            reasons[why] = reasons.get(why, 0) + 1
    top = max(reasons.items(), key=lambda kv: kv[1])[0] if reasons else ""
    step["note"] = (f"{n} of {total} {'is' if n == 1 else 'are'} not tied to an ad."
                    + (f" Most common reason: {top}" if top else ""))
    return step


def _booking_words(cfg: dict) -> str:
    picked = len(cfg.get("booking_calendar_ids") or []) + len(cfg.get("booking_user_ids") or [])
    names = _list_words(cfg.get("booking_calendars"))
    if picked and names:
        return f" or an appointment on the picked calendars and team members, or with {names}"
    if picked:
        return " or an appointment on the picked calendars and team members"
    if names:
        return f" or an appointment with {names}"
    return " or a Forum calendar appointment"


def _booking_note(step: dict, booking: dict | None) -> dict:
    """On an empty booked-call step, say what the last booking sync actually looked at, so a
    zero from "nobody booked" and a zero from "no calendar matched" read differently."""
    line = (booking or {}).get("summary")
    if line and not step.get("n"):
        step["note"] = f"{step.get('note') or ''} {line}".strip()
    return step


async def build_brand_funnels(s: AsyncSession, tenant_id, business_id,
                              start: dt.date, end: dt.date,
                              forum_ads: dict, edge_ads: dict,
                              forum_override=None, *, people: list[dict] | None = None) -> dict:
    """Two ladders. Meta rungs are the brand's own spend. Later rungs are named people."""
    cfg = forum_funnel_config(forum_override)
    labels = step_labels(cfg)
    booking = await booking_sync_status(s, tenant_id, business_id) if business_id else None
    src = await load_sources(s, tenant_id, business_id)
    if people is None:
        from .forum_event_ads import scope_for
        catalog = await load_catalog(s, tenant_id)
        location_id = await ghl_location_id(s, tenant_id, business_id) if business_id else None
        people = build_people(src, cfg, start, end, catalog, location_id,
                              scope=await scope_for(s, tenant_id, business_id))
    exists = forum_sources_exist(src, cfg)
    q_people = [ladder_card(p, "requests") for p in people if "requests" in p["steps"]]
    b_people = [ladder_card(p, "booked") for p in people if "booked" in p["steps"]]
    p_people = [ladder_card(p, "paid") for p in people if "paid" in p["steps"]]
    s_people = [ladder_card(p, "seats") for p in people if "seats" in p["steps"]]

    members = await _kind(s, tenant_id, business_id, "onboarded", "ghl") if business_id else []
    m_people, m_dated, m_undated, m_exists = _window_people(
        members, start, end, lambda r: (r.meta or {}).get("stage") or "Onboarded")

    amount = cfg.get("paid_amount")
    amount_label = f"${amount:,.0f}" if isinstance(amount, (int, float)) else "the configured amount"
    forum = assemble(
        "Forum VIP",
        float(forum_ads.get("spend") or 0),
        "One row per person. A seat request is an opt-in into "
        f"{_list_words(cfg.get('seat_request_stages')) or 'the opt-in stage'} (or from "
        f"{_list_words(cfg.get('seat_request_paths')) or 'the listed pages'}). A booked call is a move "
        f"into {_list_words(cfg.get('booked_stages')) or 'the booked stage'}"
        + _booking_words(cfg)
        + f". A paid seat is a {amount_label} payment"
        + (f" or the tag {_list_words(cfg.get('paid_tags'))}" if cfg.get("paid_tags") else "")
        + ". Each step is dated when it happened. Costs use Forum spend only.",
        [
            {"key": "click", "label": "Link clicks", "zone": "meta",
             "n": int(forum_ads.get("clicks") or 0), "people": []},
            {"key": "lead", "label": "Leads · Meta", "zone": "meta", "diagnostic": True,
             "n": int(forum_ads.get("leads") or 0), "people": []},
            _with_untied(_step("qualified", labels["requests"], "axcion", q_people,
                               len(q_people), 0, exists["requests"],
                               empty_note="Forum opportunities are not synced, so a seat request cannot be counted."),
                         q_people),
            _booking_note(_with_untied(_step("booked", labels["booked"], "axcion", b_people,
                               len(b_people), 0, exists["booked"],
                               empty_note="Nobody has ever reached the booked-call stage, and no appointment "
                                          "matches the booking calendars. Check the stage name in Ads settings."),
                         b_people), booking),
            _with_untied(_step("paid", labels["paid"], "axcion", p_people,
                               len(p_people), 0, exists["paid"],
                               empty_note="No payments or paid tags are synced, so a paid seat cannot be counted."),
                         p_people),
            _with_untied(_step("seat", (cfg.get("labels") or {}).get("seats") or "VIP guest seat", "axcion", s_people,
                               len(s_people), 0, exists["seats"],
                               empty_note="Forum stage events are not synced, so a seat cannot be counted."),
                         s_people),
            _step("member", "Forum member", "axcion", m_people, m_dated, m_undated, m_exists,
                  empty_note="No onboarded stage is synced, so a new Forum member cannot be dated."),
        ],
    )

    regs = await _kind(s, tenant_id, business_id, "edge_registration", "ghl") if business_id else []
    reg_people, reg_dated, reg_undated, reg_exists = _window_people(
        regs, start, end, lambda r: "Webinar registration")
    from .attendance import edge_attendees
    zoom_people, zoom_synced = await edge_attendees(s, tenant_id, start, end)
    if zoom_synced:
        att_people = [{
            "name": p.get("name"), "email": p.get("email"),
            "reached": p.get("reached") or "", "detail": "Edge Webinar",
        } for p in zoom_people]
        att_dated, att_undated, att_exists = len(att_people), 0, True
    else:
        attended_rows = [r for r in regs if str(r.status or "").strip().lower() in _ATTENDED
                         or (r.meta or {}).get("attended")]
        if attended_rows:
            att_people, att_dated, att_undated, att_exists = _window_people(
                attended_rows, start, end, lambda r: r.status or "Attended")
        else:
            att_people, att_dated, att_undated, att_exists = [], 0, 0, False

    subs = await _kind(s, tenant_id, business_id, "edge_subscription", "stripe_legacy") if business_id else []
    purchases = []
    for row in subs:
        meta = row.meta or {}
        raw = meta.get("start_date")
        start_on = None
        if raw:
            try:
                start_on = dt.date.fromisoformat(str(raw)[:10])
            except ValueError:
                start_on = None
        if start_on is None or not (start <= start_on <= end):
            continue
        if row.amount is not None and float(row.amount) <= 0:
            continue
        if "comp" in str(meta.get("plan_name") or "").lower():
            continue
        if (row.status or "") not in ("active", "trialing", "past_due"):
            continue
        purchases.append(_person(row, meta.get("plan_name") or "Edge"))
    stripe_live = False
    if business_id:
        stripe_live = await s.scalar(select(Integration.id).where(
            Integration.tenant_id == tenant_id, Integration.provider == "stripe_legacy",
            Integration.status == "connected").limit(1)) is not None
    buy_exists = bool(subs) or stripe_live

    edge = assemble(
        "Edge webinar",
        float(edge_ads.get("spend") or 0),
        "Registration is the Edge event list. Attendance is shown only when a registration "
        "is marked attended. A purchase is a paid Edge subscription that started in this window.",
        [
            {"key": "click", "label": "Link clicks", "zone": "meta",
             "n": int(edge_ads.get("clicks") or 0), "people": []},
            {"key": "lead", "label": "Leads · Meta", "zone": "meta", "diagnostic": True,
             "n": int(edge_ads.get("leads") or 0), "people": []},
            _step("registered", "Webinar registration", "axcion", reg_people,
                  reg_dated, reg_undated, reg_exists,
                  empty_note="No Edge registration list is synced."),
            _step("attended", "Attended", "axcion", att_people, att_dated, att_undated, att_exists,
                  empty_note="Attendance is not on the Edge registration, so this rung is blank."),
            _step("purchase", "Edge purchase", "axcion", purchases,
                  len(purchases), 0, buy_exists,
                  empty_note="Edge subscriptions are not synced."),
        ],
    )
    return {"forum": forum, "edge": edge}


def ad_bucket(campaigns: list[dict], *, forum: bool) -> dict:
    rows = [c for c in campaigns if (is_forum_group(c.get("group")) if forum
                                     else c.get("group") == "Edge Webinar")]
    return {
        "spend": sum(c.get("spend") or 0 for c in rows),
        "clicks": sum(c.get("link_clicks") or 0 for c in rows),
        "leads": sum(c.get("leads") or 0 for c in rows),
    }


def as_person(row, stage_fallback: str = "") -> dict:
    """One named person, shaped for the drawer and the funnel drill.

    `utm_content` is the ad id when the contact carried one. `url` opens the
    contact in GoHighLevel when we have a link. A missing ad id is said on
    `tied`, so a list never pretends an untied person belongs to an ad.
    """
    meta = row.meta or {}
    stage = str(meta.get("to_stage") or meta.get("stage") or stage_fallback or "").strip()
    utm = str(meta.get("utm_content") or "").strip()
    ad_id = str(meta.get("matched_ad_id") or "").strip()
    if not ad_id and utm.isdigit():
        ad_id = utm
    url = str(getattr(row, "source_url", None) or meta.get("source_url") or "").strip() or None
    if ad_id:
        tied = f"Ad {meta.get('matched_ad_name') or ad_id}"
    else:
        tied = "Not tied to an ad"
    return {
        "name": row.name or "Unnamed",
        "email": getattr(row, "email", None),
        "reached": row.occurred_on.isoformat() if getattr(row, "occurred_on", None) else "undated",
        "stage": stage,
        "detail": stage or stage_fallback,
        "url": url,
        "utm_content": utm or None,
        "ad_id": ad_id or None,
        "tied": tied,
    }


def explain_lead_gap(meta_leads: int, matched: list, *, ad_tagged: bool) -> str:
    """Why the Meta lead count and the named people are not the same list.

    Meta's number is a result count. The names are GoHighLevel contacts whose
    ad id matches. When the ad link has no ad id, nothing can match, and the
    sentence says that instead of showing an empty list with no reason.
    """
    n = int(meta_leads or 0)
    m = len(matched)
    leads = "lead" if n == 1 else "leads"
    if n == 0 and m == 0:
        return "Meta reported no leads in this window."
    if m == 0 and not ad_tagged:
        return (f"Meta reported {n} {leads}; 0 matched to people in GoHighLevel. "
                "The link names the ad instead of carrying an ad id, and no contact "
                "in this window has this ad's name.")
    if m == 0:
        return (f"Meta reported {n} {leads}; 0 matched to people in GoHighLevel. "
                "No contact in this window carries this ad's id or its name.")
    person = "a person" if m == 1 else "people"
    return f"Meta reported {n} {leads}; {m} matched to {person} in GoHighLevel."


def _rung_word(label: str, n: int) -> str:
    if n == 1:
        return label
    if label.endswith("y"):
        return label[:-1] + "ies"
    return label + "s"


def explain_rung(label: str, matched: list, *, ad_tagged: bool, total: int, any_tagged: bool) -> str | None:
    """A blank rung list names the reason. A list that has people needs no sentence."""
    if matched:
        return None
    if not total:
        return f"No {label} in this window."
    if not ad_tagged:
        return (f"No {label} is tied to this ad. The link names the ad instead of carrying "
                "an ad id, and no contact in this window has this ad's name.")
    if not any_tagged:
        return (f"{total} {_rung_word(label, total)} in this window, and none of them "
                "name an ad.")
    return f"No {label} in this window is tied to this ad."


def who_for_ids(audience: dict, ad_ids, *, meta_leads: int, ad_tagged: bool,
                scope: str = "ad") -> dict:
    """People behind one ad, or behind every ad in a campaign.

    An ad lists people matched to it, by ad id or by the ad name on the link.
    A campaign also lists the people who cannot be tied, so the owner sees them
    instead of an empty list. The Meta lead count stays Meta's number.
    """
    ids = {str(i) for i in (ad_ids or []) if i}

    def _hit(person) -> bool:
        if (person.get("ad_id") or "") in ids:
            return True
        return str(person.get("utm_content") or "") in ids

    def matched(key):
        return [p for p in audience.get(key) or [] if _hit(p)]

    def any_tagged(key):
        return any(p.get("ad_id") or str(p.get("utm_content") or "") in ids
                   for p in audience.get(key) or [])

    leads = matched("requests")
    untied = [p for p in audience.get("requests") or [] if not _hit(p) and not p.get("ad_id")]
    shown = list(leads)
    if scope != "ad":
        shown.extend(untied)
    note = explain_lead_gap(meta_leads, leads, ad_tagged=ad_tagged)
    if scope != "ad" and untied:
        n = len(untied)
        note += (f" {n} {'person is' if n == 1 else 'people are'} not tied to an ad, "
                 "because the contact does not name one.")
    seats = matched("seats")
    booked = matched("booked")
    paid = matched("paid")
    return {
        "leads": {"meta": int(meta_leads or 0), "people": shown, "note": note},
        "seats": {
            "people": seats,
            "note": explain_rung("confirmed seat", seats, ad_tagged=ad_tagged,
                                 total=len(audience.get("seats") or []), any_tagged=any_tagged("seats")),
        },
        "booked": {
            "n": len(booked),
            "people": booked,
            "note": explain_rung("booked call", booked, ad_tagged=ad_tagged,
                                 total=len(audience.get("booked") or []), any_tagged=any_tagged("booked")),
        },
        "paid": {
            "n": len(paid),
            "people": paid,
            "note": explain_rung("paid seat", paid, ad_tagged=ad_tagged,
                                 total=len(audience.get("paid") or []), any_tagged=any_tagged("paid")),
        },
    }



async def forum_audience(s: AsyncSession, tenant_id, business_id, start, end, override,
                         *, people: list[dict] | None = None) -> dict:
    """Named Forum people in the window per step, each with a date, a stage, a GHL link and
    the ad (ad_id) or the reason there is none. Built from forum_people, so the ladder, the
    table and these lists count the same people."""
    empty = {"requests": [], "booked": [], "paid": [], "seats": []}
    if not business_id:
        return empty
    if people is None:
        from .forum_event_ads import scope_for
        src = await load_sources(s, tenant_id, business_id)
        people = build_people(src, forum_funnel_config(override), start, end,
                              await load_catalog(s, tenant_id),
                              await ghl_location_id(s, tenant_id, business_id),
                              scope=await scope_for(s, tenant_id, business_id))
    return {step: [person_card(p, step) for p in people if step in (p.get("steps") or {})]
            for step in empty}


async def seat_request_hits(s: AsyncSession, tenant_id, business_id, start, end, override):
    """Seat-request people in the window (kept for older callers)."""
    return (await forum_audience(s, tenant_id, business_id, start, end, override))["requests"]


def apply_ad_match(rows, catalog: list[dict] | None) -> None:
    """Set matched_ad_id on copies from the link's ad id or its ad name. Does not write the CRM."""
    if not catalog:
        return
    for row in rows:
        meta = row.meta
        utms = contact_utms({"meta": meta or {}})
        for key, val in utms.items():
            if val and not meta.get(key):
                meta[key] = val
        found = match_ad(utms, catalog)
        if not found:
            continue
        meta["matched_ad_id"] = found
        ad = next((a for a in catalog if str(a.get("external_id")) == found), None)
        if ad and ad.get("name"):
            meta["matched_ad_name"] = ad["name"]


def seats_by_ad(seat_rows: list, ad_external_ids: set[str], catalog: list[dict] | None = None) -> dict | None:
    """Seats tied to an ad. None when no seat carries an ad id, an ad name, or an ad set.

    With a catalog, a contact is matched by ad id or by the ad name on the link.
    Without one, only utm_content equal to an ad id counts, which is what the
    older tests describe.
    """
    def _signal(meta) -> bool:
        utms = contact_utms({"meta": meta or {}})
        return any(utms.get(k) for k in ("utm_content", "utm_term", "utm_campaign", "utm_id"))

    if not any(_signal(getattr(r, "meta", None) or {}) for r in seat_rows):
        return None
    counts = {ext: 0 for ext in ad_external_ids}
    for row in seat_rows:
        meta = row.meta or {}
        found = match_ad(contact_utms({"meta": meta}), catalog) if catalog else None
        if not found:
            content = str(meta.get("utm_content") or "").strip()
            found = content if content in counts else None
        if found and found in counts:
            counts[found] += 1
    return counts
