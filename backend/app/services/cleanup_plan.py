"""Books Cleanup -- the Plan: what a membership company costs to run today, what it has to make, three member plans
over a period the owners pick, and (once a plan is locked as the budget) what was actually spent against it.

Built 2026-12-04 for the Forum, from Spring and Connor's texts that day: 90 members is the floor, 120 to 150 the goal,
and the Forum has to make Spring $1,000,000 a year before taxes -- her 60% of its profit. Those are the STARTING
values below, and every one of them is a setting on the page. Nothing here names a company, a person or an account:
the company is the one the file keeps a dues schedule for and the app projects from its members' records
(services/cleanup_live.py), the owner's name is the file's, and the lines are the file's.

THE MODEL, the way the page says it:

  * HISTORY is the corrected books month by month (the file's year), then QuickBooks month by month after it (the
    normal Books tab's monthly pull, `account_period_balance`, matched to the same lines). "Today" is the average of
    the months the owners pick (`lookback`), the last three full ones to start.
  * MEMBERS follow each plan's milestones ("90 by January, 150 by December"): a straight line between them from
    today's count, held after the last. About a twelfth of members come up for renewal each month, and the share
    who don't renew leave; new members are what it takes to reach the next month's count after that.
  * REVENUE is members times the price a member pays a year, less refunds; plus any other revenue line, fixed or a
    member a month.
  * EVERY COST LINE is in one of three buckets: FIXED (the same a month at 40 members or 150), A MEMBER (a month, for
    each member), or A NEW MEMBER (once, when each one joins). Every line starts as fixed at today's pace, which is
    how the books spend today; the owners move the ones that grow. On top: costs that start once members reach a
    number ("a second community manager at 120"), and one-time costs on a month (a retreat).
  * THE OWNER'S TAKE is their share of the profit, before taxes. The floor is the fewest members, held for a year,
    whose profit gets the owner to the target.

Saved settings live in the tab's inputs under ["plan", company, ...] (books_cleanup.validate_change sends them here),
owners and admins only: they are the owners' plan. A LOCKED budget is the computed plan as it stood when locked
(POST /cleanup/plan/lock), so editing the plan afterwards never moves what the months are measured against.
The plan never changes the books, the entries, QuickBooks or anybody's record.
"""
from __future__ import annotations

import datetime as dt
import re
from calendar import monthrange
from collections import defaultdict

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

# The starting values from the Dec 4, 2026 texts. Each is a setting; these are only where it starts.
STARTING = {"target": 1_000_000.0, "owner_share": 60.0, "over_pct": 10.0, "over_min": 100.0,
            "members": {"floor": [("start", 90)], "goal": [("start", 90), ("end", 120)],
                        "stretch": [("start", 90), ("end", 150)]}}
PLANS = [("floor", "Floor"), ("goal", "Goal"), ("stretch", "Stretch")]
BUCKETS = ("fixed", "member", "new")
MAX_MONTHS = 60                    # the longest period the page plans: five years
LOOKBACK_DEFAULT = 3               # the last three full months of history, to start
MAX_MEMBERS = 5000
_MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
_KEY = re.compile(r"^(\d{4})-(0[1-9]|1[0-2])$")


class PlanError(ValueError):
    """A plan setting the company can't hold: said to the person, as a 400."""


def _r(x: float) -> float:
    return round(float(x) + 0.0, 2)


# ── months ───────────────────────────────────────────────────────────────────────────────────────

def key_of(d: dt.date) -> str:
    return f"{d.year}-{d.month:02d}"


def add_months(k: str, n: int) -> str:
    y, m = int(k[:4]), int(k[5:7]) - 1 + n
    return f"{y + m // 12}-{m % 12 + 1:02d}"


def months_between(a: str, b: str) -> int:
    """How many months from `a` to `b` (0 when they're the same month)."""
    return (int(b[:4]) - int(a[:4])) * 12 + int(b[5:7]) - int(a[5:7])


def keys(start: str, end: str) -> list[str]:
    return [add_months(start, i) for i in range(months_between(start, end) + 1)]


def label(k: str) -> str:
    return f"{_MON[int(k[5:7]) - 1]} {k[:4]}"


def span_label(ks: list[str]) -> str:
    """ "Jul – Sep 2026", "Nov 2026 – Jan 2027", or one month's label; "" for none. Months picked out of order or
    with gaps are said as a count."""
    if not ks:
        return ""
    ks = sorted(ks)
    if len(ks) == 1:
        return label(ks[0])
    if months_between(ks[0], ks[-1]) != len(ks) - 1:
        return f"{len(ks)} months, {label(ks[0])} to {label(ks[-1])}"
    a, b = label(ks[0]), label(ks[-1])
    return f"{a[:3]} – {b}" if a[4:] == b[4:] else f"{a} – {b}"


def valid_key(v) -> str:
    if not isinstance(v, str) or not _KEY.match(v) or not 2000 <= int(v[:4]) <= 2100:
        raise PlanError("A month is written like 2027-01.")
    return v


def _quarter(k: str) -> str:
    return f"{k[:4]}-Q{(int(k[5:7]) - 1) // 3 + 1}"


# ── which company plans ──────────────────────────────────────────────────────────────────────────

def plan_company(data: dict) -> str | None:
    """The company the Plan is for: the one the file keeps a dues schedule for, when the file doesn't project it
    itself -- the company the app projects from its members' records (cleanup_live.build's own rule). One company
    for now; the file's own projected company (contracts that don't renew) comes next."""
    co = (data.get("dues") or {}).get("company")
    if not co or co not in data.get("companies", []) or co == (data.get("forward") or {}).get("company"):
        return None
    return co


# ── the saved settings ───────────────────────────────────────────────────────────────────────────

def _number(v, lo, hi, said):
    if isinstance(v, bool):
        raise PlanError(said)
    try:
        x = float(v)
    except (TypeError, ValueError):
        raise PlanError(said)
    if x != x or not lo <= x <= hi:
        raise PlanError(said)
    return round(x, 2)


