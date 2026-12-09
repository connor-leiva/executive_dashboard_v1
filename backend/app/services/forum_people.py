"""The Forum's paid-event funnel, one row per PERSON.

Three steps after Meta's lead: a seat request, a booked call, a paid seat. Each is read from
whatever GoHighLevel actually records for it, and a person who shows up in several places (an
opt-in stage event, the open opportunity, a calendar booking, a $997 charge) is ONE person,
joined on contact id, opportunity id and email.

Every person carries the ad they came from, or the plain reason they cannot be tied to one. The
ladder on Performance, the campaign / ad set / ad table, and every list a count opens are built
from this one list, so a number and the people behind it cannot disagree.

Read-only. Nothing here writes to GoHighLevel, to Meta, or to the stored CRM rows: every
classification is made on copies at read time, so changing a setting re-answers history.
"""
from __future__ import annotations

import datetime as dt
import re
import unicodedata

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..models import Integration, MetricRecord
from .scorecard_resolvers import vip_channel
from .sync import contact_utms, explain_match, is_confirmed_seat, looks_like_meta

STEPS = ("requests", "booked", "paid", "seats")
STEP_LABELS = {"requests": "Seat request", "booked": "Booked call", "paid": "Paid seat",
               "seats": "Confirmed seat"}

# The Forum's own defaults, for The Forum Dallas (Feb 5-7 2027). Every key is editable in Ads
# Settings, and a saved key replaces only itself.
DEFAULT_FORUM_FUNNEL = {
    # The sales pipeline the stages below must sit in. Checked only on rows that name their
    # pipeline; rows written before the pipeline was stored still count.
    "pipelines": ["01.1 - Forum Main Sales Funnel"],
    "seat_request_stages": ["Dallas VIP: Opt-In (cart open)"],
    # Opt-ins whose source or page contains one of these count as a seat request too. The older
    # VIP page and guest application stay on by default so past windows keep their numbers.
    "seat_request_paths": ["/invitation", "/vip", "/guest-application"],
    "booked_stages": ["Dallas VIP: Call Booked"],
    # Calendar bookings count as a booked call when the calendar, or the team member it is
    # assigned to, matches one of these. Empty means every synced Forum appointment counts.
    "booking_calendars": ["Matt Griner"],
    "paid_stages": [],
    "paid_tags": ["forum dallas feb 2027 guest paid"],
    "paid_amount": 997.0,
    # GoHighLevel ids picked in Ads Settings. Read by id, so a calendar whose name does not
    # contain the person's name ("... Discovery Call with ...") is still found. Names above stay
    # as a fallback. Empty by default: nobody's calendar is assumed.
    "booking_calendar_ids": [],
    "booking_user_ids": [],
    # GoHighLevel stage ids picked in Ads Settings, one list per step. A row that carries a
    # stage id is judged by these once its step has any, so a renamed stage keeps counting.
    # The stage names above stay as the fallback: for rows synced before stage ids were
    # stored, and for a step with nothing picked. Empty by default.
    "seat_request_stage_ids": [],
    "booked_stage_ids": [],
    "paid_stage_ids": [],
    # Test contacts. A person with one of these tags, or whose email contains one of these
    # pieces ("+test", "@example"), is left out of every step. Empty by default.
    "exclude_tags": [],
    "exclude_email_contains": [],
    # What the steps are called on screen, e.g. {"requests": "Abandoned cart"}. Empty keeps
    # STEP_LABELS.
    "labels": {},
    # Meta's learning phase. Until this date the verdicts say "Too early" and the read-out
    # says "Hold until learning ends". None means no date was set.
    "learning_ends_on": None,
    # Thresholds for the Working / Not working / Too early chip. Empty means the defaults in
    # ads_rules.DEFAULT_VERDICT.
    "verdict": {},
    # Which Meta action types stand for each step, for "Meta saw N / GoHighLevel has M". A step
    # left out keeps meta_actions.DEFAULT_META_ACTIONS; an empty list stops comparing it.
    "meta_actions": {},
    # The Monday weekly read-out (services/forum_readout.py). Off, and to nobody, until set:
    # enabled, recipients, and its thresholds. Empty means forum_readout.DEFAULT_READOUT.
    "weekly_readout": {},
}
_KNOWN_KEYS = tuple(DEFAULT_FORUM_FUNNEL)
_LIST_KEYS = tuple(k for k, v in DEFAULT_FORUM_FUNNEL.items() if isinstance(v, list))
_ID_KEYS = ("booking_calendar_ids", "booking_user_ids",
            "seat_request_stage_ids", "booked_stage_ids", "paid_stage_ids")
# Each step's picked stage ids, and the typed stage names that are its fallback.
STAGE_KEYS = {"requests": ("seat_request_stage_ids", "seat_request_stages"),
              "booked": ("booked_stage_ids", "booked_stages"),
              "paid": ("paid_stage_ids", "paid_stages")}
LABEL_KEYS = ("requests", "booked", "paid", "seats")

_CANCELLED_APPT = frozenset({"cancelled", "canceled", "invalid", "noshow_cancelled"})
_OPT_IN_SEGMENTS = frozenset({"vip_guest", "dallas_vip"})
_PAY_SOURCES = ("ghl", "stripe_legacy")


# ── settings ─────────────────────────────────────────────────────────────────────────────────
def _copy(value):
    if isinstance(value, list):
        return list(value)
    if isinstance(value, dict):
        return dict(value)
    return value


def forum_funnel_config(override) -> dict:
    """Defaults, with a saved forum block laid over the keys it actually sets."""
    out = {key: _copy(value) for key, value in DEFAULT_FORUM_FUNNEL.items()}
    block = override.get("forum") if isinstance(override, dict) else None
    if isinstance(block, dict):
        for key in _KNOWN_KEYS:
            if key in block and block[key] is not None:
                out[key] = _copy(block[key])
    return out


def forum_funnel_view(override) -> dict:
    custom = isinstance(override, dict) and isinstance(override.get("forum"), dict)
    return {
        "config": forum_funnel_config(override),
        "custom": custom,
        "defaults": {key: _copy(value) for key, value in DEFAULT_FORUM_FUNNEL.items()},
        # The verdict thresholds in force when a box is left blank, for the Settings hints.
        "verdict_defaults": _verdict_defaults(),
        # The weekly read-out's settings in force when a box is left blank.
        "readout_defaults": _readout_defaults(),
    }


