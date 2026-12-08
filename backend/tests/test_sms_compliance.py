"""Recruiting texts: recorded consent, and quiet hours in the RECIPIENT's time zone.

The window is Mon-Sat 9am-8pm and Sunday noon-8pm, local to the recipient, which satisfies
Florida and Oklahoma (8am-8pm) and Texas (9am-9pm, noon on Sunday) at once. Where the recipient
may be in several zones, every one of them has to be inside the window; with no evidence at all,
that is every US zone.
"""
import datetime as dt
import uuid
import zoneinfo

import pytest
from sqlalchemy import select

from app.db import SessionLocal
from app.models import RecruitingAction, RecruitingCandidate
from app.services import recruiting_actions as A
from app.services import recruiting_settings as RS
from app.services import recruiting_sync as RSync
from app.services import sms_compliance as C

from .test_recruiting_writeback import _body, _seeded, _setup  # noqa: F401 - module fixture

UTC = dt.timezone.utc
CT = zoneinfo.ZoneInfo("America/Chicago")
ET = zoneinfo.ZoneInfo("America/New_York")
MT = zoneinfo.ZoneInfo("America/Denver")
# 2026-09-24 is a Thursday, 2026-09-26 a Saturday, 2026-09-27 a Sunday.
THU, SAT, SUN = dt.date(2026, 9, 24), dt.date(2026, 9, 26), dt.date(2026, 9, 27)


def at(day: dt.date, hour: int, minute: int = 0, tz=CT) -> dt.datetime:
    return dt.datetime(day.year, day.month, day.day, hour, minute, tzinfo=tz)


def _cand(**over):
    """An unsaved candidate: check_compliance only reads attributes."""
    c = RecruitingCandidate(name="Dana Price", dnd={},
                            sms_consent_at=dt.datetime(2026, 9, 1, tzinfo=UTC),
                            sms_consent_source="ghl_tag:sms-consent", sms_zones=["America/Chicago"])
    for k, v in over.items():
        setattr(c, k, v)
    return c


_INTEG = type("I", (), {"config": {"quiet_hours": {"start": 8, "end": 21},
                                   "location_timezone": "America/Denver"}})()


# ── where the recipient is ──────────────────────────────────────────────────────────────────

def test_zones_come_from_the_phone_number_and_the_address():
    assert C.phone_zones("+1 801 555 0142") == {"America/Denver"}
    assert C.phone_zones("(212) 555-0100") == {"America/New_York"}
    assert C.phone_zones("not a phone") == set()
    assert C.state_code("Texas") == "TX" and C.state_code("tx") == "TX"
    assert C.state_code("Narnia") is None
    # A state that spans two zones contributes both, so an address never picks the lenient one.
    assert set(C.contact_zones(state="TX")) == {"America/Chicago", "America/Denver"}
    assert set(C.contact_zones(state="FL")) == {"America/New_York", "America/Chicago"}
    # Phone and address together: the union, because the person may be at either.
    assert set(C.contact_zones("+1 212 555 0100", "UT")) == {"America/New_York", "America/Denver"}


def test_no_evidence_means_every_us_zone():
    zones = C.contact_zones(None, None)
    assert zones == list(C.ALL_US_ZONES)
    assert {"America/New_York", "America/Los_Angeles", "Pacific/Honolulu"} <= set(zones)
    # Territories are never assumed - only used when the address says so.
    assert "Pacific/Guam" not in zones
    assert C.evidence_zones(None, None) is None


# ── the window ──────────────────────────────────────────────────────────────────────────────

def test_weekdays_and_saturday_run_9am_to_8pm():
    tx = ["America/Chicago"]
    assert not C.allowed_at(at(THU, 8, 59), tx)          # Florida/Oklahoma allow 8am; 9am is the floor
    assert C.allowed_at(at(THU, 9, 0), tx)
    assert C.allowed_at(at(THU, 19, 59), tx)
    assert not C.allowed_at(at(THU, 20, 0), tx)          # Texas allows 9pm; 8pm is the ceiling
    assert C.allowed_at(at(SAT, 9, 30), tx)


def test_texas_sunday_starts_at_noon():
    tx = ["America/Chicago"]
    assert not C.allowed_at(at(SUN, 9, 30), tx)
    assert not C.allowed_at(at(SUN, 11, 59), tx)
    assert C.allowed_at(at(SUN, 12, 0), tx)
    assert not C.allowed_at(at(SUN, 20, 0), tx)
    # A Sunday-morning send is held to noon the same day, not refused.
    assert C.next_allowed(at(SUN, 9, 30), tx) == at(SUN, 12, 0).astimezone(UTC)
    # Saturday night rolls to Sunday NOON, not Sunday 9am.
    assert C.next_allowed(at(SAT, 21, 0), tx) == at(SUN, 12, 0).astimezone(UTC)