def _text(v, n, default=""):
    if v is None or v == "":
        return default
    if not isinstance(v, str) or len(v) > n:
        raise PlanError(f"Text up to {n} characters.")
    return v.strip() or default


def plan_lines(data: dict) -> tuple[list[str], list[str]]:
    """The revenue and cost lines a plan can set: the file's, but the dues line (members times the price) and the
    lines below operating profit."""
    dues = (data.get("dues") or {}).get("line")
    return ([l for l in data["lines"]["revenue"] if l != dues], list(data["lines"]["costs"]))


def validate(data: dict, path: list[str], value):
    """One plan setting, checked: ["plan", company, field] or ["plan", company, "lines"|"plans"|"accounts", key].
    None resets a setting to where it starts (history, the records, or the Dec 4 values)."""
    co = plan_company(data)
    if len(path) < 3 or path[1] != co:
        raise PlanError("There's no plan for that company.")
    field, rest = path[2], path[3:]
    rev_lines, cost_lines = plan_lines(data)
    dollars = lambda v, top=100_000_000: _number(v, 0, top, "An amount in dollars, from zero up.")
    percent = lambda v: _number(v, 0, 100, "A percentage from 0 to 100.")

    def members(v):
        x = _number(v, 0, MAX_MEMBERS, f"A number of members, 0 to {MAX_MEMBERS:,}.")
        return int(round(x))

    if not rest:
        if value is None and field in ("period", "target", "owner_share", "price", "renew_pct", "refunds_pct",
                                       "over_pct", "over_min", "lookback", "steps", "once"):
            return None
        if field == "period":
            if not isinstance(value, dict):
                raise PlanError("A period is a first month and a last month.")
            a, b = valid_key(value.get("start")), valid_key(value.get("end"))
            if b < a:
                raise PlanError("The last month comes after the first.")
            if months_between(a, b) + 1 > MAX_MONTHS:
                raise PlanError(f"A plan runs up to {MAX_MONTHS} months.")
            return {"start": a, "end": b}
        if field in ("target", "price", "over_min"):
            return dollars(value)
        if field in ("owner_share", "renew_pct", "refunds_pct", "over_pct"):
            return percent(value)
        if field == "lookback":
            if not isinstance(value, list) or not value or len(value) > 36:
                raise PlanError("Pick one to 36 months.")
            out = sorted({valid_key(k) for k in value})
            return out
        if field == "steps":
            if not isinstance(value, list) or len(value) > 12:
                raise PlanError("Up to twelve costs that start as members grow.")
            out = []
            for x in value:
                if not isinstance(x, dict) or x.get("line") not in cost_lines:
                    raise PlanError("Each one needs a cost line.")
                out.append({"label": _text(x.get("label"), 80, "A cost that starts as we grow"), "line": x["line"],
                            "amount": dollars(x.get("amount"), 10_000_000), "at": members(x.get("at")),
                            "on": bool(x.get("on", True))})
            return out
        if field == "once":
            if not isinstance(value, list) or len(value) > 24:
                raise PlanError("Up to 24 one-time costs.")
            out = []
            for x in value:
                if not isinstance(x, dict) or x.get("line") not in cost_lines:
                    raise PlanError("Each one needs a cost line.")
                out.append({"label": _text(x.get("label"), 80, "A one-time cost"), "line": x["line"],
                            "key": valid_key(x.get("key")), "amount": dollars(x.get("amount"), 10_000_000),
                            "on": bool(x.get("on", True))})
            return out
    elif len(rest) == 1:
        k = rest[0]
        if field == "lines":
            if k not in rev_lines + cost_lines:
                raise PlanError("That line isn't one the plan sets." if k != (data.get("dues") or {}).get("line")
                                else "Dues are members times the price: set the price instead.")
            if value is None:
                return None
            if not isinstance(value, dict) or value.get("bucket") not in BUCKETS:
                raise PlanError("A line is fixed, a member a month, or a new member.")
            if value["bucket"] == "new" and k not in cost_lines:
                raise PlanError("Only a cost is paid for each new member.")
            amt = value.get("amount")
            return {"bucket": value["bucket"], "amount": None if amt is None else dollars(amt, 10_000_000)}
        if field == "plans" and k in dict(PLANS):
            if value is None:
                return None
            ms = value.get("milestones") if isinstance(value, dict) else None
            if not isinstance(ms, list) or len(ms) > 12:
                raise PlanError("Up to twelve milestones: a number of members by a month.")
            seen = {}
            for x in ms:
                if not isinstance(x, dict):
                    raise PlanError("A milestone is a number of members by a month.")
                seen[valid_key(x.get("key"))] = members(x.get("members"))
            return {"milestones": [{"key": key, "members": n} for key, n in sorted(seen.items())]}
        if field == "accounts" and isinstance(k, str) and 0 < len(k) <= 50:
            below = list(data["lines"].get("below") or [])
            if value is None or value == "skip" or value in rev_lines + cost_lines + below \
                    + [(data.get("dues") or {}).get("line")]:
                return value
            raise PlanError("Pick a line, or leave it out.")
    raise PlanError(f"Nothing to change at {'/'.join(path)}.")


# ── QuickBooks, after the file's year ───────────────────────────────────────────────────────────

PL_REVENUE = {"Income", "Other Income"}
PL_COST = {"Expense", "Other Expense", "Cost of Goods Sold"}


def _norm(name: str | None) -> str:
    """An account name compared loosely: case, spaces and the leading account number of each level don't count
    ("61300 Contract Labor:Virtual Assistants" is "contract labor:virtual assistants")."""
    segs = [re.sub(r"^\d[\d.\-]*\s+", "", s.strip().lower()) for s in str(name or "").split(":")]
    return ":".join(re.sub(r"\s+", " ", s) for s in segs if s)


