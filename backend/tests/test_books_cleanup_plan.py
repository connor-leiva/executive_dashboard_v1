"""Books Cleanup -- the Plan: what the Forum costs today, what it has to make, three member plans over a period the
owners pick, and the locked budget against what was actually spent (services/cleanup_plan.py).

On the invented three-company file (test_books_cleanup.py) the club is the membership company. Its corrected months
are round: $900 of dues a month, and $300 ads, $550 staff, $30 software and $50 card fees (plus a $200 event in March).
A hand-built block from its members' records stands in for the CRM: 10 members today paying $1,200 a year on average,
90% renewing, two who joined in February and one in March. "Today" is Dec 4, 2026, so the plan starts in Jan 2027.

Every figure below is worked by hand from those, and pinned:

  * members follow each plan's milestones in a straight line from today's count, and hold after the last;
  * new members are the growth plus those who don't renew (a twelfth of the members come up each month);
  * dues are members times the price, less refunds; every cost line is fixed, a member a month or a new member;
  * costs that start at a member count, and one-time costs on a month;
  * the floor is the fewest members, held a year, whose profit gets the owner's share to the target;
  * months and settings: the months "today" reads, the period, the quarters and years it rolls up to.

And through the router: QuickBooks months after the file's year are matched to the same lines (the file's map, then
the owners' own picks, the rest kept and said); a plan setting is an owner's or admin's, and says who set it; a locked
budget doesn't move when the plan does, and Plan vs actual flags a line over it. Nothing here changes the books.
"""
import datetime as dt

import pytest
from httpx import ASGITransport, AsyncClient

from app.db import SessionLocal
from app.main import app
from app.models import AccountPeriodBalance, Business, CoaMap, MetricRecord, Tenant, User
from app.routers.books_cleanup import load_dataset
from app.security import hash_pw, make_token
from app.services import books_cleanup as eng
from app.services import cleanup_live as live
from app.services import cleanup_plan as cp
from tests.test_books_cleanup import CLUB, _l, books, forwarded

TODAY = dt.date(2026, 12, 4)
QB = {"connected": False, "months": {}, "accounts": []}


def block(**kw):
    return {"company": CLUB, "revenue_line": "Membership dues", "contracts": {"members": 10},
            "assumptions": {"new_value": 1200.0, "renew_pct": 90}, "retention": {"lost12": 1, "members": 10},
            "pricing": {"members": 10}, "joins": {"2026-02": 2, "2026-03": 1}, "detail": {"left_out": []}, **kw}


def plan(saved=None, data=None, today=TODAY, qb=QB, **kw):
    return cp.Plan(books(data=data or forwarded()), block(**kw), saved or {}, qb, today)


def line(p, name):
    return next(x for x in p.lines if x["line"] == name)


# ── today, from the months picked ──────────────────────────────────────────────────────────────

def test_today_is_the_last_three_full_months_and_the_owners_can_pick_others():
    p = plan()
    assert p.lookback == ["2026-01", "2026-02", "2026-03"]
    assert line(p, "Event costs")["avg"] == pytest.approx(66.67, abs=0.01)
    t = p.today_view()
    assert (t["members"], t["price"], t["dues_month"], t["costs_month"]) == (10, 1200.0, 900.0, 996.67)
    # the books earned $900 a month from 10 members: $1,080 a year each, beside the records' $1,200
    assert t["price_books"] == 1080.0
    # leave March's event out: today's costs are the regular months
    p2 = plan({"lookback": ["2026-01", "2026-02"]})
    assert line(p2, "Event costs")["avg"] == 0 and p2.today_view()["costs_month"] == 930.0
    assert p2.s["lookback"]["label"] == "Jan – Feb 2026" and p2.s["lookback"]["set"]
    # joins a month over the months picked, from the records' enrollment dates
    assert p.joins_a_month() == 1.0 and p2.joins_a_month() == 1.0


def test_a_month_the_books_end_part_way_through_isnt_today_unless_picked():
    data = forwarded()
    data["period"]["end"] = "2026-03-15"
    p = plan(data=data)
    assert [h["partial"] for h in p.hist] == [False, False, True]
    assert p.lookback == ["2026-01", "2026-02"]


def test_the_period_starts_the_year_after_the_books_and_is_the_owners_to_set():
    p = plan()
    assert (p.keys[0], p.keys[-1], len(p.keys)) == ("2027-01", "2027-12", 12)
    p = plan({"period": {"start": "2027-04", "end": "2028-09"}})
    assert (p.keys[0], p.keys[-1], len(p.keys)) == ("2027-04", "2028-09", 18)


# ── members, revenue and the buckets ────────────────────────────────────────────────────────────

SAVED = {"lookback": ["2026-01", "2026-02"],
         "lines": {"Payment processing": {"bucket": "member", "amount": None},          # $50 over 10 members: $5
                   "Advertising and marketing": {"bucket": "new", "amount": 100}}}


