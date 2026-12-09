"""Follow Up Boss tracking tags: which of a workspace's configured tags a lead carries, and nothing else.

WHY. Sympli is tracked the way ZHL already is, with a Follow Up Boss tag on the person as the
per-lead marker: one tag says "ZHL", another says "Sympli introduction made". Axcion reads those
tags so the lending board can show, per office and lead source, how often an introduction was made
(docs/specs/axcion_fub_tags_spec.md).

THE TAG NAMES ARE THE WORKSPACE'S, NEVER THIS FILE'S. They live in the FUB integration's config,
`Integration.config["tracking_tags"]`, entered by an owner or admin in Settings › Lead sources. Until
somebody types one, its key is off: nothing is matched, nothing is reported, no rate reads as 0%.
No tag text appears in code, tests or seeds -- the tests use names like `tag_a`.

ONE WAY ONLY. Axcion reads tags (GET). It never creates, renames or applies a tag in Follow Up Boss.

PRIVACY. A Follow Up Boss tag can be anything an agent typed, personal notes included. So the raw
tag list is never stored, logged or returned: a lead keeps only the KEYS of the configured tags it
carries (`lead.tracking_tags`, e.g. ["sympli_intro"]), and NULL when it carries none.

MATCHING is exact after trimming, ignoring case. Never "contains": a stray substring match would
quietly inflate a rate nobody could explain.

NOTHING HERE MAY FEED LEAD ROUTING, LEAD PRIORITY, CONTESTS, LEADERBOARDS OR PAY. Sympli is an
affiliated lender (RESPA). tests/test_tracking_tags_guard.py fails the build if this module, the
lead column or the lending board's tag rows are read from anywhere outside its allow-list.
"""
from __future__ import annotations

import hashlib

from sqlalchemy import String, cast, select, update

from ..models import Integration, Lead

CONFIG_KEY = "tracking_tags"
STATE_KEY = "tracking_tags"          # inside integration.config["fub_state"], owned by fub_sync
KEYS = ("zhl", "sympli_intro")
LABELS = {"zhl": "ZHL", "sympli_intro": "Sympli intro made"}
MATCH = "case_insensitive_exact"
MAX_TAG = 80
MAX_SOURCES = 50
MAX_SOURCE = 120

# How the sync learned whether Follow Up Boss honours `GET /people?tags=`:
#   ok          every person it returned carried the tag
#   ignored     it returned people without the tag, so the filter was not applied
#   refused     it answered 400 or 422
#   no_field    it returned people with no `tags` field at all, so tags cannot be read
# Anything but "ok" falls back to the whole-CRM backfill, which reads every person's tags daily.
FILTER_STATES = ("ok", "ignored", "refused", "no_field")


class TagConfigError(ValueError):
    """A refused save, with the field it is about so Settings can show it under that field."""

    def __init__(self, message: str, field: str | None = None):
        super().__init__(message)
        self.field = field


def default_config() -> dict:
    """The block as the spec gives it: off, both tags unset. `rev` counts a key's changes (see
    `fingerprint`) and is kept by the server, never sent by Settings."""
    return {"enabled": False,
            "tags": {k: {"fub_tag": None, "label": LABELS[k], "rev": 0} for k in KEYS},
            "match": MATCH, "team_lead_sources": None, "zillow_sources": None}


def norm(text) -> str:
    """The form two tags are compared in: trimmed, case folded."""
    return str(text or "").strip().casefold()


def _clean_tag(value) -> str | None:
    text = str(value).strip() if value is not None else ""
    return text or None


def _clean_sources(value) -> list[str] | None:
    if not isinstance(value, list):
        return None
    out = list(dict.fromkeys(str(v).strip() for v in value if str(v or "").strip()))
    return out or None


def config_of(source) -> dict:
    """The stored block, normalised: an Integration, its config dict, or the block itself. Anything
    malformed reads as its default, which is off."""
    if isinstance(source, Integration):
        source = (source.config or {}).get(CONFIG_KEY)
    elif isinstance(source, dict) and CONFIG_KEY in source and "tags" not in source:
        source = source.get(CONFIG_KEY)
    raw = source if isinstance(source, dict) else {}
    cfg = default_config()
    cfg["enabled"] = raw.get("enabled") is True
    tags = raw.get("tags") if isinstance(raw.get("tags"), dict) else {}
    for k in KEYS:
        row = tags.get(k) if isinstance(tags.get(k), dict) else {}
        cfg["tags"][k]["fub_tag"] = _clean_tag(row.get("fub_tag"))
        rev = row.get("rev")
        cfg["tags"][k]["rev"] = rev if isinstance(rev, int) and not isinstance(rev, bool) and rev >= 0 else 0
    cfg["team_lead_sources"] = _clean_sources(raw.get("team_lead_sources"))
    cfg["zillow_sources"] = _clean_sources(raw.get("zillow_sources"))
    return cfg


