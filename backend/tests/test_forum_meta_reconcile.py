"""Meta's counts beside GoHighLevel's, and tying people to ads when the link has no utm_id.

Every name, id and number here is invented.
"""
import datetime as dt
from types import SimpleNamespace as NS

import pytest

from app.services import meta_actions as M
from app.services.ads_funnel_table import table_from
from app.services.forum_people import build_people, catalog_from, clean_forum_block, forum_funnel_config
from app.services.sync import explain_match

CAMP_A, CAMP_B = "9100001", "9100002"


def _catalog():
    return [
        {"external_id": "ad-1", "name": "Hook – Testimonial", "adset_name": "Agents – Broad",
         "adset_external_id": "set-1", "campaign_external_id": CAMP_A, "campaign_name": "Seat Push A"},
        {"external_id": "ad-2", "name": "Hook – Carousel", "adset_name": "Agents – Broad",
         "adset_external_id": "set-1", "campaign_external_id": CAMP_A, "campaign_name": "Seat Push A"},
        {"external_id": "ad-3", "name": "Hook – Shared Name", "adset_name": "Lookalike",
         "adset_external_id": "set-2", "campaign_external_id": CAMP_A, "campaign_name": "Seat Push A"},
        {"external_id": "ad-4", "name": "Hook – Shared Name", "adset_name": "Retarget",
         "adset_external_id": "set-3", "campaign_external_id": CAMP_B, "campaign_name": "Seat Push B"},
        {"external_id": "ad-5", "name": "Solo creative", "adset_name": "Solo set",
         "adset_external_id": "set-4", "campaign_external_id": CAMP_B, "campaign_name": "Seat Push B"},
    ]


# ── item 4: no utm_id ─────────────────────────────────────────────────────────────────────
def test_only_utm_term_ties_the_ad_by_name():
    got = explain_match({"utm_source": "fb", "utm_term": "Hook – Testimonial"}, _catalog())
    assert got["ad"] == "ad-1" and got["adset"] == "set-1" and got["campaign"] == CAMP_A
    assert got["method"] == "ad name on the link" and got["reason"] is None
    # Encoded en dash and different case are the same name.
    got = explain_match({"utm_term": "hook%20%E2%80%93%20testimonial"}, _catalog())
    assert got["ad"] == "ad-1"


def test_campaign_name_without_utm_id_still_ties():
    got = explain_match({"utm_source": "meta", "utm_campaign": "Seat Push A",
                         "utm_content": "Agents – Broad", "utm_term": "Hook – Carousel"}, _catalog())
    assert got["ad"] == "ad-2" and got["method"] == "ad name on the link"


def test_a_shared_ad_name_is_narrowed_by_the_ad_set_name():
    got = explain_match({"utm_source": "meta", "utm_content": "Retarget", "utm_term": "Hook – Shared Name"},
                        _catalog())
    assert got["ad"] == "ad-4" and got["campaign"] == CAMP_B


def test_a_shared_ad_name_across_campaigns_says_why_and_ties_nothing():
    got = explain_match({"utm_source": "meta", "utm_term": "Hook – Shared Name"}, _catalog())
    assert got["ad"] is None and got["campaign"] is None and got["adset"] is None
    assert "no campaign (no utm_id or utm_campaign)" in got["reason"]
    assert "2 synced ads are named “Hook – Shared Name”" in got["reason"]


def test_only_the_ad_set_name_ties_the_ad_set_or_its_only_ad():
    solo = explain_match({"utm_source": "meta", "utm_content": "Solo set"}, _catalog())
    assert solo["ad"] == "ad-5" and solo["method"] == "the only ad in the ad set on the link"
    two = explain_match({"utm_source": "meta", "utm_content": "Agents – Broad"}, _catalog())
    assert two["ad"] is None and two["adset"] == "set-1" and two["campaign"] == CAMP_A
    assert "has 2 ads" in two["reason"]
    renamed = explain_match({"utm_source": "meta", "utm_content": "Agents – Broad",
                             "utm_term": "Hook – Old Name"}, _catalog())
    assert renamed["ad"] is None and renamed["adset"] == "set-1"
    assert "renamed" in renamed["reason"]


def test_clear_reasons_when_nothing_on_the_link_names_an_ad():
    none = explain_match({}, _catalog())
    assert none["reason"] == "The GoHighLevel contact has no ad details (no UTMs on the link or the contact)."
    source_only = explain_match({"utm_source": "meta"}, _catalog())
    assert "with no campaign or ad on the link" in source_only["reason"]
    unknown_term = explain_match({"utm_source": "meta", "utm_term": "Never Published"}, _catalog())
    assert unknown_term["ad"] is None
    assert unknown_term["reason"].startswith("The link has no campaign (no utm_id or utm_campaign), "
                                             "and no synced ad is named “Never Published”")
    unknown_set = explain_match({"utm_source": "meta", "utm_content": "Nobody's set"}, _catalog())
    assert "no synced ad set is named “Nobody's set”" in unknown_set["reason"]