def test_members_follow_the_milestones_from_todays_count():
    p = plan(SAVED)
    # the floor: 90 from January, from 10 today
    assert p.path("floor", ["2026-12", "2027-01", "2027-06", "2027-12"]) == {
        "2026-12": 10, "2027-01": 90, "2027-06": 90, "2027-12": 90}
    # the goal: 90 in January, 120 in December, a straight line between
    goal = p.path("goal", p.keys)
    assert goal["2027-01"] == 90 and goal["2027-12"] == 120 and goal["2027-04"] == round(90 + 30 * 3 / 11)
    # a milestone in today's month or before is where the line starts
    p = plan({"plans": {"floor": {"milestones": [{"key": "2026-10", "members": 40}, {"key": "2027-03", "members": 70}]}}})
    assert p.path("floor", ["2026-11", "2026-12", "2027-03", "2027-09"]) == {
        "2026-11": 40, "2026-12": 40, "2027-03": 70, "2027-09": 70}


def test_each_month_by_hand():
    p = plan(SAVED)
    rows = {r["key"]: r for r in p.project("floor")["rows"]}
    by = p.project("floor")["by_line"]
    jan, feb = rows["2027-01"], rows["2027-02"]
    # January: from 10 to 90, and 10 x 10% / 12 who don't renew
    assert jan["new"] == pytest.approx(80 + 10 * 0.1 / 12)
    assert jan["revenue"] == pytest.approx(90 * 100)                       # 90 members at $1,200 a year
    assert by["Advertising and marketing"][0] == pytest.approx(100 * jan["new"])
    assert by["Payment processing"][0] == pytest.approx(5 * 90)
    assert jan["costs"] == pytest.approx(100 * jan["new"] + 550 + 30 + 450)
    # February holds at 90: the only new members replace the 0.75 who left
    assert feb["new"] == pytest.approx(0.75)
    assert feb["costs"] == pytest.approx(75 + 550 + 30 + 450)
    assert feb["profit"] == pytest.approx(9000 - 1105)
    assert feb["take"] == pytest.approx(0.6 * (9000 - 1105))
    assert feb["target"] == pytest.approx(1_000_000 / 12)


def test_refunds_come_off_the_dues_at_the_books_rate():
    data = forwarded()
    data["ledger"] += [_l(CLUB, "Club", "revenue", "Refunds", m, -90.0, "Club refunds") for m in (1, 2, 3)]
    p = plan(data=data)
    assert p.refund_lines == ["Refunds"] and p.s["refunds_pct"]["value"] == 10.0
    assert "Refunds" not in [x["line"] for x in p.lines]
    assert p.project("floor")["rows"][1]["revenue"] == pytest.approx(90 * 100 * 0.9)
    assert plan({"refunds_pct": 0}, data=data).project("floor")["rows"][1]["revenue"] == pytest.approx(9000)


def test_costs_that_start_at_a_member_count_and_one_time_costs():
    saved = {**SAVED, "steps": [{"label": "A second manager", "line": "Staff and contractors", "amount": 1000,
                                 "at": 100, "on": True}],
             "once": [{"label": "A retreat", "line": "Event costs", "key": "2027-06", "amount": 5000, "on": True},
                      {"label": "Off", "line": "Event costs", "key": "2027-07", "amount": 9999, "on": False}]}
    p = plan(saved)
    proj = p.project("goal")
    staff = dict(zip(proj["keys"], proj["by_line"]["Staff and contractors"]))
    members = {r["key"]: r["members"] for r in proj["rows"]}
    assert all(staff[k] == (1550 if members[k] >= 100 else 550) for k in proj["keys"])
    assert members["2027-04"] < 100 <= members["2027-05"]
    events = dict(zip(proj["keys"], proj["by_line"]["Event costs"]))
    assert events["2027-06"] == 5000 and events["2027-07"] == 0


# ── the floor ──────────────────────────────────────────────────────────────────────────────────

def test_the_floor_is_the_fewest_members_whose_year_gets_the_owner_there():
    p = plan({**SAVED, "target": 60_000})
    # a member adds $1,200 less $60 of fees and $10 of replacing the 10% who leave; the year costs $6,960 before any
    f = p.floor(90)
    assert (f["per_member"], f["base"]) == (1130.0, 6960.0)
    # 0.6 x (1,130n - 6,960) >= 60,000 first at 95 (94 makes $59,556)
    assert f["members_needed"] == 95 and p.year_at(94)["take"] == 59556.0 and p.year_at(95)["take"] == 60234.0
    assert f["at_floor"]["take"] == pytest.approx(0.6 * (1130 * 90 - 6960))
    # the price 90 members would have to pay: 100,000 of profit + 6,960 + 90 x 70, over 90
    assert f["price_needed"] == pytest.approx((100_000 + 6960 + 90 * 70) / 90, abs=0.01)
    # at today's ten
    assert f["at_today"]["take"] == pytest.approx(0.6 * (1130 * 10 - 6960))


def test_a_floor_out_of_reach_says_so():
    p = plan({**SAVED, "price": 0})
    assert p.floor(90)["members_needed"] is None


