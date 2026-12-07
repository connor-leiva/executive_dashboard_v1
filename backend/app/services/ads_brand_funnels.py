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
from .scorecard_resolvers import vip_channel
from .sync import contact_utms, is_confirmed_seat, match_ad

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


# Forum rung names. The code default ships the Dallas opt-in we already know about.
# ad_account.funnel_override["forum"] replaces any key the account has saved, and a
# missing key keeps this default, so filling in a booked stage does not drop the
# invitation page. Stage matching is a case-insensitive contains, so "call booked"
# matches "VIP Guest - Call Booked" without a second hard-coded string.
DEFAULT_FORUM_FUNNEL = {
    "seat_request_stages": ["Dallas VIP: Opt-In (cart open)"],
    "seat_request_paths": ["/vip", "/guest-application", "/invitation"],
    "booked_stages": ["call booked"],
    "paid_stages": [],
    "paid_amount": 997.0,
}

_CANCELLED_APPT = frozenset({"cancelled", "canceled", "invalid"})
_OPT_IN_SEGMENTS = frozenset({"vip_guest", "dallas_vip"})
_KNOWN_FORUM_KEYS = tuple(DEFAULT_FORUM_FUNNEL)


def _norm_stage(value) -> str:
    return " ".join(str(value or "").lower().split())


def _stage_of(row) -> str:
    meta = row.meta or {}
    return str(meta.get("to_stage") or meta.get("stage") or "")


def _stage_hit(stage, needles) -> bool:
    """A configured stage name matches when it appears inside the GHL stage.

    Needles shorter than four characters are ignored. "vip" would match half the
    pipeline, and that is not a stage name somebody meant to type.
    """
    hay = _norm_stage(stage)
    if not hay:
        return False
    for needle in needles or []:
        text = _norm_stage(needle)
        if len(text) < 4:
            continue
        if text in hay:
            return True
    return False


def _path_hit(meta, paths) -> bool:
    blob = f"{(meta or {}).get('opp_source') or ''} {(meta or {}).get('page_url') or ''}".lower()
    for path in paths or []:
        text = str(path or "").strip().lower()
        if len(text) < 2:
            continue
        if text in blob:
            return True
    return False


def _copy_default(value):
    return list(value) if isinstance(value, list) else value


def forum_funnel_config(override) -> dict:
    """Defaults, with a saved forum block laid over the keys it actually sets."""
    out = {key: _copy_default(value) for key, value in DEFAULT_FORUM_FUNNEL.items()}
    block = {}
    if isinstance(override, dict) and isinstance(override.get("forum"), dict):
        block = override["forum"]
    for key in _KNOWN_FORUM_KEYS:
        if key in block and block[key] is not None:
            out[key] = block[key]
    return out


def forum_funnel_view(override) -> dict:
    custom = isinstance(override, dict) and isinstance(override.get("forum"), dict)
    return {
        "config": forum_funnel_config(override),
        "custom": custom,
        "defaults": {key: _copy_default(value) for key, value in DEFAULT_FORUM_FUNNEL.items()},
    }


def _clean_lines(raw, *, kind: str) -> list[str]:
    if raw is None:
        return []
    if isinstance(raw, str):
        raw = raw.splitlines()
    if not isinstance(raw, list):
        raise ValueError(f"{kind} must be a list")
    out = []
    for item in raw:
        text = " ".join(str(item or "").split())
        if not text:
            continue
        if len(text) > 120:
            raise ValueError(f"{kind} entries must be 120 characters or fewer")
        if text not in out:
            out.append(text)
        if len(out) > 30:
            raise ValueError(f"{kind} has too many entries")
    return out


def _clean_paths(raw) -> list[str]:
    out = []
    for text in _clean_lines(raw, kind="Page paths"):
        path = text if text.startswith("/") else f"/{text}"
        path = path.split("?", 1)[0].split("#", 1)[0]
        if " " in path or ".." in path:
            raise ValueError(f"'{text}' is not a page path")
        low = path.lower()
        if low not in out:
            out.append(low)
    return out


