"""Campaign grouping, thresholds, and banding. SPEC-ads-module.md Part 10.3.

Pure functions, no database, no I/O - so every rule here is testable without a fixture and
without a Meta token.

WHY GROUPING IS DATA. Sarah's dashboard classified campaigns with a naming heuristic compiled
into a regex, which means the moment somebody renames a campaign, spend silently moves between
groups and nobody is told. Same shape as Launch.stage_map, and the same answer: a code default
that reproduces today's behaviour exactly, a per-account override that is data, one pure
classifier, and anything unmatched SURFACED rather than swallowed.

MULTI-TENANT. Nothing here reads global state. Every function takes the rules or thresholds it
should use, and the caller resolves those from `ad_account.group_rules` / `.thresholds`, falling
back to these defaults when the account has configured nothing. A tenant that never opens the
settings still gets correct behaviour; a tenant that does gets theirs and nobody else's.
"""
from __future__ import annotations

import re

# Spring B runs one Meta account for several programmes. The default groups are the brands
# and launches the L10 actually discusses. First match wins, so Dallas and Scottsdale are
# named before the generic Forum rule, and The Shift before a bare "edge".
DEFAULT_GROUP_RULES: list[dict] = [
    {"match": "contains", "value": "forum dallas", "label": "Forum Dallas"},
    {"match": "contains", "value": "dallas forum", "label": "Forum Dallas"},
    {"match": "contains", "value": "scottsdale", "label": "Forum Scottsdale"},
    {"match": "contains", "value": "the shift", "label": "beCollective / The Shift"},
    {"match": "contains", "value": "becollective", "label": "beCollective / The Shift"},
    {"match": "contains", "value": "be collective", "label": "beCollective / The Shift"},
    {"match": "contains", "value": "edge", "label": "Edge Webinar"},
    {"match": "contains", "value": "forum", "label": "Forum"},
]

FORUM_GROUPS = frozenset({"Forum Dallas", "Forum Scottsdale", "Forum"})

FALLBACK_GROUP = "Other"


def _norm(s: str) -> str:
    """Separator-normalised, CASE PRESERVED. `KB - The Shift` becomes `KB-The Shift`.

    NOT cosmetic. The shipped default matches the prefix `kb-`, taken from the mockup where
    campaigns were named `KB-Webinar-Retarget`. The live account names them `KB - The Shift -
    August2026`, with spaces around the dash - so nothing matched, all nineteen campaigns fell to
    Other, and "Where it came from" became one undifferentiated bar. Two spaces were the whole
    difference.

    Whitespace AROUND a dash collapses into the dash; whitespace on its own does not. Losing that
    distinction would flatten `KB - The Shift` to four equal tokens and label the group "The"
    rather than "The Shift". En and em dashes count as dashes, because Meta's own campaign names
    contain them.
    """
    t = re.sub(r"[\s]*[-–—_][\s]*", "-", str(s or ""))
    return re.sub(r"\s+", " ", t).strip().strip("-")


def match_name(name: str, match: str, value: str) -> bool:
    """Does a campaign name match a rule's value, under `prefix` or `contains`?

    Public because the allocation engine's traced method has to match campaigns the SAME way
    campaign grouping does (ALLOCATION-RULES-SPEC 5.4). Copying `_norm` into that module would
    be a second normalization, and the two would drift the first time one of them learned about
    a new kind of dash. `classify_campaign` below calls this rather than repeating it, so there
    is one answer to "does this campaign match" in the product.

    Returns False for an empty name, an empty value, or a value that normalizes away: a rule
    that matches everything is never what somebody meant to type.
    """
    if not name or not value:
        return False
    v = _norm(value).lower()
    if not v:
        return False
    low = _norm(name).lower()
    if match == "prefix":
        return low.startswith(v)
    if match == "contains":
        return v in low
    return False


def is_forum_group(label: str | None) -> bool:
    """Spend that belongs on Cost per Qualified Lead: Forum, not The Shift or the Edge."""
    return (label or "") in FORUM_GROUPS


