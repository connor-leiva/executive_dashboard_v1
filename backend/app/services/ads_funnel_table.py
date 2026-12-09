"""The Forum funnel by brand, campaign, ad set or ad: Meta's spend and leads beside the people.

Spend and Meta leads come from the synced Meta insights (leads counted the way Ads Manager
counts Results, see services.ads.counted_leads). Seat requests, booked calls and paid seats are
PEOPLE from forum_people, each tied to the campaign, ad set and ad their link names, or put on a
"Not tied to an ad" row that says why. A row's counts are the lengths of its people lists, so a
number and the list it opens cannot disagree.

Read-only: reads the stored Meta and GoHighLevel rows, writes nothing anywhere.
"""
from __future__ import annotations

import datetime as dt

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..models import Ad, AdAccount, AdCampaign, AdInsightDaily
from . import ads as A
from . import ads_rules as R
from . import meta_actions as M
from .forum_people import (
    build_people,
    catalog_from,
    forum_funnel_config,
    ghl_location_id,
    load_sources,
    step_labels,
)

LEVELS = ("brand", "campaign", "adset", "ad")
PEOPLE_STEPS = ("requests", "booked", "paid")
UNTIED = "untied"


def _money(spend: float, n: int):
    return A.cost_per(spend, n) if n else None


def _person_out(p: dict, names: dict) -> dict:
    """What the drawer shows about one person, whatever row it was opened from."""
    return {
        "id": p["id"], "name": p.get("name") or "Unnamed", "email": p.get("email"),
        "url": p.get("url"), "stage": p.get("stage") or "",
        "steps": p.get("steps") or {}, "via": p.get("via") or {},
        "campaign": names["campaign"].get(p.get("campaign") or ""),
        "adset": names["adset"].get(p.get("adset") or ""),
        "ad": p.get("ad_name") or names["ad"].get(p.get("ad") or ""),
        "tie": p.get("tie"),
        "why": p.get("why"),
        "utm": p.get("utm") or {},
    }


def _adset_key(camp_ext: str, adset_ext: str | None, adset_name: str | None) -> str:
    return f"{camp_ext}|{adset_ext or 'name:' + (adset_name or '').strip().lower()}"