def _readout_defaults() -> dict:
    from .forum_readout import DEFAULT_READOUT
    return {k: _copy(v) for k, v in DEFAULT_READOUT.items()}


def _verdict_defaults() -> dict:
    from .ads_rules import verdict_settings
    return verdict_settings(None)


def _clean_lines(raw, *, kind: str, lower: bool = False) -> list[str]:
    if raw is None:
        return []
    if isinstance(raw, str):
        raw = raw.splitlines()
    if not isinstance(raw, list):
        raise ValueError(f"{kind} must be a list")
    out = []
    for item in raw:
        text = " ".join(str(item or "").split())
        if lower:
            text = text.lower()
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


_LABELS = {
    "pipelines": "Pipelines", "seat_request_stages": "Seat request stages",
    "booked_stages": "Booked call stages", "booking_calendars": "Booking calendars",
    "paid_stages": "Paid seat stages", "paid_tags": "Paid seat tags",
    "booking_calendar_ids": "Booking calendar ids", "booking_user_ids": "Booking team member ids",
    "seat_request_stage_ids": "Seat request stage ids", "booked_stage_ids": "Booked call stage ids",
    "paid_stage_ids": "Paid seat stage ids",
    "exclude_tags": "Test contact tags", "exclude_email_contains": "Test email pieces",
}

_GHL_ID = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


def _clean_ids(raw, *, kind: str) -> list[str]:
    """GoHighLevel ids, case kept. An id is letters, digits, dashes and underscores."""
    out = []
    for text in _clean_lines(raw, kind=kind):
        if _GHL_ID.fullmatch(text) is None:
            raise ValueError(f"'{text}' is not a GoHighLevel id")
        if text not in out:
            out.append(text)
    return out


def _clean_excludes(raw, *, kind: str) -> list[str]:
    out = []
    for text in _clean_lines(raw, kind=kind, lower=True):
        if len(text) < 2:
            raise ValueError(f"{kind} entries need at least two characters")
        out.append(text)
    return out


def _clean_labels(raw) -> dict:
    """{step: label}. A blank label drops back to the default."""
    if raw is None:
        return {}
    if not isinstance(raw, dict):
        raise ValueError("Step labels must be an object")
    out = {}
    for key, value in raw.items():
        if key not in LABEL_KEYS:
            raise ValueError(f"'{key}' is not a funnel step")
        text = " ".join(str(value or "").split())
        if not text:
            continue
        if len(text) > 40:
            raise ValueError("Step labels must be 40 characters or fewer")
        out[key] = text
    return out


def _clean_day(raw, *, kind: str) -> str | None:
    if raw in (None, ""):
        return None
    try:
        return dt.date.fromisoformat(str(raw)[:10]).isoformat()
    except ValueError:
        raise ValueError(f"{kind} must be a date (YYYY-MM-DD)") from None


# Verdict thresholds that can be saved, with their bounds. The defaults live in
# ads_rules.DEFAULT_VERDICT; a key left out keeps its default.
_VERDICT_KEYS = {
    "min_spend": (0, 1_000_000), "min_impressions": (0, 100_000_000),
    "min_leads": (1, 100_000), "min_requests": (1, 100_000), "min_paid": (1, 100_000),
    "target_cost_per_request": (0, 1_000_000), "target_cost_per_paid": (0, 1_000_000),
}


def _clean_verdict(raw) -> dict:
    if raw is None:
        return {}
    if not isinstance(raw, dict):
        raise ValueError("Verdict thresholds must be an object")
    out = {}
    for key, value in raw.items():
        if key not in _VERDICT_KEYS:
            raise ValueError(f"'{key}' is not a verdict threshold")
        if value in (None, ""):
            continue
        try:
            num = float(value)
        except (TypeError, ValueError):
            raise ValueError(f"{key} must be a number") from None
        lo, hi = _VERDICT_KEYS[key]
        if not (lo <= num <= hi):
            raise ValueError(f"{key} must be between {lo:,} and {hi:,}")
        out[key] = int(num) if key.startswith("min_") and key != "min_spend" else round(num, 2)
    return out


def step_labels(cfg: dict | None) -> dict:
    """The on-screen name of each step: the saved label, else the default."""
    saved = (cfg or {}).get("labels") if isinstance((cfg or {}).get("labels"), dict) else {}
    return {k: (saved.get(k) or STEP_LABELS[k]) for k in STEPS}


def clean_forum_block(raw, base: dict | None = None) -> dict:
    """The forum block to store. Keys the caller omitted keep `base`, then the default.

    A settings save sends every field. A smaller patch that only names the booked stage must
    not wipe the Dallas opt-in stage back to an empty list.
    """
    if not isinstance(raw, dict):
        raise ValueError("Forum funnel settings must be an object")
    out = forum_funnel_config({"forum": base} if isinstance(base, dict) else None)
    for key in _LIST_KEYS:
        if key not in raw:
            continue
        if key == "seat_request_paths":
            out[key] = _clean_paths(raw.get(key))
        elif key in _ID_KEYS:
            out[key] = _clean_ids(raw.get(key), kind=_LABELS.get(key, key))
        elif key in ("exclude_tags", "exclude_email_contains"):
            out[key] = _clean_excludes(raw.get(key), kind=_LABELS.get(key, key))
        else:
            out[key] = _clean_lines(raw.get(key), kind=_LABELS.get(key, key),
                                    lower=(key == "paid_tags"))
    if "paid_amount" in raw:
        out["paid_amount"] = _clean_amount(raw.get("paid_amount"))
    if "labels" in raw:
        out["labels"] = _clean_labels(raw.get("labels"))
    if "learning_ends_on" in raw:
        out["learning_ends_on"] = _clean_day(raw.get("learning_ends_on"), kind="Learning ends on")
    if "verdict" in raw:
        out["verdict"] = _clean_verdict(raw.get("verdict"))
    if "meta_actions" in raw:
        from .meta_actions import clean_meta_actions
        out["meta_actions"] = clean_meta_actions(raw.get("meta_actions"))
    if "weekly_readout" in raw:
        from .forum_readout import clean_readout_settings
        out["weekly_readout"] = clean_readout_settings(raw.get("weekly_readout"))
    return out