def fatigue_signal(ctr_recent, ctr_prior, freq_recent, freq_prior) -> bool:
    """Frequency rising while CTR falls. Missing numbers are not a flag."""
    if None in (ctr_recent, ctr_prior, freq_recent, freq_prior):
        return False
    return float(freq_recent) > float(freq_prior) and float(ctr_recent) < float(ctr_prior)


def classify_campaign(name: str, rules: list[dict] | None = None) -> str:
    """Which group a campaign name belongs to. Pure, and deliberately boring.

    Returns FALLBACK_GROUP when nothing matches, and the read service COUNTS those rather than
    hiding them: a rising "Other" count is the leading indicator that the naming convention has
    drifted away from the rules, which is the moment before every group total quietly stops
    meaning what it used to.
    """
    if not name:
        return FALLBACK_GROUP
    n = _norm(name)
    low = n.lower()
    for r in rules if rules is not None else DEFAULT_GROUP_RULES:
        value = _norm(r.get("value")).lower()
        if not value:
            continue
        if r.get("match") == "prefix" and match_name(name, "prefix", r.get("value")):
            if not r.get("split"):
                return r.get("label") or FALLBACK_GROUP
            # The segment after the prefix, sliced from the CASE-PRESERVED form. Title-casing it
            # would render ForumVIP as "Forumvip" and BeCollective as "Becollective" - the ad
            # account's own capitalisation is how its operator recognises the thing.
            tail = [t for t in n[len(value):].split("-") if t.strip()]
            head = r.get("label") or FALLBACK_GROUP
            return f"{head} · {tail[0].strip()}" if tail else head
        if r.get("match") == "contains" and match_name(name, "contains", r.get("value")):
            return r.get("label") or FALLBACK_GROUP
    return FALLBACK_GROUP


MATCH_KINDS = ("prefix", "contains")
MAX_RULES = 40


def validate_group_rules(rules) -> list[str]:
    """Problems with a proposed rule set, as plain sentences. Empty list means it is usable.

    The PATCH endpoint wrote whatever JSON it was handed straight onto the column. classify_campaign
    is defensive enough not to raise on nonsense, which is worse rather than better: a malformed
    rule set silently classifies everything as Other, and the failure looks exactly like a naming
    drift somebody would then go hunting for in Ads Manager.
    """
    if rules is None:
        return []                                   # null means "use the defaults", which is valid
    if not isinstance(rules, list):
        return ["Grouping rules must be a list."]
    if len(rules) > MAX_RULES:
        return [f"Too many rules ({len(rules)}); the limit is {MAX_RULES}."]

    problems: list[str] = []
    for i, r in enumerate(rules, 1):
        if not isinstance(r, dict):
            problems.append(f"Rule {i} is not an object.")
            continue
        if r.get("match") not in MATCH_KINDS:
            problems.append(f"Rule {i}: match must be one of {', '.join(MATCH_KINDS)}.")
        if not str(r.get("value") or "").strip():
            problems.append(f"Rule {i}: needs something to match on.")
        label = r.get("label")
        if label is not None and not isinstance(label, str):
            problems.append(f"Rule {i}: label must be text.")
        if isinstance(label, str) and len(label) > 80:
            problems.append(f"Rule {i}: label is too long (80 characters max).")
        if "split" in r and not isinstance(r["split"], bool):
            problems.append(f"Rule {i}: split must be true or false.")
    return problems


# Thresholds cover the funnel, not just the click layer - the point of the module is that a
# campaign can be excellent on every click metric and produce nothing.
#
# "direction" says which way is good: gte means higher is better (CTR, ROAS), lte means lower is
# better (CPM, CPL, CAC). Getting that backwards would paint a disaster green.
DEFAULT_THRESHOLDS: dict = {
    "ctr":  {"good": 1.0,    "warn": 0.5,    "direction": "gte"},   # percent
    "cpm":  {"good": 10.0,   "warn": 15.0,   "direction": "lte"},   # dollars
    "cpl":  {"good": 100.0,  "warn": 200.0,  "direction": "lte"},
    "cac":  {"good": 1200.0, "warn": 2000.0, "direction": "lte"},   # per enrollment
    "roas": {"good": 6.0,    "warn": 3.0,    "direction": "gte"},   # on CONTRACTED value
    "min_spending_campaigns": 3,
}

