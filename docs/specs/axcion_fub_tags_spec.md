# Spec: ingest Follow Up Boss tags (ZHL, Sympli Intro Made) and use them in Sympli attach reporting

**Repo:** connor-leiva/executive_dashboard_v1, branch off `main` (verified against 74f25ab, Dec 8, 2026).
**Status:** brief for Claude Code. Spec only. Do not merge. Open a PR for review and wait to be told to merge.
**Author's note:** written Dec 8, 2026 (CT) from the Sympli context pack, Sara Wodrich's Dec 7 handoff PDF, a read-only Sisu lender map and a read-only repo check. Evidence files are in `/workspace/sympli/`.

## 1. Goal

Make Sympli tracking work the way ZHL tracking does, using the Follow Up Boss (FUB) tag as the per-lead marker:

- **Lead source:** which FUB leads are ZHL-track (Zillow) and which are Sympli-track (team leads that are not Zillow).
- **Loan destination:** where each closed buyer deal's loan went, from Sisu's mortgage vendor (Sympli, ZHL, other named lender, unknown, cash).
- **Attach rate by office and lead source:** introductions made (the tags) and Sympli attach, side by side with ZHL.

This PR is the **tag half**: ingest the tags, store a minimal flag per lead, and report on it with Axcion's existing components.

## 2. Hard rules (do not break any of these)

1. **Do not guess tag names.** Sara's tag list and her Claude ZHL export are missing. The pack's working names (`ZHL`, `Sympli Intro Made`) come from her PDF and are **TBD until Connor confirms**. Tag names are a **per-tenant config value**, default empty, never a literal in code, tests or seeds (tests use obviously fake names such as `tag_a`, `tag_b`).
2. **Read-only toward live systems.** Axcion only reads FUB (GET). No tag, custom field, smart list, action plan or automation is created or changed in FUB, GHL, Sisu or Arive by this work. The spec of any FUB-side setup (smart list "Buyer appointment met, no Sympli Intro Made", reminder text, three-way text template) is documentation only.
3. **Nothing may feed lead routing, lead priority, contests, leaderboards or pay.** Sympli is an affiliated lender (RESPA). No new data from this PR may be read by: `services/follow_ups.py` and the Needs You Today lists, anything that assigns or prioritises leads, `services/scorecard_routing.py` as a contest or ranking, the Referral Flywheel leaderboard, or any compensation/commission code. Enforced by a test (section 8).
4. **Per-agent introduction views are leadership-only (role-gated) until Connor confirms the RESPA position with Louis.** Office-level and lead-source-level numbers can be shown to anyone with the Sympli tab. Anything that names an agent or a client is owner/admin only, enforced in the API (not just hidden in the UI), the same way `AGENT_LEVEL_KEYS` is enforced in `routers/ulrg.py` (about line 164). Agents are never ranked or sorted by introduction count; lists are alphabetical.
5. **Reuse, do not invent.** No new UI library, no chart library (the frontend has none; do not add one), no new design tokens, no new icon set. Use what the repo already uses: `Card`, `SBtn`, `Pill`, `Note`, the bordered tables with parchment headers, `Segmented`, `AuditDrawer`, `SubTabs`, `kit.jsx` helpers, theme tokens `T`. Bars, if any, are plain divs the way `CommandCenter.jsx` and `Cohorts.jsx` already do them.
6. **Screenshots in the PR for every new or changed screen** (see section 9).
7. **Privacy.** `Lead` deliberately holds a name and one email only (see the `Lead` docstring in `models.py`). Do not store the raw FUB tag list. FUB tags can carry personal notes. Store only which of the configured tags a lead has.

## 3. What exists today (verified in the repo)

