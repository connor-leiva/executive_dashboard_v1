"""Re-pointing an event at a new tag set, paid seats, and ticket revenue.

Live, the Q4 event was edited in place into The Forum Dallas (new key, goal 50, guest tag
"forum dallas feb 2027 guest", no member tag, price $997) and the tab kept showing Q4's
31 guests and 51 members. These tests pin the fix: the old rows stop counting the moment the
tags change, they are kept rather than deleted, and the goal counts PAID seats.
"""
import datetime as dt

from sqlalchemy import delete, select

from app.db import SessionLocal
from app.models import Business, ForumEvent, ForumEventGuest, ForumEventWeekly, MetricRecord
from app.services import forum_event as FE
from tests.test_forum_event import (  # noqa: F401 - _seeded is the module's autouse seed
    _api, _compute, _contact, _event, _opp, _seeded, _sync, _token,
)

DALLAS = "forum dallas feb 2027 guest"
PAID = "forum dallas feb 2027 guest paid"


async def _repoint(eid, **fields):
    """What the settings drawer does: edit the same event row, and stamp the tag change."""
    async with SessionLocal() as s:
        ev = (await s.execute(select(ForumEvent).where(ForumEvent.id == eid))).scalar_one()
        for k, v in fields.items():
            setattr(ev, k, v)
        ev.scope_changed_at = dt.datetime.now(dt.timezone.utc) + dt.timedelta(seconds=1)
        await s.commit()


async def test_editing_the_tags_stops_the_old_people_counting_and_keeps_their_rows():
    tid, eid = await _event()                       # Q4: 24 guests and 35 members, unstamped
    before = await _compute(tid, eid)
    assert before["registration"]["guests"] == 24
    await _repoint(eid, name="The Forum Dallas", slug="dallas-feb-2027", guest_goal=50,
                   guest_tags=[DALLAS], member_tags=[], vip_price=997)
    after = await _compute(tid, eid)
    reg = after["registration"]
    assert reg["guests"] == 0 and reg["paid"] == 0
    assert reg["members_registered"] is None, "no member tag: not tracked, not zero"
    assert after["sync"]["hidden_rows"] == 59
    assert after["sync"]["refreshing"] is True
    assert after["revenue"]["ticket_booked"] == 0
    async with SessionLocal() as s:
        kept = (await s.execute(select(ForumEventGuest).where(
            ForumEventGuest.event_id == eid))).scalars().all()
    assert len(kept) == 59, "the Q4 rows are kept"


async def test_the_sync_after_a_repoint_counts_only_the_new_tag_and_deletes_nothing_old(monkeypatch):
    tid, eid = await _event()
    await _repoint(eid, guest_tags=[DALLAS], member_tags=[], vip_price=997, guest_goal=50)
    contacts = [
        _contact("d1", DALLAS, PAID),                         # paid by tag
        _contact("d2", DALLAS),                               # paid by a $997 payment
        _contact("d3", DALLAS, "forum dallas feb 2027 guest comp"),   # comped
        _contact("d4", DALLAS),                               # opted in, not paid
        _contact("c1", "the forum q4 2026 guest rsvp"),       # a Q4 guest, not Dallas
    ]
    async with SessionLocal() as s:
        biz = (await s.execute(select(Business).where(Business.key == "springb"))).scalar_one()
        await s.execute(delete(MetricRecord).where(MetricRecord.tenant_id == tid,
                                                   MetricRecord.kind == "payment"))
        s.add_all([
            MetricRecord(tenant_id=tid, business_id=biz.id, source="ghl", kind="payment",
                         external_id="pay-d2", name="Person d2", amount=997, status="succeeded",
                         occurred_on=dt.date(2026, 12, 2), meta={"contact_id": "d2", "charge_id": "ch2"}),
            # A $997 installment of a subscription is not a seat.
            MetricRecord(tenant_id=tid, business_id=biz.id, source="ghl", kind="payment",
                         external_id="pay-d4", name="Person d4", amount=997, status="succeeded",
                         occurred_on=dt.date(2026, 12, 2),
                         meta={"contact_id": "d4", "subscription_id": "sub_x"}),
        ])
        await s.commit()
    stat = await _sync(monkeypatch, eid, tid, contacts, [_opp("o1", "d1", stage="s_conf")])
    assert stat["guests"] == 4
    assert stat["untagged"] == 0, "rows from the earlier tag set are not deleted"
    assert stat["kept_from_earlier_tags"] >= 58

    out = await _compute(tid, eid)
    reg = out["registration"]
    assert (reg["guests"], reg["paid"], reg["comped"], reg["unpaid"]) == (4, 2, 1, 1)
    assert reg["goal"] == 50 and reg["goal_basis"] == "paid" and reg["toward_goal"] == 2
    assert reg["pct_to_goal"] == round(2 / 50, 4)
    assert out["revenue"]["ticket_booked"] == 2 * 997
    assert out["revenue"]["ticket_collected"] == 997
    assert out["revenue"]["seat_goal_revenue"] == 50 * 997
    assert out["sync"]["refreshing"] is False

    tok = await _token()
    r = await _api("get", f"/api/v1/businesses/springb/events/{eid}/drill/event_paid", tok)
    assert r.status_code == 200, r.text
    paid = {row["name"]: row["paid"] for row in r.json()["rows"]}
    assert paid == {"Person d1": "Paid tag", "Person d2": "$997 payment on 2026-12-02"}
    r = await _api("get", f"/api/v1/businesses/springb/events/{eid}/drill/event_unpaid", tok)
    assert [row["name"] for row in r.json()["rows"]] == ["Person d4"]

    # A second pass with d4 untagged removes d4 only; the Q4 rows are still there.
    async with SessionLocal() as s:
        n_before = len((await s.execute(select(ForumEventGuest).where(
            ForumEventGuest.event_id == eid))).scalars().all())
    stat = await _sync(monkeypatch, eid, tid, contacts[:3])
    assert stat["untagged"] == 1
    async with SessionLocal() as s:
        n_after = len((await s.execute(select(ForumEventGuest).where(
            ForumEventGuest.event_id == eid))).scalars().all())
    assert n_after == n_before - 1