def apply_forum_override(existing, incoming):
    """Merge a settings patch into funnel_override. None clears the whole override.

    Other keys on the override are left in place. This column was reserved for the program
    funnel as well, and a Forum save must not delete that.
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
            prior = base.get("forum") if isinstance(base.get("forum"), dict) else None
            base["forum"] = clean_forum_block(incoming["forum"], prior)
    for key, value in incoming.items():
        if key != "forum":
            base[key] = value
    return base or None


# ── matching rules ───────────────────────────────────────────────────────────────────────────
def _norm(value) -> str:
    return " ".join(str(value or "").lower().split())


def stage_hit(stage, needles) -> bool:
    """A configured stage name matches when it appears inside the GHL stage, ignoring case.

    Needles shorter than four characters are ignored: "vip" would match half the pipeline,
    and that is not a stage name somebody meant to type."""
    hay = _norm(stage)
    if not hay:
        return False
    return any(len(_norm(n)) >= 4 and _norm(n) in hay for n in (needles or []))


def _pipeline_ok(meta: dict, cfg: dict) -> bool:
    wanted = [_norm(p) for p in (cfg.get("pipelines") or []) if _norm(p)]
    have = _norm((meta or {}).get("pipeline"))
    if not wanted or not have:
        return True                       # unknown pipeline on an older row: do not drop it
    return any(w in have or have in w for w in wanted)


def _stage_of(row) -> str:
    meta = row.meta or {}
    return str(meta.get("to_stage") or meta.get("stage") or "")


def _stage_id_of(row) -> str:
    """The GoHighLevel id of the stage a row is in: `to_stage_id` on a stage change (stored
    since stage ids were added), `stage_id` on the opportunity snapshot. Empty when unknown."""
    meta = row.meta or {}
    return str(meta.get("to_stage_id") or meta.get("stage_id") or "").strip()


def step_stage_hit(row, cfg, step: str) -> bool:
    """Whether an opportunity row sits in one of the stages set for `step`.

    By id first: once a step has stage ids picked, a row that carries a stage id counts only
    when its id is picked, whatever the stage is called now. A row with no stage id (synced
    before ids were stored), or a step with no ids picked, falls back to the typed stage
    names inside the configured pipeline, exactly as before."""
    id_key, name_key = STAGE_KEYS[step]
    ids = {str(x) for x in (cfg.get(id_key) or []) if x}
    sid = _stage_id_of(row)
    if ids and sid:
        return sid in ids
    return stage_hit(_stage_of(row), cfg.get(name_key)) and _pipeline_ok(row.meta or {}, cfg)


def _path_hit(meta, paths) -> bool:
    blob = f"{(meta or {}).get('opp_source') or ''} {(meta or {}).get('page_url') or ''}".lower()
    return any(len(str(p or "").strip()) >= 2 and str(p).strip().lower() in blob for p in (paths or []))


def _is_opt_in_context(row) -> bool:
    if str(getattr(row, "segment", None) or "").lower() in _OPT_IN_SEGMENTS:
        return True
    stage = _stage_of(row).lower()
    return "opt-in" in stage or "opt in" in stage


def is_seat_request(row, cfg) -> bool:
    """An opt-in that counts as a Forum seat request.

    A configured stage counts on its own, inside the configured pipeline. Otherwise an opt-in
    from one of the listed pages does. Sisu registrations stay on Justin's side.
    """
    meta = row.meta or {}
    if step_stage_hit(row, cfg, "requests"):
        return True
    if vip_channel(meta) == "sisu":
        return False
    if not _is_opt_in_context(row):
        return False
    if is_confirmed_seat(meta.get("to_stage") or meta.get("stage"), _stage_id_of(row)):
        return False
    return _path_hit(meta, cfg.get("seat_request_paths")) or (
        vip_channel(meta) == "spring" and any(
            p in ("/vip", "/guest-application") for p in (cfg.get("seat_request_paths") or [])))


def norm_name(value) -> str:
    """A name as it is compared: lower case, accents and punctuation dropped, spaces collapsed.

    "The Forum: Discovery-Call with  Matt" -> "the forum discovery call with matt". GoHighLevel
    names carry colons, dashes and double spaces that nobody types into a settings box."""
    text = unicodedata.normalize("NFKD", str(value or ""))
    text = "".join(ch for ch in text if not unicodedata.combining(ch)).lower()
    text = re.sub(r"[^\w\s]|_", " ", text)
    return " ".join(text.split())


def booking_matches(row, cfg, users: dict | None = None) -> bool:
    """A calendar appointment that counts as a booked call.

    A picked calendar id or team-member id matches exactly. A typed name matches when it
    appears, normalised, inside the calendar or team-member name. Nothing set at all means
    every synced appointment counts, as before."""
    names = [n for n in (norm_name(w) for w in (cfg.get("booking_calendars") or [])) if n]
    cal_ids = {str(x) for x in (cfg.get("booking_calendar_ids") or []) if x}
    user_ids = {str(x) for x in (cfg.get("booking_user_ids") or []) if x}
    if not (names or cal_ids or user_ids):
        return True
    meta = row.meta or {}
    if cal_ids and str(meta.get("calendar_id") or "") in cal_ids:
        return True
    if user_ids and (str(meta.get("assigned_user_id") or "") in user_ids
                     or str(meta.get("user_id") or "") in user_ids):
        return True
    if not names:
        return False
    hay = " | ".join(norm_name(x) for x in (
        meta.get("calendar_name"), meta.get("calendar_id"), meta.get("assigned_user"),
        meta.get("assigned_user_id"), (users or {}).get(str(meta.get("assigned_user_id") or "")),
        meta.get("user_name"), meta.get("user_id")) if x)
    return any(w in hay for w in names)


def _person_tags(rows) -> set[str]:
    out: set[str] = set()
    for row in rows:
        meta = row.meta or {}
        for bag in (meta.get("tags"), meta.get("forum_tags")):
            if isinstance(bag, str):
                bag = [bag]
            for t in bag or []:
                low = _norm(t)
                if low:
                    out.add(low)
    return out


def _person_emails(rows) -> set[str]:
    out: set[str] = set()
    for row in rows:
        for raw in (getattr(row, "email", None), (row.meta or {}).get("email")):
            low = str(raw or "").strip().lower()
            if low:
                out.add(low)
    return out


def excluded_reason(rows, cfg) -> str | None:
    """Why a person is a test contact, or None. Read from every row the person was joined from."""
    tags = {_norm(t) for t in (cfg.get("exclude_tags") or []) if _norm(t)}
    if tags:
        hit = sorted(tags & _person_tags(rows))
        if hit:
            return f"tag “{hit[0]}”"
    pieces = [str(p).strip().lower() for p in (cfg.get("exclude_email_contains") or []) if str(p or "").strip()]
    if pieces:
        for email in sorted(_person_emails(rows)):
            piece = next((p for p in pieces if p in email), None)
            if piece:
                return f"email contains “{piece}”"
    return None


def _net(row) -> float | None:
    try:
        gross = float(row.amount or 0)
    except (TypeError, ValueError):
        return None
    try:
        refunded = float((row.meta or {}).get("amount_refunded") or 0)
    except (TypeError, ValueError):
        refunded = 0.0
    return gross - refunded


def is_seat_payment(row, cfg) -> bool:
    """A succeeded, unrefunded, one-off charge of the seat price.

    A charge that belongs to a subscription is an installment of something else (a $997
    monthly membership would otherwise read as a seat every month)."""
    if str(getattr(row, "source", "") or "") not in _PAY_SOURCES:
        return False
    if str(row.status or "").strip().lower() != "succeeded":
        return False
    if (row.meta or {}).get("subscription_id"):
        return False
    net = _net(row)
    try:
        return net is not None and abs(net - float(cfg.get("paid_amount") or 0)) < 0.02
    except (TypeError, ValueError):
        return False


def has_paid_tag(tags, cfg) -> bool:
    wanted = [_norm(t) for t in (cfg.get("paid_tags") or []) if _norm(t)]
    have = [_norm(t) for t in (tags or []) if t]
    return any(w == h for w in wanted for h in have)


# ── event scope ──────────────────────────────────────────────────────────────────────────────
# Stage names are shared by every event now ("VIP: Call Booked" with no event prefix), so a
# stage alone cannot say which event an opportunity is for. A scope does: the GoHighLevel
# opportunity sources an event's opt-ins arrive with, and the event's own tags. Built by
# forum_event_ads.event_scope / scope_for; None means count everyone, as before.
def make_scope(*, sources=(), guest_tags=(), exact_tags=(), events=()) -> dict | None:
    """A scope from its parts, or None when it names nothing (nothing to scope by)."""
    def clean(values):
        out = []
        for v in values or []:
            low = _norm(v)
            if low and low not in out:
                out.append(low)
        return out
    scope = {"sources": clean(sources), "guest_tags": clean(guest_tags),
             "exact_tags": clean(exact_tags), "events": [str(e) for e in events or [] if e]}
    if not (scope["sources"] or scope["guest_tags"] or scope["exact_tags"]):
        return None
    return scope


def merge_scopes(scopes) -> dict | None:
    """One scope covering every scope given: a person in any of them is in. None when none."""
    real = [x for x in scopes or [] if x]
    if not real:
        return None
    return make_scope(sources=[v for x in real for v in x.get("sources") or []],
                      guest_tags=[v for x in real for v in x.get("guest_tags") or []],
                      exact_tags=[v for x in real for v in x.get("exact_tags") or []],
                      events=[v for x in real for v in x.get("events") or []])


def source_in_scope(row, scope: dict) -> bool | None:
    """Whether an opportunity row's GoHighLevel source is one of the scope's sources (case and
    spacing ignored). None when the row carries no source to judge."""
    src = _norm((row.meta or {}).get("opp_source"))
    if not src:
        return None
    return src in (scope.get("sources") or [])


def tags_in_scope(tags, scope: dict) -> bool:
    """Whether a person carries one of the event's tags. Guest tags match as substrings (the
    Event tab's rule: "... guest" also catches "... guest paid"); member and paid tags exactly."""
    have = {_norm(t) for t in tags or [] if _norm(t)}
    if not have:
        return False
    if have & set(scope.get("exact_tags") or []):
        return True
    return any(g in h for g in scope.get("guest_tags") or [] for h in have)