BANDS = ("good", "warn", "bad", "none")


def band(metric: str, value: float | None, thresholds: dict | None = None) -> str:
    """Which band a number sits in. The SERVER decides this; the client only colours it.

    None bands as "none", never as "bad". A missing number and a terrible number are different
    facts, and rendering "no closes yet" in the same red as "a catastrophic CAC" is how a
    dashboard teaches people to distrust it. rate() returns None on a zero denominator precisely
    so this distinction survives all the way to the pixel.
    """
    if value is None:
        return "none"
    cfg = (thresholds or DEFAULT_THRESHOLDS).get(metric)
    if not isinstance(cfg, dict):
        return "none"
    good, warn = cfg.get("good"), cfg.get("warn")
    if good is None or warn is None:
        return "none"
    if cfg.get("direction") == "lte":          # lower is better
        if value <= good:
            return "good"
        return "warn" if value <= warn else "bad"
    if value >= good:                          # higher is better
        return "good"
    return "warn" if value >= warn else "bad"


def group_campaigns(rows: list[dict], rules: list[dict] | None = None,
                    name_key: str = "name") -> tuple[dict[str, list[dict]], int]:
    """Group campaign rows and report how many fell through.

    Returns (groups, unmatched_count). The count is returned rather than logged because it
    belongs on the page: "N campaigns fell to Other" is a finding, not a diagnostic.
    """
    out: dict[str, list[dict]] = {}
    unmatched = 0
    for row in rows:
        g = classify_campaign(row.get(name_key) or "", rules)
        if g == FALLBACK_GROUP:
            unmatched += 1
        out.setdefault(g, []).append(row)
    return out, unmatched


# ── Working / Not working / Too early ────────────────────────────────────────────────────────
# A LABEL, never an action. It sits beside a row in the funnel table and in the weekly read-out
# and changes nothing in Meta. The safe defaults are here and only here; every one of them can
# be overridden per account in Ads Settings (funnel_override.forum.verdict). The delivery floor
# is ads_recommend.DEFAULT_GUARD's, so a label and a recommendation never disagree about what
# "enough delivery" means.
DEFAULT_VERDICT: dict = {
    "min_leads": 3,                  # Meta leads before cost per lead is read as a trend
    "min_requests": 3,               # seat requests before cost per request is read as one
    "min_paid": 5,                   # paid seats before cost per paid seat is read as one
    "target_cost_per_request": None, # unset: no request target, cost per lead bands decide
    "target_cost_per_paid": None,    # unset: no paid-seat target
}
VERDICT_LABELS = {"working": "Working", "not_working": "Not working", "too_early": "Too early"}


def verdict_settings(saved: dict | None = None) -> dict:
    """The thresholds in force: DEFAULT_GUARD's delivery floor, DEFAULT_VERDICT, then saved."""
    from .ads_recommend import DEFAULT_GUARD          # ads_recommend imports this module
    out = {"min_spend": DEFAULT_GUARD["min_spend"], "min_impressions": DEFAULT_GUARD["min_impressions"],
           **DEFAULT_VERDICT}
    for key, value in (saved or {}).items():
        if key in out and value is not None:
            out[key] = value
    return out


def _day(value):
    import datetime as _dt
    if value in (None, ""):
        return None
    if isinstance(value, _dt.date):
        return value
    try:
        return _dt.date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def in_learning(learning_ends_on, today) -> bool:
    """True while Meta's learning phase has not ended. No date set means not known to be learning."""
    end = _day(learning_ends_on)
    return bool(end and today and today < end)


def _usd(n) -> str:
    n = float(n)
    return f"${n:,.2f}" if n < 100 else f"${n:,.0f}"


