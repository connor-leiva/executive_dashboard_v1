"""Follow Up Boss client.

REST, Basic auth: the API key as the username, empty password. Base https://api.followupboss.com/v1.

PAGED WITH FUB'S `next` CURSOR, NOT OFFSET. FUB asks for `next` everywhere and enforces it deep
into a result set. The offset walk this replaced took eight minutes a run on the first live
account, every thirty minutes, and read every field of every person to use four of them -- so
`fields` asks for only what the app stores.

RATE LIMITS. 125 requests per 10 seconds without a registered system key. A 429 comes back with
Retry-After; the page is retried after it rather than failing a sync halfway through a walk. A
gateway error (502, 503, 504) is retried with a growing wait, as the legacy reporting client did.

`nextLink`. FUB's `_metadata` carries the cursor twice: `next`, a token, and `nextLink`, the whole
next URL. The lead-source walk follows `nextLink` the way the legacy dashboard did (`pages(...,
follow_link=True)`), and only when it points at the same host as the client -- the API key is never
sent anywhere else. Every other walk keeps the `next` token.

DATES ARE DATES. FUB sends ISO timestamps in UTC. Everything here returns `datetime`/`date`
objects, never the string: a string in a Date column is exactly what asyncpg refused on every
production run until this was rewritten, while the test suite -- which never ran the sync -- saw
nothing.
"""
from __future__ import annotations

import asyncio
import datetime as dt
from dataclasses import dataclass

import httpx

from ..config import settings

# Installed by tests (an httpx.MockTransport). None means the real network.
TRANSPORT: httpx.AsyncBaseTransport | None = None

PAGE = 100
MAX_RETRIES = 5
GATEWAY_ERRORS = (502, 503, 504)
# The wait between retries. A name of its own so a test can skip the waiting.
_sleep = asyncio.sleep

# Only what the app keeps. `name` is FUB's display name; first/last are the fallback when it is
# blank. `emails` is here for ONE reason -- it is the key that joins a FUB lead to a Sisu
# transaction and an Arive loan, which is how "did this Realtor.com lead finance with Sympli"
# gets answered. Only the primary address is stored (see map_person); no phones, no addresses.
PERSON_FIELDS = ",".join((
    "id", "name", "firstName", "lastName", "stage", "source", "contacted", "assignedUserId",
    "created", "updated", "lastActivity", "emails",
    # FUB's own assigned-to name, for a person whose FUB user Axcion does not hold as an agent: the
    # name the legacy lead-source report showed.
    "assignedTo",
    # One number, for What's Working's median-price row (lead-source spec phase 5). Not a reason
    # to keep anything else from the person payload.
    "price",
    # Read only to tell which of the workspace's CONFIGURED tracking tags a person carries
    # (services/tracking_tags). The list itself is never stored, logged or returned: tags are free
    # text an agent typed, notes included. map_person keeps the matching config keys and drops it.
    "tags",
))


@dataclass(frozen=True)
class FubCreds:
    """One tenant's Follow Up Boss account.

    This used to be a module-level tuple built from settings at IMPORT time, so every tenant
    shared one API key — and the key could not even be changed without a restart. Credentials
    now travel with the call.
    """
    api_key: str
    base_url: str = ""

    @property
    def auth(self) -> tuple[str, str]:
        # FUB uses Basic auth: the API key as the username, empty password.
        return (self.api_key, "")

    @property
    def base(self) -> str:
        return (self.base_url or settings.FUB_API_BASE).rstrip("/")


def client(creds: FubCreds) -> httpx.AsyncClient:
    """One connection for a whole walk, rather than a new client per page."""
    return httpx.AsyncClient(base_url=creds.base, auth=creds.auth, timeout=30,
                             transport=TRANSPORT)


async def get(c: httpx.AsyncClient, path: str, params: dict | None = None) -> dict:
    """GET one page, waiting out a 429 (and a gateway error) rather than failing the walk it
    belongs to. `path` may also be a whole URL on the client's own host: a `nextLink`."""
    for attempt in range(MAX_RETRIES + 1):
        r = await c.get(path, params=params)
        if r.status_code == 429 and attempt < MAX_RETRIES:
            try:
                wait = float(r.headers.get("Retry-After") or 0)
            except ValueError:
                wait = 0
            await _sleep(min(max(wait, 1.0), 30.0))
            continue
        if r.status_code in GATEWAY_ERRORS and attempt < MAX_RETRIES:
            await _sleep(min(2.0 ** attempt, 30.0))
            continue
        r.raise_for_status()
        return r.json()
    raise RuntimeError("unreachable")  # pragma: no cover -- the loop returns or raises