def active(cfg: dict) -> dict[str, str]:
    """{key: normalised tag} for every key that is read now: the block is enabled and the tag is set.
    Empty when tracking is off, which is the default."""
    cfg = config_of(cfg)
    if not cfg["enabled"]:
        return {}
    return {k: norm(cfg["tags"][k]["fub_tag"]) for k in KEYS if cfg["tags"][k]["fub_tag"]}


def fingerprint(tag, rev: int = 0) -> str:
    """Stands in for a key's current setting in the sync's saved state, so the state never holds the
    tag's text. `rev` goes up on every save that changes what the key matches (renamed, unset,
    switched off and on), so a read made under the old setting is never mistaken for one made
    under the new -- even when the text ends up the same, or a sync started before the save."""
    return hashlib.sha256(f"{rev}:{norm(tag)}".encode("utf-8")).hexdigest()[:16]


def key_fingerprint(cfg: dict, key: str) -> str | None:
    """The fingerprint of `key` as configured now, or None when it is not read."""
    cfg = config_of(cfg)
    tag = cfg["tags"][key]["fub_tag"]
    return fingerprint(tag, cfg["tags"][key]["rev"]) if tag and cfg["enabled"] else None


def match(person: dict, act: dict[str, str]) -> list[str] | None:
    """The configured keys this person's tags carry, in KEYS order; [] when none.

    None when the tags were NOT read -- nothing is active, or this payload carries no `tags` list --
    so the caller leaves what is stored alone rather than clearing it on a payload that never said."""
    if not act:
        return None
    tags = person.get("tags")
    if not isinstance(tags, list):
        return None
    have = {norm(t) for t in tags if isinstance(t, str) and t.strip()}
    return [k for k in KEYS if k in act and act[k] in have]


def validate(body: dict) -> dict:
    """A Settings save as the stored block, or TagConfigError. Keys are fixed; a tag is 1 to 80
    characters with no comma (Follow Up Boss reads a comma in `tags=` as two tags); the two differ."""
    if not isinstance(body, dict):
        raise TagConfigError("Send the tracking tags as an object.")
    extra = set(body) - {"enabled", "tags", "match", "team_lead_sources", "zillow_sources"}
    if extra:
        raise TagConfigError(f"Unknown setting: {sorted(extra)[0]}.")
    if body.get("match", MATCH) != MATCH:
        raise TagConfigError("Tags are matched exactly, ignoring case. No other match mode is offered.", "match")
    tags_in = body.get("tags") or {}
    if not isinstance(tags_in, dict):
        raise TagConfigError("Send the tags as an object keyed by tag.")
    unknown = set(tags_in) - set(KEYS)
    if unknown:
        raise TagConfigError(f"Unknown tag key: {sorted(unknown)[0]}. The keys are fixed.")
    cfg = default_config()
    cfg["enabled"] = bool(body.get("enabled"))
    for k in KEYS:
        row = tags_in.get(k)
        if row is None:
            continue
        if not isinstance(row, dict):
            raise TagConfigError(f"Send {LABELS[k]} as an object.", k)
        value = row.get("fub_tag")
        if isinstance(value, list):
            raise TagConfigError(f"{LABELS[k]} takes one tag.", k)
        if value is not None and not isinstance(value, str):
            raise TagConfigError(f"{LABELS[k]} must be text.", k)
        tag = _clean_tag(value)
        if tag is not None:
            if len(tag) > MAX_TAG:
                raise TagConfigError(f"{LABELS[k]} is longer than {MAX_TAG} characters.", k)
            if "," in tag:
                raise TagConfigError(f"{LABELS[k]} can't contain a comma: Follow Up Boss would read it as two tags.", k)
            if any(ord(ch) < 32 for ch in tag):
                raise TagConfigError(f"{LABELS[k]} can't contain a line break or tab.", k)
        cfg["tags"][k]["fub_tag"] = tag
    a, b = (cfg["tags"][k]["fub_tag"] for k in KEYS)
    if a and b and norm(a) == norm(b):
        raise TagConfigError("The two tags must be different.", KEYS[1])
    for field in ("team_lead_sources", "zillow_sources"):
        value = body.get(field)
        if value is None:
            continue
        if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
            raise TagConfigError("Send the sources as a list of text.", field)
        cleaned = _clean_sources(value)
        if cleaned and len(cleaned) > MAX_SOURCES:
            raise TagConfigError(f"At most {MAX_SOURCES} sources.", field)
        if cleaned and any(len(v) > MAX_SOURCE for v in cleaned):
            raise TagConfigError(f"A source is longer than {MAX_SOURCE} characters.", field)
        cfg[field] = cleaned
    return cfg