def account_index(data: dict, co: str) -> dict[str, str]:
    """The file's own account-to-line map for one company ({normalized account: line}): every account the review
    put on a line (`acct_line`), and each line's main account (`main`)."""
    acc = data.get("accounts") or {}
    out: dict[str, str] = {}
    for k, line in (acc.get("acct_line") or {}).items():          # "company|account": line
        c, _, a = k.partition("|")
        if c == co and line and a:
            out[_norm(a)] = line
    for k, account in (acc.get("main") or {}).items():             # "company|line": its main account
        c, _, ln = k.partition("|")
        if c == co and account:
            out.setdefault(_norm(account), ln)
    return out


def match_line(index: dict[str, str], saved: dict, qid: str, name: str, fqn: str | None) -> tuple[str | None, str]:
    """Which line a QuickBooks account is on: the owners' own pick, else the file's map by its full name, its leaf
    name or its last level. ("skip", "saved") when they left it out; (None, "") when nothing places it."""
    if saved.get(qid):
        return saved[qid], "saved"
    for n in (fqn, name, (fqn or "").split(":")[-1]):
        if n and (line := index.get(_norm(n))):
            return line, "file"
    return None, ""


async def quickbooks_months(s: AsyncSession, tenant_id, business, data: dict, co: str, saved_accounts: dict,
                            after: str, today: dt.date) -> dict:
    """The company's QuickBooks activity, month by month, for every month after `after` through today's: each P&L
    account's movement (the normal Books tab's monthly trial-balance pull), placed on the file's lines. What the map
    can't place is kept by account and said, never dropped. Reads only."""
    from ..models import AccountPeriodBalance, CoaMap
    out = {"connected": business is not None, "business": getattr(business, "name", None), "as_of": None,
           "months": {}, "accounts": []}
    if business is None:
        return out
    maps = {m.qbo_account_id: m for m in (await s.execute(select(CoaMap).where(
        CoaMap.tenant_id == tenant_id, CoaMap.business_id == business.id))).scalars()}
    first = add_months(after, 1)
    rows = (await s.execute(select(AccountPeriodBalance).where(
        AccountPeriodBalance.tenant_id == tenant_id, AccountPeriodBalance.business_id == business.id,
        AccountPeriodBalance.period_start >= dt.date(int(first[:4]), int(first[5:7]), 1),
        AccountPeriodBalance.period_start <= today))).scalars().all()
    index = account_index(data, co)
    lines = data["lines"]
    months: dict[str, dict] = {}
    accounts: dict[str, dict] = {}
    as_of = None
    for r in rows:
        ps, pe = r.period_start, r.period_end
        # one calendar month exactly: the table holds the dashboard's windows (quarter, year to date) too
        if ps.day != 1 or pe != dt.date(ps.year, ps.month, monthrange(ps.year, ps.month)[1]):
            continue
        m = maps.get(r.qbo_account_id)
        kind = (m.qbo_account_type or "") if m else ""
        if kind not in PL_REVENUE and kind not in PL_COST:
            continue
        amount = float(r.amount or 0)
        if abs(amount) < 0.005:
            continue
        k = key_of(ps)
        mon = months.setdefault(k, {"revenue": defaultdict(float), "costs": defaultdict(float),
                                    "below": 0.0, "unplaced": 0.0, "partial": k == key_of(today)})
        line, how = match_line(index, saved_accounts, r.qbo_account_id, m.qbo_account_name, m.qbo_account_fqn)
        a = accounts.setdefault(r.qbo_account_id, {
            "id": r.qbo_account_id, "name": m.qbo_account_fqn or m.qbo_account_name, "type": kind,
            "side": "revenue" if kind in PL_REVENUE else "cost", "line": line, "how": how, "total": 0.0,
            "months": defaultdict(float)})
        # what it is on the P&L's own terms: money in for an income account, money out for a cost
        shown = -amount if kind in PL_REVENUE else amount
        a["total"] += shown
        a["months"][k] += shown
        if line in lines["costs"]:
            mon["costs"][line] += amount                 # debit-positive: a cost as it reads
        elif line in lines["revenue"]:
            mon["revenue"][line] -= amount               # credit-normal: revenue as it reads
        elif line == "skip" or line in (lines.get("below") or []):
            mon["below"] += shown
        else:
            mon["unplaced"] += shown
        if r.synced_at and (as_of is None or r.synced_at > as_of):
            as_of = r.synced_at
    out["as_of"] = as_of.isoformat() if as_of else None
    out["months"] = {k: {"revenue": {x: _r(v) for x, v in m["revenue"].items()},
                         "costs": {x: _r(v) for x, v in m["costs"].items()},
                         "below": _r(m["below"]), "unplaced": _r(m["unplaced"]), "partial": m["partial"]}
                     for k, m in sorted(months.items())}
    out["accounts"] = sorted(({**a, "total": _r(a["total"]), "months": {k: _r(v) for k, v in sorted(a["months"].items())}}
                              for a in accounts.values()), key=lambda a: (a["line"] is not None, -abs(a["total"])))
    return out


# ── history: the corrected books, then QuickBooks ───────────────────────────────────────────────

def history(bk, co: str, qb: dict) -> list[dict]:
    """Every month with figures, oldest first: the file's months from its corrected books, then QuickBooks' months
    after the file's last. Each {key, label, source, partial, revenue: {line}, costs: {line}}."""
    year = int(bk.d["period"]["start"][:4])
    end = dt.date.fromisoformat(bk.d["period"]["end"])
    out = []
    for m in bk.MONTHS:
        k = f"{year}-{m:02d}"
        partial = k == key_of(end) and end.day < monthrange(end.year, end.month)[1]
        out.append({"key": k, "label": label(k), "source": "books", "partial": partial,
                    "through": end.isoformat() if partial else None,
                    "revenue": {x: _r(bk.corr.get((co, x, m), 0.0)) for x in bk.REVENUE},
                    "costs": {x: _r(bk.corr.get((co, x, m), 0.0)) for x in bk.COSTS}})
    last = out[-1]["key"] if out else None
    for k, m in (qb.get("months") or {}).items():
        if last and k <= last:
            continue
        out.append({"key": k, "label": label(k), "source": "quickbooks", "partial": m["partial"], "through": None,
                    "revenue": dict(m["revenue"]), "costs": dict(m["costs"]), "unplaced": m["unplaced"]})
    return out