def test_a_person_with_only_utm_term_is_tied_in_the_people_list():
    from tests.test_forum_funnel_table import _rec
    row = _rec("forum_stage_event", name="Term Only", occurred_on=dt.date(2026, 12, 2), segment="dallas_vip",
               meta={"opp_id": "opp-term", "contact_id": "c-term",
                     "to_stage": "Dallas VIP: Opt-In (cart open)", "utm_source": "fb",
                     "utm_term": "Hook – Testimonial"})
    nobody = _rec("forum_stage_event", name="No Link", occurred_on=dt.date(2026, 12, 2), segment="dallas_vip",
                  meta={"opp_id": "opp-none", "contact_id": "c-none",
                        "to_stage": "Dallas VIP: Opt-In (cart open)"})
    ads = [NS(external_id=a["external_id"], name=a["name"], adset_name=a["adset_name"],
              adset_external_id=a["adset_external_id"], campaign_id=1 if a["campaign_external_id"] == CAMP_A else 2)
           for a in _catalog()]
    camps = [NS(id=1, external_id=CAMP_A, name="Seat Push A"), NS(id=2, external_id=CAMP_B, name="Seat Push B")]
    people = {p["name"]: p for p in build_people({"events": [row, nobody]}, forum_funnel_config(None),
                                                 dt.date(2026, 12, 1), dt.date(2026, 12, 7),
                                                 catalog_from(ads, camps))}
    assert people["Term Only"]["ad"] == "ad-1" and people["Term Only"]["why"] is None
    assert people["No Link"]["ad"] is None and "no ad details" in people["No Link"]["why"]


# ── item 3: Meta saw N / GoHighLevel has M ────────────────────────────────────────────────
def _acts(**kw):
    return [{"action_type": k.replace("__", "."), "value": str(v)} for k, v in kw.items()]


def test_meta_action_settings_validate_and_default():
    assert M.meta_actions_in_force(None) == {"requests": ["lead"], "booked": ["schedule"], "paid": ["purchase"]}
    assert M.meta_actions_in_force({"booked": ["offsite_conversion.fb_pixel_custom"]})["booked"] == [
        "offsite_conversion.fb_pixel_custom"]
    assert M.clean_meta_actions({"booked": "Schedule\noffsite_conversion.fb_pixel_custom"}) == {
        "booked": ["schedule", "offsite_conversion.fb_pixel_custom"]}
    for bad in ({"seats": ["lead"]}, {"paid": ["not a type!"]}, {"paid": "a b"}, ["lead"]):
        with pytest.raises(ValueError):
            M.clean_meta_actions(bad)
    block = clean_forum_block({"meta_actions": {"paid": ["purchase", "offsite_conversion.custom.123"]}})
    assert block["meta_actions"] == {"paid": ["purchase", "offsite_conversion.custom.123"]}


def test_seen_types_and_per_day_per_ad_set_totals():
    ads_by_id = {1: NS(adset_external_id="set-1", adset_name="Agents – Broad"),
                 2: NS(adset_external_id="set-2", adset_name="Lookalike")}
    d1, d2 = dt.date(2026, 12, 1), dt.date(2026, 12, 2)
    rows = [NS(ad_id=1, occurred_on=d1, spend=40, actions=_acts(lead=3, schedule=1)),
            NS(ad_id=2, occurred_on=d1, spend=10, actions=_acts(lead=1)),
            NS(ad_id=1, occurred_on=d1, spend=5, actions=_acts(offsite_conversion__fb_pixel_custom=2)),
            NS(ad_id=1, occurred_on=d2, spend=20, actions={"data": _acts(purchase=1)}),
            NS(ad_id=99, occurred_on=d2, spend=1, actions=None)]
    seen = M.seen_action_types(rows)
    assert seen == {"lead": 4, "offsite_conversion.fb_pixel_custom": 2, "purchase": 1, "schedule": 1}
    out = M.by_day_and_adset(rows, ads_by_id, M.meta_actions_in_force(None))
    first = next(r for r in out if r["day"] == "2026-12-01" and r["adset_external_id"] == "set-1")
    assert first["spend"] == 45.0 and first["meta"] == {"requests": 3, "booked": 1, "paid": 0}
    assert any(r["adset_name"] == "(ad set not synced)" for r in out)       # kept, never dropped


def test_the_table_says_what_meta_saw_beside_each_step():
    from tests.test_forum_funnel_table import _ins, _meta_ads, _src
    camps, ads = _meta_ads()
    cfg = forum_funnel_config({"forum": {"meta_actions": {"booked": ["schedule", "offsite_conversion.fb_pixel_custom"],
                                                          "paid": []}}})
    people = build_people(_src(), cfg, dt.date(2026, 12, 1), dt.date(2026, 12, 7), catalog_from(ads, camps), "loc1")
    out = table_from("ad", campaigns=camps, ads=ads, camp_insights=[], cfg=cfg, people=people,
                     ad_insights=[_ins(ad_id=11, spend=400.0, actions=_acts(lead=4, schedule=1,
                                                                            offsite_conversion__fb_pixel_custom=2,
                                                                            purchase=1))])
    ad = next(r for r in out["rows"] if r["name"] == "Matt – Testimonial v2")
    assert ad["meta"] == {"requests": 4, "booked": 3, "paid": 0}     # paid not compared: empty list
    assert ad["meta_lines"]["requests"] == "Meta saw 4 / GoHighLevel has 1 seat request"
    assert ad["meta_lines"]["booked"] == "Meta saw 3 / GoHighLevel has 1 booked call"
    assert "paid" not in ad["meta_lines"]
    assert out["totals"]["meta"]["requests"] == 4
    assert out["meta_actions"]["paid"] == []
    assert out["meta_seen"]["offsite_conversion.fb_pixel_custom"] == 2
    untied = next(r for r in out["rows"] if r.get("untied"))
    assert untied["meta"] is None and untied["meta_lines"] == {}
