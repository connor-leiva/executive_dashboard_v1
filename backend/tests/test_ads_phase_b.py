"""Forum VIP and Edge ladders: named people, missing rungs stay blank, seats follow utm_content."""
import datetime as dt
import uuid

import pytest

from app.db import SessionLocal, engine
from app.models import Base, Business, Integration, MetricRecord, Tenant
from app.services.ads_brand_funnels import (
    apply_forum_override,
    build_brand_funnels,
    clean_forum_block,
    seats_by_ad,
)


@pytest.fixture
async def env():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    async with SessionLocal() as s:
        t = Tenant(slug=f"b-{uuid.uuid4().hex[:8]}", name="PhaseB")
        s.add(t)
        await s.flush()
        b = Business(tenant_id=t.id, key=f"f{uuid.uuid4().hex[:4]}", name="The Forum",
                     tag="mb", kind="membership", sort_order=0)
        s.add(b)
        await s.flush()
        s.add(Integration(tenant_id=t.id, provider="stripe_legacy", business_id=b.id,
                          status="connected"))
        await s.commit()
        yield {"tid": t.id, "bid": b.id}


def _row(env, **kw):
    base = dict(tenant_id=env["tid"], business_id=env["bid"], source="ghl", status="entered")
    base.update(kw)
    return MetricRecord(**base)


async def test_forum_and_edge_ladders_name_the_people_and_leave_attendance_blank(env):
    start, end = dt.date(2026, 11, 2), dt.date(2026, 11, 8)
    async with SessionLocal() as s:
        s.add_all([
            _row(env, kind="forum_stage_event", external_id="q1", name="Ada Lovelace",
                 email="ada@example.com", segment="vip_guest", occurred_on=start,
                 meta={"opp_id": "o1", "opp_source": "VIP Page", "utm_content": "120210"}),
            _row(env, kind="forum_stage_event", external_id="q2", name="Justin Guest",
                 segment="vip_guest", occurred_on=start,
                 meta={"opp_id": "o2", "opp_source": "Sisu"}),
            _row(env, kind="forum_stage_event", external_id="s1", name="Ada Lovelace",
                 email="ada@example.com", segment="vip_guest_seat", occurred_on=start,
                 meta={"opp_id": "o1", "to_stage": "VIP Guest: Confirmed", "utm_content": "120210"}),
            _row(env, kind="forum_stage_event", external_id="s2", name="Walk In",
                 segment="vip_guest_seat", occurred_on=start,
                 meta={"opp_id": "o3", "to_stage": "VIP Guest: Attended"}),
            _row(env, kind="onboarded", external_id="m1", name="Ada Lovelace",
                 email="ada@example.com", occurred_on=end, meta={"stage": "Onboarded"}),
            _row(env, kind="edge_registration", external_id="e1", name="Grace Hopper",
                 email="grace@example.com", status="registered", occurred_on=start),
            _row(env, source="stripe_legacy", kind="edge_subscription", external_id="sub1",
                 name="Grace Hopper", email="grace@example.com", status="active", amount=99,
                 meta={"start_date": "2026-11-04", "plan_name": "Edge Monthly"}),
        ])
        await s.commit()
        out = await build_brand_funnels(
            s, env["tid"], env["bid"], start, end,
            {"spend": 700, "clicks": 100, "leads": 10},
            {"spend": 200, "clicks": 40, "leads": 4})

    forum = {r["key"]: r for r in out["forum"]["rungs"]}
    assert forum["qualified"]["n"] == 1
    assert forum["qualified"]["people"][0]["name"] == "Ada Lovelace"
    # Meta's lead actions and Spring's guests are different denominators.
    # $700 / 10 Meta leads is not $700 / 1 Spring guest.
    assert forum["lead"]["n"] == 10
    assert forum["lead"]["cost_per"] == 70
    assert forum["qualified"]["cost_per"] == 700
    assert forum["seat"]["n"] == 1
    assert forum["seat"]["cost_per"] == 700
    assert forum["member"]["n"] == 1
    assert forum["member"]["cost_per"] == 700
    edge = {r["key"]: r for r in out["edge"]["rungs"]}
    assert edge["registered"]["n"] == 1
    assert edge["attended"]["missing"] is True and edge["attended"]["n"] is None
    assert edge["purchase"]["n"] == 1
    assert edge["purchase"]["people"][0]["name"] == "Grace Hopper"


