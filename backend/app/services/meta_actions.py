"""What Meta saw, beside what GoHighLevel has: Meta action types totalled from stored rows.

Read-only. Everything here reads the `actions` already stored on ad_insight_daily (kept whole
at sync), so no call goes to Meta and nothing is written anywhere.

Which Meta action types stand for which funnel step is a setting (`meta_actions` in the
account's Forum funnel settings), because it depends on how the pixel is set up:

  * Standard events arrive under their own type (`lead`, and for Schedule and Purchase the
    types Meta reports for those events).
  * Custom pixel events arrive summed under `offsite_conversion.fb_pixel_custom`, WITHOUT the
    event's name: the sync asks for `actions` with no `action_breakdowns`, so two custom
    events cannot be told apart. A Custom Conversion defined in Events Manager arrives under
    its own type, `offsite_conversion.custom.<id>`.

Nothing here guesses a name. `seen_action_types` lists the types actually present in the
stored rows, so the setting can be chosen from what Meta really returns.
"""
from __future__ import annotations

import re
from collections import defaultdict

from ..integrations.meta_ads import action_count

STEPS = ("requests", "booked", "paid")
DEFAULT_META_ACTIONS: dict[str, list[str]] = {
    "requests": ["lead"],
    "booked": ["schedule"],
    "paid": ["purchase"],
}
_ACTION_TYPE = re.compile(r"^[a-z0-9_.]{1,80}$")


def clean_meta_actions(raw) -> dict:
    """{step: [action types]} for the settings PATCH. Raises ValueError on a bad entry.
    A step left out keeps its default; an empty list means "do not compare this step"."""
    if raw is None:
        return {}
    if not isinstance(raw, dict):
        raise ValueError("Meta action types must be an object of steps")
    out: dict[str, list[str]] = {}
    for step, value in raw.items():
        if step not in STEPS:
            raise ValueError(f"'{step}' is not a funnel step")
        if isinstance(value, str):
            value = value.splitlines()
        if not isinstance(value, list):
            raise ValueError("Meta action types must be a list")
        types: list[str] = []
        for item in value:
            text = str(item or "").strip().lower()
            if not text:
                continue
            if not _ACTION_TYPE.match(text):
                raise ValueError(f"{text!r} is not a Meta action type")
            if text not in types:
                types.append(text)
        if len(types) > 10:
            raise ValueError("At most ten action types per step")
        out[step] = types
    return out


def meta_actions_in_force(saved) -> dict[str, list[str]]:
    """The defaults with the saved steps laid over them."""
    out = {k: list(v) for k, v in DEFAULT_META_ACTIONS.items()}
    if isinstance(saved, dict):
        for step in STEPS:
            if isinstance(saved.get(step), list):
                out[step] = [str(x).lower() for x in saved[step]]
    return out


def step_counts(actions, wanted: dict[str, list[str]]) -> dict[str, int]:
    """One insight row's Meta counts per funnel step."""
    return {step: action_count(actions, set(wanted.get(step) or [])) for step in STEPS}


def seen_action_types(rows) -> dict[str, int]:
    """Every action type present in the rows, with its total, largest first."""
    totals: dict[str, int] = defaultdict(int)
    for r in rows:
        acts = r.actions if not isinstance(r, dict) else r.get("actions")
        items = acts if isinstance(acts, list) else ((acts or {}).get("data") or [])
        for a in items:
            if not isinstance(a, dict):
                continue
            kind = str(a.get("action_type") or "").lower()
            try:
                totals[kind] += int(float(a.get("value") or 0))
            except (TypeError, ValueError):
                continue
    return dict(sorted(((k, v) for k, v in totals.items() if k), key=lambda kv: (-kv[1], kv[0])))


def by_day_and_adset(ad_rows, ads_by_id: dict, wanted: dict[str, list[str]]) -> list[dict]:
    """Ad-level insight rows totalled per day and ad set: spend, and Meta's count per step.
    Rows whose ad is not in the catalog are kept under an unnamed ad set, never dropped."""
    out: dict[tuple, dict] = {}
    for r in ad_rows:
        ad = ads_by_id.get(r.ad_id)
        set_id = str(getattr(ad, "adset_external_id", None) or "") if ad is not None else ""
        set_name = getattr(ad, "adset_name", None) if ad is not None else None
        key = (r.occurred_on, set_id or set_name or "")
        row = out.setdefault(key, {"day": r.occurred_on.isoformat() if r.occurred_on else None,
                                   "adset_external_id": set_id or None,
                                   "adset_name": set_name or "(ad set not synced)",
                                   "spend": 0.0, "meta": {s: 0 for s in STEPS}})
        row["spend"] = round(row["spend"] + float(r.spend or 0), 2)
        for step, n in step_counts(r.actions, wanted).items():
            row["meta"][step] += n
    return sorted(out.values(), key=lambda x: (x["day"] or "", x["adset_name"] or ""))


def compare_line(meta: int | None, ghl: int, label: str) -> str | None:
    """'Meta saw N / GoHighLevel has M' for one step, or None when the step is not compared."""
    if meta is None:
        return None
    return f"Meta saw {meta:,} / GoHighLevel has {ghl:,} {label.lower()}{'' if ghl == 1 else 's'}"