def _clean_amount(raw) -> float:
    if raw in (None, ""):
        return float(DEFAULT_FORUM_FUNNEL["paid_amount"])
    try:
        amount = float(raw)
    except (TypeError, ValueError):
        raise ValueError("Paid seat amount must be a number") from None
    if not (0 < amount <= 1_000_000):
        raise ValueError("Paid seat amount must be greater than zero")
    return round(amount, 2)


def clean_forum_block(raw, base: dict | None = None) -> dict:
    """The forum block to store. Keys the caller omitted keep `base`, then the default.

    A settings save sends every field. A smaller patch that only names the booked
    stage must not wipe the Dallas opt-in stage back to an empty list.
    """
    if not isinstance(raw, dict):
        raise ValueError("Forum funnel settings must be an object")
    prior = forum_funnel_config({"forum": base} if isinstance(base, dict) else None)
    out = dict(prior)
    if "seat_request_stages" in raw:
        out["seat_request_stages"] = _clean_lines(raw.get("seat_request_stages"), kind="Seat request stages")
    if "seat_request_paths" in raw:
        out["seat_request_paths"] = _clean_paths(raw.get("seat_request_paths"))
    if "booked_stages" in raw:
        out["booked_stages"] = _clean_lines(raw.get("booked_stages"), kind="Booked call stages")
    if "paid_stages" in raw:
        out["paid_stages"] = _clean_lines(raw.get("paid_stages"), kind="Paid seat stages")
    if "paid_amount" in raw:
        out["paid_amount"] = _clean_amount(raw.get("paid_amount"))
    return out


def apply_forum_override(existing, incoming):
    """Merge a settings patch into funnel_override. None clears the whole override.

    Other keys on the override are left in place. This column was reserved for the
    program funnel as well, and a Forum save must not delete that.
    """
    if incoming is None:
        return None
    if not isinstance(incoming, dict):
        raise ValueError("Funnel settings must be an object")
    base = dict(existing) if isinstance(existing, dict) else {}
    if "forum" in incoming:
        if incoming["forum"] is None:
            base.pop("forum", None)
        else:
            base["forum"] = clean_forum_block(incoming["forum"], base.get("forum") if isinstance(base.get("forum"), dict) else None)
    for key, value in incoming.items():
        if key != "forum":
            base[key] = value
    return base or None


class _Hit:
    """A person on a rung. A copy, so classifying never writes back onto the CRM row."""

    def __init__(self, row, meta=None, occurred_on=None):
        self.name = row.name
        self.email = getattr(row, "email", None)
        self.external_id = row.external_id
        self.segment = getattr(row, "segment", None)
        self.kind = getattr(row, "kind", None)
        self.status = getattr(row, "status", None)
        self.occurred_on = row.occurred_on if occurred_on is None else occurred_on
        self.source_url = getattr(row, "source_url", None)
        self.meta = dict(row.meta or {}) if meta is None else dict(meta)


def _on_date(row) -> dt.date | None:
    if row.occurred_on is not None:
        return row.occurred_on
    raw = (row.meta or {}).get("last_stage_change_at") or (row.meta or {}).get("booked")
    if not raw:
        return None
    try:
        return dt.date.fromisoformat(str(raw)[:10])
    except ValueError:
        return None


def _identity_keys(row) -> list[str]:
    meta = row.meta or {}
    keys = []
    contact = str(meta.get("contact_id") or "").strip().lower()
    if contact:
        keys.append(f"c:{contact}")
    opp = str(meta.get("opp_id") or "").strip().lower()
    if not opp and getattr(row, "kind", None) == "recruiting":
        opp = str(row.external_id or "").strip().lower()
    if opp:
        keys.append(f"o:{opp}")
    email = str(getattr(row, "email", None) or meta.get("email") or "").strip().lower()
    if email:
        keys.append(f"e:{email}")
    name = " ".join(str(row.name or "").lower().split())
    if name and name not in ("payment", "appt"):
        keys.append(f"n:{name}")
    return keys


def _dedup_hits(rows) -> list:
    seen, out = set(), []
    for row in rows:
        keys = _identity_keys(row) or [f"x:{row.external_id}"]
        if any(key in seen for key in keys):
            continue
        seen.update(keys)
        out.append(row)
    return out


_UTM_COPY = ("utm_source", "utm_medium", "utm_campaign", "utm_content", "utm_term", "utm_id", "page_url")