def test_quarters_and_years_add_up_to_the_months():
    p = plan({**SAVED, "period": {"start": "2027-01", "end": "2028-06"}})
    s = cp.summarize(p, "goal", "Goal")
    months, quarters, years = (s["grains"][g] for g in ("month", "quarter", "year"))
    assert [r["label"] for r in quarters["rows"]][:2] == ["Q1 2027", "Q2 2027"] and len(quarters["rows"]) == 6
    assert [r["key"] for r in years["rows"]] == ["2027", "2028"] and [r["months"] for r in years["rows"]] == [12, 6]
    for g in (quarters, years):
        assert sum(r["profit"] for r in g["rows"]) == pytest.approx(sum(r["profit"] for r in months["rows"]), abs=0.05)
        assert g["rows"][-1]["members"] == months["rows"][-1]["members"]
        for x, v in g["lines"].items():
            assert sum(v) == pytest.approx(sum(months["lines"][x]), abs=0.05)
    assert s["totals"]["target"] == pytest.approx(1_500_000)


# ── what the redesigned page prints, computed here and not in the browser (build guide §7.2) ────

def test_the_take_as_a_whole_percent_of_the_target():
    # the floor plan: 90 members all year. Each month $9,000 of dues less $550 + $30 + $450 of fixed and member costs,
    # and $100 for each new member: 80.08 in January, 0.75 a month after. Profit 95,640 - 100 x 88.33 = 86,806.67
    s = cp.summarize(plan({**SAVED, "target": 60_000}), "floor", "Floor")
    assert s["totals"]["take"] == pytest.approx(0.6 * 86_806.67, abs=0.01)
    assert s["pct_of_target"] == 87                                  # 52,084 of 60,000
    assert cp.summarize(plan({**SAVED, "target": 0}), "floor", "Floor")["pct_of_target"] == 0


def test_each_line_summed_over_the_period_and_over_or_short():
    s = cp.summarize(plan({**SAVED, "target": 60_000}), "floor", "Floor")
    months, quarters = s["grains"]["month"], s["grains"]["quarter"]
    # every line's total is its twelve months added up, and the lines are all there
    assert set(s["line_totals"]) == set(months["lines"]) == set(s["rev_lines"] + s["cost_lines"])
    for x, v in s["line_totals"].items():
        assert v == pytest.approx(sum(months["lines"][x]), abs=0.05)
    # by hand: 90 members at $1,200 is $108,000 of dues; $5 a member a month is 5 x 90 x 12; staff is $550 a month;
    # advertising is $100 for each of the 88.33 new members (80.08 in January, 0.75 a month after)
    assert s["line_totals"]["Membership dues"] == 108_000.0
    assert s["line_totals"]["Payment processing"] == 5400.0
    assert s["line_totals"]["Staff and contractors"] == 6600.0
    assert s["line_totals"]["Advertising and marketing"] == pytest.approx(100 * (80 + 10 * 0.1 / 12 + 11 * 0.75), abs=0.01)
    # over or short is the take less the target: February makes 0.6 x (9,000 - 1,105) against 60,000 / 12
    feb = months["rows"][1]
    assert feb["over_short"] == pytest.approx(0.6 * 7895 - 5000, abs=0.01) and feb["over_short"] < 0
    # a quarter's is its three months', and the year's is the take less the target (52,084 of 60,000)
    assert quarters["rows"][1]["over_short"] == pytest.approx(sum(r["over_short"] for r in months["rows"][3:6]), abs=0.02)
    assert s["totals"]["over_short"] == pytest.approx(0.6 * 86_806.67 - 60_000, abs=0.01)
    # a plan that gets there reads over, with its sign
    over = cp.summarize(plan({**SAVED, "target": 12_000}), "floor", "Floor")
    assert over["totals"]["over_short"] == pytest.approx(0.6 * 86_806.67 - 12_000, abs=0.01) and over["meets"]


def test_the_take_added_up_month_by_month_ends_on_the_total():
    s = cp.summarize(plan({**SAVED, "target": 60_000}), "floor", "Floor")
    rows = s["grains"]["month"]["rows"]
    # by hand: January's take is its own; February adds 0.6 x (9,000 - 1,105) = 4,737
    assert rows[0]["take_to_date"] == rows[0]["take"]
    assert rows[1]["take_to_date"] == pytest.approx(rows[0]["take"] + 0.6 * 7895, abs=0.01)
    # it never skips a month, and the last month is the plan's total (52,084)
    so_far = 0.0
    for r in rows:
        so_far += r["take"]
        assert r["take_to_date"] == pytest.approx(so_far, abs=0.02 * len(rows))
    assert rows[-1]["take_to_date"] == pytest.approx(s["totals"]["take"], abs=0.01)
    assert rows[-1]["take_to_date"] == pytest.approx(0.6 * 86_806.67, abs=0.01)
    # quarters and years are sums already: only the months carry it
    assert all("take_to_date" not in r for g in ("quarter", "year") for r in s["grains"][g]["rows"])


def test_what_the_floor_is_short_by_never_goes_below_zero():
    # 90 members make 0.6 x (1,130 x 90 - 6,960) = 56,844 in a year: 3,156 short of 60,000, and not short of 50,000
    assert plan({**SAVED, "target": 60_000}).floor(90)["short_at_floor"] == 3156.0
    assert plan({**SAVED, "target": 50_000}).floor(90)["short_at_floor"] == 0.0