def test_every_possible_zone_must_be_inside_the_window():
    """A Florida number may be in the panhandle (Central). 9:15 Eastern is 8:15 Central, so it
    waits until 9am Central = 10am Eastern."""
    fl = C.contact_zones("+1 850 555 0100", "FL")
    assert not C.allowed_at(at(THU, 9, 15, ET), fl)
    assert C.next_allowed(at(THU, 9, 15, ET), fl) == at(THU, 9, 0, CT).astimezone(UTC)
    # ...and at the other end, 7:30pm Central is 8:30pm Eastern: too late.
    assert not C.allowed_at(at(THU, 19, 30, CT), fl)


def test_unknown_recipients_get_the_most_restrictive_window():
    """Eastern to Hawaii: on a September weekday that is 3pm-8pm Eastern (9am-2pm Hawaii)."""
    every = C.contact_zones()
    assert not C.allowed_at(at(THU, 14, 59, ET), every)
    assert C.next_allowed(at(THU, 10, 0, ET), every) == at(THU, 15, 0, ET).astimezone(UTC)
    assert C.allowed_at(at(THU, 19, 59, ET), every)
    assert not C.allowed_at(at(THU, 20, 0, ET), every)
    # Sunday: noon in Hawaii is 6pm Eastern, so there is still a window, 6pm-8pm Eastern.
    assert C.next_allowed(at(SUN, 12, 0, ET), every) == at(SUN, 18, 0, ET).astimezone(UTC)


def test_a_workspace_can_narrow_the_window_but_never_widen_it():
    tx = ["America/Chicago"]
    assert C.window(6, 23) == (9, 20)
    assert not C.allowed_at(at(THU, 8, 30), tx, start=6, end=23)
    assert not C.allowed_at(at(THU, 20, 30), tx, start=6, end=23)
    assert not C.allowed_at(at(THU, 9, 30), tx, start=10, end=18)
    assert C.allowed_at(at(THU, 10, 0), tx, start=10, end=18)
    assert C.window(15, 11) == (9, 20), "an inverted window falls back to the default"


# ── consent ─────────────────────────────────────────────────────────────────────────────────

def test_a_text_without_recorded_consent_is_refused_even_inside_hours():
    with pytest.raises(A.WriteRefused) as e:
        A.check_compliance("send_sms", _cand(sms_consent_at=None), _INTEG, at(THU, 11))
    assert e.value.code == 422 and "no recorded consent" in e.value.reason
    assert "Dana" in e.value.reason


def test_consent_does_not_override_an_opt_out():
    with pytest.raises(A.WriteRefused) as e:
        A.check_compliance("send_sms", _cand(dnd={"sms": True}), _INTEG, at(THU, 11))
    assert "opted out of texts" in e.value.reason


def test_email_and_notes_do_not_need_text_consent():
    c = _cand(sms_consent_at=None)
    assert A.check_compliance("send_email", c, _INTEG, at(THU, 11, tz=MT)) == {}
    assert A.check_compliance("add_note", c, _INTEG, at(THU, 3)) == {}


def test_a_consented_text_is_held_in_the_recipients_zone_not_the_brokerages():
    """The brokerage is in Denver; the recipient is in Texas. 8:30am Central is 7:30am Mountain -
    the old location-clock rule would have held until 8am MOUNTAIN, which is 9am Central only by
    luck. The recipient's own clock decides."""
    held = A.check_compliance("send_sms", _cand(), _INTEG, at(THU, 8, 30))
    assert held["scheduled_at"] == at(THU, 9, 0).astimezone(UTC)
    assert A.check_compliance("send_sms", _cand(), _INTEG, at(THU, 10)) == {}
    # Unknown zones are not "the location's": they are every US zone.
    held = A.check_compliance("send_sms", _cand(sms_zones=None), _INTEG, at(THU, 10, tz=ET))
    assert held["scheduled_at"] == at(THU, 15, 0, ET).astimezone(UTC)


async def test_submit_records_a_refusal_when_consent_is_missing(monkeypatch):
    from app.config import settings
    monkeypatch.setattr(settings, "RECRUITING_WRITEBACK_ENABLED", True)
    async with SessionLocal() as s:
        t, _, user, _, cand = await _setup(s, dry=True)
        cand.sms_consent_at, cand.sms_consent_source = None, None
        await s.commit()
        body = _body(candidate_id=str(cand.id))
        with pytest.raises(A.WriteRefused) as e:
            await A.submit(s, t, user, body)
        assert e.value.code == 422
        row = (await s.execute(select(RecruitingAction).where(
            RecruitingAction.idempotency_key == body["idempotency_key"]))).scalars().first()
        assert row is not None and row.status == "refused" and "consent" in row.error