def _same_host(c: httpx.AsyncClient, link) -> bool:
    """A `nextLink` is followed only on the host this client was opened for."""
    if not isinstance(link, str) or not link.startswith(("http://", "https://")):
        return False
    try:
        return httpx.URL(link).host == c.base_url.host
    except (httpx.InvalidURL, ValueError):
        return False


async def pages(c: httpx.AsyncClient, path: str, key: str, params: dict | None = None,
                *, start: str | None = None, max_pages: int | None = None,
                follow_link: bool = False):
    """Yield (rows, next_token) page by page, following `_metadata.next`.

    `start` resumes a walk from a saved token; `max_pages` stops early, and the token yielded with
    the last page is where to resume. A token of None means the walk is complete.

    With `follow_link`, the token is `_metadata.nextLink` when FUB sends one on this host -- the
    whole next URL, query included, as the legacy client followed it -- else the `next` token.
    """
    base = {"limit": PAGE, **(params or {})}
    token, n = start, 0
    while True:
        if token and follow_link and _same_host(c, token):
            data = await get(c, token)
        else:
            data = await get(c, path, {**base, "next": token} if token else base)
        rows = data.get(key) or []
        meta = data.get("_metadata") or {}
        link = meta.get("nextLink")
        token = (link if follow_link and _same_host(c, link) else None) or meta.get("next") or None
        n += 1
        if not rows:
            token = None
        yield rows, token
        if token is None or (max_pages is not None and n >= max_pages):
            return


async def collect(creds: FubCreds, path: str, key: str, params: dict | None = None) -> list[dict]:
    out: list[dict] = []
    async with client(creds) as c:
        async for rows, _ in pages(c, path, key, params):
            out.extend(rows)
    return out


async def fub_users(creds: FubCreds) -> list[dict]:
    """Every user on the account. This stopped at the first 100 -- exactly 100 were stored for a
    team with more -- so nobody after them could ever be matched to a portal member."""
    return await collect(creds, "/users", "users")


async def fub_people(creds: FubCreds, **filters) -> list[dict]:
    """People, with only the fields the app keeps. `filters` are FUB's own query parameters."""
    return await collect(creds, "/people", "people", {"fields": PERSON_FIELDS, **filters})


# ── mapping ───────────────────────────────────────────────────────────────────────────────