def test_where_each_dollar_goes_and_the_three_cents_add_to_100():
    s = cp.summarize(plan({**SAVED, "target": 60_000}), "floor", "Floor")
    sp = s["split"]
    # of $108,000: costs 21,193.33 (20 cents), the owner's 52,084 (48 cents), and the rest is what is left of 100
    assert (sp["costs_cents"], sp["take_cents"], sp["rest_cents"], sp["loss"], sp["over"]) == (20, 48, 32, False, 0.0)
    assert sp["costs_cents"] + sp["take_cents"] + sp["rest_cents"] == 100
    # a cost line of 2% of revenue or more is its own part, largest first; software's $360 is under 2% and, being the
    # only small one, keeps its name; a line that costs nothing is not a part. Then the share, then the rest.
    assert [(x["label"], x["kind"], x["amount"], x["cents"]) for x in sp["parts"]] == [
        ("Advertising and marketing", "cost", 8833.33, 8), ("Staff and contractors", "cost", 6600.0, 6),
        ("Payment processing", "cost", 5400.0, 5), ("Software and subscriptions", "cost", 360.0, 0),
        ("The owner's share", "take", 52084.0, 48), ("The rest of the profit", "rest", 34722.67, 32)]
    # two small lines fold into one part that says how many
    two = cp.split({"revenue": 100_000.0, "costs": 31_500.0, "profit": 68_500.0, "take": 41_100.0},
                   {"A": 30_000.0, "B": 900.0, "C": 600.0, "D": 0.0}, ["A", "B", "C", "D"])
    assert [(x["label"], x["amount"]) for x in two["parts"]][:2] == [("A", 30_000.0), ("Other costs (2 lines)", 1500.0)]
    assert (two["costs_cents"], two["take_cents"], two["rest_cents"]) == (32, 41, 27)
    # the rounding never pushes the three past 100: 50.5 and 49.5 cents would round to 51 and 50
    tight = cp.split({"revenue": 1000.0, "costs": 505.0, "profit": 495.0, "take": 495.0}, {"A": 505.0}, ["A"])
    assert (tight["costs_cents"], tight["take_cents"], tight["rest_cents"]) == (51, 49, 0)
    assert [x["kind"] for x in tight["parts"]] == ["cost", "take"]         # the owner takes all of it: no rest part


def test_a_plan_that_loses_money_has_no_profit_to_split():
    # staff at $20,000 a month against $9,000 of dues
    lines = {**SAVED["lines"], "Staff and contractors": {"bucket": "fixed", "amount": 20_000}}
    s = cp.summarize(plan({**SAVED, "lines": lines}), "floor", "Floor")
    sp = s["split"]
    assert s["totals"]["profit"] < 0 and sp["loss"] is True
    assert sp["over"] == pytest.approx(s["totals"]["costs"] - s["totals"]["revenue"], abs=0.01) and sp["over"] > 0
    assert (sp["take_cents"], sp["rest_cents"]) == (0, 0) and {x["kind"] for x in sp["parts"]} == {"cost"}
    assert sp["parts"][0]["label"] == "Staff and contractors" and sp["parts"][0]["amount"] == 240_000.0


def test_the_members_bar_and_each_cost_lines_share_of_today():
    # it takes 95 (the floor test above): 10 today, the Floor plan's 90 adds 80, and 5 are still to find
    assert plan({**SAVED, "target": 60_000}).floor(90)["bar"] == {"today": 10, "gain": 80, "gap": 5, "spare": 0}
    # at $50,000 it takes 80 (0.6 x (1,130 x 80 - 6,960) = 50,064): the Floor plan's 90 passes it with 10 to spare
    f = plan({**SAVED, "target": 50_000}).floor(90)
    assert f["members_needed"] == 80 and f["bar"] == {"today": 10, "gain": 70, "gap": 0, "spare": 10}
    assert plan({**SAVED, "price": 0}).floor(90)["bar"] is None            # nothing gets there: no bar
    # today's costs are $930 a month: staff 550, advertising 300, processing 50, software 30
    p = plan(SAVED)
    assert {l["line"]: l["share_today"] for l in p.lines} == {
        "Event costs": 0.0, "Advertising and marketing": 32.3, "Staff and contractors": 59.1,
        "Software and subscriptions": 3.2, "Payment processing": 5.4}


# ── the settings ───────────────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("path,value,said", [
    (["plan", "Hub Co", "target"], 5, "no plan for that company"),
    (["plan", CLUB, "period"], {"start": "2027-05", "end": "2027-01"}, "comes after"),
    (["plan", CLUB, "period"], {"start": "2027-01", "end": "2032-02"}, "up to 60 months"),
    (["plan", CLUB, "period"], {"start": "2027-1", "end": "2027-12"}, "written like"),
    (["plan", CLUB, "owner_share"], 140, "percentage"),
    (["plan", CLUB, "lines", "Membership dues"], {"bucket": "fixed"}, "set the price instead"),
    (["plan", CLUB, "lines", "Sponsorships"], {"bucket": "new"}, "Only a cost"),
    (["plan", CLUB, "lines", "Staff and contractors"], {"bucket": "weekly"}, "fixed, a member a month"),
    (["plan", CLUB, "steps"], [{"line": "Sponsorships", "amount": 1, "at": 1}], "cost line"),
    (["plan", CLUB, "locked"], {"plan": "floor"}, "Nothing to change"),
    (["plan", CLUB, "stamps"], {}, "Nothing to change"),
])
def test_a_setting_the_plan_cant_hold_is_refused(path, value, said):
    with pytest.raises(eng.InputError, match=said):
        eng.validate_change(forwarded(), path, value)


