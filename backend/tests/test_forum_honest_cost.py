"""Honest cost per step: the tied cost beside the all-people cost, test contacts hidden, step
labels from settings, and a Working / Not working / Too early chip that is never an action.

All names, emails, ids and amounts are invented.
"""
import datetime as dt

import pytest

from app.services import ads_rules as R
from app.services.ads_funnel_table import table_from
from app.services.forum_people import (DEFAULT_FORUM_FUNNEL, build_people, catalog_from,
                                       clean_forum_block, excluded_reason, forum_funnel_config,
                                       step_labels)
from tests.test_forum_funnel_table import END, START, _ins, _meta_ads, _rec, _src


def _people(cfg=None, stats=None, src=None):
    camps, ads = _meta_ads()
    return build_people(src or _src(), cfg or forum_funnel_config(None), START, END,
                        catalog_from(ads, camps), "loc1", stats)


# ── tied vs all ──────────────────────────────────────────────────────────────────────────
def test_the_total_has_a_tied_cost_and_says_why_it_differs():
    camps, ads = _meta_ads()
    out = table_from("ad", campaigns=camps, ads=ads, camp_insights=[],
                     ad_insights=[_ins(ad_id=11, spend=400.0), _ins(ad_id=12, spend=200.0)],
                     people=_people())
    totals = out["totals"]
    # Two paid seats in the window: one tied to the campaign by its link, one with no ad at all.
    assert totals["counts"]["paid"] == 2
    assert totals["tied"]["paid"] == 1 and totals["untied"]["paid"] == 1
    assert totals["cost_per"]["paid"] == round(totals["spend"] / 2, 2)
    assert totals["cost_per_tied"]["paid"] == round(totals["spend"] / 1, 2)
    assert totals["cost_per_tied"]["paid"] > totals["cost_per"]["paid"]
    note = totals["tied_note"]
    assert note.startswith("Not tied to an ad: ") and "1 paid seat" in note
    assert "member buying a guest seat" in note
    # Every row also carries its tied cost (equal to its own cost: a row's people are its own).
    for row in out["rows"]:
        assert "cost_per_tied" in row


def test_no_tied_note_when_everyone_is_tied():
    camps, ads = _meta_ads()
    dana_only = {**_src(), "payments": [], "recruiting": [r for r in _src()["recruiting"]
                                                      if r.name == "Dana Whitfield"],
                 "events": [e for e in _src()["events"] if e.name == "Dana Whitfield"],
                 "bookings": [], "appts": []}
    out = table_from("ad", campaigns=camps, ads=ads, camp_insights=[],
                     ad_insights=[_ins(ad_id=11, spend=400.0)], people=_people(src=dana_only))
    assert out["totals"]["tied_note"] is None
    assert out["totals"]["cost_per_tied"]["requests"] == out["totals"]["cost_per"]["requests"]


# ── test contacts ───────────────────────────────────────────────────────────────────────
def test_test_contacts_are_hidden_by_tag_or_email_and_counted():
    src = _src()
    src["recruiting"].append(_rec("recruiting", external_id="opp-test", name="Test Person",
                                  email="qa+test@example.org", status="open",
                                  meta={"contact_id": "c-test", "stage": "Dallas VIP: Opt-In (cart open)",
                                        "pipeline": "01.1 - Forum Main Sales Funnel",
                                        "last_stage_change_at": "2026-12-02T12:00:00Z"}))
    src["recruiting"].append(_rec("recruiting", external_id="opp-tag", name="Tagged Tester",
                                  status="open",
                                  meta={"contact_id": "c-tag", "stage": "Dallas VIP: Opt-In (cart open)",
                                        "pipeline": "01.1 - Forum Main Sales Funnel",
                                        "last_stage_change_at": "2026-12-02T12:00:00Z",
                                        "tags": ["internal test"]}))
    names = {p["name"] for p in _people(src=src)}
    assert {"Test Person", "Tagged Tester"} <= names          # defaults hide nobody

    cfg = forum_funnel_config({"forum": {"exclude_tags": ["Internal Test"],
                                         "exclude_email_contains": ["+test"]}})
    stats: dict = {}
    names = {p["name"] for p in _people(cfg=cfg, stats=stats, src=src)}
    assert not {"Test Person", "Tagged Tester"} & names
    assert {"Dana Whitfield", "Marcus Alvey"} <= names        # real people untouched
    assert stats["hidden"] == 2
    assert set(stats["hidden_reasons"]) == {"tag “internal test”", "email contains “+test”"}


def test_excluded_reason_and_the_settings_validation():
    cfg = forum_funnel_config({"forum": {"exclude_tags": ["qa"], "exclude_email_contains": ["@example.org"]}})
    row = _rec("recruiting", email="someone@EXAMPLE.org", meta={"tags": []})
    assert excluded_reason([row], cfg) == "email contains “@example.org”"
    assert excluded_reason([_rec("recruiting", meta={"tags": ["QA"]})], cfg) == "tag “qa”"
    assert excluded_reason([_rec("recruiting", email="real@person.test")], cfg) is None
    assert DEFAULT_FORUM_FUNNEL["exclude_tags"] == [] and DEFAULT_FORUM_FUNNEL["exclude_email_contains"] == []
    block = clean_forum_block({"exclude_tags": [" QA ", "qa", ""], "exclude_email_contains": ["+test"]})
    assert block["exclude_tags"] == ["qa"] and block["exclude_email_contains"] == ["+test"]
    # One setting per line is accepted as typed in the textarea; a one-letter piece is refused
    # because it would hide almost everybody.
    assert clean_forum_block({"exclude_tags": "qa\ndemo"})["exclude_tags"] == ["qa", "demo"]
    with pytest.raises(ValueError):
        clean_forum_block({"exclude_email_contains": ["@"]})
    with pytest.raises(ValueError):
        clean_forum_block({"exclude_tags": {"qa": 1}})
    with pytest.raises(ValueError):
        clean_forum_block({"exclude_email_contains": ["x" * 300]})