_OPP_KINDS = ("forum_stage_event", "recruiting")


# ── dates ────────────────────────────────────────────────────────────────────────────────────
def _date(raw) -> dt.date | None:
    if raw is None or raw == "":
        return None
    if isinstance(raw, dt.datetime):
        return raw.date()
    if isinstance(raw, dt.date):
        return raw
    try:
        return dt.date.fromisoformat(str(raw)[:10])
    except ValueError:
        return None


def _row_day(row) -> dt.date | None:
    if getattr(row, "occurred_on", None) is not None:
        return row.occurred_on
    meta = row.meta or {}
    return _date(meta.get("last_stage_change_at") or meta.get("booked") or meta.get("created_at"))


# ── identity ─────────────────────────────────────────────────────────────────────────────────
def _keys(row) -> list[str]:
    meta = row.meta or {}
    keys = []
    kind = getattr(row, "kind", None)
    contact = str(meta.get("contact_id") or "").strip().lower()
    if not contact and kind in ("forum_event_guest",):
        contact = str(getattr(row, "contact_id", "") or "").strip().lower()
    if contact:
        keys.append(f"c:{contact}")
    opp = str(meta.get("opp_id") or "").strip().lower()
    if not opp and kind == "recruiting":
        opp = str(row.external_id or "").strip().lower()
    if opp:
        keys.append(f"o:{opp}")
    email = str(getattr(row, "email", None) or meta.get("email") or "").strip().lower()
    if email and "@" in email:
        keys.append(f"e:{email}")
    if not keys:
        name = " ".join(str(getattr(row, "name", "") or "").lower().split())
        if name and name not in ("payment", "appt", "appointment", "unnamed"):
            keys.append(f"n:{name}")
    return keys


class _Union:
    def __init__(self):
        self.parent: dict[str, str] = {}

    def find(self, k: str) -> str:
        self.parent.setdefault(k, k)
        while self.parent[k] != k:
            self.parent[k] = self.parent[self.parent[k]]
            k = self.parent[k]
        return k

    def join(self, keys: list[str]) -> None:
        if not keys:
            return
        root = self.find(keys[0])
        for k in keys[1:]:
            other = self.find(k)
            if other != root:
                self.parent[other] = root


