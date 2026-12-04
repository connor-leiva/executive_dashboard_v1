"""When a recruiting text may be sent, in the RECIPIENT'S time zone.

State telephone-solicitation laws limit the hours a business may text someone, measured in the
recipient's local time:

  Florida   8am-8pm, every day                       (Fla. Stat. 501.059)
  Oklahoma  8am-8pm, every day                       (Okla. Stat. tit. 15, 775C.1 et seq.)
  Texas     9am-9pm Mon-Sat, noon-9pm Sunday         (Tex. Bus. & Com. Code 301.051)

(Citations for orientation; counsel should confirm them and whether other rules - frequency
caps, state holidays - apply to how a workspace texts.)

One window satisfies all three, and it is what every text uses, wherever the recipient is:

  Monday-Saturday 9am-8pm, Sunday noon-8pm, recipient's local time.

A workspace's own quiet_hours can only NARROW that window, never widen it.

WHERE THE RECIPIENT IS. Not knowable for certain: a mobile number keeps its area code when
somebody moves. So every zone the evidence allows is collected - the phone number's zones AND the
contact's address state's zones - and a send is allowed only when it is inside the window in EVERY
one of them. With no evidence at all, that set is every US time zone (Eastern to Hawaii), which is
the most restrictive rule there is: on a weekday it leaves roughly 3pm-8pm Eastern.

This module decides timing only. Consent and do-not-contact are checked by the caller.
"""
from __future__ import annotations

import datetime as dt
import zoneinfo

# Monday-Saturday and Sunday floors, and the ceiling for every day. Hours, local time.
WEEKDAY_START, SUNDAY_START, END = 9, 12, 20

# Every zone a US state or DC observes. A state that spans two zones lists both, so an address
# alone never narrows the check to the more permissive one.
STATE_ZONES: dict[str, tuple[str, ...]] = {
    "AL": ("America/Chicago",), "AK": ("America/Anchorage", "America/Adak"),
    "AZ": ("America/Phoenix", "America/Denver"),            # Navajo Nation observes DST
    "AR": ("America/Chicago",), "CA": ("America/Los_Angeles",), "CO": ("America/Denver",),
    "CT": ("America/New_York",), "DE": ("America/New_York",), "DC": ("America/New_York",),
    "FL": ("America/New_York", "America/Chicago"), "GA": ("America/New_York",),
    "HI": ("Pacific/Honolulu",), "ID": ("America/Boise", "America/Los_Angeles"),
    "IL": ("America/Chicago",), "IN": ("America/Indiana/Indianapolis", "America/Chicago"),
    "IA": ("America/Chicago",), "KS": ("America/Chicago", "America/Denver"),
    "KY": ("America/New_York", "America/Chicago"), "LA": ("America/Chicago",),
    "ME": ("America/New_York",), "MD": ("America/New_York",), "MA": ("America/New_York",),
    "MI": ("America/Detroit", "America/Chicago"), "MN": ("America/Chicago",),
    "MS": ("America/Chicago",), "MO": ("America/Chicago",), "MT": ("America/Denver",),
    "NE": ("America/Chicago", "America/Denver"), "NV": ("America/Los_Angeles", "America/Denver"),
    "NH": ("America/New_York",), "NJ": ("America/New_York",), "NM": ("America/Denver",),
    "NY": ("America/New_York",), "NC": ("America/New_York",),
    "ND": ("America/Chicago", "America/Denver"), "OH": ("America/New_York",),
    "OK": ("America/Chicago", "America/Denver"),             # Kenton keeps Mountain time
    "OR": ("America/Los_Angeles", "America/Boise"), "PA": ("America/New_York",),
    "RI": ("America/New_York",), "SC": ("America/New_York",),
    "SD": ("America/Chicago", "America/Denver"), "TN": ("America/New_York", "America/Chicago"),
    "TX": ("America/Chicago", "America/Denver"),             # El Paso and Hudspeth are Mountain
    "UT": ("America/Denver",), "VT": ("America/New_York",), "VA": ("America/New_York",),
    "WA": ("America/Los_Angeles",), "WV": ("America/New_York",), "WI": ("America/Chicago",),
    "WY": ("America/Denver",),
    # Territories: only ever used when the address says so, never in the fallback.
    "PR": ("America/Puerto_Rico",), "VI": ("America/St_Thomas",), "GU": ("Pacific/Guam",),
    "AS": ("Pacific/Pago_Pago",), "MP": ("Pacific/Saipan",),
}
_TERRITORIES = {"PR", "VI", "GU", "AS", "MP"}
# No evidence: every zone in the 50 states and DC.
ALL_US_ZONES: tuple[str, ...] = tuple(sorted({
    z for st, zs in STATE_ZONES.items() if st not in _TERRITORIES for z in zs}))