# ── the plan ─────────────────────────────────────────────────────────────────────────────────────

class Plan:
    """One company's plan, computed once from its history, its members' records and the saved settings."""

    def __init__(self, bk, block: dict, saved: dict | None, qb: dict, today: dt.date, stamps: dict | None = None):
        self.bk, self.block, self.today = bk, block, today
        self.co = block["company"]
        self.saved = saved or {}
        self.stamps = stamps if stamps is not None else (self.saved.get("stamps") or {})
        self.qb = qb
        self.dues = block["revenue_line"]
        self.hist = history(bk, self.co, qb)
        self.by_key = {h["key"]: h for h in self.hist}
        self._settings()
        self._lines()

    # ---- the settings, each with where it starts
    def _src(self, field: str, default, said: str):
        v = self.saved.get(field)
        st = self.stamps.get(field)
        return {"value": default if v is None else v, "default": default, "set": v is not None,
                "source": said if v is None else "set here", "stamp": st if v is not None else None}

    def _settings(self):
        b = self.block
        today_key = key_of(self.today)
        full = [h["key"] for h in self.hist if not h["partial"] and h["key"] < today_key]
        default_lb = full[-LOOKBACK_DEFAULT:]
        lb = self.saved.get("lookback")
        self.lookback = [k for k in (lb or default_lb) if k in self.by_key]
        self.lookback_missing = [k for k in (lb or []) if k not in self.by_key]
        books_end = key_of(dt.date.fromisoformat(self.bk.d["period"]["end"]))
        y = int(books_end[:4]) + 1
        period = self.saved.get("period") or {"start": f"{y}-01", "end": f"{y}-12"}
        self.keys = keys(period["start"], period["end"])
        members_now = int((b.get("contracts") or {}).get("members") or 0)
        self.members_now = members_now
        price = float((b.get("assumptions") or {}).get("new_value") or 0)
        n_primary = int((b.get("pricing") or {}).get("members") or members_now)
        fwd = (self.bk.inp.get("forward") or {}).get(self.co) or {}
        renew = fwd.get("renew_pct")
        renew_from = "Forecast's renewal rate"
        if renew is None:
            renew = float((b.get("assumptions") or {}).get("renew_pct") or 0)
            ret = b.get("retention") or {}
            renew_from = (f"the last twelve months: {ret.get('lost12', 0)} of "
                          f"{ret.get('members', 0) + ret.get('lost12', 0)} members left") if ret.get("lost12") \
                else "the records: no lost memberships in the last twelve months"
        refunds, refund_lines = self._refunds()
        lb_said = span_label(self.lookback) or "no months"
        self.refund_lines = refund_lines
        self.s = {
            "period": {**self._src("period", period, "the year after the books"),
                       "value": period},
            "lookback": {**self._src("lookback", default_lb, "the last three full months"), "value": self.lookback,
                         "label": lb_said},
            "target": self._src("target", STARTING["target"], "Dec 4: what it has to make"),
            "owner_share": self._src("owner_share", STARTING["owner_share"], "Dec 4: the owner's share"),
            "price": self._src("price", _r(price), f"what the {n_primary} members on record pay a year, on average"),
            "renew_pct": self._src("renew_pct", float(renew), renew_from),
            "refunds_pct": self._src("refunds_pct", refunds,
                                     f"refunds against dues, {lb_said}" if refund_lines else "no refunds on the books"),
            "over_pct": self._src("over_pct", STARTING["over_pct"], "a line more than this over is flagged"),
            "over_min": self._src("over_min", STARTING["over_min"], "differences smaller than this aren't flagged"),
        }
        v = lambda f: float(self.s[f]["value"])
        self.price, self.renew, self.refunds = v("price"), v("renew_pct") / 100, v("refunds_pct") / 100
        self.share, self.target = v("owner_share") / 100, v("target")
        self.steps = [x for x in (self.saved.get("steps") or [])]
        self.once = [x for x in (self.saved.get("once") or [])]

    def _avg(self, side: str, line: str) -> float:
        ks = self.lookback
        return sum(float(self.by_key[k][side].get(line, 0.0)) for k in ks) / len(ks) if ks else 0.0

    def _refunds(self) -> tuple[float, list[str]]:
        """Refunds as a share of dues over the months picked: the revenue lines that take money back (their total
        over the history is below zero)."""
        lines = [x for x in self.bk.REVENUE if x != self.dues
                 and sum(float(h["revenue"].get(x, 0.0)) for h in self.hist) < -0.5]
        ks = self.lookback
        dues = sum(float(self.by_key[k]["revenue"].get(self.dues, 0.0)) for k in ks)
        back = -sum(float(self.by_key[k]["revenue"].get(x, 0.0)) for k in ks for x in lines)
        return (_r(max(0.0, min(100.0, back / dues * 100))) if dues > 0 else 0.0), lines

    def joins_a_month(self) -> float:
        """New members a month in the months picked, from the records' enrollment dates (members still active)."""
        j = self.block.get("joins") or {}
        return sum(float(j.get(k, 0)) for k in self.lookback) / len(self.lookback) if self.lookback else 0.0

    def _lines(self):
        """Every line the plan carries, with its bucket, its amount and where each came from."""
        rev_all = [x for x in self.bk.REVENUE if x != self.dues and x not in self.refund_lines]
        saved = self.saved.get("lines") or {}
        has = lambda side, x: any(abs(float(h[side].get(x, 0.0))) >= 0.5 for h in self.hist) or x in saved
        joins = self.joins_a_month()
        out = []
        for side, names in (("revenue", rev_all), ("costs", self.bk.COSTS)):
            for x in names:
                if not has(side, x):
                    continue
                avg = self._avg(side, x)
                sv = saved.get(x) or {}
                bucket = sv.get("bucket") or "fixed"
                per = {"fixed": avg, "member": avg / self.members_now if self.members_now else 0.0,
                       "new": avg / joins if joins else 0.0}
                amount = sv.get("amount")
                flag = None
                if bucket == "new" and amount is None and not joins:
                    flag = "No one joined in those months on the records, so there's nothing to divide by: set it."
                if bucket == "member" and amount is None and not self.members_now:
                    flag = "No members on record today, so there's nothing to divide by: set it."
                out.append({"line": x, "side": "revenue" if side == "revenue" else "cost", "avg": _r(avg),
                            "bucket": bucket, "amount": _r(per[bucket] if amount is None else amount),
                            "default": {b: _r(v) for b, v in per.items()}, "set": bool(sv),
                            "stamp": self.stamps.get(f"lines/{x}") if sv else None, "flag": flag,
                            "uncertain": x.startswith(("Uncategorized", "Not yet"))})
        # a cost line's average as a percent of today's costs, one decimal (step 5's share bars); None for revenue
        today_costs = sum(self._avg("costs", x) for x in self.bk.COSTS)
        for l in out:
            l["share_today"] = (None if l["side"] != "cost"
                                else round(l["avg"] / today_costs * 100, 1) if today_costs > 0 else 0.0)
        self.lines = out

    # ---- members, month by month
    def milestones(self, p: str) -> list[dict]:
        saved = (self.saved.get("plans") or {}).get(p)
        if saved is not None:
            return list(saved.get("milestones") or [])
        start, end = self.keys[0], self.keys[-1]
        return [{"key": start if w == "start" else end, "members": n} for w, n in STARTING["members"][p]]

    def path(self, p: str, ks: list[str]) -> dict[str, int]:
        """Members at the end of each month: from today's count in today's month, a straight line to each milestone,
        held after the last. A milestone in today's month or before it is where the line starts instead of today's
        count (a plan for a period already under way); months before today's sit at that start."""
        now = key_of(self.today)
        ms = sorted(self.milestones(p), key=lambda m: m["key"])
        past = [m for m in ms if m["key"] <= now]
        pts = [(now, float(past[-1]["members"] if past else self.members_now))]
        pts += [(m["key"], float(m["members"])) for m in ms if m["key"] > now]
        out = {}
        for k in ks:
            if k <= pts[0][0]:
                v = pts[0][1]
            elif k >= pts[-1][0]:
                v = pts[-1][1]
            else:
                v = pts[-1][1]
                for (a, va), (b, vb) in zip(pts, pts[1:]):
                    if a <= k <= b:
                        v = va + (vb - va) * months_between(a, k) / months_between(a, b)
                        break
            out[k] = int(round(v))
        return out

    # ---- one plan, month by month
    def project(self, p: str) -> dict:
        ks = self.keys
        before = add_months(ks[0], -1)
        mem = self.path(p, [before] + ks)
        rev_lines = [l for l in self.lines if l["side"] == "revenue"]
        cost_lines = [l for l in self.lines if l["side"] == "cost"]
        step_lines = [x["line"] for x in self.steps if x.get("on")] + [x["line"] for x in self.once if x.get("on")]
        names_rev = [self.dues] + [l["line"] for l in rev_lines]
        names_cost = [l["line"] for l in cost_lines] + [x for x in dict.fromkeys(step_lines)
                                                        if x not in {l["line"] for l in cost_lines}]
        by_line = {x: [] for x in names_rev + names_cost}
        rows = []
        for i, k in enumerate(ks):
            prev = mem[ks[i - 1] if i else before]
            m = mem[k]
            leaving = prev * (1 - self.renew) / 12
            new = max(0.0, m - prev + leaving)
            vals = defaultdict(float)
            vals[self.dues] = m * self.price / 12 * (1 - self.refunds)
            for l in rev_lines:
                vals[l["line"]] = l["amount"] * (m if l["bucket"] == "member" else 1)
            for l in cost_lines:
                vals[l["line"]] = l["amount"] * {"fixed": 1, "member": m, "new": new}[l["bucket"]]
            for x in self.steps:
                if x.get("on") and m >= int(x["at"]):
                    vals[x["line"]] += float(x["amount"])
            for x in self.once:
                if x.get("on") and x["key"] == k:
                    vals[x["line"]] += float(x["amount"])
            revenue = sum(vals[x] for x in names_rev)
            costs = sum(vals[x] for x in names_cost)
            profit = revenue - costs
            for x in by_line:
                by_line[x].append(vals[x])
            rows.append({"key": k, "members": m, "new": new, "leaving": leaving, "revenue": revenue, "costs": costs,
                         "profit": profit, "take": self.share * profit, "target": self.target / 12})
        return {"keys": ks, "rows": rows, "by_line": by_line, "rev_lines": names_rev, "cost_lines": names_cost,
                "start_members": mem[before]}

    # ---- the floor: the fewest members, held a year, that get the owner to the target
    def year_at(self, n: int) -> dict:
        rev = [l for l in self.lines if l["side"] == "revenue"]
        cost = [l for l in self.lines if l["side"] == "cost"]
        dues = n * self.price * (1 - self.refunds)
        other = sum(l["amount"] * 12 * (n if l["bucket"] == "member" else 1) for l in rev)
        replacements = n * (1 - self.renew)
        spend = sum(l["amount"] * {"fixed": 12, "member": 12 * n, "new": replacements}[l["bucket"]] for l in cost)
        spend += sum(float(x["amount"]) * 12 for x in self.steps if x.get("on") and n >= int(x["at"]))
        months = len(self.keys)
        once = sum(float(x["amount"]) for x in self.once if x.get("on") and x["key"] in set(self.keys))
        spend += once * 12 / months if months else 0.0
        profit = dues + other - spend
        return {"members": n, "revenue": _r(dues + other), "costs": _r(spend), "profit": _r(profit),
                "take": _r(self.share * profit)}

    def floor(self, floor_members: int) -> dict:
        need = None
        if self.share > 0:
            for n in range(0, MAX_MEMBERS + 1):
                if self.year_at(n)["take"] >= self.target - 0.005:
                    need = n
                    break
        at = self.year_at(floor_members)
        # the price a member would have to pay for the floor's members alone to get there (the rest as it is)
        price_needed = None
        if floor_members and self.share > 0 and self.refunds < 1:
            without = self.year_at(floor_members)
            dues_now = floor_members * self.price * (1 - self.refunds)
            need_profit = self.target / self.share
            price_needed = _r(max(0.0, (need_profit - (without["profit"] - dues_now))
                                  / (floor_members * (1 - self.refunds))))
        zero = self.year_at(0)
        one = self.year_at(1)
        return {"target": self.target, "share": self.share * 100, "members_needed": need,
                "profit_needed": _r(self.target / self.share) if self.share else None,
                "floor_members": floor_members, "at_floor": at, "price_needed": price_needed,
                # the target less the take at the floor's members, never below zero
                "short_at_floor": _r(max(0.0, self.target - at["take"])),
                # the members bar, in whole members: today's, what the Floor plan adds, what is still to find, and
                # what the Floor plan has to spare once it passes the need
                "bar": None if need is None else {
                    "today": self.members_now,
                    "gain": max(0, min(floor_members, need) - self.members_now),
                    "gap": max(0, need - max(floor_members, self.members_now)),
                    "spare": max(0, floor_members - max(need, self.members_now))},
                "at_today": self.year_at(self.members_now), "members_now": self.members_now,
                # what each member adds to the year's profit, and what the year costs before the first one
                "per_member": _r(one["profit"] - zero["profit"]), "base": _r(-zero["profit"])}

    # ---- today, from the months picked
    def today_view(self) -> dict:
        rev = sum(self._avg("revenue", x) for x in self.bk.REVENUE)
        cost = sum(self._avg("costs", x) for x in self.bk.COSTS)
        dues = self._avg("revenue", self.dues)
        b = self.block
        det = b.get("detail") or {}
        return {"members": self.members_now, "left_out": len(det.get("left_out") or []) or det.get("left_out_count", 0),
                "price": _r(self.price), "price_records": self.s["price"]["default"],
                "dues_month": _r(dues), "price_books": _r(dues * 12 / self.members_now) if self.members_now else None,
                "revenue_month": _r(rev), "costs_month": _r(cost), "profit_month": _r(rev - cost),
                "take_year": _r(self.share * (rev - cost) * 12), "joins_month": _r(self.joins_a_month()),
                "cost_member_month": _r(cost / self.members_now) if self.members_now else None,
                "months": len(self.lookback), "label": self.s["lookback"]["label"],
                "sources": sorted({self.by_key[k]["source"] for k in self.lookback})}