class _GuestRow:
    """A ForumEventGuest seen through the MetricRecord shape this module reads."""

    def __init__(self, g):
        self.kind = "forum_event_guest"
        self.contact_id = g.contact_id
        self.name = g.name
        self.email = None
        self.external_id = g.contact_id
        self.status = None
        self.amount = None
        self.source = "ghl"
        self.source_url = None
        self.segment = None
        self.occurred_on = None
        self.registered_on = g.registered_on
        self.meta = {"contact_id": g.contact_id, "stage": g.stage,
                     "opp_id": g.opportunity_id, "forum_tags": list(getattr(g, "tags", None) or [])}


# ── the list ─────────────────────────────────────────────────────────────────────────────────
async def _kind(s: AsyncSession, tenant_id, business_id, kind: str, source: str | None = None):
    q = select(MetricRecord).where(
        MetricRecord.tenant_id == tenant_id, MetricRecord.business_id == business_id,
        MetricRecord.kind == kind)
    if source:
        q = q.where(MetricRecord.source == source)
    return list((await s.execute(q)).scalars())


async def ghl_location_id(s: AsyncSession, tenant_id, business_id) -> str | None:
    q = select(Integration).where(Integration.tenant_id == tenant_id, Integration.provider == "ghl")
    integ = None
    if business_id:
        integ = (await s.execute(q.where(Integration.business_id == business_id).limit(1))).scalar_one_or_none()
    if integ is None:
        integ = (await s.execute(q.limit(1))).scalar_one_or_none()
    loc = (integ.config or {}).get("location_id") if integ is not None else None
    return str(loc) if loc else None


async def load_catalog(s: AsyncSession, tenant_id, ad_account_id=None) -> list[dict]:
    from ..models import Ad, AdCampaign
    qa = select(Ad).where(Ad.tenant_id == tenant_id)
    qc = select(AdCampaign).where(AdCampaign.tenant_id == tenant_id)
    if ad_account_id is not None:
        qa = qa.where(Ad.ad_account_id == ad_account_id)
        qc = qc.where(AdCampaign.ad_account_id == ad_account_id)
    ads = list((await s.execute(qa)).scalars())
    camps = list((await s.execute(qc)).scalars())
    return catalog_from(ads, camps)


def catalog_from(ads, campaigns) -> list[dict]:
    by_id = {c.id: c for c in campaigns}
    out = []
    for ad in ads:
        camp = by_id.get(ad.campaign_id)
        out.append({
            "external_id": str(ad.external_id or ""),
            "name": ad.name,
            "adset_name": ad.adset_name,
            "adset_external_id": str(getattr(ad, "adset_external_id", None) or "") or None,
            "campaign_external_id": str(camp.external_id) if camp and camp.external_id else "",
            "campaign_name": camp.name if camp else "",
        })
    return out


async def load_sources(s: AsyncSession, tenant_id, business_id) -> dict:
    """Every row the Forum funnel reads, once. Empty lists when there is no business."""
    if not business_id:
        return {"events": [], "recruiting": [], "appts": [], "bookings": [], "payments": [],
                "guests": [], "users": {}}
    from ..models import ForumEvent, ForumEventGuest
    events = await _kind(s, tenant_id, business_id, "forum_stage_event", "ghl")
    recruiting = await _kind(s, tenant_id, business_id, "recruiting", "ghl")
    appts = await _kind(s, tenant_id, business_id, "forum_appt_set", "ghl")
    bookings = await _kind(s, tenant_id, business_id, "forum_booking", "ghl")
    payments = [r for r in await _kind(s, tenant_id, business_id, "payment")
                if str(r.source or "") in _PAY_SOURCES]
    # Team-member names come with the booked-call calendar rows; they name the person on the
    # older appointment rows too, which only carry the member's id.
    users = {str((r.meta or {}).get("assigned_user_id")): str((r.meta or {}).get("assigned_user"))
             for r in bookings if (r.meta or {}).get("assigned_user_id") and (r.meta or {}).get("assigned_user")}
    from .forum_event import row_in_scope
    active = {e.id: e for e in (await s.execute(select(ForumEvent).where(
        ForumEvent.tenant_id == tenant_id, ForumEvent.business_id == business_id,
        ForumEvent.is_active.is_(True)))).scalars()}
    guest_rows = (await s.execute(select(ForumEventGuest).where(
        ForumEventGuest.tenant_id == tenant_id,
        ForumEventGuest.event_id.in_(list(active) or [None])))).scalars().all() if active else []
    # Only rows synced under each event's current tags carry this quarter's paid tags.
    guests = [_GuestRow(g) for g in guest_rows
              if getattr(g, "tags", None) and row_in_scope(active[g.event_id], g)]
    return {"events": events, "recruiting": recruiting, "appts": appts, "bookings": bookings,
            "payments": payments, "guests": guests, "users": users}


def _person_url(rows, location_id) -> str | None:
    for row in rows:
        url = getattr(row, "source_url", None) or (row.meta or {}).get("source_url")
        if url:
            return str(url)
    if location_id:
        from ..integrations.ghl import contact_url
        for row in rows:
            cid = (row.meta or {}).get("contact_id") or (
                row.contact_id if getattr(row, "kind", None) == "forum_event_guest" else None)
            if cid:
                return contact_url(location_id, cid)
    return None


_NAME_RANK = {"recruiting": 0, "forum_stage_event": 1, "forum_event_guest": 2, "payment": 3,
              "forum_booking": 4, "forum_appt_set": 5}


def _person_name(rows) -> str:
    for row in sorted(rows, key=lambda r: _NAME_RANK.get(getattr(r, "kind", ""), 9)):
        name = str(getattr(row, "name", None) or "").strip()
        if name and name.lower() not in ("payment", "unnamed"):
            return name
    return "Unnamed"


def _click(rows) -> dict:
    """The person's click: the opportunity snapshot first (the sync puts the contact's best
    click there), then stage events newest first, then anything else that carries UTMs."""
    ordered = sorted(rows, key=lambda r: (_NAME_RANK.get(getattr(r, "kind", ""), 9),
                                          -((_row_day(r) or dt.date.min).toordinal())))
    found = []
    for row in ordered:
        utms = contact_utms({"meta": row.meta or {}})
        if utms:
            found.append(utms)
    if not found:
        return {}
    return next((u for u in found if looks_like_meta(u)), found[0])


