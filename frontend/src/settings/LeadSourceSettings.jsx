/* Settings › Lead sources (docs/specs/ulrg-reporting-dashboard-port.md, phase 1 and phase 6).

   Which Follow Up Boss source strings are one channel on the brokerage's reports, when each
   channel's program started, which QuickBooks lines are its spend, and who else bears part of it.
   The weekly digest for a group is configured on the same page (DigestCard).

   SPEND IS A MAPPING, NOT A NUMBER. There is no field for a monthly cost anywhere on this page. The
   rules pick QuickBooks lines, the server sums them, and the preview shows what the rules catch
   before anybody trusts a ROI built on them.

   EVERY NUMBER IS THE SERVER'S. The preview, the overlap warning and the "history starts" note all
   arrive computed; this file lays them out. Built from Settings' own kit (settings/kit.jsx), the
   inputs Recruiting uses, books/ui's Pill for status, and the app's SubTabs.

   ONE GROUP, FOUR TABS. A selected group's settings are one card with a tab each for the group,
   its Follow Up Boss sources, its QuickBooks spend and its weekly digest, each with its own save.
   Every label sits above its field, and a refused save says why under the field it is about. */
import { useCallback, useEffect, useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { T } from "../theme.js";
import { getJSON, postJSON, patchJSON, putJSON, delJSON } from "../api.js";
import { Card, SBtn } from "./kit.jsx";
import { Pill } from "../books/ui.jsx";
import SubTabs from "../SubTabs.jsx";
import DigestCard from "./DigestCard.jsx";

const API_BASE = import.meta.env.VITE_API_BASE;

const FB = "var(--font-text)", FD = "var(--font-display)", FM = "var(--font-data)";
// A label is a column: its words, then its field. As a block with an inline input, a short field
// sat BESIDE its label wherever the row left room.
const label = { display: "flex", flexDirection: "column", alignItems: "flex-start", gap: 2, fontFamily: FB, fontSize: 12,
                fontWeight: 600, color: T.slate, marginTop: 14, minWidth: 0 };
const check = { ...label, flexDirection: "row", alignItems: "center", gap: 8 };
const input = { width: "100%", boxSizing: "border-box", fontFamily: FB, fontSize: 13, color: T.ink,
                background: T.white, border: `1px solid ${T.line}`, borderRadius: 8, padding: "8px 10px", marginTop: 4 };
const num = { ...input, fontFamily: FM, width: 120 };
const h2 = { fontFamily: FD, fontSize: 16, fontWeight: 600, color: T.ink };
const lede = { fontFamily: FB, fontSize: 13, color: T.secondary, marginTop: 4, lineHeight: 1.5, maxWidth: 640 };
const meta = { fontFamily: FM, fontSize: 12, color: T.muted };
const errText = { fontFamily: FB, fontSize: 13, color: T.poppyText, marginTop: 12 };
const fieldErrText = { fontFamily: FB, fontSize: 12, fontWeight: 500, color: T.poppyText, marginTop: 4, lineHeight: 1.45 };
const savedText = { fontFamily: FB, fontSize: 12, color: T.meadowInk };

const MODES = [["contains", "Contains"], ["exact", "Exact"], ["regex", "Pattern (regex)"]];
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const monthLabel = (ym) => (ym ? `${MONTHS[Number(ym.slice(5, 7)) - 1]} ${ym.slice(0, 4)}` : "");
const dayLabel = (iso) => (iso ? `${MONTHS[Number(iso.slice(5, 7)) - 1]} ${Number(iso.slice(8, 10))}, ${iso.slice(0, 4)}` : "");
const money = (n) => (n == null ? "—" : `${n < 0 ? "−" : ""}$${Math.abs(Math.round(n)).toLocaleString("en-US")}`);
// The server's reason in words. A 422 carries a list of field complaints; join their messages
// rather than print "[object Object]".
const errOf = (e, fallback) => {
  const d = e && e.detail;
  if (Array.isArray(d)) return d.map((x) => x && x.msg).filter(Boolean).join("; ") || fallback;
  return String((typeof d === "string" && d) || (e && e.message) || fallback);
};

/* Which field a refusal is about, from the server's own sentence (services/lead_sources.py and the
   router's _apply). Anything unrecognised shows above the save button instead. */
function fieldOf(text) {
  if (/^Line \d+|variant/i.test(text)) return "variants";
  if (/display name/i.test(text)) return "display_name";
  if (/team-side EXP/i.test(text)) return "exp_risk_team_default";
  if (/agent-side EXP/i.test(text)) return "exp_risk_agent_default";
  if (/display order/i.test(text)) return "display_order";
  if (/match mode/i.test(text)) return "match_mode";
  if (/\bkey\b/i.test(text)) return "key";
  return null;
}

/* A settings section either stands alone as a card or sits inside the group's tabbed card. */
function Shell({ bare, children }) {
  return bare ? <div>{children}</div> : <Card>{children}</Card>;
}

/* A boxed sentence in the gold the dashboard uses for "look at this" (SampleBanner, the zero-
   referral chip), never red: an overlap is a thing to know, not a failure. */
function Note({ children, tone = "gold" }) {
  const t = tone === "gold"
    ? { bg: T.daffodilBg, edge: T.daffodil, ink: T.ink }
    : { bg: T.parchment, edge: T.line, ink: T.secondary };
  return (
    <div role="note" style={{ boxSizing: "border-box", background: t.bg, border: `1px solid ${t.edge}`,
      borderRadius: 10, padding: "10px 12px", fontFamily: FB, fontSize: 13, color: t.ink, lineHeight: 1.5,
      marginTop: 12 }}>{children}</div>
  );
}

function StatusFor({ g }) {
  if (!g.is_active) return <Pill tone="muted">Inactive</Pill>;
  if (g.matches_nothing) return <Pill tone="warn">No variants</Pill>;
  return <Pill tone="good">Active</Pill>;
}

/* ── the list ───────────────────────────────────────────────────────────────────────────── */

function GroupList({ groups, selected, onSelect, onAdd, canEdit }) {
  return (
    <Card>
      <div style={{ display: "flex", alignItems: "flex-start", gap: 12, flexWrap: "wrap" }}>
        <div style={{ flex: "1 1 320px" }}>
          <div style={h2}>Lead sources</div>
          <div style={lede}>
            Which Follow Up Boss sources count as one channel on the brokerage's cohort, pipeline and
            What's Working reports, and where that channel's spend lives in QuickBooks.
          </div>
        </div>
        {canEdit && <SBtn kind="primary" onClick={onAdd}>Add a lead source</SBtn>}
      </div>
      <div style={{ marginTop: 16, border: `1px solid ${T.line}`, borderRadius: 10, overflow: "hidden" }}>
        {groups.map((g, i) => {
          const on = selected === g.key;
          return (
            <button key={g.key} type="button" onClick={() => onSelect(g.key)} aria-pressed={on}
              style={{ display: "grid", gridTemplateColumns: "minmax(0,1fr) auto", gap: 12, alignItems: "center",
                width: "100%", textAlign: "left", font: "inherit", cursor: "pointer", border: "none",
                borderTop: i ? `1px solid ${T.line}` : "none", padding: "12px 12px",
                background: on ? T.parchment : T.white }}>
              <span style={{ minWidth: 0 }}>
                <span style={{ display: "flex", alignItems: "baseline", gap: 8, flexWrap: "wrap" }}>
                  <span style={{ fontFamily: FB, fontSize: 14, fontWeight: on ? 600 : 500, color: T.ink }}>{g.display_name}</span>
                  <span style={meta}>{g.key}</span>
                </span>
                <span style={{ ...meta, display: "block", marginTop: 4 }}>
                  {[`${g.variants.length} variant${g.variants.length === 1 ? "" : "s"} · ${g.match_mode}`,
                    g.program_start ? `from ${monthLabel(g.program_start.slice(0, 7))}` : "no program start",
                    g.spend_mapped ? "QuickBooks mapped" : "spend not mapped",
                    ...(g.cost_shares || []).map((sh) => `${sh.share_pct}% borne by ${sh.bearer_name}`)].join(" · ")}
                </span>
              </span>
              <StatusFor g={g} />
            </button>
          );
        })}
        {groups.length === 0 && (
          <div style={{ fontFamily: FB, fontSize: 13, color: T.muted, padding: "16px 12px" }}>
            No lead sources yet. Add one to start a cohort report for that channel.
          </div>
        )}
      </div>
    </Card>
  );
}

/* ── one group's settings ───────────────────────────────────────────────────────────────── */

function toDraft(g) {
  return {
    key: g?.key || "", display_name: g?.display_name || "", variants: (g?.variants || []).join("\n"),
    match_mode: g?.match_mode || "contains", program_start: g?.program_start || "",
    is_active: g ? g.is_active : true, display_order: g?.display_order ?? 0,
    exp_risk_team_default: g?.exp_risk_team_default ?? 0, exp_risk_agent_default: g?.exp_risk_agent_default ?? 0,
  };
}

function GroupEditor({ bizKey, group, creating, onSaved, onCancel, onDeleted, bare }) {
  const [d, setD] = useState(() => toDraft(group));
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState(null);                 // { field, text }
  const [saved, setSaved] = useState(false);
  useEffect(() => { setD(toDraft(group)); setErr(null); setSaved(false); }, [group?.key, creating]);
  const set = (k) => (e) => { setD({ ...d, [k]: e.target.type === "checkbox" ? e.target.checked : e.target.value }); setSaved(false); };
  const variants = d.variants.split("\n").map((v) => v.trim()).filter(Boolean);

  async function save() {
    setBusy(true); setErr(null);
    // The box's lines as typed, blanks included: the server names a bad one by its line, and
    // line 3 there has to be line 3 here. It drops the blanks itself.
    const body = { display_name: d.display_name, variants: d.variants.split("\n").map((v) => v.trim()), match_mode: d.match_mode,
                   program_start: d.program_start || null, is_active: d.is_active,
                   display_order: Number(d.display_order) || 0,
                   exp_risk_team_default: Number(d.exp_risk_team_default) || 0,
                   exp_risk_agent_default: Number(d.exp_risk_agent_default) || 0 };
    try {
      const out = creating
        ? await postJSON(`/businesses/${bizKey}/lead-sources`, { ...body, key: d.key.trim() })
        : await patchJSON(`/businesses/${bizKey}/lead-sources/${group.key}`, body);
      setSaved(true);
      onSaved(out.key);
    } catch (e) {
      const text = errOf(e, "Couldn't save the lead source.");
      setErr({ field: fieldOf(text), text });
    } finally { setBusy(false); }
  }

  async function remove() {
    if (!window.confirm(`Delete ${group.display_name}? Its reports stop showing. The rows behind them stay.`)) return;
    setBusy(true); setErr(null);
    try { await delJSON(`/businesses/${bizKey}/lead-sources/${group.key}`); onDeleted(); }
    catch (e) { setErr({ field: null, text: errOf(e, "Couldn't delete the lead source.") }); }
    finally { setBusy(false); }
  }

  // A field the refusal is about: a red edge, the reason under it, and the two tied together for a screen reader.
  const bad = (f) => err && err.field === f;
  const edge = (f) => (bad(f) ? { borderColor: T.poppyText } : {});
  const aria = (f) => (bad(f) ? { "aria-invalid": true, "aria-describedby": `ls-err-${f}` } : {});
  const below = (f) => (bad(f) ? <span id={`ls-err-${f}`} role="alert" style={fieldErrText}>{err.text}</span> : null);
  // Labels line up at the top; the fee row aligns to the bottom so the Active checkbox sits level with the inputs.
  const grid = (n, align = "start") => ({ display: "grid", gridTemplateColumns: `repeat(auto-fit, minmax(min(100%, ${n}px), 1fr))`,
                                          columnGap: 16, alignItems: align });

  return (
    <Shell bare={bare}>
      {!bare && <div style={h2}>{creating ? "New lead source" : group.display_name}</div>}
      {!bare && (
        <div style={lede}>
          A Follow Up Boss person is in this channel when their source matches a variant. Cohorts start at the
          program start month, read in the workspace's calendar.
        </div>
      )}
      <div style={grid(200)}>
        <label style={label}>Display name
          <input style={{ ...input, ...edge("display_name") }} value={d.display_name} onChange={set("display_name")} maxLength={120} {...aria("display_name")} />
          {below("display_name")}
        </label>
        <label style={label}>Key
          <input style={{ ...input, fontFamily: FM, background: creating ? T.white : T.parchment, ...edge("key") }} value={d.key}
            onChange={set("key")} disabled={!creating} placeholder="realtor_com" maxLength={64} {...aria("key")} />
          {below("key")}
        </label>
        <label style={label}>Match mode
          <select style={{ ...input, ...edge("match_mode") }} value={d.match_mode} onChange={set("match_mode")} {...aria("match_mode")}>
            {MODES.map(([k, l]) => <option key={k} value={k}>{l}</option>)}
          </select>
          {below("match_mode")}
        </label>
        <label style={label}>Program start
          <input type="date" style={input} value={d.program_start} onChange={set("program_start")} />
        </label>
      </div>

      <label style={label}>Source variants
        <textarea rows={6} style={{ ...input, fontFamily: FM, lineHeight: 1.6, ...edge("variants") }} value={d.variants}
          onChange={set("variants")} placeholder={"One per line, as Follow Up Boss spells it"} {...aria("variants")} />
        {below("variants")}
      </label>
      <div style={{ ...meta, marginTop: 6 }}>
        {variants.length} of 50 · {d.match_mode === "contains"
          ? "a source containing any line matches, so Realtor.com also matches Realtor.com MVIP"
          : d.match_mode === "exact" ? "a source must equal a line, ignoring case"
            : "each line is a pattern, ignoring case"}
      </div>

      <div style={grid(160, "end")}>
        <label style={label}>EXP risk fee, team side
          <input type="number" min="0" step="1" style={{ ...num, ...edge("exp_risk_team_default") }} value={d.exp_risk_team_default}
            onChange={set("exp_risk_team_default")} {...aria("exp_risk_team_default")} />
          {below("exp_risk_team_default")}
        </label>
        <label style={label}>EXP risk fee, agent side
          <input type="number" min="0" step="1" style={{ ...num, ...edge("exp_risk_agent_default") }} value={d.exp_risk_agent_default}
            onChange={set("exp_risk_agent_default")} {...aria("exp_risk_agent_default")} />
          {below("exp_risk_agent_default")}
        </label>
        <label style={label}>Display order
          <input type="number" min="0" max="999" style={{ ...num, width: 96, ...edge("display_order") }} value={d.display_order}
            onChange={set("display_order")} {...aria("display_order")} />
          {below("display_order")}
        </label>
        <label style={{ ...check, paddingBottom: 10 }}>
          <input type="checkbox" checked={d.is_active} onChange={set("is_active")} /> Active
        </label>
      </div>
      <div style={{ ...meta, fontFamily: FB, marginTop: 8, lineHeight: 1.5 }}>
        The EXP fees stand in when Sisu's commission record has no EXP risk adjustment. A line that matches two
        groups' spend rules counts in the lower display order only.
      </div>

      {err && !err.field && <div style={errText} role="alert">{err.text}</div>}
      <div style={{ display: "flex", alignItems: "center", gap: 8, marginTop: 16, flexWrap: "wrap" }}>
        <SBtn kind="primary" disabled={busy} onClick={save}>{busy ? "Saving…" : creating ? "Add a lead source" : "Save lead source"}</SBtn>
        {creating && <SBtn onClick={onCancel}>Cancel</SBtn>}
        {saved && <span style={savedText}>Saved.</span>}
        <span style={{ flex: 1 }} />
        {!creating && <SBtn disabled={busy} onClick={remove}>Delete</SBtn>}
      </div>
    </Shell>
  );
}

/* ── Follow Up Boss source strings ─────────────────────────────────────────────────────── */

const count = (n) => (n == null ? "—" : Number(n).toLocaleString("en-US"));

/* Where a string stands against the group. The sync asks Follow Up Boss for each VARIANT by its exact
   spelling, so a string the group only matches by "contains" is in the reports once it is synced some
   other way, but is not fetched by source until it is listed. */
function SourceStatus({ row }) {
  if (row.is_variant) return <Pill tone="good">Variant</Pill>;
  if (row.in_group) return <Pill tone="warn">Matched, not listed</Pill>;
  return <Pill tone="muted">Not in this group</Pill>;
}

function FubSourcesCard({ bizKey, group, bizName, onChanged, bare }) {
  const [view, setView] = useState(null);
  const [busy, setBusy] = useState(null);           // "check" | a source being added
  const [err, setErr] = useState(null);

  const load = useCallback(() => {
    setView(null);
    getJSON(`/businesses/${bizKey}/lead-sources/${group.key}/fub-sources`)
      .then((v) => { setView(v); setErr(null); })
      .catch((e) => setErr(errOf(e, "Couldn't load the Follow Up Boss sources.")));
  }, [bizKey, group.key]);
  useEffect(load, [load, group.variants.join("\n")]);

  async function check() {
    setBusy("check"); setErr(null);
    try { setView(await postJSON(`/businesses/${bizKey}/lead-sources/${group.key}/fub-sources/check`, {})); }
    catch (e) { setErr(errOf(e, "Couldn't reach Follow Up Boss.")); }
    finally { setBusy(null); }
  }

  async function add(source) {
    setBusy(source); setErr(null);
    try {
      await patchJSON(`/businesses/${bizKey}/lead-sources/${group.key}`, { variants: [...group.variants, source] });
      onChanged(group.key);
    } catch (e) { setErr(errOf(e, "Couldn't add the variant.")); }
    finally { setBusy(null); }
  }

  if (!view) {
    return <Shell bare={bare}>{!bare && <div style={h2}>Follow Up Boss sources</div>}
      <div style={{ ...lede, color: err ? T.poppyText : T.muted }}>{err || "Loading…"}</div></Shell>;
  }

  const fub = view.fub;
  const since = view.program_start ? monthLabel(view.program_start.slice(0, 7)) : null;
  const run = fub.last_run || {};
  // Against the group's variants as saved now: one added since the last sync is not read yet.
  const listed = [...new Set(group.variants)];
  const done = listed.filter((v) => fub.variants?.[v]?.backfilled).length;
  const inGroup = view.sources.filter((r) => r.in_group).reduce((a, r) => a + (r.synced_count || 0), 0);
  const th = { fontSize: 12, fontWeight: 600, color: T.muted, padding: "8px 12px", textAlign: "left", whiteSpace: "nowrap" };
  const td = { padding: "8px 12px", borderTop: `1px solid ${T.line}`, verticalAlign: "middle" };
  const numCell = { ...td, textAlign: "right", fontFamily: FM, color: T.ink, fontVariantNumeric: "tabular-nums" };

  return (
    <Shell bare={bare}>
      <div style={{ display: "flex", alignItems: "flex-start", gap: 12, flexWrap: "wrap" }}>
        <div style={{ flex: "1 1 320px" }}>
          {!bare && <div style={h2}>Follow Up Boss sources · {group.display_name}</div>}
          <div style={{ ...lede, marginTop: bare ? 0 : 4 }}>
            The source strings Follow Up Boss holds near this group's, and how many people each has brought
            {since ? ` since ${since}` : ""}. The sync reads each variant by its exact spelling, so a string that
            isn't listed is a cohort coming up short. Add it as a variant.
          </div>
        </div>
        {view.can_edit && fub.state === "connected" && (
          <SBtn icon="search" disabled={!!busy} onClick={check}>{busy === "check" ? "Checking…" : "Check Follow Up Boss"}</SBtn>
        )}
      </div>

      {fub.state === "missing" && (
        <Note>Follow Up Boss isn't connected for {bizName}, so no lead is read for this group. <Link to="/settings/integrations" style={{ color: T.teal, fontWeight: 600 }}>Connect it in Integrations</Link>.</Note>
      )}
      {fub.state === "elsewhere" && (
        <Note>
          Follow Up Boss is connected to {fub.elsewhere}, not {bizName}. The sync reads people for the lead sources on
          the business Follow Up Boss is attached to, so this group gets none. <Link to="/settings/integrations" style={{ color: T.teal, fontWeight: 600 }}>Change it in Integrations</Link>.
        </Note>
      )}
      {fub.state === "no_key" && <Note>Follow Up Boss is set up for {bizName} without an API key, so nothing is read yet.</Note>}
      {view.stale && <Note>These counts were taken before the program start changed. Check again for the new range.</Note>}

      <div style={{ ...meta, fontFamily: FB, marginTop: 12, lineHeight: 1.5 }}>
        {fub.last_run_at
          ? [`Last Follow Up Boss sync ${dayLabel(fub.last_run_at.slice(0, 10))}`,
             listed.length ? `${done} of ${listed.length} variant${listed.length === 1 ? "" : "s"} fully read` : null,
             `${count(inGroup)} of this group's people synced here`,
             run.errors && run.errors.length ? `${run.errors.length} failed` : null].filter(Boolean).join(" · ")
          : "Follow Up Boss hasn't synced since this was set up. The next sync reads this group's people."}
        {view.checked_at ? ` · Sources checked ${dayLabel(view.checked_at.slice(0, 10))}` : ""}
      </div>
      {run.errors && run.errors.length > 0 && (
        <Note>{run.errors.join("; ")}. The next sync tries those variants again.</Note>
      )}

      <div style={{ marginTop: 16, border: `1px solid ${T.line}`, borderRadius: 10, overflowX: "auto" }}>
        <table style={{ width: "100%", borderCollapse: "collapse", fontFamily: FB, fontSize: 13 }}>
          <thead style={{ background: T.parchment }}>
            <tr>
              <th style={th}>Source, as Follow Up Boss spells it</th>
              <th style={{ ...th, textAlign: "right" }}>In Follow Up Boss</th>
              <th style={{ ...th, textAlign: "right" }}>Synced here</th>
              <th style={th}>This group</th>
              <th style={th} aria-label="Action" />
            </tr>
          </thead>
          <tbody>
            {view.sources.map((r) => (
              <tr key={r.source}>
                <td style={{ ...td, fontFamily: FM, color: T.ink }}>{r.source}</td>
                <td style={numCell} title={r.fub_count == null ? "Not checked in Follow Up Boss yet" : undefined}>{count(r.fub_count)}</td>
                <td style={numCell}>{count(r.synced_count)}</td>
                <td style={td}><SourceStatus row={r} /></td>
                <td style={{ ...td, textAlign: "right" }}>
                  {view.can_edit && !r.is_variant && (
                    <SBtn small disabled={!!busy} onClick={() => add(r.source)}>{busy === r.source ? "Adding…" : "Add as variant"}</SBtn>
                  )}
                </td>
              </tr>
            ))}
            {view.sources.length === 0 && (
              <tr><td colSpan={5} style={{ ...td, borderTop: "none", color: T.muted, padding: "16px 12px" }}>
                {view.checked_at ? "Follow Up Boss holds none of these strings, and none is synced here yet."
                  : fub.state === "connected" ? "Not checked yet. Check Follow Up Boss to see which strings it holds."
                    : "Nothing synced here yet."}
              </td></tr>
            )}
          </tbody>
        </table>
      </div>

      {view.searches.length > 0 && (
        <div style={{ marginTop: 16 }}>
          <div style={{ fontFamily: FB, fontSize: 13, fontWeight: 600, color: T.ink }}>Follow Up Boss search</div>
          <div style={{ ...lede, marginTop: 4 }}>
            Search reads names and addresses as well as sources, so these totals are a hint, not a count.
          </div>
          {view.searches.map((sr) => (
            <div key={sr.q} style={{ ...meta, fontFamily: FB, marginTop: 6 }}>
              “{sr.q}”: {count(sr.total)} {sr.total === 1 ? "person" : "people"}{since ? ` since ${since}` : ""}
              {sr.sample_source ? <>, one with source <span style={{ fontFamily: FM, color: T.ink }}>{sr.sample_source}</span></> : null}
            </div>
          ))}
        </div>
      )}
      {view.other_sources > 0 && (
        <div style={{ ...meta, fontFamily: FB, marginTop: 12 }}>
          {view.other_sources} other source string{view.other_sources === 1 ? "" : "s"} synced{since ? ` since ${since}` : ""} share no
          word with this group and aren't shown.
        </div>
      )}
      {err && <div style={errText}>{err}</div>}
    </Shell>
  );
}

/* ── Follow Up Boss tracking tags (docs/specs/axcion_fub_tags_spec.md §6.1) ─────────────────
   Which Follow Up Boss tag marks a ZHL lead and which marks a Sympli introduction. The names are the
   workspace's own and start empty: nothing is guessed. Counts only, never names; the people behind a
   rate are on the Sympli board's drill, which is leadership-only. */

const TAG_STATUS = {
  not_set: ["muted", "Not set"],
  off: ["muted", "Off"],
  reading: ["good", "Reading"],
  no_people: ["warn", "No people found"],
};

function TagStatus({ status }) {
  const [tone, text] = TAG_STATUS[status] || TAG_STATUS.not_set;
  return <Pill tone={tone}>{text}</Pill>;
}

function TrackingTagsCard() {
  const [view, setView] = useState(null);
  const [draft, setDraft] = useState(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState(null);            // { text, field }
  const [saved, setSaved] = useState(false);

  const adopt = (v) => {
    setView(v);
    setDraft({ enabled: v.enabled, tags: Object.fromEntries(v.tags.map((t) => [t.key, t.fub_tag || ""])) });
  };
  useEffect(() => {
    getJSON("/settings/integrations/fub/tracking-tags")
      .then(adopt)
      .catch((e) => setErr({ text: errOf(e, "Couldn't load the tracking tags.") }));
  }, []);

  async function save() {
    setBusy(true); setErr(null); setSaved(false);
    try {
      adopt(await putJSON("/settings/integrations/fub/tracking-tags", {
        enabled: draft.enabled,
        tags: Object.fromEntries(Object.entries(draft.tags).map(([k, v]) => [k, { fub_tag: v.trim() || null }])),
      }));
      setSaved(true);
    } catch (e) {
      const d = e && e.detail;
      setErr(d && typeof d === "object" && d.message ? { text: d.message, field: d.field }
        : { text: errOf(e, "Couldn't save the tracking tags.") });
    } finally { setBusy(false); }
  }

  if (!view || !draft) {
    return <Card><div style={h2}>Tracking tags</div>
      <div style={{ ...lede, color: err ? T.poppyText : T.muted }}>{err ? err.text : "Loading…"}</div></Card>;
  }

  const th = { fontSize: 12, fontWeight: 600, color: T.muted, padding: "8px 12px", textAlign: "left", whiteSpace: "nowrap" };
  const td = { padding: "8px 12px", borderTop: `1px solid ${T.line}`, verticalAlign: "middle" };
  const numCell = { ...td, textAlign: "right", fontFamily: FM, color: T.ink, fontVariantNumeric: "tabular-nums" };
  const dirty = draft.enabled !== view.enabled || view.tags.some((t) => (draft.tags[t.key] || "").trim() !== (t.fub_tag || ""));
  const fallback = ["ignored", "refused", "no_field"].includes(view.filter);
  const set = (key) => (e) => { setSaved(false); setDraft((d) => ({ ...d, tags: { ...d.tags, [key]: e.target.value } })); };

  return (
    <Card>
      <div style={h2}>Tracking tags</div>
      <div style={lede}>
        The Follow Up Boss tag that marks a ZHL lead and the one that marks a Sympli introduction. The Sympli board's
        intro and ZHL rows read them, matched exactly with case ignored, and stay empty until a tag is set here.
      </div>
      <Note>Tag names are set per account. Axcion only reads tags from Follow Up Boss; it never writes them.</Note>
      {!view.connected && (
        <Note tone="plain">Follow Up Boss isn't connected, so no tag can be read yet. <Link to="/settings/integrations" style={{ color: T.teal, fontWeight: 600 }}>Connect it in Integrations</Link>.</Note>
      )}
      {view.connected && fallback && (
        <Note tone="plain">
          {view.filter === "no_field"
            ? "Follow Up Boss returned people without their tags, so none can be read. Check that the API key's user can see tags."
            : "Follow Up Boss didn't filter people by tag, so Axcion reads tags as its daily pass over every person reaches them. The rows fill in when that pass finishes."}
        </Note>
      )}

      <label style={{ ...check, marginTop: 16 }}>
        <input type="checkbox" checked={draft.enabled} disabled={!view.connected}
          onChange={(e) => { setSaved(false); setDraft((d) => ({ ...d, enabled: e.target.checked })); }} />
        Read these tags from Follow Up Boss
      </label>

      <div style={{ marginTop: 12, border: `1px solid ${T.line}`, borderRadius: 10, overflowX: "auto" }}>
        <table style={{ width: "100%", borderCollapse: "collapse", fontFamily: FB, fontSize: 13 }}>
          <thead style={{ background: T.parchment }}>
            <tr>
              <th style={th}>Tracks</th>
              <th style={th}>Tag, as Follow Up Boss spells it</th>
              <th style={th}>Status</th>
              <th style={{ ...th, textAlign: "right" }}>People with the tag</th>
              <th style={th}>Last read</th>
            </tr>
          </thead>
          <tbody>
            {view.tags.map((t) => {
              const bad = err && err.field === t.key;
              return (
                <tr key={t.key}>
                  <td style={{ ...td, color: T.ink, fontWeight: 600, whiteSpace: "nowrap" }}>{t.label}</td>
                  <td style={{ ...td, minWidth: 220 }}>
                    <input style={{ ...input, marginTop: 0, fontFamily: FM, ...(bad ? { borderColor: T.poppyText } : {}) }}
                      value={draft.tags[t.key]} onChange={set(t.key)} maxLength={80} placeholder="Exact tag text"
                      aria-label={`${t.label} tag`} aria-invalid={bad || undefined}
                      aria-describedby={bad ? `tt-err-${t.key}` : undefined} />
                    {bad && <div id={`tt-err-${t.key}`} role="alert" style={fieldErrText}>{err.text}</div>}
                  </td>
                  <td style={td}><TagStatus status={t.status} /></td>
                  <td style={numCell} title={t.count == null ? "Not read yet" : undefined}>{count(t.count)}</td>
                  <td style={{ ...td, ...meta }}>{t.read_at ? dayLabel(t.read_at.slice(0, 10)) : "—"}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <div style={{ ...meta, fontFamily: FB, marginTop: 8, lineHeight: 1.5 }}>
        Changing a tag forgets the people found under the old one, and the next Follow Up Boss sync reads the new one.
        Tags are re-read daily, so a tag removed in Follow Up Boss can take a day to drop off.
        {!view.team_lead_sources ? " Team leads are not defined yet, so the board counts every deal that isn't from Zillow as a team lead." : ""}
      </div>

      {err && !err.field && <div style={errText} role="alert">{err.text}</div>}
      <div style={{ display: "flex", alignItems: "center", gap: 8, marginTop: 16, flexWrap: "wrap" }}>
        <SBtn kind="primary" disabled={busy || !dirty || !view.connected} onClick={save}>{busy ? "Saving…" : "Save tracking tags"}</SBtn>
        {saved && <span style={savedText}>Saved. The next Follow Up Boss sync reads the tags.</span>}
      </div>
    </Card>
  );
}

/* ── QuickBooks spend ───────────────────────────────────────────────────────────────────── */

function SpendCard({ bizKey, group, bizName, bare }) {
  const [view, setView] = useState(null);
  const [rules, setRules] = useState([]);
  const [shares, setShares] = useState([]);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState(null);
  const [saved, setSaved] = useState(false);

  const load = useCallback(() => {
    setView(null);
    getJSON(`/businesses/${bizKey}/lead-sources/${group.key}/spend`)
      .then((v) => { setView(v); setRules(v.rules); setShares(v.cost_shares); setErr(null); })
      .catch((e) => setErr(errOf(e, "Couldn't load the spend mapping.")));
  }, [bizKey, group.key]);
  useEffect(load, [load]);

  if (!view) {
    return <Shell bare={bare}>{!bare && <div style={h2}>QuickBooks spend</div>}
      <div style={{ ...lede, color: err ? T.poppyText : T.muted }}>{err || "Loading…"}</div></Shell>;
  }

  const companyId = view.businesses.find((b) => b.key === bizKey)?.id;
  const accounts = view.options.accounts;
  const vendors = view.options.vendors;
  const accountName = (id) => accounts.find((a) => a.id === id)?.path || `Account ${id}`;
  const vendorName = (id) => vendors.find((v) => v.id === id)?.name || `Vendor ${id}`;
  const shareTotal = shares.reduce((a, sh) => a + (Number(sh.share_pct) || 0), 0);
  const bearerOptions = view.businesses.filter((b) => b.key !== bizKey);
  const qb = view.quickbooks;
  // By MONTH, as the report reads spend: history from 3 February covers a 1 February program.
  const startsLate = qb.history_starts && group.program_start && qb.history_starts.slice(0, 7) > group.program_start.slice(0, 7);
  const accountLabel = (a) => {
    const parts = (a.path || "").split(":").map((x) => x.trim()).filter(Boolean);
    const parent = parts.length > 1 ? parts[parts.length - 2] : null;
    return [a.name, parent, a.id].filter(Boolean).join(" · ");
  };

  const setRule = (i, patch) => { setRules(rules.map((r, j) => (j === i ? { ...r, ...patch } : r))); setSaved(false); };
  const setShare = (i, patch) => { setShares(shares.map((r, j) => (j === i ? { ...r, ...patch } : r))); setSaved(false); };

  async function save() {
    setBusy(true); setErr(null);
    try {
      const v = await putJSON(`/businesses/${bizKey}/lead-sources/${group.key}/spend`, {
        rules: rules.map((r) => ({ business_id: r.business_id || companyId, account_qbo_id: r.account_qbo_id || null,
                                   vendor_qbo_id: r.vendor_qbo_id || null, class_label: r.class_label || null })),
        cost_shares: shares.map((sh) => ({ bearer_business_id: sh.bearer_business_id, share_pct: Number(sh.share_pct) })),
      });
      setView(v); setRules(v.rules); setShares(v.cost_shares); setSaved(true);
    } catch (e) {
      setErr(errOf(e, "Couldn't save the spend mapping."));
    } finally { setBusy(false); }
  }

  const cell = { ...input, marginTop: 0 };
  return (
    <Shell bare={bare}>
      {!bare && <div style={h2}>QuickBooks spend · {group.display_name}</div>}
      <div style={{ ...lede, marginTop: bare ? 0 : 4 }}>
        Spend is every line in {bizName}'s QuickBooks that one of these rules matches, in the month of its books
        date. Within a rule, everything set must match. A line that matches several rules counts once.
      </div>

      {!qb.connected && (
        <Note>QuickBooks isn't connected for {bizName}, so no spend can be read yet. <Link to="/settings/integrations" style={{ color: T.teal, fontWeight: 600 }}>Connect it in Integrations</Link>.</Note>
      )}
      {qb.connected && !qb.synced && <Note>QuickBooks is connected but hasn't finished its first sync. Spend appears after it does.</Note>}
      {startsLate && (
        <Note>
          {bizName}'s stored QuickBooks history starts {dayLabel(qb.history_starts)}, after this program's start
          ({dayLabel(group.program_start)}). Months before then read as no spend. Set the books backfill start to the
          program start in Integrations and re-sync to count them.
        </Note>
      )}

      <div style={{ marginTop: 16, border: `1px solid ${T.line}`, borderRadius: 10, overflow: "hidden" }}>
        <div style={{ display: "grid", gridTemplateColumns: "minmax(0,1.4fr) minmax(0,1fr) minmax(0,0.7fr) 32px", gap: 8,
          padding: "8px 12px", background: T.parchment, borderBottom: `1px solid ${T.line}` }}>
          {["Expense account (the line's)", "Vendor (the payee's)", "Class contains", ""].map((h) => (
            <span key={h} style={{ fontFamily: FB, fontSize: 12, fontWeight: 600, color: T.muted }}>{h}</span>
          ))}
        </div>
        {rules.map((r, i) => (
          <div key={i} style={{ display: "grid", gridTemplateColumns: "minmax(0,1.4fr) minmax(0,1fr) minmax(0,0.7fr) 32px",
            gap: 8, alignItems: "center", padding: "8px 12px", borderTop: i ? `1px solid ${T.line}` : "none" }}>
            <select style={cell} value={r.account_qbo_id || ""} disabled={!view.can_edit}
              onChange={(e) => setRule(i, { account_qbo_id: e.target.value || null })} aria-label="Expense account">
              <option value="">Any account</option>
              {r.account_qbo_id && !accounts.some((a) => a.id === r.account_qbo_id) && (
                <option value={r.account_qbo_id}>{accountName(r.account_qbo_id)}</option>)}
              {accounts.map((a) => <option key={`${a.business_id}:${a.id}`} value={a.id} title={a.path}>{accountLabel(a)}</option>)}
            </select>
            <select style={cell} value={r.vendor_qbo_id || ""} disabled={!view.can_edit}
              onChange={(e) => setRule(i, { vendor_qbo_id: e.target.value || null })} aria-label="Vendor">
              <option value="">Any vendor</option>
              {r.vendor_qbo_id && !vendors.some((v) => v.id === r.vendor_qbo_id) && (
                <option value={r.vendor_qbo_id}>{vendorName(r.vendor_qbo_id)}</option>)}
              {vendors.map((v) => <option key={`${v.business_id}:${v.id}`} value={v.id}>{v.name} · {v.id}</option>)}
            </select>
            <input style={cell} value={r.class_label || ""} disabled={!view.can_edit} placeholder="optional"
              onChange={(e) => setRule(i, { class_label: e.target.value })} aria-label="Class contains" />
            {view.can_edit
              ? <button type="button" onClick={() => { setRules(rules.filter((_, j) => j !== i)); setSaved(false); }}
                  aria-label="Remove rule" style={{ border: "none", background: "transparent", cursor: "pointer",
                    color: T.muted, fontSize: 16, lineHeight: 1 }}>✕</button>
              : <span />}
          </div>
        ))}
        {rules.length === 0 && (
          <div style={{ fontFamily: FB, fontSize: 13, color: T.muted, padding: "16px 12px" }}>
            No rules yet, so the report shows company dollar without spend or ROI.
          </div>
        )}
      </div>
      {view.can_edit && (
        <div style={{ marginTop: 8 }}>
          <SBtn small onClick={() => { setRules([...rules, { business_id: companyId, account_qbo_id: null, vendor_qbo_id: null, class_label: "" }]); setSaved(false); }}>
            Add a rule
          </SBtn>
        </div>
      )}

      {Object.keys(view.overlap_with_other_groups || {}).length > 0 && (
        <Note>
          {Object.entries(view.overlap_with_other_groups).map(([k, n]) => `${n} line${n === 1 ? "" : "s"} also match ${k}`).join(", ")}.
          Those count in the group with the lower display order, not here.
        </Note>
      )}

      <div style={{ marginTop: 24, fontFamily: FB, fontSize: 13, fontWeight: 600, color: T.ink }}>Cost share</div>
      <div style={{ ...lede, marginTop: 4 }}>
        Another business bearing part of this spend, by agreement. Net spend is gross spend less the shares. Nothing
        is read from the other business's books.
      </div>
      {shares.map((sh, i) => (
        <div key={i} style={{ display: "flex", gap: 8, alignItems: "center", marginTop: 8, flexWrap: "wrap" }}>
          <select style={{ ...input, marginTop: 0, width: "auto", minWidth: 220 }} value={sh.bearer_business_id}
            disabled={!view.can_edit} onChange={(e) => setShare(i, { bearer_business_id: e.target.value })} aria-label="Business">
            {bearerOptions.map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}
          </select>
          <input type="number" min="0" max="100" step="0.5" style={{ ...num, marginTop: 0, width: 96 }}
            value={sh.share_pct} disabled={!view.can_edit} onChange={(e) => setShare(i, { share_pct: e.target.value })}
            aria-label="Share percent" />
          <span style={meta}>%</span>
          {view.can_edit && (
            <button type="button" onClick={() => { setShares(shares.filter((_, j) => j !== i)); setSaved(false); }}
              aria-label="Remove share" style={{ border: "none", background: "transparent", cursor: "pointer", color: T.muted, fontSize: 16 }}>✕</button>
          )}
        </div>
      ))}
      <div style={{ display: "flex", alignItems: "center", gap: 12, marginTop: 8, flexWrap: "wrap" }}>
        {view.can_edit && bearerOptions.length > 0 && (
          <SBtn small onClick={() => { setShares([...shares, { bearer_business_id: bearerOptions[0].id, share_pct: 0 }]); setSaved(false); }}>
            Add a share
          </SBtn>
        )}
        <span style={{ ...meta, color: shareTotal > 100 ? T.poppyText : T.muted }}>
          {shares.length ? `${shareTotal}% borne elsewhere · ${Math.max(0, 100 - shareTotal)}% by ${bizName}` : `All of it borne by ${bizName}`}
        </span>
      </div>

      {err && <div style={errText}>{err}</div>}
      {view.can_edit && (
        <div style={{ display: "flex", alignItems: "center", gap: 8, marginTop: 16 }}>
          <SBtn kind="primary" disabled={busy} onClick={save}>{busy ? "Saving…" : "Save spend mapping"}</SBtn>
          {saved && <span style={savedText}>Saved. The report reads it on its next load.</span>}
        </div>
      )}

      <div style={{ marginTop: 24, paddingTop: 16, borderTop: `1px solid ${T.line}` }}>
        <div style={{ display: "flex", alignItems: "baseline", gap: 8, flexWrap: "wrap" }}>
          <span style={{ fontFamily: FB, fontSize: 13, fontWeight: 600, color: T.ink }}>What the saved rules catch</span>
          <span style={meta}>{view.preview.lines} line{view.preview.lines === 1 ? "" : "s"} · {money(view.preview.gross)} gross</span>
        </div>
        {view.preview.months.length > 0 ? (
          <table style={{ borderCollapse: "collapse", marginTop: 8, fontFamily: FB, fontSize: 13 }}>
            <thead>
              <tr>{["Month", "Gross", `Net of ${view.share_pct}%`].map((h, i) => (
                <th key={h} style={{ fontSize: 12, fontWeight: 600, color: T.muted, padding: "4px 16px 4px 0", textAlign: i ? "right" : "left" }}>{h}</th>))}</tr>
            </thead>
            <tbody>
              {view.preview.months.map((m) => (
                <tr key={m.month} style={{ borderTop: `1px solid ${T.line}` }}>
                  <td style={{ padding: "6px 16px 6px 0", color: T.slate }}>{monthLabel(m.month)}</td>
                  <td style={{ padding: "6px 16px 6px 0", textAlign: "right", fontFamily: FM, color: T.ink, fontVariantNumeric: "tabular-nums" }}>{money(m.gross)}</td>
                  <td style={{ padding: "6px 0", textAlign: "right", fontFamily: FM, color: T.ink, fontVariantNumeric: "tabular-nums" }}>{money(m.net)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        ) : (
          <div style={{ fontFamily: FB, fontSize: 13, color: T.muted, marginTop: 8 }}>
            {view.rules.length ? "No QuickBooks lines match these rules yet." : "Nothing, because there are no rules."}
          </div>
        )}
        {view.lines_matching_several_rules > 0 && (
          <div style={{ ...meta, marginTop: 8 }}>{view.lines_matching_several_rules} line{view.lines_matching_several_rules === 1 ? " matches" : "s match"} more than one rule and {view.lines_matching_several_rules === 1 ? "is" : "are"} counted once.</div>
        )}
      </div>
    </Shell>
  );
}

/* ── the page ───────────────────────────────────────────────────────────────────────────── */

const TABS = [["group", "Group"], ["sources", "Follow Up Boss sources"], ["spend", "QuickBooks spend"], ["digest", "Weekly digest"]];

export default function LeadSourceSettings() {
  const [params, setParams] = useSearchParams();
  const [businesses, setBusinesses] = useState(null);
  const [data, setData] = useState(null);
  const [err, setErr] = useState(null);
  const [creating, setCreating] = useState(false);
  const brokerages = useMemo(() => (businesses || []).filter((b) => b.kind === "real_estate"), [businesses]);
  const bizKey = params.get("business") || brokerages[0]?.key;
  const selected = params.get("group");

  useEffect(() => {
    if (!API_BASE) return;
    getJSON("/businesses").then(setBusinesses).catch((e) => setErr(errOf(e, "Couldn't load the businesses.")));
  }, []);

  const load = useCallback((keep) => {
    if (!bizKey) return;
    getJSON(`/businesses/${bizKey}/lead-sources?include_inactive=true`)
      .then((d) => {
        setData(d);
        const want = keep || selected;
        if (!want || !d.groups.some((g) => g.key === want)) {
          const first = d.groups[0]?.key;
          setParams((p) => { const n = new URLSearchParams(p); if (first) n.set("group", first); else n.delete("group"); return n; }, { replace: true });
        }
      })
      .catch((e) => setErr(errOf(e, "Couldn't load the lead sources.")));
  }, [bizKey]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { load(); }, [load]);

  const select = (key) => { setCreating(false); setParams((p) => { const n = new URLSearchParams(p); n.set("group", key); n.delete("tab"); return n; }); };
  const tab = TABS.some(([k]) => k === params.get("tab")) ? params.get("tab") : "group";
  const setTab = (k) => setParams((p) => { const n = new URLSearchParams(p); if (k === "group") n.delete("tab"); else n.set("tab", k); return n; }, { replace: true });

  if (!API_BASE) {
    return <Card title="Lead sources" hint="Lead sources are set on the live app, against your own Follow Up Boss and QuickBooks data." />;
  }
  if (err && !data) return <Card><div style={{ fontFamily: FB, fontSize: 13, color: T.poppyText }}>{err}</div></Card>;
  if (businesses && !brokerages.length) {
    return <Card title="Lead sources" hint="Lead-source reports run on a brokerage, and this workspace has none. Add one under Businesses first." />;
  }
  if (!data) return <Card><div style={{ fontFamily: FB, fontSize: 13, color: T.muted }}>Loading…</div></Card>;

  const group = data.groups.find((g) => g.key === selected);
  const biz = brokerages.find((b) => b.key === bizKey) || data.business;

  return (
    <>
      {brokerages.length > 1 && (
        <div style={{ display: "flex", gap: 8, alignItems: "center", marginBottom: 16 }}>
          <span style={{ fontFamily: FB, fontSize: 12, fontWeight: 600, color: T.slate }}>Brokerage</span>
          <select style={{ ...input, marginTop: 0, width: "auto" }} value={bizKey}
            onChange={(e) => setParams({ business: e.target.value })}>
            {brokerages.map((b) => <option key={b.key} value={b.key}>{b.name}</option>)}
          </select>
        </div>
      )}
      <GroupList groups={data.groups} selected={creating ? null : selected} onSelect={select}
        onAdd={() => setCreating(true)} canEdit={data.can_edit} />
      {creating && (
        <GroupEditor bizKey={bizKey} group={null} creating onCancel={() => setCreating(false)}
          onSaved={(key) => { setCreating(false); load(key); select(key); }} onDeleted={() => {}} />
      )}
      {!creating && group && (
        <Card>
          <div style={{ display: "flex", alignItems: "center", gap: 12, marginBottom: 12, flexWrap: "wrap" }}>
            <div style={h2}>{group.display_name}</div>
            <span style={meta}>{group.key}</span>
          </div>
          <SubTabs tabs={TABS.map(([k, l]) => ({ k, label: l }))} active={tab} onChange={setTab} />
          {tab === "group" && (
            <GroupEditor bare bizKey={bizKey} group={group} creating={false} onSaved={(key) => load(key)}
              onDeleted={() => { setParams({ business: bizKey }); load(); }} />
          )}
          {tab === "sources" && <FubSourcesCard bare bizKey={bizKey} group={group} bizName={biz.name} onChanged={(key) => load(key)} />}
          {tab === "spend" && <SpendCard bare bizKey={bizKey} group={group} bizName={biz.name} />}
          {tab === "digest" && <DigestCard bare bizKey={bizKey} group={group} />}
        </Card>
      )}
      {data.can_edit && <TrackingTagsCard />}
    </>
  );
}