def table_from(level: str, *, campaigns: list, ads: list, camp_insights: list, ad_insights: list,
               people: list[dict], rules=None, lead_actions=None, brand: str | None = None,
               campaign_id=None, cfg: dict | None = None, thresholds: dict | None = None,
               today: dt.date | None = None, include_untied: bool | None = None) -> dict:
    """The table, from rows already loaded. Pure, so tests can drive it without a database.

    `cfg` is the account's Forum funnel config: it names the steps (labels), and carries the
    verdict thresholds and Meta's learning-phase end date for the Working / Not working / Too
    early chip. `thresholds` are the account's cost-per-lead bands."""
    level = level if level in LEVELS else "campaign"
    cfg = cfg or {}
    labels = step_labels(cfg)
    wanted = M.meta_actions_in_force(cfg.get("meta_actions"))
    seen_rows: list = []
    camps = {c.id: c for c in campaigns}
    camp_by_ext = {str(c.external_id): c for c in campaigns if c.external_id}
    ad_by_ext = {str(a.external_id): a for a in ads if a.external_id}
    group_of = {c.id: R.classify_campaign(c.name, rules) for c in campaigns}

    def camp_brand(camp) -> str:
        return group_of.get(camp.id, R.FALLBACK_GROUP) if camp is not None else R.FALLBACK_GROUP

    def in_scope(camp) -> bool:
        if campaign_id is not None and (camp is None or str(camp.id) != str(campaign_id)):
            return False
        if brand and camp_brand(camp) != brand:
            return False
        return True

    rows: dict[str, dict] = {}

    def row_for(key: str, **info) -> dict:
        r = rows.get(key)
        if r is None:
            r = rows[key] = {"key": key, "level": level, "spend": 0.0, "impressions": 0,
                             "reach": 0, "link_clicks": 0, "leads": 0, "meta": {s: 0 for s in PEOPLE_STEPS},
                             **{s: [] for s in PEOPLE_STEPS}, "note": None, **info}
        return r

    def campaign_info(camp) -> dict:
        return {"brand": camp_brand(camp), "campaign": camp.name if camp else None,
                "campaign_id": str(camp.id) if camp else None,
                "campaign_external_id": str(camp.external_id) if camp else None,
                "status": camp.status if camp else None}

    def key_for_ad(ad) -> tuple[str, dict] | None:
        camp = camps.get(ad.campaign_id)
        if not in_scope(camp):
            return None
        info = campaign_info(camp)
        if level == "brand":
            return f"brand:{info['brand']}", {"name": info["brand"], "brand": info["brand"]}
        if level == "campaign":
            return f"campaign:{info['campaign_external_id']}", {**info, "name": info["campaign"]}
        if level == "adset":
            k = _adset_key(info["campaign_external_id"] or "", ad.adset_external_id, ad.adset_name)
            return f"adset:{k}", {**info, "name": ad.adset_name or "(ad set without a name)",
                                  "adset": ad.adset_name}
        return f"ad:{ad.external_id}", {**info, "name": ad.name or ad.external_id,
                                        "adset": ad.adset_name, "ad_external_id": ad.external_id,
                                        "ad_status": ad.status}

    # Spend and Meta leads. Brand and campaign rows read the campaign insights, which are what
    # Ads Manager shows for a campaign; ad set and ad rows add up the ad insights.
    if level in ("brand", "campaign"):
        for ins in camp_insights:
            camp = camps.get(ins.campaign_id)
            if camp is None or not in_scope(camp):
                continue
            info = campaign_info(camp)
            if level == "brand":
                r = row_for(f"brand:{info['brand']}", name=info["brand"], brand=info["brand"])
            else:
                r = row_for(f"campaign:{info['campaign_external_id']}", **info, name=info["campaign"])
            _add(r, ins, lead_actions, wanted)
            seen_rows.append(ins)
    else:
        ads_by_id = {a.id: a for a in ads}
        for ins in ad_insights:
            ad = ads_by_id.get(ins.ad_id)
            if ad is None:
                continue
            found = key_for_ad(ad)
            if found is None:
                continue
            key, info = found
            _add(row_for(key, **info), ins, lead_actions, wanted)
            seen_rows.append(ins)

    # People. Each lands on the row its tie reaches at this level, or on a partial row that
    # names what is missing, or on "Not tied to an ad" with the reason.
    forum_scope = (include_untied if include_untied is not None
                   else not brand or R.is_forum_group(brand))
    untied: dict[str, dict] = {}
    for p in people:
        ad = ad_by_ext.get(str(p.get("ad") or ""))
        camp = (camps.get(ad.campaign_id) if ad is not None
                else camp_by_ext.get(str(p.get("campaign") or "")))
        target = None
        if ad is not None:
            found = key_for_ad(ad)
            target = found if found is not None else "skip"
        elif camp is not None:
            if not in_scope(camp):
                target = "skip"
            else:
                info = campaign_info(camp)
                why = p.get("why") or "The link does not name an ad in this campaign."
                if level == "brand":
                    target = (f"brand:{info['brand']}", {"name": info["brand"], "brand": info["brand"]})
                elif level == "campaign":
                    target = (f"campaign:{info['campaign_external_id']}", {**info, "name": info["campaign"]})
                else:
                    adset_ext = str(p.get("adset") or "")
                    set_ad = next((a for a in ads if str(a.adset_external_id or "") == adset_ext), None) if adset_ext else None
                    if level == "adset" and set_ad is not None:
                        k = _adset_key(info["campaign_external_id"] or "", set_ad.adset_external_id, set_ad.adset_name)
                        target = (f"adset:{k}", {**info, "name": set_ad.adset_name or "(ad set without a name)",
                                                 "adset": set_ad.adset_name})
                    elif set_ad is not None:
                        k = _adset_key(info["campaign_external_id"] or "", set_ad.adset_external_id, set_ad.adset_name)
                        target = (f"partial:{k}", {**info, "name": "Ad not identified",
                                                   "adset": set_ad.adset_name, "partial": True, "note": why})
                    else:
                        target = (f"partial:{info['campaign_external_id']}",
                                  {**info, "name": "Ad set and ad not identified" if level == "ad"
                                   else "Ad set not identified", "partial": True, "note": why})
        if target == "skip":
            continue
        if target is None:
            if not forum_scope or campaign_id is not None:
                continue
            reason = p.get("why") or "No ad details on the contact."
            r = untied.setdefault(reason, {"key": f"{UNTIED}:{len(untied)}", "level": level,
                                           "name": "Not tied to an ad", "note": reason,
                                           "untied": True, "spend": None, "impressions": None,
                                           "reach": None, "link_clicks": None, "leads": None, "meta": None,
                                           **{s: [] for s in PEOPLE_STEPS}})
        else:
            key, info = target
            r = row_for(key, **info)
            if info.get("note") and not r.get("note"):
                r["note"] = info["note"]
        for step in PEOPLE_STEPS:
            if step in (p.get("steps") or {}):
                r[step].append(p["id"])

    out_rows = []
    for r in [*rows.values(), *untied.values()]:
        spend = r.get("spend")
        counts = {s: len(r[s]) for s in PEOPLE_STEPS}
        if not r.get("untied") and not any(counts.values()) and not spend and not r.get("leads"):
            continue
        r["forum"] = R.is_forum_group(r.get("brand")) if r.get("brand") else bool(r.get("untied"))
        r["counts"] = counts
        if spend is not None:
            r["cpl"] = A.cpl(spend, r["leads"])
            r["cost_per"] = {s: _money(spend, counts[s]) for s in PEOPLE_STEPS}
        else:
            r["cpl"], r["cost_per"] = None, {s: None for s in PEOPLE_STEPS}
        # Everyone on a row with spend got there through its ad, ad set or campaign, so the
        # row's tied cost is its cost. Only the totals can differ (see below).
        r["cost_per_tied"] = dict(r["cost_per"])
        r["lead_note"] = _lead_note(r, labels)
        r["meta_lines"] = _meta_lines(r.get("meta"), counts, wanted, labels)
        r["verdict"] = (None if level == "brand" or r.get("partial") else
                        R.row_verdict(r, cfg.get("verdict"), thresholds=thresholds,
                                      learning_ends_on=cfg.get("learning_ends_on"), today=today,
                                      labels=labels))
        out_rows.append(r)
    out_rows.sort(key=lambda r: (bool(r.get("untied")), bool(r.get("partial")),
                                 -(r.get("spend") or 0), -sum(r["counts"].values()),
                                 str(r.get("name") or "").lower()))

    spend = sum(r.get("spend") or 0 for r in out_rows)
    leads = sum(r.get("leads") or 0 for r in out_rows)
    shown = {pid for r in out_rows for s in PEOPLE_STEPS for pid in r[s]}
    totals = {"spend": spend, "leads": leads, "cpl": A.cpl(spend, leads),
              "impressions": sum(r.get("impressions") or 0 for r in out_rows),
              "link_clicks": sum(r.get("link_clicks") or 0 for r in out_rows),
              "counts": {}, "cost_per": {}, "tied": {}, "cost_per_tied": {}, "untied": {}}
    for step in PEOPLE_STEPS:
        ids = {pid for r in out_rows for pid in r[step]}
        tied = {pid for r in out_rows if not r.get("untied") for pid in r[step]}
        totals["counts"][step] = len(ids)
        totals["tied"][step] = len(tied)
        totals["untied"][step] = len(ids) - len(tied)
        totals["cost_per"][step] = _money(spend, len(ids))
        # The honest cost: spend divided by only the people an ad can be credited with. Someone
        # who never clicked an ad (a member buying a guest seat) is real, but not the ads' doing.
        totals["cost_per_tied"][step] = _money(spend, len(tied))
    totals["tied_note"] = _tied_note(totals, labels)
    totals["meta"] = {s: sum((r.get("meta") or {}).get(s, 0) for r in out_rows) for s in PEOPLE_STEPS}
    totals["meta_lines"] = _meta_lines(totals["meta"], totals["counts"], wanted, labels)

    names = {"campaign": {str(c.external_id): c.name for c in campaigns if c.external_id},
             "adset": {str(a.adset_external_id): a.adset_name for a in ads if a.adset_external_id},
             "ad": {str(a.external_id): a.name for a in ads if a.external_id}}
    return {
        "level": level,
        "rows": out_rows,
        "totals": totals,
        "people": {p["id"]: _person_out(p, names) for p in people if p["id"] in shown},
        "step_labels": {s: labels[s] for s in PEOPLE_STEPS},
        "verdict_settings": R.verdict_settings(cfg.get("verdict")),
        "learning": {"ends_on": cfg.get("learning_ends_on"),
                     "active": R.in_learning(cfg.get("learning_ends_on"), today)},
        # Which Meta action types each step is compared with, and every type Meta actually
        # returned in these rows, so the setting is chosen from real types, not guessed names.
        "meta_actions": wanted,
        "meta_seen": M.seen_action_types(seen_rows),
    }