async def test_the_goal_can_count_every_guest_instead():
    tid, eid = await _event(goal_basis="guests")
    reg = (await _compute(tid, eid))["registration"]
    assert reg["goal_basis"] == "guests" and reg["toward_goal"] == 24


async def test_saving_new_tags_through_the_api_stamps_the_change_and_queues_a_refresh(monkeypatch):
    import app.routers.forum_events as R
    queued = []

    async def fake_resync(tenant_id, event_id):
        queued.append(event_id)

    monkeypatch.setattr(R, "resync_event", fake_resync)
    tid, eid = await _event()
    tok = await _token()
    r = await _api("put", f"/api/v1/businesses/springb/events/{eid}", tok,
                   json={"guest_tags": [DALLAS], "member_tags": [], "paid_tags": [PAID],
                         "goal_basis": "paid"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["registration"]["guests"] == 0, "Q4 people stop counting on save"
    assert body["sync"]["refreshing"] is True
    assert body["event"]["paid_tags"] == [PAID] and body["event"]["goal_basis"] == "paid"
    assert [str(x) for x in queued] == [str(eid)]

    # A goal-only edit is not a tag change: nothing hidden, nothing queued.
    queued.clear()
    tid, eid = await _event()
    r = await _api("put", f"/api/v1/businesses/springb/events/{eid}", tok, json={"guest_goal": 70})
    assert r.json()["registration"]["guests"] == 24 and queued == []

    r = await _api("put", f"/api/v1/businesses/springb/events/{eid}", tok, json={"goal_basis": "seats"})
    assert r.status_code == 400


def test_the_paid_tag_defaults_to_the_guest_tag_plus_paid():
    ev = ForumEvent(name="d", slug="d", guest_tags=["Forum Dallas Feb 2027 Guest"])
    assert FE.effective_paid_tags(ev) == [PAID]
    ev.paid_tags = ["VIP Paid"]
    assert FE.effective_paid_tags(ev) == ["vip paid"]


async def test_another_event_keeps_its_people_and_last_quarters_weeks_stop_showing(monkeypatch):
    """Ported from the parallel fix on this branch: an emptied member list must not still say
    51, last quarter's weekly row must not be this quarter's "was", and a second event's own
    people are untouched. Nothing is deleted to get there."""
    tid, eid = await _event(vip_price=997, guest_goal=50)
    async with SessionLocal() as s:
        ev = (await s.execute(select(ForumEvent).where(ForumEvent.id == eid))).scalar_one()
        s.add(ForumEventWeekly(tenant_id=tid, event_id=eid, week_start=dt.date(2026, 9, 21),
                               guests=31, members_registered=51, converted=0, guests_cum=31))
        other = ForumEvent(tenant_id=tid, business_id=ev.business_id, name="Q3", slug="q3-2026",
                           guest_tags=["q3 guest"], member_tags=["q3 member"], is_active=False)
        s.add(other)
        await s.flush()
        s.add(ForumEventGuest(tenant_id=tid, event_id=other.id, contact_id="q3",
                              kind="guest", name="Q3 Guest"))
        await s.commit()
        oid = other.id
    await _repoint(eid, guest_tags=[DALLAS], member_tags=[], declined_tags=[])

    stale = await _compute(tid, eid)
    reg = stale["registration"]
    assert (reg["guests"], reg["room"], reg["members_registered"]) == (0, 0, None)
    assert stale["revenue"]["ticket_booked"] == 0
    assert stale["momentum"]["guests"]["was"] in (None, 0)

    await _sync(monkeypatch, eid, tid, [
        _contact("p1", DALLAS, PAID, name="Paid One"),
        _contact("p2", DALLAS, PAID, name="Paid Two"),
        _contact("old", "the forum q4 2026 guest rsvp", name="Old Q4"),
        _contact("mem", "the forum q4 2026 rsvp", name="Old Member"),
    ])
    out = await _compute(tid, eid)
    reg = out["registration"]
    assert (reg["guests"], reg["room"], reg["paid"]) == (2, 2, 2)
    assert reg["members_registered"] is None
    # No member tag: no chase list either (merged in from the follow-up on main).
    assert reg["members_unanswered"] is None and reg["members_registered_pct"] is None
    assert out["revenue"]["ticket_booked"] == 1994
    async with SessionLocal() as s:
        other_names = {r.name for r in (await s.execute(select(ForumEventGuest).where(
            ForumEventGuest.event_id == oid))).scalars()}
        weeks = (await s.execute(select(ForumEventWeekly).where(
            ForumEventWeekly.event_id == eid))).scalars().all()
    assert other_names == {"Q3 Guest"}, "another event keeps its own people"
    assert any(w.members_registered == 51 for w in weeks), "last quarter's week is kept"
    assert out["momentum"]["guests"]["now"] == 2


def test_internal_keys_never_price_a_member_or_name_a_stage():
    assert FE.public_price_map({"_roster": "x", "PIF": {"acv": 12000}}) == {"PIF": {"acv": 12000}}
    assert "_roster" not in FE.effective_stage_map({"_roster": ["x"]})