def _borrow_utm(rows, donors) -> None:
    """Copy the click's UTMs onto a rung from the same person, filling blanks only.

    A calendar booking and a $997 charge often carry no UTM. The opt-in that came
    from the ad does, and it may name the ad (utm_term) rather than carry an ad id.
    """
    index = {}
    for row in donors:
        bag = {k: (row.meta or {}).get(k) for k in _UTM_COPY if (row.meta or {}).get(k)}
        if not bag:
            continue
        for key in _identity_keys(row):
            index.setdefault(key, bag)
    for row in rows:
        meta = row.meta
        for key in _identity_keys(row):
            bag = index.get(key)
            if not bag:
                continue
            for k, v in bag.items():
                if v and not meta.get(k):
                    meta[k] = v
            break


def _in_window(row, start, end, *, allow_undated: bool) -> bool:
    day = _on_date(row)
    if day is None:
        return allow_undated
    return start <= day <= end


def _is_opt_in_context(row) -> bool:
    segment = str(getattr(row, "segment", None) or "").lower()
    if segment in _OPT_IN_SEGMENTS:
        return True
    stage = _stage_of(row).lower()
    return "opt-in" in stage or "opt in" in stage


def _is_seat_request(row, cfg) -> bool:
    """An opt-in that should count as a Forum seat request.

    A configured stage counts on its own — Dallas VIP: Opt-In (cart open) is not in
    the vip_guest group, so the old segment check never saw it. The older VIP page
    and guest application still count, and so does any page path on the list,
    including /invitation. Sisu registrations stay on Justin's side.
    """
    meta = row.meta or {}
    if _stage_hit(_stage_of(row), cfg.get("seat_request_stages")):
        return True
    if vip_channel(meta) == "sisu":
        return False
    if not _is_opt_in_context(row):
        return False
    if is_confirmed_seat(meta.get("to_stage") or meta.get("stage"), meta.get("stage_id")):
        return False
    if vip_channel(meta) == "spring":
        return True
    return _path_hit(meta, cfg.get("seat_request_paths"))


def collect_seat_requests(events, recruiting, cfg, start, end) -> tuple[list, bool]:
    """Seat requests in the window, and whether the source has ever been written.

    Stage events are the history. The current opportunity is the fallback for someone
    already sitting in the stage when no entry event was stored, dated by
    lastStageChangeAt. Undated open opportunities are not dumped into every window.
    """
    hits = []
    for row in events:
        if not _is_seat_request(row, cfg):
            continue
        if not _in_window(row, start, end, allow_undated=True):
            continue
        hits.append(_Hit(row))
    for row in recruiting:
        if not _is_seat_request(row, cfg):
            continue
        if not _in_window(row, start, end, allow_undated=False):
            continue
        hit = _Hit(row, occurred_on=_on_date(row))
        hits.append(hit)
    return _dedup_hits(hits), bool(events) or bool(recruiting)


def collect_booked(events, recruiting, appointments, cfg, start, end) -> tuple[list, bool]:
    """A booked call is a Forum calendar appointment, or a move into a booked stage.

    Cancelled appointments are not a booking. The calendar is the source that does
    not need a stage name; the stage list is there for a workflow that moves the
    opportunity and never writes the calendar.
    """
    hits = []
    for row in appointments:
        if str(row.status or "").strip().lower() in _CANCELLED_APPT:
            continue
        if not _in_window(row, start, end, allow_undated=False):
            continue
        hits.append(_Hit(row))
    # Stage events may be undated and still count. The live opportunity must carry a date,
    # or every open deal would land in whatever window the page happens to be showing.
    for row, from_event in [(row, True) for row in events] + [(row, False) for row in recruiting]:
        if not _stage_hit(_stage_of(row), cfg.get("booked_stages")):
            continue
        if not _in_window(row, start, end, allow_undated=from_event):
            continue
        hits.append(_Hit(row, occurred_on=_on_date(row) or row.occurred_on))
    seen_stage = any(_stage_hit(_stage_of(row), cfg.get("booked_stages")) for row in [*events, *recruiting])
    return _dedup_hits(hits), bool(appointments) or seen_stage