def test_settings_are_merged_one_at_a_time_and_reset_to_where_they_start():
    data = forwarded()
    ms = eng.validate_change(data, ["plan", CLUB, "plans", "goal"],
                             {"milestones": [{"key": "2027-12", "members": 150}, {"key": "2027-02", "members": 95.4}]})
    assert ms == {"milestones": [{"key": "2027-02", "members": 95}, {"key": "2027-12", "members": 150}]}
    saved = {}
    eng.set_path(saved, ["plan", CLUB, "lines", "Payment processing"], {"bucket": "member", "amount": None})
    eng.set_path(saved, ["plan", CLUB, "lines", "Software and subscriptions"], {"bucket": "fixed", "amount": 45})
    eng.set_path(saved, ["plan", CLUB, "plans", "goal"], ms)
    merged = eng.merged_inputs(data, saved)["plan"][CLUB]
    assert set(merged["lines"]) == {"Payment processing", "Software and subscriptions"}
    p = plan(merged)
    assert (line(p, "Software and subscriptions")["amount"], line(p, "Payment processing")["amount"]) == (45.0, 5.0)
    assert p.milestones("goal")[0] == {"key": "2027-02", "members": 95}
    # None puts a setting back where it starts
    eng.set_path(saved, ["plan", CLUB, "lines", "Software and subscriptions"], None)
    eng.set_path(saved, ["plan", CLUB, "plans", "goal"], None)
    p = plan(eng.merged_inputs(data, saved)["plan"][CLUB])
    assert line(p, "Software and subscriptions")["amount"] == 30.0 and not line(p, "Software and subscriptions")["set"]
    assert p.milestones("goal") == [{"key": "2027-01", "members": 90}, {"key": "2027-12", "members": 120}]


def test_the_renewal_rate_starts_from_forecasts():
    data = forwarded()
    data["inputs"]["forward"] = {CLUB: {"renew_pct": 75}}
    p = plan(data=data)
    assert p.s["renew_pct"]["value"] == 75 and p.s["renew_pct"]["source"] == "Forecast's renewal rate"


# ── QuickBooks after the file's year, through the router ──────────────────────────────────────

D = dt.date
NOW = D(2026, 5, 20)            # the plan read in May: April from QuickBooks, May so far


def _H(token):
    return {"Authorization": f"Bearer {token}", "x-tenant-host": "planco.localhost"}


def _client():
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver")


async def _workspace(s):
    t = Tenant(slug="planco", name="Planco", plan="portfolio")
    s.add(t)
    await s.flush()
    biz = Business(tenant_id=t.id, key="club", name="Club Holdings", tag="Memberships", kind="membership")
    s.add(biz)
    await s.flush()
    mem = lambda cid, total, renew: MetricRecord(
        tenant_id=t.id, business_id=biz.id, source="ghl", kind="member", external_id=cid, name=f"Member {cid}",
        email=f"{cid}@club.test", status="active",
        meta={"membership": {"total_cost": total, "payment": "pif", "member_kind": "primary", "renewal_date": renew,
                             "enrollment_date": "2025-07-01"}})
    s.add_all([mem("a", 1200, "2026-07-01"), mem("b", 1800, "2026-09-01")])
    # the chart: one account the file's map knows by its full name (behind an account number), one income account,
    # one nothing places, and a bank account that isn't on the P&L
    acct = lambda qid, name, fqn, kind: CoaMap(tenant_id=t.id, business_id=biz.id, qbo_account_id=qid,
                                              qbo_account_name=name, qbo_account_fqn=fqn, qbo_account_type=kind)
    s.add_all([acct("1", "Staff", f"61000 {CLUB} Staff and contractors", "Expense"),
               acct("2", "Club dues", "Club dues", "Income"),
               acct("3", "Mystery vendor", "Mystery vendor", "Expense"),
               acct("4", "Checking", "Checking", "Bank")])
    row = lambda qid, ps, pe, amount: AccountPeriodBalance(tenant_id=t.id, business_id=biz.id, period_start=ps,
                                                           period_end=pe, qbo_account_id=qid, amount=amount)
    s.add_all([row("1", D(2026, 4, 1), D(2026, 4, 30), 2000), row("2", D(2026, 4, 1), D(2026, 4, 30), -1500),
               row("3", D(2026, 4, 1), D(2026, 4, 30), 70), row("4", D(2026, 4, 1), D(2026, 4, 30), 9999),
               row("1", D(2026, 5, 1), D(2026, 5, 31), 400),
               # the dashboard's quarter window holds the same months again: never read as a month
               row("1", D(2026, 4, 1), D(2026, 6, 30), 2400),
               # the file's own months are the corrected books, not QuickBooks
               row("1", D(2026, 3, 1), D(2026, 3, 31), 123456)])
    people = {"owner": "owner", "admin": "admin", "keeper": "member", "outsider": "member"}
    tabs = lambda who, role: None if role != "member" else ["forum"] if who == "outsider" else ["cleanup"]
    users = {who: User(tenant_id=t.id, email=f"{who}@planco.test", name=who.title(), role=role,
                       password_hash=hash_pw("x" * 12), status="active",
                       tab_access=tabs(who, role)) for who, role in people.items()}
    s.add_all(users.values())
    await s.flush()
    await load_dataset(s, t.id, forwarded(), user_id=users["owner"].id)
    await s.commit()
    return {who: make_token(u.id, t.id, 0) for who, u in users.items()}