# ── labels ───────────────────────────────────────────────────────────────────────────────
def test_step_labels_come_from_settings():
    assert step_labels(forum_funnel_config(None))["requests"] == "Seat request"
    cfg = forum_funnel_config({"forum": {"labels": {"requests": "Abandoned cart", "paid": "Paid seat"}}})
    labels = step_labels(cfg)
    assert labels["requests"] == "Abandoned cart" and labels["booked"] == "Booked call"
    camps, ads = _meta_ads()
    out = table_from("ad", campaigns=camps, ads=ads, camp_insights=[],
                     ad_insights=[_ins(ad_id=11, spend=400.0)], people=_people(cfg=cfg), cfg=cfg)
    assert out["step_labels"]["requests"] == "Abandoned cart"
    with pytest.raises(ValueError):
        clean_forum_block({"labels": {"nonsense": "x"}})
    assert clean_forum_block({"labels": {"requests": "  Abandoned   cart "}})["labels"] == {
        "requests": "Abandoned cart"}


# ── the verdict chip ─────────────────────────────────────────────────────────────────────
def _row(**kw):
    base = {"spend": 600.0, "impressions": 20000, "leads": 0, "cpl": None,
            "counts": {"requests": 0, "booked": 0, "paid": 0}, "cost_per": {}}
    base.update(kw)
    return base


def test_too_early_below_the_minimum_delivery():
    v = R.row_verdict(_row(spend=10.0, impressions=300))
    assert v["key"] == "too_early" and "minimum delivery" in v["reason"]
    assert v["label"] == "Too early"


def test_too_early_while_meta_is_learning_with_hold_flag():
    today = dt.date(2026, 12, 8)
    v = R.row_verdict(_row(leads=40, cpl=15.0), learning_ends_on="2026-12-15", today=today)
    assert v["key"] == "too_early" and v["hold"] is True
    assert "Hold until learning ends" in v["reason"]
    after = R.row_verdict(_row(leads=40, cpl=15.0), learning_ends_on="2026-12-01", today=today)
    assert after["key"] == "working" and after["hold"] is False


def test_one_paid_seat_is_not_a_trend():
    v = R.row_verdict(_row(leads=1, cpl=600.0, counts={"requests": 1, "paid": 1},
                           cost_per={"requests": 600.0, "paid": 600.0}),
                      {"target_cost_per_paid": 1000})
    assert v["key"] == "too_early"


def test_working_and_not_working_by_targets_and_bands():
    good = R.row_verdict(_row(leads=6, cpl=50.0, counts={"requests": 4, "paid": 0},
                              cost_per={"requests": 150.0}), {"target_cost_per_request": 200})
    assert good["key"] == "working" and "under the $200 target" in good["reason"]
    bad = R.row_verdict(_row(leads=6, cpl=50.0, counts={"requests": 4, "paid": 0},
                             cost_per={"requests": 150.0}), {"target_cost_per_request": 100})
    assert bad["key"] == "not_working"
    burned = R.row_verdict(_row(spend=450.0))
    assert burned["key"] == "not_working" and "no Meta leads" in burned["reason"]
    banded = R.row_verdict(_row(leads=5, cpl=400.0))
    assert banded["key"] == "not_working" and "bad band" in banded["reason"]
    # Never an action: only these three keys exist.
    assert set(R.VERDICT_LABELS) == {"working", "not_working", "too_early"}


def test_untied_rows_and_rows_without_spend_get_no_chip():
    assert R.row_verdict({"untied": True, "spend": None}) is None
    assert R.row_verdict({"spend": None}) is None


def test_verdict_thresholds_come_from_settings_with_safe_defaults():
    s = R.verdict_settings(None)
    assert s["min_spend"] > 0 and s["min_impressions"] > 0 and s["min_paid"] == 5
    assert R.verdict_settings({"min_paid": 2})["min_paid"] == 2
    block = clean_forum_block({"verdict": {"min_paid": "3", "target_cost_per_paid": 800},
                               "learning_ends_on": "2026-12-15"})
    assert block["verdict"] == {"min_paid": 3, "target_cost_per_paid": 800.0}
    assert block["learning_ends_on"] == "2026-12-15"
    with pytest.raises(ValueError):
        clean_forum_block({"verdict": {"min_paid": 0}})
    with pytest.raises(ValueError):
        clean_forum_block({"learning_ends_on": "next week"})


def test_the_table_rows_carry_the_chip_and_the_brand_row_does_not():
    camps, ads = _meta_ads()
    cfg = forum_funnel_config({"forum": {"learning_ends_on": "2026-12-31"}})
    out = table_from("ad", campaigns=camps, ads=ads, camp_insights=[],
                     ad_insights=[_ins(ad_id=11, spend=400.0)], people=_people(cfg=cfg), cfg=cfg,
                     today=dt.date(2026, 12, 8))
    ad = next(r for r in out["rows"] if r["name"] == "Matt – Testimonial v2")
    assert ad["verdict"]["key"] == "too_early" and ad["verdict"]["hold"] is True
    assert out["learning"] == {"ends_on": "2026-12-31", "active": True}
    brand = table_from("brand", campaigns=camps, ads=ads, camp_insights=[_ins(campaign_id=1, spend=400.0)],
                       ad_insights=[], people=_people(cfg=cfg), cfg=cfg, today=dt.date(2026, 12, 8))
    assert all(r.get("verdict") is None for r in brand["rows"])