def _add(row: dict, ins, lead_actions, wanted: dict | None = None) -> None:
    row["spend"] += float(ins.spend or 0)
    row["impressions"] += ins.impressions or 0
    # Daily reach, added up: Meta's unique reach over several days is not stored (one row per
    # day), so a person reached on two days counts twice here.
    row["reach"] += getattr(ins, "reach", None) or 0
    row["link_clicks"] += ins.inline_link_clicks or 0
    row["leads"] += A.counted_leads(ins.actions, ins.leads, lead_actions)
    if wanted:
        for step, n in M.step_counts(ins.actions, wanted).items():
            row["meta"][step] += n


def _meta_lines(meta: dict | None, counts: dict, wanted: dict, labels: dict) -> dict:
    """{step: "Meta saw N / GoHighLevel has M ..."} for the steps that have action types set."""
    if meta is None:
        return {}
    return {s: M.compare_line(meta.get(s, 0), counts.get(s, 0), labels.get(s, s))
            for s in PEOPLE_STEPS if wanted.get(s)}


def _tied_note(totals: dict, labels: dict) -> str | None:
    """Why the total cost and the cost per tied person differ, in one sentence."""
    parts = []
    for step in PEOPLE_STEPS:
        n = int((totals.get("untied") or {}).get(step) or 0)
        if n:
            word = labels.get(step, step).lower()
            parts.append(f"{n} {word}{'' if n == 1 else 's'}")
    if not parts:
        return None
    total = sum(int((totals.get("untied") or {}).get(s) or 0) for s in PEOPLE_STEPS)
    return (f"Not tied to an ad: {', '.join(parts)} (for example a member buying a guest seat, or "
            f"someone who never clicked an ad). The tied cost divides spend by only the "
            f"{'person' if total == 1 else 'people'} an ad can be credited with.")


