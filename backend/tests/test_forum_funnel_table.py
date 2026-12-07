"""The Forum funnel per person, and the brand / campaign / ad set / ad table built from it.

Live Dallas links: utm_campaign={{campaign.name}}, utm_content={{adset.name}},
utm_term={{ad.name}}, utm_id = campaign id, no ad id anywhere. Names use en dashes, sometimes
URL-encoded. Every count in the table is a list of people, and anyone who cannot be tied to an
ad lands on a row that says why.
"""
import datetime as dt
import uuid
from types import SimpleNamespace as NS

from httpx import ASGITransport, AsyncClient

from app.main import app
from app.services.forum_people import build_people, catalog_from, forum_funnel_config
from app.services.ads_funnel_table import table_from

START, END = dt.date(2026, 12, 1), dt.date(2026, 12, 7)
CAMP = "Forum Dallas – Guest Seat – Feb 2027"
ADSET = "Dallas – Agents 30-55"


def _rec(kind, **kw):
    base = dict(kind=kind, name=None, email=None, external_id=uuid.uuid4().hex, status=None,
                amount=None, source="ghl", source_url=None, segment=None, occurred_on=None, meta={})
    base.update(kw)
    return NS(**base)


def _meta_ads():
    camp = NS(id=1, external_id="2380001", name=CAMP, status="ACTIVE")
    other = NS(id=2, external_id="2380002", name="KB - The Shift - Dec2026", status="ACTIVE")
    ads = [
        NS(id=11, external_id="6001", name="Matt – Testimonial v2", campaign_id=1,
           adset_external_id="5001", adset_name=ADSET, status="ACTIVE"),
        NS(id=12, external_id="6002", name="Matt – Hook v3", campaign_id=1,
           adset_external_id="5001", adset_name=ADSET, status="ACTIVE"),
        NS(id=21, external_id="6101", name="Shift – Webinar", campaign_id=2,
           adset_external_id="5101", adset_name="Shift – Broad", status="ACTIVE"),
    ]
    return [camp, other], ads


def _ins(ad_id=None, campaign_id=None, spend=0.0, actions=None):
    return NS(ad_id=ad_id, campaign_id=campaign_id, spend=spend, impressions=1000,
              inline_link_clicks=20, leads=0, actions=actions or [])


def _src():
    link = ("https://forummastermind.com/invitation?utm_source=meta&utm_medium=cpc"
            "&utm_campaign=Forum%20Dallas%20%E2%80%93%20Guest%20Seat%20%E2%80%93%20Feb%202027"
            "&utm_content=Dallas%20%E2%80%93%20Agents%2030-55"
            "&utm_term=Matt%20%E2%80%93%20Testimonial%20v2&utm_id=2380001&fbclid=abc")
    dana = _rec("recruiting", external_id="opp-dana", name="Dana Whitfield", email="dana@example.com",
                status="open", source_url="https://app.gohighlevel.com/contacts/c-dana",
                meta={"contact_id": "c-dana", "stage": "Dallas VIP: Call Booked",
                      "pipeline": "01.1 - Forum Main Sales Funnel",
                      "last_stage_change_at": "2026-12-03T15:00:00Z", "page_url": link})
    dana_optin = _rec("forum_stage_event", name="Dana Whitfield", occurred_on=dt.date(2026, 12, 1),
                      segment="dallas_vip",
                      meta={"opp_id": "opp-dana", "contact_id": "c-dana",
                            "to_stage": "Dallas VIP: Opt-In (cart open)",
                            "pipeline": "01.1 - Forum Main Sales Funnel"})
    # Campaign named on the link, ad renamed since: tied to the campaign, the reason says so.
    marcus = _rec("forum_stage_event", name="Marcus Alvey", occurred_on=dt.date(2026, 12, 2),
                  segment="dallas_vip",
                  meta={"opp_id": "opp-marcus", "contact_id": "c-marcus",
                        "to_stage": "Dallas VIP: Opt-In (cart open)",
                        "utm_source": "meta", "utm_campaign": CAMP, "utm_id": "2380001",
                        "utm_term": "Matt – Old Name"})
    marcus_paid = _rec("payment", name="Marcus Alvey", email="marcus@example.com", status="succeeded",
                       amount=997, occurred_on=dt.date(2026, 12, 4),
                       meta={"contact_id": "c-marcus", "charge_id": "ch_m"})
    # No UTMs at all, and a paid tag but no payment on file.
    priya = _rec("recruiting", external_id="opp-priya", name="Priya Shah", status="open",
                 meta={"contact_id": "c-priya", "stage": "Dallas VIP: Opt-In (cart open)",
                       "pipeline": "01.1 - Forum Main Sales Funnel",
                       "last_stage_change_at": "2026-12-02T12:00:00Z",
                       "forum_tags": ["forum dallas feb 2027 guest", "forum dallas feb 2027 guest paid"]})
    # The same stage name in another pipeline is not a Forum seat request.
    other_pipe = _rec("recruiting", external_id="opp-x", name="Wrong Pipeline", status="open",
                      meta={"contact_id": "c-x", "stage": "Dallas VIP: Opt-In (cart open)",
                            "pipeline": "Recruiting Pipeline",
                            "last_stage_change_at": "2026-12-02T12:00:00Z"})
    # A $997 subscription installment is not a seat.
    member = _rec("payment", name="Monthly Member", email="m@example.com", status="succeeded",
                  amount=997, occurred_on=dt.date(2026, 12, 3), meta={"subscription_id": "sub_1"})
    # Matt Griner's calendar books Eli; another calendar's appointment does not count.
    eli_book = _rec("forum_booking", name="Eli Ross", status="confirmed", occurred_on=dt.date(2026, 12, 5),
                    meta={"contact_id": "c-eli", "assigned_user": "Matt Griner", "assigned_user_id": "u-matt"})
    other_appt = _rec("forum_appt_set", name="Someone Else", status="confirmed",
                      occurred_on=dt.date(2026, 12, 5),
                      meta={"contact_id": "c-else", "assigned_user_id": "u-other"})
    return {"events": [dana_optin, marcus], "recruiting": [dana, priya, other_pipe],
            "appts": [other_appt], "bookings": [eli_book], "payments": [marcus_paid, member],
            "guests": [], "users": {"u-matt": "Matt Griner"}}