@pytest.fixture(scope="module")
async def ctx():
    from app.seed import seed
    await seed()
    async with SessionLocal() as s:
        return await _workspace(s)


async def test_quickbooks_months_land_on_the_files_lines_and_the_rest_is_said(ctx, monkeypatch):
    monkeypatch.setattr(live, "_today", lambda: NOW)
    async with _client() as c:
        ov = (await c.get("/api/v1/cleanup", headers=_H(ctx["keeper"]))).json()
        assert ov["plan_companies"] == [CLUB]
        r = await c.get("/api/v1/cleanup/plan", headers=_H(ctx["keeper"]))
        assert r.status_code == 200, r.text
        body = r.json()
        hist = {h["key"]: h for h in body["history"]["months"]}
        assert [h["source"] for h in body["history"]["months"]] == ["books"] * 3 + ["quickbooks"] * 2
        # April: staff 2,000 (matched by its full name, the account number aside), dues 1,500, the mystery $70 said
        assert (hist["2026-04"]["costs"], hist["2026-04"]["revenue"], hist["2026-04"]["unplaced"]) == (2000, 1500, 70)
        assert hist["2026-03"]["costs"] == 1130.0                       # the corrected books, not the 123,456
        assert hist["2026-05"]["partial"] and not hist["2026-04"]["partial"]
        # today's months are the last three full ones: Feb, Mar from the books and April from QuickBooks
        assert [h["key"] for h in body["history"]["months"] if h["in_lookback"]] == ["2026-02", "2026-03", "2026-04"]
        assert body["quickbooks"]["unplaced"] == 1 and body["can_decide"] is False
        # nothing about a member by name, only the count and the average
        assert "Member a" not in r.text and body["today_view"]["members"] == 2 and body["today_view"]["price"] == 1500

        t = (await c.get("/api/v1/cleanup/plan/track", headers=_H(ctx["keeper"]))).json()
        acc = {a["id"]: a for a in t["accounts"]}
        assert set(acc) == {"1", "2", "3"}                              # the bank isn't on the P&L
        assert (acc["1"]["line"], acc["1"]["how"]) == ("Staff and contractors", "file")
        assert (acc["2"]["line"], acc["2"]["total"]) == ("Membership dues", 1500.0)
        assert acc["3"]["line"] is None and t["accounts"][0]["id"] == "3"     # what nothing places comes first


async def test_a_plan_setting_is_an_owners_and_says_who_set_it(ctx, monkeypatch):
    monkeypatch.setattr(live, "_today", lambda: NOW)
    change = {"changes": [{"path": ["plan", CLUB, "target"], "value": 250000},
                          {"path": ["plan", CLUB, "accounts", "3"], "value": "Software and subscriptions"}]}
    async with _client() as c:
        before = (await c.get("/api/v1/cleanup", headers=_H(ctx["owner"]))).json()
        assert (await c.put("/api/v1/cleanup/inputs", headers=_H(ctx["keeper"]), json=change)).status_code == 403
        r = await c.put("/api/v1/cleanup/inputs", headers=_H(ctx["admin"]), json=change)
        assert r.status_code == 200, r.text
        body = (await c.get("/api/v1/cleanup/plan", headers=_H(ctx["owner"]))).json()
        tgt = body["settings"]["target"]
        assert (tgt["value"], tgt["default"], tgt["set"], tgt["stamp"]["by"]) == (250000, 1_000_000, True, "Admin")
        assert body["floor"]["target"] == 250000 and body["can_decide"] is True
        # the mystery account is now software, by the owners' own pick
        hist = {h["key"]: h for h in body["history"]["months"]}
        assert (hist["2026-04"]["costs"], hist["2026-04"]["unplaced"]) == (2070, 0)
        # the plan never moves the books
        after = (await c.get("/api/v1/cleanup", headers=_H(ctx["owner"]))).json()
        assert after["headline"]["net_income"] == before["headline"]["net_income"] and after["checks"] == before["checks"]
        # reset: back to where it starts, and the stamp goes with it
        await c.put("/api/v1/cleanup/inputs", headers=_H(ctx["owner"]),
                    json={"changes": [{"path": ["plan", CLUB, "target"], "value": None}]})
        tgt = (await c.get("/api/v1/cleanup/plan", headers=_H(ctx["owner"]))).json()["settings"]["target"]
        assert (tgt["value"], tgt["set"], tgt["stamp"]) == (1_000_000, False, None)