async def test_invitation_opt_ins_booked_calls_and_paid_seats(env):
    """Dallas /invitation opt-ins are seat requests. A calendar booking and a $997
    charge are the next two rungs, and a saved stage list replaces the default
    without touching an account that never set one."""
    start, end = dt.date(2026, 11, 2), dt.date(2026, 11, 8)
    async with SessionLocal() as s:
        s.add_all([
            _row(env, kind="forum_stage_event", external_id="d1", name="Dana Whitfield",
                 email="dana@example.com", segment="dallas_vip", occurred_on=start,
                 meta={"opp_id": "dallas-1", "to_stage": "Dallas VIP: Opt-In (cart open)",
                       "page_url": "https://forummastermind.com/invitation?utm_content=120210",
                       "utm_content": "120210"}),
            _row(env, kind="forum_stage_event", external_id="old", name="Old Guest",
                 segment="vip_guest", occurred_on=start,
                 meta={"opp_id": "old-1", "opp_source": "forummastermind.com/guest-application"}),
            _row(env, kind="forum_stage_event", external_id="sisu", name="Justin Guest",
                 segment="vip_guest", occurred_on=start,
                 meta={"opp_id": "sisu-1", "opp_source": "Sisu",
                       "page_url": "https://forummastermind.com/invitation"}),
            _row(env, kind="recruiting", external_id="snap-1", name="Snapshot Only",
                 status="open",
                 meta={"stage": "Dallas VIP: Opt-In (cart open)",
                       "last_stage_change_at": "2026-11-04T15:00:00Z",
                       "utm_content": "999"}),
            _row(env, kind="recruiting", external_id="snap-old", name="Too Early",
                 status="open",
                 meta={"stage": "Dallas VIP: Opt-In (cart open)",
                       "last_stage_change_at": "2026-10-01T15:00:00Z"}),
            _row(env, kind="forum_appt_set", external_id="appt-1", name="Dana Whitfield",
                 email="dana@example.com", status="confirmed", occurred_on=start,
                 meta={"contact_id": "c-dana"}),
            _row(env, kind="forum_stage_event", external_id="booked-stage", name="Dana Whitfield",
                 email="dana@example.com", segment="dallas_vip", occurred_on=end,
                 meta={"opp_id": "dallas-1", "to_stage": "Dallas VIP: Call Booked"}),
            _row(env, kind="forum_appt_set", external_id="appt-cancel", name="No Show Cancelled",
                 status="cancelled", occurred_on=start, meta={}),
            _row(env, kind="payment", external_id="pay-997", name="Dana Whitfield",
                 email="dana@example.com", status="succeeded", amount=997, occurred_on=end,
                 meta={"charge_id": "ch_1", "amount_refunded": 0}),
            _row(env, source="stripe_legacy", kind="payment", external_id="pay-dup",
                 name="Dana Whitfield", email="dana@example.com", status="succeeded",
                 amount=997, occurred_on=end, meta={"charge_id": "ch_1"}),
            _row(env, kind="payment", external_id="pay-500", name="Small",
                 email="small@example.com", status="succeeded", amount=500, occurred_on=end,
                 meta={}),
            _row(env, kind="payment", external_id="pay-refund", name="Refunded",
                 email="back@example.com", status="succeeded", amount=997, occurred_on=end,
                 meta={"amount_refunded": 997}),
        ])
        await s.commit()
        out = await build_brand_funnels(
            s, env["tid"], env["bid"], start, end,
            {"spend": 997, "clicks": 40, "leads": 2},
            {"spend": 0, "clicks": 0, "leads": 0})

    forum = {r["key"]: r for r in out["forum"]["rungs"]}
    names = {p["name"] for p in forum["qualified"]["people"]}
    assert names == {"Dana Whitfield", "Old Guest", "Snapshot Only"}
    assert "Justin Guest" not in names
    assert any("ad 120210" in p["detail"] for p in forum["qualified"]["people"])
    assert forum["qualified"]["cost_per"] == pytest.approx(997 / 3)
    # The calendar booking and the "Call Booked" stage are the same person.
    assert forum["booked"]["n"] == 1
    assert forum["booked"]["missing"] is False
    assert "ad 120210" in forum["booked"]["people"][0]["detail"]
    assert forum["booked"]["cost_per"] == pytest.approx(997)
    # The Stripe copy of the same charge is not a second seat. $500 and a full refund are not.
    assert forum["paid"]["n"] == 1
    assert forum["paid"]["people"][0]["name"] == "Dana Whitfield"
    assert forum["paid"]["cost_per"] == pytest.approx(997)
    assert "ad 120210" in forum["paid"]["people"][0]["detail"]

    dana = next(p for p in forum["qualified"]["people"] if p["name"] == "Dana Whitfield")
    assert "120210" in dana["detail"]