_STATE_NAMES = {
    "alabama": "AL", "alaska": "AK", "arizona": "AZ", "arkansas": "AR", "california": "CA",
    "colorado": "CO", "connecticut": "CT", "delaware": "DE", "district of columbia": "DC",
    "florida": "FL", "georgia": "GA", "hawaii": "HI", "idaho": "ID", "illinois": "IL",
    "indiana": "IN", "iowa": "IA", "kansas": "KS", "kentucky": "KY", "louisiana": "LA",
    "maine": "ME", "maryland": "MD", "massachusetts": "MA", "michigan": "MI", "minnesota": "MN",
    "mississippi": "MS", "missouri": "MO", "montana": "MT", "nebraska": "NE", "nevada": "NV",
    "new hampshire": "NH", "new jersey": "NJ", "new mexico": "NM", "new york": "NY",
    "north carolina": "NC", "north dakota": "ND", "ohio": "OH", "oklahoma": "OK", "oregon": "OR",
    "pennsylvania": "PA", "rhode island": "RI", "south carolina": "SC", "south dakota": "SD",
    "tennessee": "TN", "texas": "TX", "utah": "UT", "vermont": "VT", "virginia": "VA",
    "washington": "WA", "west virginia": "WV", "wisconsin": "WI", "wyoming": "WY",
    "puerto rico": "PR", "guam": "GU",
}


def state_code(value: str | None) -> str | None:
    """"UT", "ut", "Utah" -> "UT". Anything unrecognised -> None (and so: no evidence)."""
    v = (value or "").strip()
    if not v:
        return None
    if v.upper() in STATE_ZONES:
        return v.upper()
    return _STATE_NAMES.get(v.lower())


def phone_zones(phone: str | None) -> set[str]:
    """The zones a phone number may be in, from the full number (longest-prefix match, which is
    finer than the area code where an area code straddles two zones). Empty if unknown."""
    if not phone:
        return set()
    try:
        import phonenumbers
        from phonenumbers import timezone as pn_tz
        num = phonenumbers.parse(phone, "US")
        if not phonenumbers.is_possible_number(num):
            return set()
        zones = pn_tz.time_zones_for_number(num)
    except Exception:  # noqa: BLE001 - unparseable is simply "no evidence"
        return set()
    return {z for z in zones if z and not z.startswith("Etc/")}


def evidence_zones(phone: str | None = None, state: str | None = None) -> list[str] | None:
    """What the sync stores: the zones the evidence supports, or None when there is none."""
    zones = set(phone_zones(phone))
    code = state_code(state)
    if code:
        zones.update(STATE_ZONES[code])
    return sorted(zones) or None


def contact_zones(phone: str | None = None, state: str | None = None) -> list[str]:
    """Every zone the recipient may be in. Never empty: no evidence means every US zone."""
    zones = set(phone_zones(phone))
    code = state_code(state)
    if code:
        zones.update(STATE_ZONES[code])
    if not zones:
        return list(ALL_US_ZONES)
    return sorted(zones)


def _zone(name: str):
    try:
        return zoneinfo.ZoneInfo(name)
    except Exception:  # noqa: BLE001
        return None


def window(start: int | None = None, end: int | None = None) -> tuple[int, int]:
    """The weekday window after a workspace's quiet_hours narrow it. Never wider than 9am-8pm."""
    s = max(WEEKDAY_START, int(start if start is not None else WEEKDAY_START))
    e = min(END, int(end if end is not None else END))
    return (s, e) if s < e else (WEEKDAY_START, END)


def allowed_at(when: dt.datetime, zones, start: int | None = None, end: int | None = None) -> bool:
    """Is `when` inside the window in every one of `zones`?"""
    s, e = window(start, end)
    resolved = [z for z in (_zone(n) for n in (zones or ALL_US_ZONES)) if z is not None]
    if not resolved:                               # every name unknown -> most restrictive
        resolved = [z for z in (_zone(n) for n in ALL_US_ZONES) if z is not None]
    for tz in resolved:
        local = when.astimezone(tz)
        floor = max(s, SUNDAY_START) if local.weekday() == 6 else s
        if not (floor <= local.hour < e):
            return False
    return True


_STEP = dt.timedelta(minutes=15)
_HORIZON = dt.timedelta(days=8)


def next_allowed(when: dt.datetime, zones, start: int | None = None,
                 end: int | None = None) -> dt.datetime | None:
    """The first moment at or after `when` that is inside the window everywhere, in UTC. None
    means `when` itself is fine. Every US zone is a whole-hour offset, so the window opens on a
    quarter-hour and a 15-minute walk finds it exactly."""
    when = when if when.tzinfo else when.replace(tzinfo=dt.timezone.utc)
    if allowed_at(when, zones, start, end):
        return None
    t = when.astimezone(dt.timezone.utc).replace(second=0, microsecond=0)
    t += dt.timedelta(minutes=(-t.minute) % 15)
    limit = when + _HORIZON
    while t <= limit:
        if allowed_at(t, zones, start, end):
            return t
        t += _STEP
    # Unreachable for any real set of US zones; refuse to guess rather than send at a bad hour.
    raise ValueError("No permitted sending time within eight days for these time zones.")