async def test_a_save_says_what_each_path_held_before_so_the_page_can_undo(ctx, monkeypatch):
    monkeypatch.setattr(live, "_today", lambda: NOW)
    H, price = _H(ctx["owner"]), ["plan", CLUB, "price"]
    put = lambda c, changes: c.put("/api/v1/cleanup/inputs", headers=H, json={"changes": changes})
    async with _client() as c:
        start = (await c.get("/api/v1/cleanup/plan", headers=H)).json()["settings"]["price"]
        assert start["set"] is False
        # nobody had saved a price: it held nothing, not the default the plan starts from
        r = await put(c, [{"path": price, "value": 1800}])
        assert r.status_code == 200 and r.json()["was"] == [None]
        # saved again: the first value
        assert (await put(c, [{"path": price, "value": 2000}])).json()["was"] == [1800]
        # two at once come back in the order sent, and a list is given back whole
        steps = [{"line": "Staff and contractors", "amount": 500, "at": 5, "label": "A hire", "on": True}]
        r = await put(c, [{"path": ["plan", CLUB, "steps"], "value": steps}, {"path": price, "value": 2100}])
        assert r.json()["was"] == [None, 2000]
        r = await put(c, [{"path": ["plan", CLUB, "steps"], "value": []}])
        assert [x["label"] for x in r.json()["was"][0]] == ["A hire"]
        # Undo sends `was` back. Back to the first save, the price is still somebody's setting...
        await put(c, [{"path": price, "value": 1800}])
        now = (await c.get("/api/v1/cleanup/plan", headers=H)).json()["settings"]["price"]
        assert (now["value"], now["set"]) == (1800, True)
        # ...and back past it, with the None the first save returned, it starts from the records again: no stamp
        assert (await put(c, [{"path": price, "value": None}])).json()["was"] == [1800]
        now = (await c.get("/api/v1/cleanup/plan", headers=H)).json()["settings"]["price"]
        assert (now["value"], now["set"], now["stamp"]) == (start["value"], False, None)
        # a save that is refused changes nothing and returns no `was`
        r = await put(c, [{"path": ["plan", CLUB, "owner_share"], "value": 150}])
        assert r.status_code == 400 and "percentage" in r.json()["detail"]


async def test_a_preview_shows_what_a_change_would_do_and_writes_nothing(ctx, monkeypatch):
    monkeypatch.setattr(live, "_today", lambda: NOW)
    H, url = _H(ctx["owner"]), "/api/v1/cleanup/plan/preview"
    at = lambda *rest: ["plan", CLUB, *rest]
    async with _client() as c:
        version = (await c.get("/api/v1/cleanup", headers=H)).json()["version"]
        before = (await c.get("/api/v1/cleanup/plan", headers=H)).json()
        price = before["settings"]["price"]["value"]
        r = await c.post(url, headers=H, json={"company": CLUB, "changes": [{"path": at("price"), "value": price + 600}]})
        assert r.status_code == 200, r.text
        tried = r.json()
        assert tried["preview"] is True and tried["settings"]["price"]["value"] == price + 600
        # a dearer membership moves the Floor plan's take, by hand: 60% of $600 more from each of its 90 members
        floor, floor_was = tried["plans"][0]["totals"], before["plans"][0]["totals"]
        assert floor["take"] > floor_was["take"]
        assert floor["revenue"] - floor_was["revenue"] == pytest.approx(
            600 * before["plans"][0]["end_members"] * (1 - before["settings"]["refunds_pct"]["value"] / 100), abs=1)
        # nothing was written: the plan reads as it did, no stamp, and the overview's version stands
        after = (await c.get("/api/v1/cleanup/plan", headers=H)).json()
        assert after["plans"][0]["totals"] == floor_was and "preview" not in after
        assert after["settings"]["price"] == before["settings"]["price"] and after["settings"]["price"]["stamp"] is None
        assert (await c.get("/api/v1/cleanup", headers=H)).json()["version"] == version
        # several at once, as What if sends them: the price, the renewal rate and one plan's last milestone
        goal = {"milestones": [{"key": "2027-01", "members": 90}, {"key": "2027-12", "members": 140}]}
        r = await c.post(url, headers=H, json={"company": CLUB, "changes": [
            {"path": at("price"), "value": price + 600}, {"path": at("renew_pct"), "value": 60},
            {"path": at("plans", "goal"), "value": goal}]})
        both = r.json()
        assert both["plans"][1]["end_members"] == 140 and both["settings"]["renew_pct"]["value"] == 60
        assert both["plans"][1]["totals"]["new"] > tried["plans"][1]["totals"]["new"]        # more leave, more to sign
        assert (await c.get("/api/v1/cleanup/plan", headers=H)).json()["plans"][1]["end_members"] == before["plans"][1]["end_members"]
        # no changes at all is the plan as saved
        same = (await c.post(url, headers=H, json={"company": CLUB, "changes": []})).json()
        assert same["plans"][0]["totals"] == floor_was
        # it only reads, so someone who cannot decide may try one; someone without the tab is refused, as on the plan
        r = await c.post(url, headers=_H(ctx["keeper"]), json={"company": CLUB, "changes": [{"path": at("price"), "value": 900}]})
        assert r.status_code == 200 and r.json()["can_decide"] is False
        body = {"company": CLUB, "changes": [{"path": at("price"), "value": 900}]}
        assert (await c.post(url, headers=_H(ctx["outsider"]), json=body)).status_code == 403
        assert (await c.get("/api/v1/cleanup/plan", headers=_H(ctx["outsider"]))).status_code == 403