def parse_ts(value) -> dt.datetime | None:
    """An FUB timestamp as an aware UTC datetime, or None."""
    if not value:
        return None
    try:
        d = dt.datetime.fromisoformat(str(value).strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    if d.tzinfo is None:
        d = d.replace(tzinfo=dt.timezone.utc)
    return d.astimezone(dt.timezone.utc)


def clip(value, length: int) -> str | None:
    """Text cut to its column. SQLite ignores a String(n) length and Postgres refuses the row."""
    if value is None:
        return None
    text = str(value).strip()
    return text[:length] if text else None


# Data contract this app needs (FUB fields -> these):
#   agents:  external_id, name, email, is_active
#   leads:   external_id, stage, agent_external_id, created_at_src (a date, in the workspace's
#            zone), email (the primary one, the attribution join key)
def map_user(u: dict) -> dict:
    name = u.get("name") or f'{u.get("firstName") or ""} {u.get("lastName") or ""}'.strip()
    return {
        "external_id": str(u.get("id")),
        "name": clip(name, 200) or f"FUB user {u.get('id')}",
        "email": clip((u.get("email") or "").lower(), 255),
        "is_active": (u.get("status") or "Active").lower() == "active",
    }


def map_task(t: dict, tz: dt.tzinfo = dt.timezone.utc) -> dict:
    """An open task. `dueDate` is the day it is due; `dueDateTime`, when FUB sends one, the time.
    A task with only a time is placed on the workspace's day for that time."""
    due_at = parse_ts(t.get("dueDateTime"))
    due_on = None
    raw = str(t.get("dueDate") or "")[:10]
    if raw:
        try:
            due_on = dt.date.fromisoformat(raw)
        except ValueError:
            due_on = None
    if due_on is None and due_at is not None:
        due_on = due_at.astimezone(tz).date()
    person = t.get("personId")
    assigned = t.get("assignedUserId")
    return {
        "external_id": str(t.get("id")),
        "person_external_id": str(person) if person not in (None, 0, "0", "") else None,
        "agent_external_id": str(assigned) if assigned not in (None, 0, "0", "") else None,
        "name": clip(t.get("name"), 300),
        "task_type": clip(t.get("type"), 40),
        "due_on": due_on,
        "due_at": due_at,
    }


def primary_email(p: dict) -> str | None:
    """The one address to keep, lowercased.

    FUB holds a LIST per person and the order is not the priority: the flagged primary can be
    second or third. Taking `emails[0]` therefore picks a stale or secondary address often enough
    to break a join silently, which is the failure this helper exists to prevent. Falls back to
    the first address with a value, then to the older flat `primaryEmail`/`email` shapes that
    some FUB payloads still use.
    """
    rows = p.get("emails")
    if isinstance(rows, list):
        for want_primary in (True, False):
            for row in rows:
                if not isinstance(row, dict):
                    continue
                if want_primary and not row.get("isPrimary"):
                    continue
                value = (row.get("value") or "").strip().lower()
                if value:
                    return clip(value, 255)
    flat = (p.get("primaryEmail") or p.get("email") or "").strip().lower()
    return clip(flat, 255) or None


def _assigned_name(p: dict) -> str | None:
    """FUB's `assignedTo`: a name string, or on some payloads an object with one."""
    v = p.get("assignedTo")
    if isinstance(v, dict):
        v = v.get("name") or " ".join(x for x in (v.get("firstName"), v.get("lastName")) if x)
    return clip(str(v).strip(), 120) if v not in (None, "", 0) else None


def map_person(p: dict, tz: dt.tzinfo = dt.timezone.utc, link_base: str | None = None,
               tags: dict | None = None) -> dict:
    """One FUB person as the lead row's fields. `link_base` is the account's people URL
    (`https://{domain}.followupboss.com/2/people/view`), known once `/identity` has been read.

    `tags` is the workspace's tracking-tag config (Integration.config["tracking_tags"]). With it,
    `tracking_tags` is the list of config KEYS whose tag this person carries -- never the tags
    themselves. It is None, meaning "leave what is stored alone", when no config is passed, tracking
    is off, no tag is set, or the payload carries no `tags` list."""
    from ..services import tracking_tags as _tt     # the matcher; imported late to stay a leaf here
    assigned = p.get("assignedUserId")
    created = parse_ts(p.get("created") or p.get("createdAt"))
    name = p.get("name") or f'{p.get("firstName") or ""} {p.get("lastName") or ""}'.strip()
    contacted = p.get("contacted")
    return {
        "external_id": str(p.get("id")),
        "stage": clip(p.get("stage"), 80),
        # 0 means "nobody" in FUB's payloads as well as null.
        "agent_external_id": str(assigned) if assigned not in (None, 0, "0", "") else None,
        # The day it arrived in the WORKSPACE's calendar, which is what a period filter means: a
        # lead at 11pm Mountain on the 30th belongs to that month, not to the UTC date after it.
        "created_at_src": created.astimezone(tz).date() if created else None,
        "name": clip(name, 200),
        "origin": clip(p.get("source"), 120),
        "email": primary_email(p),
        "contacted": bool(contacted) if contacted is not None else None,
        "src_created_at": created,
        "src_updated_at": parse_ts(p.get("updated")),
        "last_activity_at": parse_ts(p.get("lastActivity")),
        "price": coerce_price(p.get("price")),
        "assigned_name": _assigned_name(p),
        "src_url": clip(f"{link_base}/{p.get('id')}", 255) if link_base and p.get("id") else None,
        "tracking_tags": _tt.match(p, _tt.active(tags)) if tags is not None else None,
    }


def link_base(account_domain: str | None) -> str | None:
    """The account's people URL, from the domain `/identity` reports -- never a host in code."""
    domain = (account_domain or "").strip()
    return f"https://{domain}.followupboss.com/2/people/view" if domain else None


async def count_people(c: httpx.AsyncClient, params: dict) -> tuple[int, dict | None]:
    """How many people FUB holds for a filter, and the first of them: one request, `limit=1`.
    The legacy dashboard's variant probe. The total is FUB's `_metadata.total`."""
    data = await get(c, "/people", {"limit": 1, "fields": "id,source,created", **params})
    rows = data.get("people") or []
    total = (data.get("_metadata") or {}).get("total")
    try:
        total = int(total)
    except (TypeError, ValueError):
        total = len(rows)
    return total, (rows[0] if rows else None)


def coerce_price(value) -> float | None:
    """FUB's `price`: sometimes a number, sometimes "$485,000", often absent. None unless positive."""
    if value in (None, "", 0, "0") or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value) if value > 0 else None
    cleaned = str(value).replace("$", "").replace(",", "").strip()
    try:
        v = float(cleaned)
    except ValueError:
        return None
    return v if v > 0 else None