# ── rolling a plan's months up to quarters and years ────────────────────────────────────────────

def roll(proj: dict, grain: str) -> dict:
    """A projection at a grain: months as they are, or summed by quarter or calendar year (members at the end of each,
    new members and money summed). Each line's figures line up with the rows."""
    group = {"month": lambda k: k, "quarter": _quarter, "year": lambda k: k[:4]}[grain]
    order, rows, idx = [], {}, defaultdict(list)
    for i, r in enumerate(proj["rows"]):
        g = group(r["key"])
        if g not in rows:
            order.append(g)
            rows[g] = {"key": g, "months": 0, "members": 0, "new": 0.0, "leaving": 0.0, "revenue": 0.0, "costs": 0.0,
                       "profit": 0.0, "take": 0.0, "target": 0.0}
        x = rows[g]
        x["months"] += 1
        x["members"] = r["members"]
        for f in ("new", "leaving", "revenue", "costs", "profit", "take", "target"):
            x[f] += r[f]
        idx[g].append(i)

    def lab(g):
        if grain == "month":
            return label(g)
        if grain == "quarter":
            return f"Q{g[-1]} {g[:4]}"
        return g

    # over_short: the take less the target, worked from the unrounded sums so the page never subtracts
    out_rows = [{**{f: (_r(v) if isinstance(v, float) else v) for f, v in rows[g].items()}, "label": lab(g),
                 "new": round(rows[g]["new"], 1), "leaving": round(rows[g]["leaving"], 1),
                 "over_short": _r(rows[g]["take"] - rows[g]["target"])} for g in order]
    if grain == "month":
        # the take added up from the plan's first month (the chart's share measure), from the unrounded months
        so_far = 0.0
        for row, g in zip(out_rows, order):
            so_far += rows[g]["take"]
            row["take_to_date"] = _r(so_far)
    lines = {x: [_r(sum(v[i] for i in idx[g])) for g in order] for x, v in proj["by_line"].items()}
    return {"rows": out_rows, "lines": lines}