def row_verdict(row: dict, settings: dict | None = None, *, thresholds: dict | None = None,
                learning_ends_on=None, today=None, labels: dict | None = None) -> dict | None:
    """Working, Not working or Too early for one funnel-table row, with the one-line reason.

    None for a row with no spend of its own (the "Not tied to an ad" rows): there is nothing to
    judge. One paid seat is never a trend: costs are read only past the minimum counts."""
    if row.get("spend") is None or row.get("untied"):
        return None
    cfg = verdict_settings(settings)
    spend = float(row.get("spend") or 0)
    impressions = int(row.get("impressions") or 0)
    leads = int(row.get("leads") or 0)
    counts = row.get("counts") or {}
    cost = row.get("cost_per") or {}
    n_req, n_paid = int(counts.get("requests") or 0), int(counts.get("paid") or 0)
    labels = labels or {}
    req_word = (labels.get("requests") or "seat request").lower()
    paid_word = (labels.get("paid") or "paid seat").lower()

    def out(key: str, reason: str) -> dict:
        hold = in_learning(learning_ends_on, today)
        return {"key": key, "label": VERDICT_LABELS[key], "reason": reason, "hold": hold}

    if in_learning(learning_ends_on, today):
        so_far = (f" So far {n_req} {req_word}{'' if n_req == 1 else 's'}"
                  + (f" at {_usd(cost['requests'])} each" if cost.get("requests") else "") + ".")
        return out("too_early", f"Meta is still learning until {_day(learning_ends_on).isoformat()}. "
                                f"Hold until learning ends.{so_far}")
    if spend < float(cfg["min_spend"]) or impressions < int(cfg["min_impressions"]):
        return out("too_early", f"Below the minimum delivery ({_usd(cfg['min_spend'])} and "
                                f"{int(cfg['min_impressions']):,} impressions).")
    target_paid = cfg.get("target_cost_per_paid")
    if target_paid and n_paid >= int(cfg["min_paid"]) and cost.get("paid") is not None:
        if cost["paid"] <= float(target_paid):
            return out("working", f"{n_paid} {paid_word}s at {_usd(cost['paid'])} each, "
                                  f"under the {_usd(target_paid)} target.")
        return out("not_working", f"{_usd(cost['paid'])} per {paid_word}, over the {_usd(target_paid)} target.")
    target_req = cfg.get("target_cost_per_request")
    if target_req and n_req >= int(cfg["min_requests"]) and cost.get("requests") is not None:
        if cost["requests"] <= float(target_req):
            return out("working", f"{n_req} {req_word}s at {_usd(cost['requests'])} each, "
                                  f"under the {_usd(target_req)} target.")
        return out("not_working", f"{_usd(cost['requests'])} per {req_word}, over the {_usd(target_req)} target.")
    if leads == 0 and n_req == 0:
        cpl_cfg = (thresholds or DEFAULT_THRESHOLDS).get("cpl") or DEFAULT_THRESHOLDS["cpl"]
        bar = float(target_req or cpl_cfg.get("warn") or 0)
        if bar and spend >= bar:
            return out("not_working", f"Spent {_usd(spend)}, more than {_usd(bar)}, with no Meta leads "
                                      f"and no {req_word}s.")
        return out("too_early", f"No Meta leads or {req_word}s yet after {_usd(spend)}.")
    if leads >= int(cfg["min_leads"]) and row.get("cpl") is not None:
        b = band("cpl", row.get("cpl"), thresholds)
        cpl_cfg = (thresholds or DEFAULT_THRESHOLDS).get("cpl") or {}
        if b == "good":
            return out("working", f"Cost per lead {_usd(row['cpl'])} is in the good band "
                                  f"({_usd(cpl_cfg.get('good'))} or less).")
        if b == "bad":
            return out("not_working", f"Cost per lead {_usd(row['cpl'])} is in the bad band "
                                      f"(over {_usd(cpl_cfg.get('warn'))}).")
        if b == "warn":
            return out("too_early", f"Cost per lead {_usd(row['cpl'])} is between the good and bad "
                                    "bands. Not clearly working yet.")
    return out("too_early", f"Only {leads} Meta lead{'' if leads == 1 else 's'} and {n_req} "
                            f"{req_word}{'' if n_req == 1 else 's'} so far.")