def build_people(src: dict, cfg: dict, start: dt.date, end: dt.date, catalog: list[dict] | None,
                 location_id: str | None = None, stats: dict | None = None,
                 scope: dict | None = None) -> list[dict]:
    """Everybody who reached a Forum step inside [start, end], with the step dates and the ad.

    Event-date basis: a person counts on a step when that step HAPPENED in the window. A seat
    request in October and a booked call in November is a November booking and an October
    request. Stage events with no date still count, as they always have. A paid tag with no
    payment on file is dated by the person's seat request, else their stage change.

    Test contacts (cfg exclude_tags / exclude_email_contains) are left out of every step. Pass
    `stats` to learn how many were hidden: stats["hidden"] and stats["hidden_reasons"].

    With a `scope` (make_scope), an opportunity counts only when its GoHighLevel source is one
    of the scope's sources or the person carries one of the event's tags; a calendar booking,
    a payment or a guest tag counts only for a person with such an opportunity or tag. People
    left with no step are counted in stats["out_of_scope"].
    """
    if stats is not None:
        stats.setdefault("hidden", 0)
        stats.setdefault("hidden_reasons", {})
        stats.setdefault("out_of_scope", 0)
    events, recruiting = src.get("events") or [], src.get("recruiting") or []
    appts, bookings = src.get("appts") or [], src.get("bookings") or []
    payments, guests = src.get("payments") or [], src.get("guests") or []
    users = src.get("users") or {}
    every = [*recruiting, *events, *appts, *bookings, *payments, *guests]
    uf = _Union()
    for row in every:
        uf.join(_keys(row))

    by_person: dict[str, dict] = {}

    def person(row) -> dict | None:
        keys = _keys(row)
        if not keys:
            return None
        root = uf.find(keys[0])
        p = by_person.setdefault(root, {"rows": [], "ev": {k: [] for k in STEPS}, "paid_tag": False})
        if row not in p["rows"]:
            p["rows"].append(row)
        return p

    def allowed(row) -> bool:
        """Inside the scope, or no scope at all. Judged on the person's every joined row."""
        if scope is None:
            return True
        p = person(row)
        if p is None:
            return False
        if "scope_tags" not in p:
            p["scope_tags"] = tags_in_scope(_person_tags(p["rows"]), scope)
            p["scope_any"] = p["scope_tags"] or any(
                getattr(r, "kind", None) in _OPP_KINDS and source_in_scope(r, scope)
                for r in p["rows"])
        if getattr(row, "kind", None) in _OPP_KINDS:
            own = source_in_scope(row, scope)
            # A row with no source of its own (an older seat stand-in) follows its person.
            return p["scope_tags"] or bool(own) or (own is None and p["scope_any"])
        return p["scope_any"]

    def add(row, step, day, via, *, undated_ok=False):
        p = person(row)
        if p is None:
            return
        if not allowed(row):
            p.setdefault("ev_out", {k: [] for k in STEPS})[step].append((day, via, undated_ok))
            return
        p["ev"][step].append((day, via, undated_ok))

    def mark_paid_tag(row, registered_on=None):
        p = person(row)
        if p is None:
            return
        if not allowed(row):
            p["paid_tag_out"] = True
            return
        p["paid_tag"] = True
        if registered_on is not None:
            p.setdefault("registered_on", registered_on)

    for row in every:
        person(row)

    for row in events:
        meta = row.meta or {}
        day = row.occurred_on
        if row.segment == "vip_guest_seat":
            if is_confirmed_seat(meta.get("to_stage"), _stage_id_of(row)):
                add(row, "seats", day, meta.get("to_stage") or "Confirmed", undated_ok=True)
            continue
        if is_seat_request(row, cfg):
            add(row, "requests", day, _stage_of(row) or meta.get("opp_source") or "Opt-in", undated_ok=True)
        if step_stage_hit(row, cfg, "booked"):
            add(row, "booked", day, _stage_of(row), undated_ok=True)
        if step_stage_hit(row, cfg, "paid"):
            add(row, "paid", day, _stage_of(row), undated_ok=True)

    for row in recruiting:
        meta = row.meta or {}
        changed = _date(meta.get("last_stage_change_at"))
        if is_seat_request(row, cfg):
            add(row, "requests", changed or _date(meta.get("created_at")), _stage_of(row))
        if step_stage_hit(row, cfg, "booked"):
            add(row, "booked", changed, _stage_of(row))
        if step_stage_hit(row, cfg, "paid"):
            add(row, "paid", changed, _stage_of(row))
        if has_paid_tag(meta.get("forum_tags") or meta.get("tags"), cfg):
            mark_paid_tag(row)

    for row in guests:
        if has_paid_tag((row.meta or {}).get("forum_tags"), cfg):
            mark_paid_tag(row, row.registered_on)

    for row in [*appts, *bookings]:
        if str(row.status or "").strip().lower() in _CANCELLED_APPT:
            continue
        if not booking_matches(row, cfg, users):
            continue
        meta = row.meta or {}
        label = meta.get("calendar_name") or meta.get("assigned_user") or meta.get("user_name") or "Calendar booking"
        add(row, "booked", row.occurred_on, f"{label} (calendar)")

    seen_charges: set = set()
    for row in payments:
        if not is_seat_payment(row, cfg):
            continue
        charge = str((row.meta or {}).get("charge_id") or "").strip()
        if charge and charge in seen_charges:
            continue
        if charge:
            seen_charges.add(charge)
        amount = cfg.get("paid_amount")
        add(row, "paid", row.occurred_on, f"${amount:,.0f} payment" if isinstance(amount, (int, float))
            else "Seat payment")

    out = []
    for root, p in by_person.items():
        rows = p["rows"]
        steps, via = {}, {}
        for step in STEPS:
            evidence = p["ev"][step]
            if step == "paid" and p["paid_tag"] and not any(d for d, _, _ in evidence):
                request_days = [d for d, _, _ in p["ev"]["requests"] if d]
                stage_days = [_date((r.meta or {}).get("last_stage_change_at")) for r in rows
                              if getattr(r, "kind", None) == "recruiting"]
                fallback = (min(request_days) if request_days else
                            next((d for d in stage_days if d), None) or p.get("registered_on"))
                evidence = [*evidence, (fallback, "Paid tag (no payment on file)", False)]
            elif step == "paid" and p["paid_tag"]:
                evidence = [(d, f"{v} + paid tag" if "tag" not in v else v, ok) for d, v, ok in evidence]
            hit = _window_hit(evidence, start, end)
            if hit:
                steps[step], via[step] = hit
        if not steps:
            if stats is not None and scope is not None and any(
                    _window_hit(ev, start, end) for ev in (p.get("ev_out") or {}).values()):
                stats["out_of_scope"] += 1
            continue
        hidden = excluded_reason(rows, cfg)
        if hidden:
            if stats is not None:
                stats["hidden"] += 1
                stats["hidden_reasons"][hidden] = stats["hidden_reasons"].get(hidden, 0) + 1
            continue
        click = _click(rows)
        match = explain_match(click, catalog)
        stage = ""
        snap = [r for r in rows if getattr(r, "kind", None) == "recruiting"]
        if snap:
            stage = _stage_of(snap[0])
        if not stage:
            evs = sorted((r for r in rows if getattr(r, "kind", None) == "forum_stage_event"),
                         key=lambda r: r.occurred_on or dt.date.min, reverse=True)
            stage = _stage_of(evs[0]) if evs else ""
        contact = next((str((r.meta or {}).get("contact_id")) for r in rows
                        if (r.meta or {}).get("contact_id")), None)
        email = next((str(getattr(r, "email", None) or (r.meta or {}).get("email"))
                      for r in rows if getattr(r, "email", None) or (r.meta or {}).get("email")), None)
        ad_name = None
        if match.get("ad") and catalog:
            ad_name = next((a.get("name") for a in catalog if str(a.get("external_id")) == match["ad"]), None)
        out.append({
            "id": root,
            "name": _person_name(rows),
            "email": email,
            "contact_id": contact,
            "url": _person_url(rows, location_id),
            "stage": stage or via.get("requests") or via.get("booked") or via.get("paid") or "",
            "steps": steps,
            "via": via,
            "campaign": match.get("campaign"),
            "adset": match.get("adset"),
            "ad": match.get("ad"),
            "ad_name": ad_name,
            "tie": match.get("method"),
            "why": match.get("reason"),
            "utm": {k[4:]: click.get(k) for k in ("utm_source", "utm_campaign", "utm_content", "utm_term", "utm_id")
                    if click.get(k)},
        })
    out.sort(key=lambda x: (x["name"] or "").lower())
    return out