def split(tot: dict, line_totals: dict, cost_lines: list[str]) -> dict:
    """Where each dollar of a plan's revenue goes: the cost lines worth showing, then the owner's share and the rest of
    the profit. Cents are whole cents of each revenue dollar, and with a profit the three always add to 100."""
    rev, costs, profit, take = tot["revenue"], tot["costs"], tot["profit"], tot["take"]
    base = max(rev, costs)
    cents = lambda v: int(v / rev * 100 + 0.5) if rev > 0 and v > 0 else 0     # halves round up, as the page's do
    amounts = [(x, line_totals.get(x, 0.0)) for x in cost_lines]
    big = sorted(((x, v) for x, v in amounts if base > 0 and v / base >= 0.02), key=lambda t: -t[1])
    small = [(x, v) for x, v in amounts if v > 0.5 and not (base > 0 and v / base >= 0.02)]
    parts = [{"label": x, "kind": "cost", "amount": _r(v), "cents": cents(v)} for x, v in big]
    if small:
        v = sum(v for _, v in small)
        parts.append({"label": small[0][0] if len(small) == 1 else f"Other costs ({len(small)} lines)",
                      "kind": "cost", "amount": _r(v), "cents": cents(v)})
    if profit <= 0.5:
        return {"costs_cents": cents(costs), "take_cents": 0, "rest_cents": 0, "loss": True,
                "over": _r(max(0.0, costs - rev)), "parts": parts}
    costs_cents = min(100, cents(costs))
    take_cents = max(0, min(cents(take), 100 - costs_cents))
    rest_cents = 100 - costs_cents - take_cents
    parts.append({"label": "The owner's share", "kind": "take", "amount": _r(take), "cents": take_cents})
    if profit - take > 0.5:
        parts.append({"label": "The rest of the profit", "kind": "rest", "amount": _r(profit - take), "cents": rest_cents})
    return {"costs_cents": costs_cents, "take_cents": take_cents, "rest_cents": rest_cents, "loss": False,
            "over": 0.0, "parts": parts}