def _net_amount(row) -> float | None:
    try:
        gross = float(row.amount or 0)
    except (TypeError, ValueError):
        return None
    try:
        refunded = float((row.meta or {}).get("amount_refunded") or 0)
    except (TypeError, ValueError):
        refunded = 0.0
    return gross - refunded


def _amount_matches(amount, target) -> bool:
    try:
        return abs(float(amount) - float(target)) < 0.02
    except (TypeError, ValueError):
        return False


def collect_paid(events, recruiting, payments, cfg, start, end) -> tuple[list, bool]:
    """A paid seat is a succeeded charge of the configured amount, or a paid stage.

    Refunded charges do not count. The same charge arriving from GHL and from Stripe
    is one seat. The amount is data (default $997), not a string buried in the ladder.
    """
    target = cfg.get("paid_amount")
    hits = []
    seen_charge = set()
    seen_fingerprint = set()
    for row in payments:
        if str(row.source or "") not in ("ghl", "stripe_legacy"):
            continue
        if str(row.status or "").strip().lower() != "succeeded":
            continue
        if not _in_window(row, start, end, allow_undated=False):
            continue
        net = _net_amount(row)
        if not _amount_matches(net, target):
            continue
        meta = row.meta or {}
        charge = str(meta.get("charge_id") or meta.get("charge") or "").strip()
        email = str(row.email or "").strip().lower()
        day = _on_date(row)
        cents = int(round(float(net or 0) * 100))
        fingerprint = (email, day.isoformat() if day else "", cents)
        if charge and charge in seen_charge:
            continue
        if email and fingerprint in seen_fingerprint:
            continue
        if charge:
            seen_charge.add(charge)
        if email:
            seen_fingerprint.add(fingerprint)
        hits.append(_Hit(row))
    for row, from_event in [(row, True) for row in events] + [(row, False) for row in recruiting]:
        if not _stage_hit(_stage_of(row), cfg.get("paid_stages")):
            continue
        if not _in_window(row, start, end, allow_undated=from_event):
            continue
        hits.append(_Hit(row, occurred_on=_on_date(row) or row.occurred_on))
    paid_source = any(str(getattr(r, "source", "") or "") in ("ghl", "stripe_legacy") for r in payments)
    seen_stage = any(_stage_hit(_stage_of(row), cfg.get("paid_stages")) for row in [*events, *recruiting])
    return _dedup_hits(hits), paid_source or seen_stage


def _detail(row, fallback: str) -> str:
    meta = row.meta or {}
    label = meta.get("to_stage") or meta.get("stage") or meta.get("opp_source") or meta.get("page_url") or fallback
    utm = str(meta.get("utm_content") or "").strip()
    if utm:
        return f"{label} · ad {utm}"
    return str(label or fallback)


def _people(rows, fallback: str) -> list[dict]:
    return [_person(row, _detail(row, fallback)) for row in rows]


def _with_untied(step: dict, people: list) -> dict:
    """Name the people a brand list cannot hang on an ad."""
    untied = [p for p in people if not p.get("ad_id")]
    if not untied:
        return step
    n, total = len(untied), len(people)
    step["note"] = (f"{n} of {total} {'is' if n == 1 else 'are'} not tied to an ad, "
                    "because the contact does not name one.")
    return step