def _window_hit(evidence, start: dt.date, end: dt.date):
    """(day, label) of the earliest evidence inside [start, end], else ("undated", label) for
    undated evidence that may count, else None."""
    hit = None
    for day, label, undated_ok in sorted(evidence, key=lambda e: (e[0] is None, e[0] or dt.date.min)):
        if day is None:
            if undated_ok and hit is None:
                hit = ("undated", label)
            continue
        if start <= day <= end:
            return (day.isoformat(), label)
    return hit


async def forum_people(s: AsyncSession, tenant_id, business_id, start, end, override,
                       ad_account_id=None, stats: dict | None = None,
                       scope: dict | None = None) -> list[dict]:
    if not business_id:
        return []
    cfg = forum_funnel_config(override)
    src = await load_sources(s, tenant_id, business_id)
    catalog = await load_catalog(s, tenant_id, ad_account_id)
    location = await ghl_location_id(s, tenant_id, business_id)
    return build_people(src, cfg, start, end, catalog, location, stats, scope)


# ── booked-call sync status ───────────────────────────────────────────────────────────────────
BOOKING_SYNC_KEY = "forum_booking_sync"     # on the GoHighLevel integration's config


async def booking_sync_status(s: AsyncSession, tenant_id, business_id) -> dict | None:
    """The last booked-call sync's diagnostics, as sync_forum_bookings stored them, plus one
    plain line for the screen. None when no sync has stored any yet."""
    if not business_id:
        return None
    integ = (await s.execute(select(Integration).where(
        Integration.tenant_id == tenant_id, Integration.provider == "ghl",
        Integration.business_id == business_id).limit(1))).scalar_one_or_none()
    diag = (integ.config or {}).get(BOOKING_SYNC_KEY) if integ is not None else None
    if not isinstance(diag, dict):
        return None
    return {**diag, "summary": booking_sync_line(diag)}


def booking_sync_line(diag: dict | None) -> str | None:
    if not isinstance(diag, dict):
        return None
    targets = diag.get("targets") or []
    n_t, n_a = len(targets), int(diag.get("appointments") or 0)
    line = (f"Last booking sync: matched {n_t} target{'' if n_t == 1 else 's'}, "
            f"{n_a} appointment{'' if n_a == 1 else 's'}.")
    warnings = [w for w in (diag.get("warnings") or []) if w]
    if warnings:
        line += " " + " ".join(warnings[:3])
    return line


# ── do the settings match anything in GoHighLevel? ───────────────────────────────────────────
STAGE_CHECK_KEY = "forum_stage_check"       # on the GoHighLevel integration's config, per account


def _stage_list(pipelines) -> list[dict]:
    out = []
    for p in pipelines or []:
        for st in (p or {}).get("stages") or []:
            if st and st.get("id"):
                out.append({"id": str(st.get("id")), "name": str(st.get("name") or ""),
                            "pipeline": str((p or {}).get("name") or "")})
    return out