def summarize(plan: Plan, p: str, name: str) -> dict:
    proj = plan.project(p)
    rows = proj["rows"]
    tot = {f: _r(sum(r[f] for r in rows)) for f in ("revenue", "costs", "profit", "take", "target")}
    tot["new"] = round(sum(r["new"] for r in rows), 1)
    tot["leaving"] = round(sum(r["leaving"] for r in rows), 1)
    tot["over_short"] = _r(sum(r["take"] - r["target"] for r in rows))
    months = len(rows)
    line_totals = {x: _r(sum(v)) for x, v in proj["by_line"].items()}
    saved = (plan.saved.get("plans") or {}).get(p)
    return {"key": p, "label": name, "milestones": plan.milestones(p), "set": saved is not None,
            "stamp": plan.stamps.get(f"plans/{p}") if saved is not None else None,
            "start_members": proj["start_members"], "end_members": rows[-1]["members"] if rows else 0,
            "first_members": rows[0]["members"] if rows else 0,
            "totals": tot, "months": months, "meets": tot["take"] >= tot["target"] - 0.5,
            "short_by": _r(max(0.0, tot["target"] - tot["take"])),
            # the take as a whole percent of the target (the rail's meter and its words); 0 when there is no target
            "pct_of_target": int(round(tot["take"] / tot["target"] * 100)) if tot["target"] > 0 else 0,
            "a_year": {f: _r(tot[f] * 12 / months) for f in ("revenue", "costs", "profit", "take")} if months else None,
            "rev_lines": proj["rev_lines"], "cost_lines": proj["cost_lines"],
            # each line summed over the period (the table's last column)
            "line_totals": line_totals,
            # where each dollar of revenue goes (step 4's dollar bar)
            "split": split(tot, line_totals, proj["cost_lines"]),
            "grains": {g: roll(proj, g) for g in ("month", "quarter", "year")}}


def build(bk, block: dict, saved: dict | None, qb: dict, today: dt.date, owner: str | None) -> dict:
    """Everything the Plan page shows for one company."""
    plan = Plan(bk, block, saved, qb, today)
    plans = [summarize(plan, p, name) for p, name in PLANS]
    floor_members = plans[0]["end_members"]
    partner = next((x for x in bk.d.get("partners") or [] if x["company"] == plan.co), None)
    rate = float(bk.inp["rates"].get(plan.co) or 0) * 100 if partner else 0.0
    locked = (saved or {}).get("locked")
    return {
        "company": plan.co, "owner": owner or "The owner", "today": today.isoformat(), "dues_line": plan.dues,
        "period": {"start": plan.keys[0], "end": plan.keys[-1], "months": len(plan.keys),
                   "label": span_label(plan.keys)},
        "history": {"months": [{k: h[k] for k in ("key", "label", "source", "partial", "through")}
                               | {"in_lookback": h["key"] in plan.lookback,
                                  "revenue": _r(sum(h["revenue"].values())), "costs": _r(sum(h["costs"].values())),
                                  "unplaced": h.get("unplaced", 0.0)} for h in plan.hist],
                    "missing": plan.lookback_missing},
        "quickbooks": {k: qb.get(k) for k in ("connected", "business", "as_of")}
                      | {"months": len(qb.get("months") or {}),
                         "unplaced": sum(1 for a in qb.get("accounts") or [] if a["line"] is None)},
        "today_view": plan.today_view(),
        "settings": plan.s, "lines": plan.lines, "refund_lines": plan.refund_lines,
        "steps": plan.steps, "once": plan.once,
        "floor": plan.floor(floor_members),
        "plans": plans,
        "partner": ({"name": partner["person"], "rate": _r(rate), "with_owner": _r(rate + plan.share * 100),
                     "over": rate + plan.share * 100 > 100.005} if partner else None),
        "locked": ({k: locked.get(k) for k in ("plan", "label", "at", "by", "start", "end")} if locked else None),
    }


# ── locking a plan as the budget, and tracking against it ──────────────────────────────────────

def lock(bk, block: dict, saved: dict | None, qb: dict, today: dt.date, p: str, who: str, words: str) -> dict:
    """The plan as it stands, frozen: every month's members, each line, the totals, and the owner's share and target
    it was made with. What tracking measures against until another plan is locked."""
    if p not in dict(PLANS):
        raise PlanError("Pick the floor, the goal or the stretch.")
    plan = Plan(bk, block, saved, qb, today)
    proj = plan.project(p)
    return {"plan": p, "label": _text(words, 80, f"{dict(PLANS)[p]} plan"), "at": dt.datetime.now(dt.timezone.utc)
            .isoformat(timespec="seconds"), "by": who, "start": proj["keys"][0], "end": proj["keys"][-1],
            "share": plan.share * 100, "target": plan.target, "keys": proj["keys"],
            "members": [r["members"] for r in proj["rows"]], "new": [round(r["new"], 2) for r in proj["rows"]],
            "revenue": {x: [_r(v) for v in proj["by_line"][x]] for x in proj["rev_lines"]},
            "costs": {x: [_r(v) for v in proj["by_line"][x]] for x in proj["cost_lines"]}}