def _people():
    camps, ads = _meta_ads()
    return build_people(_src(), forum_funnel_config(None), START, END, catalog_from(ads, camps), "loc1")


def test_each_person_is_counted_once_per_step_with_the_ad_or_the_reason():
    people = {p["name"]: p for p in _people()}
    assert set(people) == {"Dana Whitfield", "Marcus Alvey", "Priya Shah", "Eli Ross"}

    dana = people["Dana Whitfield"]
    assert dana["steps"] == {"requests": "2026-12-01", "booked": "2026-12-03"}
    assert dana["ad"] == "6001" and dana["adset"] == "5001" and dana["campaign"] == "2380001"
    assert dana["url"] == "https://app.gohighlevel.com/contacts/c-dana"

    marcus = people["Marcus Alvey"]
    assert marcus["steps"]["paid"] == "2026-12-04"
    assert marcus["ad"] is None and marcus["campaign"] == "2380001"
    assert "Old Name" in marcus["why"]

    priya = people["Priya Shah"]
    assert "paid" in priya["steps"] and priya["via"]["paid"].startswith("Paid tag")
    assert priya["campaign"] is None and "no ad details" in priya["why"]

    eli = people["Eli Ross"]
    assert eli["steps"] == {"booked": "2026-12-05"}
    assert "Matt Griner" in eli["via"]["booked"]


def test_the_ad_table_counts_people_and_puts_the_untied_on_their_own_rows():
    camps, ads = _meta_ads()
    lead = [{"action_type": "lead", "value": "4"}, {"action_type": "offsite_conversion.fb_pixel_lead", "value": "4"}]
    out = table_from("ad", campaigns=camps, ads=ads, camp_insights=[],
                     ad_insights=[_ins(ad_id=11, spend=400.0, actions=lead),
                                  _ins(ad_id=21, spend=100.0, actions=[{"action_type": "lead", "value": "2"}])],
                     people=_people())
    rows = {r["name"]: r for r in out["rows"]}
    ad = rows["Matt – Testimonial v2"]
    assert ad["leads"] == 4                                  # lead + pixel lead is ONE result
    assert ad["counts"] == {"requests": 1, "booked": 1, "paid": 0}
    assert ad["cost_per"]["requests"] == 400.0
    assert out["people"][ad["requests"][0]]["name"] == "Dana Whitfield"

    partial = rows["Ad set and ad not identified"]   # the link named no ad set either
    assert partial["counts"]["paid"] == 1 and "Old Name" in partial["note"]

    untied = [r for r in out["rows"] if r.get("untied")]
    assert sum(r["counts"]["requests"] for r in untied) == 1   # Priya
    assert sum(r["counts"]["booked"] for r in untied) == 1     # Eli (no link at all)
    assert all(r["note"] for r in untied)

    shift = rows["Shift – Webinar"]
    assert shift["forum"] is False and shift["counts"] == {"requests": 0, "booked": 0, "paid": 0}
    assert out["totals"]["counts"] == {"requests": 3, "booked": 2, "paid": 2}
    assert out["totals"]["tied"]["requests"] == 2


def test_campaign_and_brand_levels_roll_people_up_and_a_brand_filter_hides_the_forum_people():
    camps, ads = _meta_ads()
    ins = [_ins(campaign_id=1, spend=900.0, actions=[{"action_type": "lead", "value": "9"}]),
           _ins(campaign_id=2, spend=300.0, actions=[{"action_type": "lead", "value": "3"}])]
    out = table_from("campaign", campaigns=camps, ads=ads, camp_insights=ins, ad_insights=[],
                     people=_people())
    forum = next(r for r in out["rows"] if r["name"] == CAMP)
    assert forum["counts"] == {"requests": 2, "booked": 1, "paid": 1}
    assert forum["cost_per"]["paid"] == 900.0

    shift_only = table_from("campaign", campaigns=camps, ads=ads, camp_insights=ins, ad_insights=[],
                            people=_people(), brand=forum["brand"] + "-not")
    assert shift_only["rows"] == [] or all(not r.get("untied") for r in shift_only["rows"])

    brand = table_from("brand", campaigns=camps, ads=ads, camp_insights=ins, ad_insights=[],
                       people=_people())
    assert sum(r["spend"] or 0 for r in brand["rows"]) == 1200.0


def test_a_stage_in_another_pipeline_and_a_subscription_charge_do_not_count():
    names = {p["name"] for p in _people()}
    assert "Wrong Pipeline" not in names
    assert "Monthly Member" not in names
    assert "Someone Else" not in names


async def test_the_funnel_table_route_answers_for_the_owner():
    from tests.test_ads_api import _H, _owner_token, _seeded  # noqa: F401 - seeds the workspace
    from app.seed import seed
    await seed()
    tok = await _owner_token()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver") as c:
        r = await c.get("/api/v1/ads/funnel-table?period=30d&level=ad", headers=_H(tok))
    assert r.status_code == 200
    body = r.json()
    assert "rows" in body and "people" in body