def _lead_note(row: dict, labels: dict | None = None) -> str | None:
    """Why Meta's lead count and the people tied to the row are not the same number."""
    word = ((labels or {}).get("requests") or "Seat request").lower()
    if row.get("untied"):
        return ("These people opted in, but their GoHighLevel contact cannot be tied to a "
                f"Meta ad. {row.get('note') or ''}").strip()
    meta = int(row.get("leads") or 0)
    tied = len(row.get("requests") or [])
    if meta == 0 and tied == 0:
        return None
    lead = "lead" if meta == 1 else "leads"
    if tied == meta:
        return f"Meta reported {meta} {lead}; {tied} matching {word}{'s' if tied != 1 else ''} in GoHighLevel."
    return (f"Meta reported {meta} {lead}; {tied} {word}{'s are' if tied != 1 else ' is'} tied to this "
            "row in GoHighLevel. The rest are people whose link lost its ad details, people who opted "
            "in outside this window, or leads Meta credits by view or on another device.")


async def funnel_table(s: AsyncSession, acct: AdAccount, start: dt.date, end: dt.date,
                       level: str = "campaign", brand: str | None = None,
                       campaign_id=None) -> dict:
    tenant_id = acct.tenant_id
    campaigns = list((await s.execute(select(AdCampaign).where(
        AdCampaign.tenant_id == tenant_id, AdCampaign.ad_account_id == acct.id))).scalars())
    ads = list((await s.execute(select(Ad).where(
        Ad.tenant_id == tenant_id, Ad.ad_account_id == acct.id))).scalars())
    lvl = "campaign" if level in ("brand", "campaign") else "ad"
    insights = list((await s.execute(select(AdInsightDaily).where(
        AdInsightDaily.tenant_id == tenant_id, AdInsightDaily.ad_account_id == acct.id,
        AdInsightDaily.level == lvl,
        AdInsightDaily.occurred_on >= start, AdInsightDaily.occurred_on <= end))).scalars())
    people: list[dict] = []
    cfg = forum_funnel_config(acct.funnel_override)
    stats: dict = {"hidden": 0, "hidden_reasons": {}, "out_of_scope": 0}
    scope = None
    include_untied = None
    if acct.business_id:
        from .forum_event_ads import linked_brand_groups, scope_for
        scope = await scope_for(s, tenant_id, acct.business_id, brand=brand)
        # A brand group an active event is linked to (Event settings) is a Forum group for this
        # table, so its people with no ad show, as they do for the groups named in ads_rules.
        if brand and " ".join(brand.lower().split()) in await linked_brand_groups(s, tenant_id, acct.business_id):
            include_untied = True
        src = await load_sources(s, tenant_id, acct.business_id)
        people = build_people(src, cfg, start, end, catalog_from(ads, campaigns),
                              await ghl_location_id(s, tenant_id, acct.business_id), stats, scope)
    out = table_from(level, campaigns=campaigns, ads=ads,
                     camp_insights=insights if lvl == "campaign" else [],
                     ad_insights=insights if lvl == "ad" else [],
                     people=people, rules=acct.group_rules or None,
                     lead_actions=acct.lead_actions, brand=brand, campaign_id=campaign_id,
                     cfg=cfg, thresholds=acct.thresholds or None,
                     today=A.account_today(acct.timezone_name), include_untied=include_untied)
    out["range"] = {"start": start.isoformat(), "end": end.isoformat()}
    out["connected_crm"] = bool(acct.business_id)
    out["hidden"] = {"count": stats["hidden"], "reasons": stats["hidden_reasons"]}
    sl = out["step_labels"]
    out["note"] = (f"Spend and leads are Meta's, for the window. {sl['requests']}s, "
                   f"{sl['booked'].lower()}s and {sl['paid'].lower()}s are people in GoHighLevel whose "
                   "step happened in the window, tied to the ad named on their link (utm_term), else "
                   "its ad set (utm_content) and campaign (utm_campaign / utm_id). Costs divide the "
                   "row's spend by its people.")
    if stats["hidden"]:
        n = stats["hidden"]
        out["note"] += f" {n} test contact{'' if n == 1 else 's'} hidden."
    out["scope"] = None
    if scope is not None:
        n = stats["out_of_scope"]
        names = ", ".join(scope.get("events") or []) or "the event"
        out["scope"] = {"events": scope.get("events") or [], "sources": scope.get("sources") or [],
                        "out_of_scope": n}
        out["note"] += (f" Counting only {names}'s people: an opportunity source set on the event, "
                        f"or the event's tags.")
        if n:
            out["note"] += f" {n} other {'person' if n == 1 else 'people'} hidden."
    out["stage_check"] = None
    if acct.business_id:
        from .forum_people import stage_check_status
        out["stage_check"] = await stage_check_status(s, tenant_id, acct.business_id, acct.id)
    if acct.business_id and not out["totals"]["counts"].get("booked"):
        from .forum_people import booking_sync_status
        status = await booking_sync_status(s, tenant_id, acct.business_id)
        out["booking_sync"] = status
    return out