def check_settings(cfg: dict, *, pipelines=None, calendars=None, users=None,
                   open_by_stage: dict | None = None) -> dict:
    """Which of the Forum funnel's stage and booking settings GoHighLevel actually has.

    `pipelines` is GoHighLevel's pipeline list (each with its stages), `calendars` and `users`
    are [{"id", "name"}]. A list passed as None was not read and is not judged. Pure: the sync
    logs and stores the result, Ads Settings shows it beside the pickers.

    A picked id GoHighLevel no longer has is a warning. A typed name that matches nothing is a
    warning when it is all the step has (new rows would read 0); once ids are picked for that
    step it is only a note, because the name still counts older rows saved under it."""
    labels = step_labels(cfg)
    open_by_stage = {str(k): int(v) for k, v in (open_by_stage or {}).items() if k}
    stages_out: list[dict] = []
    booking_out: list[dict] = []
    warnings: list[str] = []
    notes: list[str] = []

    if pipelines is not None:
        stages = _stage_list(pipelines)
        by_id = {st["id"]: st for st in stages}
        wanted_pipes = [_norm(x) for x in (cfg.get("pipelines") or []) if _norm(x)]
        if wanted_pipes and not any(
                _pipeline_ok({"pipeline": p.get("name")}, cfg) for p in pipelines or [] if p.get("name")):
            warnings.append("Pipeline " + ", ".join(f"“{x}”" for x in cfg.get("pipelines") or [])
                            + " matches no pipeline in GoHighLevel, so stage names match nothing.")
        for step, (id_key, name_key) in STAGE_KEYS.items():
            label = labels[step]
            ids = [str(x) for x in (cfg.get(id_key) or []) if x]
            for sid in ids:
                st = by_id.get(sid)
                stages_out.append({"step": step, "kind": "id", "value": sid,
                                   "matches": [dict(st, open=open_by_stage.get(sid, 0))] if st else []})
                if st is None:
                    warnings.append(f"{label} stage {sid} is not in GoHighLevel any more. Pick the stage again.")
            for name in cfg.get(name_key) or []:
                hits = [dict(st, open=open_by_stage.get(st["id"], 0)) for st in stages
                        if stage_hit(st["name"], [name]) and _pipeline_ok({"pipeline": st["pipeline"]}, cfg)]
                stages_out.append({"step": step, "kind": "name", "value": name, "matches": hits})
                if hits:
                    continue
                if ids:
                    notes.append(f"{label} stage name “{name}” matches no stage in GoHighLevel now. "
                                 "It still counts older rows saved under that name.")
                else:
                    warnings.append(f"{label} stage name “{name}” matches no stage in GoHighLevel, so new "
                                    f"{label.lower()}s by stage read 0. Pick the stage instead.")

    cal_ids = [str(x) for x in (cfg.get("booking_calendar_ids") or []) if x]
    user_ids = [str(x) for x in (cfg.get("booking_user_ids") or []) if x]
    if calendars is not None:
        cal_by_id = {str(c.get("id")): c for c in calendars if c.get("id")}
        for cid in cal_ids:
            c = cal_by_id.get(cid)
            booking_out.append({"kind": "calendar_id", "value": cid,
                                "matches": [{"id": cid, "name": c.get("name")}] if c else []})
            if c is None:
                warnings.append(f"Booking calendar {cid} is not in GoHighLevel any more. Pick the calendar again.")
    if users is not None:
        user_by_id = {str(u.get("id")): u for u in users if u.get("id")}
        for uid in user_ids:
            u = user_by_id.get(uid)
            booking_out.append({"kind": "user_id", "value": uid,
                                "matches": [{"id": uid, "name": u.get("name")}] if u else []})
            if u is None:
                warnings.append(f"Booking team member {uid} is not in GoHighLevel any more. Pick them again.")
    if calendars is not None or users is not None:
        pool = [*(calendars or []), *(users or [])]
        for name in cfg.get("booking_calendars") or []:
            want = norm_name(name)
            if not want:
                continue
            hits = [{"id": str(x.get("id")), "name": x.get("name")} for x in pool
                    if x.get("id") and want in norm_name(x.get("name"))]
            booking_out.append({"kind": "name", "value": name, "matches": hits})
            if hits:
                continue
            if cal_ids or user_ids:
                notes.append(f"Booking name “{name}” matches no calendar or team member in GoHighLevel now.")
            else:
                warnings.append(f"Booking name “{name}” matches no calendar or team member in GoHighLevel, "
                                "so no calendar bookings are read for it. Pick the calendar instead.")
    return {"stages": stages_out, "booking": booking_out, "warnings": warnings, "notes": notes}


def stage_check_lines(check: dict, labels: dict | None = None) -> list[str]:
    """The stage half of a check as log lines: what each setting matched, or that it matched
    nothing. Stage names and ids only: no person is named."""
    labels = labels or STEP_LABELS
    lines = []
    for item in (check or {}).get("stages") or []:
        label = labels.get(item.get("step"), item.get("step"))
        how = "id" if item.get("kind") == "id" else "name"
        hits = item.get("matches") or []
        if hits:
            found = "; ".join(f"“{h.get('name')}” [{h.get('id')}] in “{h.get('pipeline')}”, "
                              f"{int(h.get('open') or 0)} open" for h in hits)
            lines.append(f"{label} by {how} “{item.get('value')}”: {found}")
        else:
            lines.append(f"{label} by {how} “{item.get('value')}”: matches nothing")
    return lines


async def stage_check_status(s: AsyncSession, tenant_id, business_id, ad_account_id) -> dict | None:
    """The last sync's stage check for this ad account, as the sync stored it. None if none yet."""
    if not business_id or ad_account_id is None:
        return None
    integ = (await s.execute(select(Integration).where(
        Integration.tenant_id == tenant_id, Integration.provider == "ghl",
        Integration.business_id == business_id).limit(1))).scalar_one_or_none()
    stored = (integ.config or {}).get(STAGE_CHECK_KEY) if integ is not None else None
    if not isinstance(stored, dict):
        return None
    mine = (stored.get("accounts") or {}).get(str(ad_account_id))
    if not isinstance(mine, dict):
        return None
    return {"checked_at": stored.get("checked_at"), **mine}


# ── shaping for the drawers ──────────────────────────────────────────────────────────────────
def person_card(p: dict, step: str) -> dict:
    """One person as a drill row: the date of THIS step, the stage, the GHL link, the ad."""
    when = (p.get("steps") or {}).get(step) or "undated"
    if p.get("ad"):
        tied = f"Ad: {p.get('ad_name') or p['ad']}"
    elif p.get("adset") or p.get("campaign"):
        tied = "Campaign" + (" and ad set" if p.get("adset") else "") + " only. " + (p.get("why") or "")
    else:
        tied = f"Not tied to an ad. {p.get('why') or ''}".strip()
    return {
        "name": p.get("name") or "Unnamed",
        "email": p.get("email"),
        "reached": when,
        "stage": p.get("stage") or STEP_LABELS.get(step, ""),
        "detail": (p.get("via") or {}).get(step) or STEP_LABELS.get(step, ""),
        "url": p.get("url"),
        "ad_id": p.get("ad"),
        "utm_content": (p.get("utm") or {}).get("content"),
        "tied": tied.strip(),
        "tied_to_ad": bool(p.get("ad") or p.get("adset") or p.get("campaign")),
        "why": p.get("why"),
    }


def step_people(people: list[dict], step: str) -> list[dict]:
    return [person_card(p, step) for p in people if step in (p.get("steps") or {})]