def track(bk, block: dict, saved: dict | None, qb: dict, today: dt.date, owner: str | None) -> dict:
    """The locked budget against what was actually earned and spent, month by month and line by line: the corrected
    books for the file's months, QuickBooks for the months after. Months not in yet say so. With no budget locked,
    the plan period's actual months alone."""
    plan = Plan(bk, block, saved, qb, today)
    locked = (saved or {}).get("locked")
    over_pct, over_min = float(plan.s["over_pct"]["value"]), float(plan.s["over_min"]["value"])
    ks = locked["keys"] if locked else plan.keys
    share = float(locked["share"]) / 100 if locked else plan.share
    target = float(locked["target"]) if locked else plan.target
    rev_names = list(locked["revenue"]) if locked else [plan.dues] + [l["line"] for l in plan.lines
                                                                       if l["side"] == "revenue"]
    cost_names = list(locked["costs"]) if locked else [l["line"] for l in plan.lines if l["side"] == "cost"]
    # every line that has an actual in these months, even if the budget didn't plan it
    for k in ks:
        h = plan.by_key.get(k)
        if not h:
            continue
        for x, v in h["revenue"].items():
            if abs(v) >= 0.5 and x not in rev_names:
                rev_names.append(x)
        for x, v in h["costs"].items():
            if abs(v) >= 0.5 and x not in cost_names:
                cost_names.append(x)

    def flag(side, budget, actual, partial=False):
        """over or under by more than the owners' threshold, else on. A month still in progress is only "open" --
        unless its spending is already over, which a finished month can only make worse."""
        if actual is None:
            return None
        gap = (actual - budget) if side == "cost" else (budget - actual)
        room = max(over_min, abs(budget) * over_pct / 100)
        if gap > room:
            return ("over" if side == "cost" else "under") if not partial or side == "cost" else "open"
        if -gap > room:
            return ("under" if side == "cost" else "over") if not partial or side == "revenue" else "open"
        return "open" if partial else "on"

    months = []
    lines = [{"line": x, "side": side, "budget": [], "actual": []}
             for side, names in (("revenue", rev_names), ("cost", cost_names)) for x in names]
    for i, k in enumerate(ks):
        h = plan.by_key.get(k)
        actual = None
        if h:
            actual = {"revenue": _r(sum(h["revenue"].get(x, 0.0) for x in plan.bk.REVENUE)),
                      "costs": _r(sum(h["costs"].values()))}
            actual["profit"] = _r(actual["revenue"] - actual["costs"])
            actual["take"] = _r(share * actual["profit"])
        bud = None
        if locked:
            br = sum(v[i] for v in locked["revenue"].values())
            bc = sum(v[i] for v in locked["costs"].values())
            bud = {"revenue": _r(br), "costs": _r(bc), "profit": _r(br - bc), "take": _r(share * (br - bc)),
                   "members": locked["members"][i]}
        partial = bool(h and h["partial"])
        months.append({"key": k, "label": label(k), "source": h["source"] if h else None,
                       "partial": partial, "budget": bud, "actual": actual,
                       "unplaced": h.get("unplaced", 0.0) if h else 0.0,
                       "status": flag("cost", bud["costs"], actual["costs"], partial) if bud and actual else None})
        for ln in lines:
            x = ln["line"]
            src = "revenue" if ln["side"] == "revenue" else "costs"
            b = (locked[src].get(x) or [0.0] * len(ks))[i] if locked else None
            ln["budget"].append(_r(b) if b is not None else None)
            ln["actual"].append(_r(h[src].get(x, 0.0)) if h else None)
    # "to date" runs through the last finished month with actuals; a month still in progress is shown on its own
    done = [i for i, m in enumerate(months) if m["actual"] is not None and not m["partial"]]
    through = months[done[-1]]["key"] if done else None
    upto = done[-1] + 1 if done else 0
    in_progress = next((m["key"] for m in months if m["partial"] and m["actual"] is not None), None)

    def ytd(series, n):
        vals = [v for v in series[:n] if v is not None]
        return _r(sum(vals)) if vals else None

    for ln in lines:
        ln["budget_to_date"] = ytd(ln["budget"], upto) if locked else None
        ln["actual_to_date"] = ytd(ln["actual"], upto)
        ln["budget_total"] = ytd(ln["budget"], len(ks)) if locked else None
        ln["status"] = (flag(ln["side"], ln["budget_to_date"] or 0.0, ln["actual_to_date"])
                        if locked and ln["actual_to_date"] is not None else None)
        ln["months"] = [flag(ln["side"], b or 0.0, a, m["partial"]) if locked and a is not None else None
                        for b, a, m in zip(ln["budget"], ln["actual"], months)]
    tot = lambda f, which: _r(sum((m[which] or {}).get(f, 0.0) for m in months[:upto] if m[which]))
    to_date = {f: {"budget": tot(f, "budget") if locked else None, "actual": tot(f, "actual")}
               for f in ("revenue", "costs", "profit", "take")}
    return {
        "company": plan.co, "owner": owner or "The owner", "today": today.isoformat(),
        "locked": ({k: locked.get(k) for k in ("plan", "label", "at", "by", "start", "end", "share", "target")}
                   if locked else None),
        "plan_period": {"start": plan.keys[0], "end": plan.keys[-1]},
        "share": share * 100, "target": target, "over_pct": over_pct, "over_min": over_min,
        "months": months, "lines": [ln for ln in lines if any(v for v in ln["budget"] if v) or
                                    any(v for v in ln["actual"] if v)],
        "through": through, "in_progress": in_progress, "to_date": to_date, "months_to_date": upto,
        "quickbooks": {k: qb.get(k) for k in ("connected", "business", "as_of")},
        "accounts": [{k: a[k] for k in ("id", "name", "type", "side", "line", "how", "total")}
                     | {"in_period": _r(sum(v for k, v in a["months"].items() if k in set(ks)))}
                     for a in qb.get("accounts") or []],
        "books_through": bk.d["period"]["end"],
    }