async def test_consent_withdrawn_before_a_retry_stops_the_text(monkeypatch):
    """Checked again immediately before ANY send: a queued retry whose recipient lost consent in
    the meantime is refused, and GHL is never called."""
    from app.config import settings
    monkeypatch.setattr(settings, "RECRUITING_WRITEBACK_ENABLED", True)
    called = []

    async def _no_ghl(*a, **kw):
        called.append(a)
        raise AssertionError("GHL was called for a text with no consent")
    monkeypatch.setattr("app.integrations.ghl.ghl_request", _no_ghl)

    async with SessionLocal() as s:
        t, integ, user, seat, cand = await _setup(s)
        integ.access_token_enc = None             # irrelevant: the check comes first
        row = RecruitingAction(
            tenant_id=t, idempotency_key=uuid.uuid4().hex, seat_id=seat.id, actor_user_id=user.id,
            candidate_id=cand.id, kind="send_sms", request={"message": "hi"}, status="queued",
            attempts=1, next_attempt_at=dt.datetime.now(UTC) - dt.timedelta(minutes=1))
        s.add(row)
        cand.sms_consent_at, cand.sms_consent_source = None, None
        await s.commit()
        await A._attempt(s, row, cand, integ, seat)
        assert row.status == "refused" and "consent" in row.error
    assert not called


async def test_a_retry_outside_the_window_is_scheduled_not_sent_now(monkeypatch):
    """A retry that comes round at 10pm for a Texas recipient is handed to GHL with a
    scheduledTimestamp for 9am, rather than sent at 10pm."""
    from app.config import settings
    from app.integrations import ghl
    monkeypatch.setattr(settings, "RECRUITING_WRITEBACK_ENABLED", True)
    sent = {}

    class _Resp:
        def json(self):
            return {"messageId": "m-1"}

    async def _capture(method, path, **kw):
        sent.update(kw.get("json") or {})
        return _Resp()
    monkeypatch.setattr(ghl, "ghl_request", _capture)

    monkeypatch.setattr(A, "_utcnow", lambda: at(THU, 22, 0).astimezone(UTC))

    async with SessionLocal() as s:
        t, integ, user, seat, cand = await _setup(s)
        from app.security import enc
        integ.access_token_enc = enc("pit")
        cand.sms_zones = ["America/Chicago"]
        row = RecruitingAction(
            tenant_id=t, idempotency_key=uuid.uuid4().hex, seat_id=seat.id, actor_user_id=user.id,
            candidate_id=cand.id, kind="send_sms", request={"message": "hi"}, status="queued",
            attempts=1)
        s.add(row)
        await s.commit()
        await A._attempt(s, row, cand, integ, seat)
    assert sent.get("scheduledTimestamp") == int(at(dt.date(2026, 9, 25), 9, 0).timestamp())


# ── where consent comes from ────────────────────────────────────────────────────────────────

def test_the_sync_records_consent_from_the_workspace_tag_and_drops_it_with_the_tag():
    now = dt.datetime(2026, 10, 1, tzinfo=UTC)
    row = RecruitingCandidate()
    RSync._apply_sms_consent(row, {"tags": ["Lead", "SMS-Consent"]}, "sms-consent", now)
    assert row.sms_consent_at == now and row.sms_consent_source == "ghl_tag:sms-consent"
    later = now + dt.timedelta(days=3)
    RSync._apply_sms_consent(row, {"tags": ["sms-consent"]}, "sms-consent", later)
    assert row.sms_consent_at == now, "first seen, not last seen"
    RSync._apply_sms_consent(row, {"tags": ["Lead"]}, "sms-consent", later)
    assert row.sms_consent_at is None and row.sms_consent_source is None
    # No tag configured: nothing is ever recorded.
    RSync._apply_sms_consent(row, {"tags": ["sms-consent"]}, "", later)
    assert row.sms_consent_at is None
    # Consent recorded some other way is not the tag's to withdraw.
    other = RecruitingCandidate(sms_consent_at=now, sms_consent_source="manual")
    RSync._apply_sms_consent(other, {"tags": []}, "sms-consent", later)
    assert other.sms_consent_at == now


def test_the_consent_tag_is_a_workspace_setting():
    assert RS.DEFAULTS["sms_consent_tag"] is None
    assert RS.clean_settings({"sms_consent_tag": "  sms-consent "})["sms_consent_tag"] == "sms-consent"
    assert RS.clean_settings({})["sms_consent_tag"] is None