async def test_a_preview_refuses_what_a_save_would(ctx, monkeypatch):
    monkeypatch.setattr(live, "_today", lambda: NOW)
    H, url = _H(ctx["owner"]), "/api/v1/cleanup/plan/preview"
    async with _client() as c:
        version = (await c.get("/api/v1/cleanup", headers=H)).json()["version"]
        post = lambda changes, company=CLUB: c.post(url, headers=H, json={"company": company, "changes": changes})
        # the server's own sentence, as a save would give it
        r = await post([{"path": ["plan", CLUB, "renew_pct"], "value": 140}])
        assert r.status_code == 400 and r.json()["detail"] == "A percentage from 0 to 100."
        saved = await c.put("/api/v1/cleanup/inputs", headers=H,
                            json={"changes": [{"path": ["plan", CLUB, "renew_pct"], "value": 140}]})
        assert saved.status_code == 400 and saved.json()["detail"] == r.json()["detail"]
        # only the plan's own settings, only this company's, and at most twelve
        assert (await post([{"path": ["forward", CLUB, "renew_pct"], "value": 50}])).status_code == 400
        assert (await post([{"path": ["plan", "Somebody Else", "price"], "value": 50}])).status_code == 400
        assert (await post([{"path": ["plan", CLUB, "price"], "value": 50}], "Somebody Else")).status_code == 404
        assert (await post([{"path": ["plan", CLUB, "price"], "value": 1000 + i} for i in range(13)])).status_code == 422
        assert (await c.get("/api/v1/cleanup", headers=H)).json()["version"] == version


async def test_a_locked_budget_holds_and_plan_vs_actual_flags_a_line_over_it(ctx, monkeypatch):
    monkeypatch.setattr(live, "_today", lambda: NOW)
    H = _H(ctx["owner"])
    async with _client() as c:
        await c.put("/api/v1/cleanup/inputs", headers=H, json={"changes": [
            {"path": ["plan", CLUB, "period"], "value": {"start": "2026-04", "end": "2026-09"}},
            {"path": ["plan", CLUB, "lookback"], "value": ["2026-01", "2026-02"]}]})
        assert (await c.post("/api/v1/cleanup/plan/lock", headers=_H(ctx["keeper"]),
                             json={"company": CLUB, "plan": "floor"})).status_code == 403
        assert (await c.post("/api/v1/cleanup/plan/lock", headers=H,
                             json={"company": CLUB, "plan": "sideways"})).status_code == 400
        r = await c.post("/api/v1/cleanup/plan/lock", headers=H, json={"company": CLUB, "plan": "floor",
                                                                       "label": "The 2026 floor"})
        assert r.status_code == 200, r.text
        assert r.json()["locked"]["label"] == "The 2026 floor" and r.json()["locked"]["by"] == "Owner"

        t = (await c.get("/api/v1/cleanup/plan/track", headers=H)).json()
        # to date is through April, the last finished month; May is still going
        assert t["locked"]["plan"] == "floor" and (t["through"], t["in_progress"], t["months_to_date"]) == (
            "2026-04", "2026-05", 1)
        staff = next(ln for ln in t["lines"] if ln["line"] == "Staff and contractors")
        # the budget: $550 a month (Jan and Feb's pace); April's QuickBooks: $2,000 -- over; May so far $400 -- open,
        # not "under": the month isn't over
        assert staff["budget"][:2] == [550.0, 550.0] and staff["actual"][:3] == [2000.0, 400.0, None]
        assert staff["months"][:2] == ["over", "open"] and staff["status"] == "over"
        assert (staff["budget_to_date"], staff["actual_to_date"]) == (550.0, 2000.0)
        apr = t["months"][0]
        assert apr["source"] == "quickbooks" and apr["actual"]["costs"] == 2070.0 and apr["status"] == "over"
        assert t["months"][2]["actual"] is None and t["months"][2]["budget"] is not None

        # the plan moves; the locked budget doesn't
        await c.put("/api/v1/cleanup/inputs", headers=H, json={"changes": [
            {"path": ["plan", CLUB, "lines", "Staff and contractors"], "value": {"bucket": "fixed", "amount": 5000}}]})
        t2 = (await c.get("/api/v1/cleanup/plan/track", headers=H)).json()
        assert next(ln for ln in t2["lines"] if ln["line"] == "Staff and contractors")["budget"][0] == 550.0

        # clearing it keeps the one before
        r = await c.post("/api/v1/cleanup/plan/lock", headers=H, json={"company": CLUB, "clear": True})
        assert r.status_code == 200 and r.json()["locked"] is None
        assert (await c.get("/api/v1/cleanup/plan", headers=H)).json()["locked"] is None
        saved = (await c.get("/api/v1/cleanup/saved.json", headers=H)).json()["inputs"]["plan"][CLUB]
        assert saved["locked"] is None and saved["locked_before"][0]["label"] == "The 2026 floor"