async def build_brand_funnels(s: AsyncSession, tenant_id, business_id,
                              start: dt.date, end: dt.date,
                              forum_ads: dict, edge_ads: dict,
                              forum_override=None) -> dict:
    """Two ladders. Meta rungs are the brand's own spend. Later rungs are named people."""
    cfg = forum_funnel_config(forum_override)
    forum_events = await _kind(s, tenant_id, business_id, "forum_stage_event", "ghl") if business_id else []
    recruiting = await _kind(s, tenant_id, business_id, "recruiting", "ghl") if business_id else []
    appointments = await _kind(s, tenant_id, business_id, "forum_appt_set", "ghl") if business_id else []
    payments = await _kind(s, tenant_id, business_id, "payment") if business_id else []
    qualified_rows, requests_exist = collect_seat_requests(forum_events, recruiting, cfg, start, end)
    booked_rows, booked_exist = collect_booked(forum_events, recruiting, appointments, cfg, start, end)
    paid_rows, paid_exist = collect_paid(forum_events, recruiting, payments, cfg, start, end)
    _borrow_utm(booked_rows, [*qualified_rows, *recruiting, *forum_events])
    _borrow_utm(paid_rows, [*qualified_rows, *booked_rows, *recruiting, *forum_events])
    seat_rows = []
    for row in forum_events:
        flag = _dated(row, start, end)
        if flag is False:
            continue
        meta = row.meta or {}
        if row.segment == "vip_guest_seat" and is_confirmed_seat(meta.get("to_stage"), meta.get("stage_id")):
            seat_rows.append(_Hit(row))
    seat_rows = _dedup_hits(seat_rows)
    events_exist = bool(forum_events)
    location_id = await _ghl_location_id(s, tenant_id, business_id) if business_id else None
    _stamp_links([*qualified_rows, *booked_rows, *paid_rows, *seat_rows], recruiting, location_id)
    apply_ad_match([*qualified_rows, *booked_rows, *paid_rows, *seat_rows],
                   await _load_catalog(s, tenant_id))
    q_people = _people(qualified_rows, "Seat request")
    b_people = _people(booked_rows, "Booked call")
    p_people = _people(paid_rows, "Paid seat")
    s_people = _people(seat_rows, "Confirmed")

    members = await _kind(s, tenant_id, business_id, "onboarded", "ghl") if business_id else []
    m_people, m_dated, m_undated, m_exists = _window_people(
        members, start, end, lambda r: (r.meta or {}).get("stage") or "Onboarded")

    amount = cfg.get("paid_amount")
    amount_label = f"${amount:g}" if isinstance(amount, (int, float)) else "the configured amount"
    forum = assemble(
        "Forum VIP",
        float(forum_ads.get("spend") or 0),
        "A seat request is an opt-in from the VIP page, the guest application, or the invitation "
        "page, including Dallas VIP: Opt-In (cart open). A booked call is a Forum calendar "
        "appointment or a move into a booked stage. A paid seat is a succeeded payment of "
        f"{amount_label}. A confirmed seat is VIP Guest: Confirmed or Dallas VIP guest confirmed. "
        "Costs use Forum spend only.",
        [
            {"key": "click", "label": "Link clicks", "zone": "meta",
             "n": int(forum_ads.get("clicks") or 0), "people": []},
            {"key": "lead", "label": "Leads · Meta", "zone": "meta", "diagnostic": True,
             "n": int(forum_ads.get("leads") or 0), "people": []},
            _with_untied(_step("qualified", "Seat request", "axcion", q_people,
                               len(q_people), 0, requests_exist,
                               empty_note="Forum stage events are not synced, so a seat request cannot be counted."),
                         q_people),
            _with_untied(_step("booked", "Booked call", "axcion", b_people,
                               len(b_people), 0, booked_exist,
                               empty_note="No Forum appointment calendar is synced, and no booked stage has been seen. "
                                          "Enter the stage name in Ads settings, or connect the calendar."),
                         b_people),
            _with_untied(_step("paid", "Paid seat", "axcion", p_people,
                               len(p_people), 0, paid_exist,
                               empty_note="No payments are synced, so a paid seat cannot be counted."),
                         p_people),
            _with_untied(_step("seat", "VIP guest seat", "axcion", s_people,
                               len(s_people), 0, events_exist,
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


async def seat_request_hits(s: AsyncSession, tenant_id, business_id, start, end, override):
    """Seat requests in the window, for attributing an ad by utm_content."""
    if not business_id:
        return []
    events = await _kind(s, tenant_id, business_id, "forum_stage_event", "ghl")
    recruiting = await _kind(s, tenant_id, business_id, "recruiting", "ghl")
    hits, _exists = collect_seat_requests(
        events, recruiting, forum_funnel_config(override), start, end)
    return hits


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


def _stamp_links(rows, recruiting, location_id: str | None) -> None:
    """Fill a GHL link onto copies. Never writes the stored CRM row.

    Stage events often have an opportunity id and no contact link. The current
    opportunity snapshot has the link, and a contact id plus the location builds
    one when the snapshot does not.
    """
    from ..integrations.ghl import contact_url
    by_opp = {}
    for row in recruiting or []:
        meta = row.meta or {}
        cid = str(meta.get("contact_id") or "").strip()
        by_opp[str(row.external_id)] = {"url": getattr(row, "source_url", None), "contact_id": cid}
    for row in rows:
        meta = row.meta
        if not meta.get("source_url") and getattr(row, "source_url", None):
            meta["source_url"] = row.source_url
        info = by_opp.get(str(meta.get("opp_id") or "")) or {}
        if not meta.get("contact_id") and info.get("contact_id"):
            meta["contact_id"] = info["contact_id"]
        if not meta.get("source_url") and info.get("url"):
            meta["source_url"] = info["url"]
        if not meta.get("source_url") and location_id and meta.get("contact_id"):
            meta["source_url"] = contact_url(location_id, meta["contact_id"])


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


async def _ghl_location_id(s: AsyncSession, tenant_id, business_id) -> str | None:
    q = select(Integration).where(
        Integration.tenant_id == tenant_id, Integration.provider == "ghl")
    if business_id:
        q = q.where(Integration.business_id == business_id)
    integ = (await s.execute(q.limit(1))).scalar_one_or_none()
    if integ is None and business_id:
        integ = (await s.execute(select(Integration).where(
            Integration.tenant_id == tenant_id, Integration.provider == "ghl").limit(1))).scalar_one_or_none()
    cfg = (integ.config or {}) if integ is not None else {}
    loc = cfg.get("location_id")
    return str(loc) if loc else None


async def forum_audience(s: AsyncSession, tenant_id, business_id, start, end, override) -> dict:
    """Named Forum people in the window, with a stage, a date, and a GHL link."""
    empty = {"requests": [], "booked": [], "paid": [], "seats": []}
    if not business_id:
        return empty
    cfg = forum_funnel_config(override)
    events = await _kind(s, tenant_id, business_id, "forum_stage_event", "ghl")
    recruiting = await _kind(s, tenant_id, business_id, "recruiting", "ghl")
    appointments = await _kind(s, tenant_id, business_id, "forum_appt_set", "ghl")
    payments = await _kind(s, tenant_id, business_id, "payment")
    requests, _ = collect_seat_requests(events, recruiting, cfg, start, end)
    booked, _ = collect_booked(events, recruiting, appointments, cfg, start, end)
    paid, _ = collect_paid(events, recruiting, payments, cfg, start, end)
    seats = []
    for row in events:
        if _dated(row, start, end) is False:
            continue
        meta = row.meta or {}
        if row.segment == "vip_guest_seat" and is_confirmed_seat(meta.get("to_stage"), meta.get("stage_id")):
            seats.append(_Hit(row))
    seats = _dedup_hits(seats)
    _borrow_utm(booked, [*requests, *recruiting, *events])
    _borrow_utm(paid, [*requests, *booked, *recruiting, *events])
    location = await _ghl_location_id(s, tenant_id, business_id)
    _stamp_links([*requests, *booked, *paid, *seats], recruiting, location)
    apply_ad_match([*requests, *booked, *paid, *seats], await _load_catalog(s, tenant_id))
    return {
        "requests": [as_person(r, "Seat request") for r in requests],
        "booked": [as_person(r, "Booked call") for r in booked],
        "paid": [as_person(r, "Paid seat") for r in paid],
        "seats": [as_person(r, "Confirmed") for r in seats],
    }


def _catalog_from(ads, campaigns) -> list[dict]:
    by_id = {c.id: c for c in campaigns}
    out = []
    for ad in ads:
        camp = by_id.get(ad.campaign_id)
        out.append({
            "external_id": str(ad.external_id or ""),
            "name": ad.name,
            "adset_name": ad.adset_name,
            "campaign_external_id": str(camp.external_id) if camp and camp.external_id else "",
            "campaign_name": camp.name if camp else "",
        })
    return out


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


async def _load_catalog(s: AsyncSession, tenant_id) -> list[dict]:
    from ..models import Ad, AdCampaign
    ads = list((await s.execute(select(Ad).where(Ad.tenant_id == tenant_id))).scalars())
    camps = list((await s.execute(select(AdCampaign).where(
        AdCampaign.tenant_id == tenant_id))).scalars())
    return _catalog_from(ads, camps)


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