# ── activity: calls, texts, email events, appointments (lead-source spec §4.5, phase 2) ─────
#
# Read per PERSON (`personId`), because that is the filter every one of these endpoints is
# documented to take and the one the legacy report used. The sync only ever asks for people inside
# an active lead-source group, a bounded slice per run (services/fub_sync._activity).
#
# NOTHING BUT FACTS. A call keeps its direction, time, duration and whether it carried a note; the
# note itself, the recording and the numbers are dropped here, before anything is stored.

ACTIVITY_ENDPOINTS = (
    ("call", "/calls", "calls"),
    ("text", "/textMessages", "textMessages"),
    ("email", "/emEvents", "emEvents"),
    ("appointment", "/appointments", "appointments"),
    # Deals, read per person as the legacy report read them: the pipeline counts an offer from a
    # deal's stage, and the cohort table a close from its status, before Sisu has the deal.
    ("deal", "/deals", "deals"),
)
LIVE_OUTCOMES = ("met", "kept", "completed")
SENT_EMAIL = ("sent", "delivered")


def _direction(row: dict) -> str:
    d = str(row.get("direction") or "").strip().lower()
    if d in ("outbound", "inbound"):
        return d
    inc = row.get("isIncoming")
    if isinstance(inc, bool):
        return "inbound" if inc else "outbound"
    if str(inc).strip().lower() in ("true", "1"):
        return "inbound"
    if str(inc).strip().lower() in ("false", "0"):
        return "outbound"
    return "unknown"


def map_activity(kind: str, row: dict, person_id) -> dict | None:
    """One FUB activity row as a crm_activity row, or None when it is not a touch at all.

    The live rules, verbatim from the legacy report (and its reason): a call is LIVE when it has a
    duration OR a note. FUB's manually logged calls report duration 0 even when a conversation
    happened -- the audit that found it was a 0-second call noted "Spoke to Bryn / looking for 2 to
    3 bed up to 350K" -- and a voicemail almost never gets a note. Texts and sent emails are always
    an attempt. An appointment is live when its outcome is met, kept or completed.
    """
    ext = row.get("id")
    if ext in (None, ""):
        return None
    base = {"kind": kind, "external_id": str(ext)[:64], "person_external_id": str(person_id)[:64],
            "duration_sec": None, "has_note": False, "outcome": None, "is_live": False,
            "deal_stage": None, "deal_status": None}
    if kind == "call":
        try:
            dur = float(row.get("duration") or 0)
        except (TypeError, ValueError):
            dur = 0.0
        has_note = bool(str(row.get("note") or "").strip())
        return {**base, "channel": "call", "direction": _direction(row),
                "occurred_at": parse_ts(row.get("created")), "duration_sec": dur,
                "has_note": has_note, "is_live": dur > 0 or has_note}
    if kind == "text":
        return {**base, "channel": "text", "direction": _direction(row),
                "occurred_at": parse_ts(row.get("created"))}
    if kind == "email":
        if str(row.get("type") or row.get("event_type") or "").strip().lower() not in SENT_EMAIL:
            return None                                # opens and clicks are the reader, not a touch
        return {**base, "channel": "email", "direction": "outbound",
                "occurred_at": parse_ts(row.get("occurred") or row.get("created"))}
    if kind == "appointment":
        outcome = str(row.get("outcome") or "").strip().lower() or None
        return {**base, "channel": "appt", "direction": "unknown",
                "occurred_at": parse_ts(row.get("start") or row.get("startTime")),
                "outcome": clip(outcome, 60), "is_live": outcome in LIVE_OUTCOMES}
    if kind == "deal":
        # The legacy client read `stage`; FUB's deals payload names it `stageName`. Either is kept.
        stage = str(row.get("stageName") or row.get("stage") or "").strip().lower() or None
        status = str(row.get("status") or "").strip().lower() or None
        return {**base, "channel": "deal", "direction": "unknown",
                "occurred_at": parse_ts(row.get("actualCloseDate") or row.get("closeDate")),
                "deal_stage": clip(stage, 80), "deal_status": clip(status, 40)}
    return None