def test_a_saved_forum_stage_list_replaces_only_the_keys_it_sets():
    saved = apply_forum_override(None, {"forum": {"booked_stages": ["Discovery call"]}})
    assert saved["forum"]["booked_stages"] == ["Discovery call"]
    assert "Dallas VIP: Opt-In (cart open)" in saved["forum"]["seat_request_stages"]
    assert "/invitation" in saved["forum"]["seat_request_paths"]
    cleared = apply_forum_override(saved, {"forum": None})
    assert "forum" not in (cleared or {})
    block = clean_forum_block({"paid_amount": "997"})
    assert block["paid_amount"] == 997


def test_an_ad_names_who_matched_and_says_when_the_link_has_no_id():
    from app.services.ads_brand_funnels import explain_lead_gap, who_for_ids
    audience = {
        "requests": [
            {"name": "Dana", "utm_content": "120210", "stage": "Dallas VIP: Opt-In (cart open)",
             "reached": "2026-11-02", "url": "https://app.gohighlevel.com/v2/location/loc/contacts/detail/c1"},
            {"name": "No Tag", "utm_content": None, "stage": "VIP Guest: Opt-In", "reached": "2026-11-03"},
        ],
        "booked": [
            {"name": "Dana", "utm_content": "120210", "stage": "Call booked", "reached": "2026-11-04"},
        ],
        "paid": [
            {"name": "Dana", "utm_content": "120210", "stage": "Paid seat", "reached": "2026-11-05",
             "url": "https://app.gohighlevel.com/v2/location/loc/contacts/detail/c1"},
        ],
        "seats": [],
    }
    bare = who_for_ids(audience, ["ad-bare"], meta_leads=4, ad_tagged=False)
    assert bare["leads"]["people"] == []
    assert bare["leads"]["note"] == (
        "Meta reported 4 leads; 0 matched to people in GoHighLevel "
        "because the ad link has no ad id.")
    assert "no ad id" in bare["booked"]["note"]
    tied = who_for_ids(audience, ["120210"], meta_leads=4, ad_tagged=True)
    assert [p["name"] for p in tied["leads"]["people"]] == ["Dana"]
    assert tied["leads"]["people"][0]["url"].endswith("/c1")
    assert tied["booked"]["n"] == 1 and tied["paid"]["n"] == 1
    assert "1 matched to a person" in tied["leads"]["note"]
    campaign = who_for_ids(audience, ["120210"], meta_leads=4, ad_tagged=True, scope="campaign")
    assert [p["name"] for p in campaign["leads"]["people"]] == ["Dana", "No Tag"]
    assert "no ad id on the contact" in campaign["leads"]["note"]
    assert explain_lead_gap(0, [], ad_tagged=True) == "Meta reported no leads in this window."


def test_seats_follow_utm_content_and_stay_blank_without_it():
    class Row:
        def __init__(self, content):
            self.meta = {"utm_content": content} if content else {}

    assert seats_by_ad([Row(None)], {"120210"}) is None
    assert seats_by_ad([Row("120210"), Row("other")], {"120210"}) == {"120210": 1}