def changed_keys(old: dict, new: dict) -> set[str]:
    """Keys whose matching changes: the tag text (ignoring case and edges), or the block's switch."""
    before, after = active(old), active(new)
    return {k for k in KEYS if before.get(k) != after.get(k)}


def with_revisions(old: dict, new: dict) -> dict:
    """`new` as it is stored: each key's revision carried over from `old`, and bumped for a key
    whose matching changed, so the sync reads it again from the start."""
    old, new = config_of(old), config_of(new)
    changed = changed_keys(old, new)
    for k in KEYS:
        new["tags"][k]["rev"] = old["tags"][k]["rev"] + (1 if k in changed else 0)
    return new


# ── what the sync has read, for Settings and for the reports' "could not look" ────────────────

def state_of(integ: Integration | None) -> dict:
    return dict(((integ.config or {}).get("fub_state") or {}).get(STATE_KEY) or {}) if integ else {}


def key_status(integ: Integration | None) -> dict[str, dict]:
    """Per key: `status` (not_set | off | reading | no_people), `ready` (the reports may use it),
    the last full read's count of people found, and when. Counts only, never names or tag text."""
    cfg = config_of(integ)
    act = active(cfg)
    st = state_of(integ)
    keys_state = st.get("keys") or {}
    backfill = (((integ.config or {}).get("fub_state") or {}).get("backfill") or {}) if integ else {}
    out = {}
    for k in KEYS:
        tag = cfg["tags"][k]["fub_tag"]
        ks = keys_state.get(k) or {}
        current = bool(tag) and ks.get("fp") == fingerprint(tag, cfg["tags"][k]["rev"])
        ready = False
        if k in act and current:
            if ks.get("complete_at"):
                ready = True
            elif st.get("filter") in ("ignored", "refused"):
                # Follow Up Boss doesn't filter by tag: the whole-CRM backfill reads everyone's tags
                # instead, so the key is usable once a backfill has finished since it was set.
                done, since = backfill.get("completed_at"), ks.get("since")
                ready = bool(done and since and done >= since)
        # People Axcion holds with the tag now; before the first full read, what the walk has seen.
        count = ks.get("flagged") if current else None
        if not tag:
            status = "not_set"
        elif not cfg["enabled"]:
            status = "off"
        elif ready and not count:
            status = "no_people"
        else:
            status = "reading"
        out[k] = {"label": LABELS[k], "status": status, "ready": ready, "count": count,
                  "read_at": (ks.get("complete_at") or ks.get("last_at")) if current else None}
    return out


async def fub_integration(s, tenant_id) -> Integration | None:
    """The workspace's Follow Up Boss connection, the one that holds the tag settings."""
    rows = (await s.execute(select(Integration).where(
        Integration.tenant_id == tenant_id, Integration.provider == "fub"))).scalars().all()
    return next((r for r in rows if r.status == "connected"), rows[0] if rows else None)


async def clear_flags(s, tenant_id, keys) -> int:
    """Forget the stored flags for `keys` (a tag renamed, unset or switched off), so a rate never
    counts people found under a tag that is no longer the one configured. Returns leads changed."""
    keys = set(keys) & set(KEYS)
    if not keys:
        return 0
    if keys == set(KEYS):
        res = await s.execute(update(Lead).where(
            Lead.tenant_id == tenant_id, Lead.tracking_tags_at.is_not(None))
            .values(tracking_tags=None, tracking_tags_at=None))
        return res.rowcount or 0
    # Only flagged leads hold a list, and only a few thousand people carry any configured tag, so
    # they are rewritten here rather than with dialect-specific JSON operators.
    # The keys are this module's own constants, never input, so the pattern is safe to build.
    (key,) = keys
    rows = (await s.execute(select(Lead).where(
        Lead.tenant_id == tenant_id, Lead.tracking_tags.is_not(None),
        cast(Lead.tracking_tags, String).like(f'%"{key}"%')))).scalars().all()
    changed = 0
    for lead in rows:
        kept = [k for k in (lead.tracking_tags or []) if k not in keys]
        if kept != list(lead.tracking_tags or []):
            lead.tracking_tags = kept or None
            changed += 1
    return changed