| Fact | Where |
| --- | --- |
| FUB fields requested: id, name, firstName, lastName, stage, source, contacted, assignedUserId, created, updated, lastActivity, emails, assignedTo, price. **No tags, no custom fields.** | `backend/app/integrations/fub.py` `PERSON_FIELDS`; `map_person()` |
| Scoped lead walk (PR #25): reads only people whose FUB source matches an **active** lead-source group, from the group's program start. Today only `realtor_com` is active (start 2026-02-01); `realty_com` is inactive and empty. There is no Zillow group. | `services/fub_sync.py` `_lead_sources`; `services/lead_sources.py` |
| Other FUB walks: quick passes (recent people and activity) and a whole-CRM backfill (about 130,000 people, oldest first, 300 pages a run). All use `PERSON_FIELDS`. | `services/fub_sync.py` (lines ~216, 244, 493) |
| Lead row: external_id, stage, agent_id, created_at_src, name, origin (FUB source), one email, price, src_url, assigned_name, sisu_contact_id, etc. Upsert by `(tenant, source, external_id)`. | `models.py` `Lead` (~line 1574); `services/upsert.py` |
| Deals carry `side`, `status`, `mortgage_vid`, `lead_type`, `appt_set_date`, `appt_met_date`, `signed_date`, `contract_date`, `close_date`, `lead_id` (join to Lead). | `models.py` `Transaction` |
| Per-tenant, non-secret config lives in `Integration.config` (JSON). Sisu already keeps `sympli_mortgage_vids`, `cash_vids`, `lender_names` there. | `models.py` `Integration`; `integrations/sisu.py` `resolve_vendor_config` |
| Sympli attach (`sympli_attach`, `_realtor/_zillow/_sphere`), Lender Recorded, Agents Introducing, scorecard seed and drill; agent-level keys are owner/admin only. | `services/scorecard_sympli.py`; `data/sympli_scorecard_seed.json`; `routers/ulrg.py` |
| Lead-source bucket for attach (regex on Sisu `lead_type`): zillow, realtor (realtor, realty.com, opcity, market vip), everything else sphere. | `scorecard_sympli.py` `_LEAD_BUCKETS` |
| Latest Alembic revision on main: `0118_forum_event_scope`. Re-check the head when you branch; use the next free number. | `backend/alembic/versions/` |
| FUB `GET /v1/people` documents a `tags` filter (comma-separated, OR) and returns a `tags` array of strings; people also carry `assignedLenderName`. This comes from third-party API docs. **Verify against FUB's own docs and the fake before relying on it.** | external |

## 4. Configuration (per tenant, all TBD)

Add one block to the FUB integration's config, `Integration.config["tracking_tags"]`, read and written through the existing integrations settings route pattern (`routers/integrations.py`, owner/admin only):

```json
{
  "enabled": false,
  "tags": {
    "zhl":          { "fub_tag": null, "label": "ZHL" },
    "sympli_intro": { "fub_tag": null, "label": "Sympli intro made" }
  },
  "match": "case_insensitive_exact",
  "team_lead_sources": null,
  "zillow_sources": null
}
```

- `fub_tag`: the exact FUB tag text. **null = TBD = feature off for that tag.** Nothing is guessed, nothing is defaulted. Values are entered by an admin in Settings after Sara/Connor confirm them.
- `match`: exact, case-insensitive, trimmed. No contains/regex for tags (a stray substring match would silently inflate the rate).
- `team_lead_sources`, `zillow_sources`: optional lists of Sisu `lead_type` strings / FUB sources for the "team lead, not Zillow" class in Sara's PDF. **null = fall back to the existing `lead_bucket()` (`zillow` vs everything else), and show a Note saying the class is not yet defined.** Her PDF says "every team lead not from Zillow, including pond, Realtor.com and Realty.com", which is not the same as every non-Zillow deal (SOI and referrals are not team leads). Defining the class is a Connor/Sara decision; see `sisu_lead_source_buckets.csv` for the 35 values seen on closed buyer deals and a proposed split.
- Validation: keys fixed, `fub_tag` 1 to 80 chars, at most one tag per key in this PR, the two tags must differ.
- A change to a tag name clears the stored flags for that key and schedules a re-read (section 5.3).

## 5. Backend changes

### 5.1 Ingest
- Add `"tags"` to `PERSON_FIELDS` in `integrations/fub.py`. Nothing else is added. No custom fields, no phones, no secondary emails.
- In `map_person()`, compute `tracking_tags`: the list of config keys (`"zhl"`, `"sympli_intro"`) whose configured `fub_tag` appears in the person's `tags` (case-insensitive exact). `map_person` needs the tag config passed in (an optional argument, default none, so existing callers and tests are unchanged). When `enabled` is false or a key's `fub_tag` is null, that key is never matched and `tracking_tags_at` stays null.
- Never log tag text. Log counts only.

### 5.2 Storage
- One additive migration (next free revision, guarded like 0109): `lead.tracking_tags` (JSON, nullable, list of config keys) and `lead.tracking_tags_at` (timestamptz, nullable, when the person was last read with tags). Index only if a query needs it (the reports join through `Transaction.lead_id`).
- FUB gives no timestamp for when a tag was applied. **So "intro made" has no date.** All rates below are cohorts by the lead's linked deal (appointment met, contract or close date), never "introductions made this week".

### 5.3 Scope: getting tags onto the leads that matter
PR #25's scoped walk will not reach ZHL-tagged Zillow leads or intro-tagged SOI/Realty.com leads, because no active lead-source group covers them. Do both of these:

1. **Tag-scoped pass** (in the FUB full sync, after the quick passes and the lead-source walk, in its own `try` so it cannot block them): for each configured, non-null `fub_tag`, `GET /v1/people?tags=<fub_tag>&fields=<PERSON_FIELDS>&includeTrash=true`, paged with the existing `pages()`/`next` handling and the existing 429/5xx retry. Same page budget pattern as `FUB_LEAD_SOURCE_PAGES_PER_RUN`. Upsert into `lead` with the same mapper. If FUB ignores or refuses the `tags` filter, detect it the way the `updatedAfter` check does, record `ok` / `ignored` in `fub_state`, and fall back to relying on the backfill.
2. **Clearing:** a person who no longer has the tag will not come back from the tag filter. A tag removed in FUB is only noticed when the person is re-read by another pass. So re-read the tagged leads (by id, `id=1,2,3`) on the daily re-walk and clear the flag when the tag is gone. Document that flags can be up to a day stale.

Do not add the Zillow/Realty.com FUB sources as lead-source groups as a side effect of this PR; that changes spend and report scope and is a separate decision.

### 5.4 Reporting (resolvers, in `services/scorecard_sympli.py` style)
Register with `@resolver`; return a number, `None` or `UNAVAILABLE` exactly as the existing resolvers do. Office scoping uses `group["sisu_group_id"]` like the others.

- `sympli_intro_rate`: of closed-or-open **buyer** deals whose `appt_met_date` falls in the window, from **team leads that are not Zillow**, the share whose linked lead carries `sympli_intro`. Both numerator and denominator come from the same deal set via `Transaction.lead_id`. Deals with no linked lead are not silently dropped: report them as "not linked to a FUB lead" (a match-rate figure) next to the rate.
- `sympli_attach_team_leads` (Sara's definition): buyer deals under contract in the window, team leads not Zillow, with `mortgage_vid in sympli_mortgage_vids`, over all such deals. **Show lender-unknown deals as their own count in the drill; do not hide them in the denominator.**
- `zhl_tag_rate`: of buyer deals with `appt_met_date` in the window from **Zillow** leads, the share whose linked lead carries `zhl`. Label it **"ZHL tagged"**, not "ZHL pre-approvals". Where the ZHL pre-approval count really comes from (Zillow Home Loans portal, FUB tag or Sisu) is unconfirmed. Do not rename it until Sara confirms.
- Keep existing `sympli_attach` untouched. Headline definition is Connor's call (Phase 0). The headline stays "Sympli over financed buyer closings"; the other definitions are labeled drill-downs. See `sisu_reconciliation.csv`.
- All three new metrics are **goal 0 / track only** in the seed (like Utah County attach). No goal, color-of-goal or "below target" state until Connor decides, and no pay, contest or lead-flow link.
- Loan-destination view data (small, additive): buyer closings by lender bucket (Sympli, ZHL, other named, unknown, cash), by office and lead source, from `Transaction.mortgage_vid` and `lender_names`. Treat the vendor names "Mortgage (Other)", "No Mortgage Vendor Selected" and "Mortgage (None)" as **Unknown**, and "Seller Finance" as not-a-lender. First check whether "Mortgage (Other)" arrives as a real vendor id; if it does, the Flywheel `lost_to` list currently shows it as a named competitor, which is a bug to fix in the same place.

### 5.5 Role gate
- New resolver keys that name agents or clients (`sympli_intro_rate`'s drill rows, `sympli_attach_team_leads`' drill rows, `zhl_tag_rate`'s drill rows) are added to `AGENT_LEVEL_KEYS` so the existing drill route returns `restricted: true` for non-owner/admin users.
- The metric's headline number per **office** is visible to anyone with the Sympli tab (same as `sympli_attach` today). A per-agent breakdown, if built, is its own owner/admin-only endpoint returning 403 for others, sorted alphabetically, with no rank, no percentile, no "top" or "bottom".

## 6. Frontend (reuse only)

Everything below is composed from existing components. No new component file unless it is a thin wrapper of existing ones.

1. **Settings › Lead sources (or Integrations) card "Tracking tags"** (owner/admin only). Same `Card` + `SBtn` + `Pill` + `Note` + bordered-table pattern as the "Follow Up Boss sources" card from PR #25 (`frontend/src/settings/LeadSourceSettings.jsx`, `settings/kit.jsx`). Two rows (ZHL, Sympli intro made), each with a text input for the FUB tag, a `Pill` ("Not set" muted / "Reading" good / "No people found" warn), the last-read count (counts only, no names), and a Save button. Gold `Note` at the top: "Tag names are set per account. Axcion only reads tags from Follow Up Boss; it never writes them." Enabled toggle uses the existing toggle pattern in Settings.
2. **Sympli board (existing `BrandScorecardTabs scope="sympli"`)**: the three new metrics appear as rows in the existing scorecard through the seed, with the existing drill (`DrillDrawer.jsx`). **No new screen** for the headline numbers.
3. **Drill rows** (owner/admin): alphabetical by agent, columns the existing drill already uses; for non-leadership the existing "restricted" state renders. Add the "not linked to a FUB lead" figure as a `Note` above the table.
4. **Optional, only if it stays small:** a ZHL-versus-Sympli side-by-side panel on the Sympli board, same layout twice, built from the existing `Card` and table kit. If it needs more than that, leave it for a follow-up PR and say so in the description.
5. Nothing in this PR touches the Referral Flywheel leaderboard (see section 10 for why that needs a decision).

## 7. Definitions and edge cases

- **Introduction rate** (Sara's PDF) = leads tagged Sympli intro ÷ buyer appointments met. Because tags are undated, window by the deal's `appt_met_date`. A lead with the tag but no appointment-met deal is not in either number.
- **Zillow vs team lead.** Zillow = the existing `lead_bucket() == "zillow"` unless `zillow_sources` is configured. Team lead = `team_lead_sources` if set; otherwise "not Zillow", flagged as provisional.
- **Archived/dead deals.** Follow Greg's Nov 25 filters where they apply to Arive-based numbers (exclude archived loans, 60-day look back on pre-approvals, 90 days on other stages). Not applicable to the tag math, which is Sisu plus FUB only.
- **Unknown lender.** About half of 2026 closed buyer deals (246 of 468, 52.6%) have no named lender; since Oct 1 it is 9 of 72 (12.5%). Any attach rate by lead source before October is unreliable; show the unknown share beside it.
- **Two Sympli vendor names.** "Sympli Mortgage of Utah" (94) and "Sympli Mortgage" (2) both count; existing `resolve_vendor_config` already matches both by name.

## 8. Tests

- `map_person` with tags: configured tag present, absent, differing case, extra whitespace, `fub_tag` null (never matches), `enabled` false. Raw tag text is never persisted (assert the row has no field containing it).
- Tag-scoped pass against `tests/fub_fake.py` (extend the fake with `tags` filtering): pages, `nextLink` host check, `tags` filter ignored/refused fallback, clearing a removed tag on re-read.
- Resolvers: tiny fixtures for numerator/denominator, unlinked deals counted separately, unknown lender kept visible, goal 0.
- Role gate: owner/admin get rows; any other role gets `restricted: true` on drill and 403 on any per-agent endpoint. No ordering by count anywhere (assert alphabetical).
- **Guard test (rule 3):** a static test that fails if `tracking_tags` or the new resolver keys are referenced from `follow_ups`, any lead-assignment or routing module, `scorecard_routing`, the Flywheel builder, or anything under commissions/allocations. Write it as an allow-list of importing modules.
- Migration test in the style of `test_migration_0109_lead_source_ingest.py`: single head, columns match models, additive, round-trips.
- Run the full backend suite in shards as PR #25 did and report pass/fail, calling out failures that also fail on `origin/main`. `vite build` must pass.

## 9. PR requirements

- Open as a **draft/for review PR; do not merge**. Connor merges when told.
- **Screenshots of every new or changed screen**, in `docs/sympli-tracking-2026-12-XX/NN-name.jpg`, 1512px at 2x, embedded in the PR body in a "Changed | Existing card on the same page" table like PR #25. At minimum: the Tracking tags settings card (empty/TBD state, configured state, "no people found" state), the Sympli board rows (and the restricted drill state as a non-leadership user), the leadership drill, and any ZHL-vs-Sympli panel. Use fictional dev-fixture data and say so, as PR #25 did.
- State in the PR what was NOT verified without live credentials: FUB `tags` filter and `tags` field shape, whether Utah Life's key returns tags, real volumes and rate limits, the real tag names.
- PR body lists the UI conventions reused (no new component, library, color or icon).

## 10. Decisions for Connor before or during review (do not build around these)

1. Real tag names (Sara's tag list is missing) and whether a lender custom field or FUB's own `assignedLenderName` is in use.
2. Headline attach definition (pack recommends: Sympli over financed buyer closings, cash excluded, same as the scorecard) and the introduction-rate denominator (this spec uses Sisu appointment-met deals).
3. Definition of "team lead, not Zillow" (is SOI/referral excluded? where do Brivity, Movoto, Ojoplus, Opcity, Realty.com land?).
4. **RESPA position on per-agent introduction views** (Louis). Sara's PDF grades agents on introductions at 100%; Axcion's Sympli code says no introduction is ever scored per agent. Until decided, per-agent stays leadership-only, alphabetical, no rank.
5. **The existing Referral Flywheel "Who refers, who doesn't" leaderboard** ranks agents by Sympli-captured loans and is gated by the `flywheel` tab, not by owner/admin. That is in tension with the same compliance rule. Out of scope here; flagged for a decision.
6. Whether the two Sympli lender vendors should be merged in Sisu, and whether "Mortgage (Other)" (216 deals) can be retired so the Unknown rate falls under the 5% goal.
7. Where the mortgage tracking should live if Sympli will own the tooling as IP (Nov 1 call).

## 11. Out of scope

Writing to FUB, GHL, Sisu or Arive; creating tags, fields, smart lists, action plans or automations; messaging Sara, Greg, Jared or agents; Arive changes; pay, contest or lead-flow logic; the ULRG scorecard's hand-entered ZHL Referral Rate row (leave it); adding Zillow or Realty.com as lead-source groups.

## 12. Evidence (read-only, in `/workspace/sympli/`)

`sisu_lender_map.csv`, `sisu_lender_bucket_summary.csv`, `sisu_reconciliation.csv`, `sisu_lead_source_buckets.csv`, `lead_bucket_by_lender.csv`, `unknown_rate_by_close_month.csv`, `pack_vs_repo_discrepancies.md`, `sara_handoff.txt`.
