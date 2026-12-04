/* Books Cleanup · Plan vs actual -- the budget locked on the Plan page against what was actually earned and spent, month
   by month and line by line: the corrected books for the cleanup's months, then the company's QuickBooks (the normal
   Books tab's monthly pull). A line more than the owners' threshold over its budget is flagged, in words. A month still
   in progress is "so far", never "under". Under it, every QuickBooks account with the line it lands on, the ones
   nothing places first, so no dollar goes missing without being said (GET /cleanup/plan/track).

   Reads only: picking a line for a QuickBooks account changes where the plan counts it, never QuickBooks. */
import { useState } from "react";
import { StatePanel } from "../books/ui.jsx";
import { useCleanupPlanTrack } from "./useCleanup.js";
import { Bar, Button, Chip, EYEBROW, F, L, Loss, NUM, Note, Panel, Pill, SaveLine, Seg, Sheet, change,
         dayLabel, inputStyle, keyLabel, money, shortOf } from "./kit.jsx";
import { CF_CSS, useSaver } from "./CleanupForecast.jsx";
import { Stat } from "./CleanupPlan.jsx";

const diff = (n) => change(n).replace("no change", "$0");
const cell = { padding: "7px 12px", borderTop: `1px solid ${L.ruleLine}` };
const th = (align) => ({ ...EYEBROW, textAlign: align, padding: "9px 12px", background: L.colHead, whiteSpace: "nowrap" });

/* A status said in a word, with its colour beside it: never colour alone. For revenue, "over" is ahead (good) and
   "under" is behind (bad); for a cost it's the other way round. */
function Status({ s, side }) {
  if (!s) return <span style={{ color: L.ghost }}>—</span>;
  if (s === "on") return <Pill tone="green">On budget</Pill>;
  if (s === "open") return <Pill tone="gold">So far</Pill>;
  const rev = side === "revenue";
  const bad = rev ? s === "under" : s === "over";
  const word = rev ? (s === "over" ? "Ahead" : "Behind") : (s === "over" ? "Over" : "Under");
  return <Pill tone={bad ? "red" : "blue"}>{word}</Pill>;
}

export default function CleanupTrack({ ov, rev, onSaved, goto }) {
  const list = ov.plan_companies || [];
  const [co, setCo] = useState(list[0] || null);
  const tr = useCleanupPlanTrack(co, rev);
  const [view, setView] = useState("todate");
  const [state, save] = useSaver(onSaved);
  const t = tr.data;
  const can = !!t?.can_decide;
  const lk = t?.locked;
  return (
    <Panel>
      <Bar label="Plan vs actual" right={t ? `${t.short}${t.through ? ` · through ${keyLabel(t.through)}` : ""}` : ""}>
        {list.map((c) => <Chip key={c} dark on={c === co} onClick={list.length > 1 ? () => setCo(c) : undefined}>
          {shortOf(ov, c)}</Chip>)}
      </Bar>
      <StatePanel loading={tr.loading} error={tr.error} retry={tr.retry}>
        {t && (
          <div className="cf-page" style={{ padding: "18px 26px 26px", display: "grid", gap: 14 }}>
            {lk ? (
              <Note tone="green">Measured against <strong>{lk.label}</strong>, {keyLabel(lk.start)} – {keyLabel(lk.end)},
                locked by {lk.by} on {dayLabel(lk.at.slice(0, 10))}. A line is flagged when it&rsquo;s more than{" "}
                {t.over_pct}% and {money(t.over_min)} away from its budget.</Note>
            ) : (
              <Note tone="gold">No budget is locked yet, so this shows what was actually earned and spent over the
                plan&rsquo;s months, {keyLabel(t.plan_period.start)} – {keyLabel(t.plan_period.end)}.{" "}
                {goto ? <Button onClick={() => goto("plan")}>Lock a plan</Button> : null}</Note>
            )}
            <ToDate t={t} />
            <Months t={t} />
            <Lines t={t} view={view} setView={setView} />
            <Accounts t={t} can={can} save={save} state={state} />
          </div>
        )}
      </StatePanel>
      <style>{CF_CSS}</style>
    </Panel>
  );
}

function ToDate({ t }) {
  const d = t.to_date;
  const has = t.months_to_date > 0;
  const tile = (label, f, loss) => {
    const a = d[f].actual, b = d[f].budget;
    return <Stat label={label} value={has ? money(a) : "—"} loss={loss && has ? a : null}
                 sub={!has ? "no finished month yet" : b == null ? null
                   : `budget ${money(b)} · ${change(a - b).replace("no change", "on budget")}`} />;
  };
  return (
    <div style={{ display: "grid", gap: 6 }}>
      <div style={{ fontFamily: F.body, fontSize: 13, color: L.muted }}>
        {has ? `To date: ${t.months_to_date} finished ${t.months_to_date === 1 ? "month" : "months"}, through ${keyLabel(t.through)}.`
          : "No month of the period has finished yet."}
        {t.in_progress ? ` ${keyLabel(t.in_progress)} is still going, and shows below as "so far".` : ""}</div>
      <div className="cf-tiles4">
        {tile("Revenue", "revenue")}
        {tile("Costs", "costs")}
        {tile("Profit", "profit", true)}
        {tile(`${t.owner}'s share (${t.share}%)`, "take", true)}
      </div>
    </div>
  );
}

function Months({ t }) {
  const lk = t.locked;
  const heads = [["Month", "left"], ["From", "left"], ...(lk ? [["Members planned", "right"], ["Budget: costs", "right"]] : []),
                 ["Actual: costs", "right"], ...(lk ? [["Difference", "right"], ["", "left"]] : []),
                 ...(lk ? [["Budget: profit", "right"]] : []), ["Actual: profit", "right"]];
  return (
    <Sheet title="Month by month">
      <div style={{ overflowX: "auto" }}>
        <table style={{ borderCollapse: "collapse", width: "100%", minWidth: lk ? 980 : 560, fontFamily: F.body, fontSize: 13 }}>
          <thead><tr>{heads.map(([h, a], i) => <th key={h + i} style={th(a)}>{h}</th>)}</tr></thead>
          <tbody>{t.months.map((m) => {
            const a = m.actual, b = m.budget;
            return (
              <tr key={m.key} style={{ background: m.status === "over" ? L.lossBg : L.paper }}>
                <td style={{ ...cell, fontWeight: 600, color: L.deep }}>{m.label}</td>
                <td style={{ ...cell, color: L.muted, fontSize: 12 }}>{!a ? "Not in yet"
                  : `${m.source === "books" ? "The corrected books" : "QuickBooks"}${m.partial ? ", so far" : ""}`}
                  {m.unplaced ? <span style={{ display: "block", color: L.flagInk }}>{money(m.unplaced)} not on a line</span> : null}</td>
                {lk ? <td style={{ ...cell, ...NUM, color: L.muted }}>{b ? b.members : "—"}</td> : null}
                {lk ? <td style={{ ...cell, ...NUM }}>{b ? money(b.costs) : "—"}</td> : null}
                <td style={{ ...cell, ...NUM, color: a ? L.deep : L.ghost }}>{a ? money(a.costs) : "—"}</td>
                {lk ? <td style={{ ...cell, ...NUM, color: a && b && a.costs - b.costs > 0.5 ? L.loss : L.bodyDim }}>
                  {a && b ? diff(a.costs - b.costs) : "—"}</td> : null}
                {lk ? <td style={{ ...cell }}><Status s={m.status} side="cost" /></td> : null}
                {lk ? <td style={{ ...cell, ...NUM }}>{b ? money(b.profit) : "—"}</td> : null}
                <td style={{ ...cell, ...NUM, color: a ? L.deep : L.ghost }}>{a ? <>{money(a.profit)}<Loss v={a.profit} /></> : "—"}</td>
              </tr>);
          })}</tbody>
        </table>
      </div>
      <div style={{ padding: "8px 16px 12px", fontFamily: F.body, fontSize: 12, color: L.muted }}>
        QuickBooks months are as booked: dues there may show when they were paid rather than spread over each
        member&rsquo;s year the way the cleanup earns them, so a month&rsquo;s revenue can run ahead of or behind its budget
        on timing alone.</div>
    </Sheet>
  );
}

function Lines({ t, view, setView }) {
  const lk = t.locked;
  const [month, setMonth] = useState(null);
  const withActual = t.months.filter((m) => m.actual);
  const mi = month ? t.months.findIndex((m) => m.key === month) : -1;
  const one = view === "month" && mi >= 0;
  const pick = (ln) => (one
    ? { b: ln.budget[mi], a: ln.actual[mi], s: ln.months[mi] }
    : { b: ln.budget_to_date, a: ln.actual_to_date, s: ln.status });
  const sides = [["revenue", "Revenue"], ["cost", "Costs"]];
  if (!t.lines.length) {
    return <Sheet title="Line by line"><div style={{ padding: "12px 18px", fontFamily: F.body, fontSize: 13, color: L.muted }}>
      Nothing has been earned or spent in these months yet{lk ? ", and the budget has no lines" : ""}.</div></Sheet>;
  }
  return (
    <Sheet title="Line by line" right={
      <span style={{ display: "inline-flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
        <Seg options={[["To date", "todate"], ["One month", "month"]]} value={view}
             onChange={(v) => { setView(v); if (v === "month" && !month && withActual.length) setMonth(withActual[withActual.length - 1].key); }} />
        {view === "month" ? (
          <select value={month || ""} aria-label="Which month" onChange={(e) => setMonth(e.target.value)}
                  style={{ ...inputStyle, fontFamily: F.body, width: 130 }}>
            {t.months.map((m) => <option key={m.key} value={m.key}>{m.label}{m.actual ? "" : " (not in yet)"}</option>)}
          </select>) : null}
      </span>}>
      <div style={{ overflowX: "auto" }}>
        <table style={{ borderCollapse: "collapse", width: "100%", minWidth: 760, fontFamily: F.body, fontSize: 13 }}>
          <thead><tr>
            <th style={th("left")}>Line</th>
            {lk ? <th style={th("right")}>Budget</th> : null}
            <th style={th("right")}>Actual</th>
            {lk ? <th style={th("right")}>Difference</th> : null}
            {lk ? <th style={th("left")}></th> : null}
            {lk && !one ? <th style={th("right")}>Budget, whole period</th> : null}
            {lk && !one ? <th style={th("left")}>Each month</th> : null}
          </tr></thead>
          <tbody>{sides.map(([side, name]) => [
            <tr key={side}><td colSpan={7} style={{ ...cell, ...EYEBROW, background: L.totalBand, color: L.muted,
                                                     padding: "6px 12px" }}>{name}</td></tr>,
            ...t.lines.filter((ln) => ln.side === side).map((ln) => {
              const { b, a, s } = pick(ln);
              return (
                <tr key={side + ln.line} style={{ background: s === (side === "cost" ? "over" : "under") ? L.lossBg : L.paper }}>
                  <td style={{ ...cell, color: L.deep, fontWeight: 600 }}>{ln.line}
                    {lk && ln.budget_total === 0 ? <span style={{ fontWeight: 400, color: L.ghost, fontSize: 12 }}> · not in the budget</span> : null}</td>
                  {lk ? <td style={{ ...cell, ...NUM, color: L.bodyDim }}>{b == null ? "—" : money(b)}</td> : null}
                  <td style={{ ...cell, ...NUM, color: a == null ? L.ghost : L.deep }}>{a == null ? "—" : money(a)}</td>
                  {lk ? <td style={{ ...cell, ...NUM, color: L.bodyDim }}>{a == null || b == null ? "—" : diff(a - b)}</td> : null}
                  {lk ? <td style={{ ...cell }}><Status s={s} side={side} /></td> : null}
                  {lk && !one ? <td style={{ ...cell, ...NUM, color: L.muted }}>{money(ln.budget_total)}</td> : null}
                  {lk && !one ? (
                    <td style={{ ...cell }}>
                      <span style={{ display: "inline-flex", gap: 3 }} aria-label={`${ln.line}, month by month`}>
                        {ln.months.map((x, i) => (
                          <span key={i} title={`${t.months[i].label}: ${x ? (x === "open" ? "so far" : x) : "not in yet"}${
                            ln.actual[i] != null ? ` · actual ${money(ln.actual[i])} of ${money(ln.budget[i])}` : ""}`}
                                style={{ width: 9, height: 9, borderRadius: 3, display: "inline-block",
                                         background: !x ? L.track : x === "on" ? L.accent : x === "open" ? L.flagRing
                                           : (x === "over") === (side === "cost") ? L.loss : L.infoInk }} />))}
                      </span></td>) : null}
                </tr>);
            })])}</tbody>
        </table>
      </div>
      {lk ? <div style={{ padding: "8px 16px 12px", fontFamily: F.body, fontSize: 12, color: L.muted }}>
        Each month&rsquo;s square: green on budget, red over (behind, for revenue), blue under (ahead, for revenue), gold a
        month still going, pale not in yet. Hover one for its figures.</div> : null}
    </Sheet>
  );
}

function Accounts({ t, can, save, state }) {
  const [all, setAll] = useState(false);
  const rows = t.accounts;
  const unplaced = rows.filter((a) => a.line == null);
  const shown = all ? rows : rows.slice(0, Math.max(12, unplaced.length));
  const how = { file: "the cleanup's map", saved: "", "": "nothing places it" };
  const put = (a, v) => save([{ path: ["plan", t.company, "accounts", a.id], value: v === "" ? null : v }]);
  if (!t.quickbooks?.connected) {
    return <Note>QuickBooks isn&rsquo;t connected for {t.short}, so the months after the cleanup have no actuals yet.</Note>;
  }
  return (
    <Sheet title="QuickBooks accounts, and the line each lands on" right={<SaveLine state={state} />}>
      <div style={{ padding: "10px 18px 6px", fontFamily: F.body, fontSize: 13, color: L.body }}>
        {unplaced.length ? <>{unplaced.length} {unplaced.length === 1 ? "account isn't" : "accounts aren't"} on a line yet, so{" "}
          {unplaced.length === 1 ? "its" : "their"} money isn&rsquo;t counted against the budget. Pick a line for each, or leave
          it out (an owner&rsquo;s draw, a transfer).</> : "Every account with money on it lands on a line."}
        {" "}{t.quickbooks.business ? `${t.quickbooks.business}'s` : "The"} QuickBooks{t.quickbooks.as_of
          ? `, pulled ${dayLabel(t.quickbooks.as_of.slice(0, 10))}` : ""}. Picking a line here changes only where the plan
        counts it; QuickBooks isn&rsquo;t touched.</div>
      <div style={{ overflowX: "auto" }}>
        <table style={{ borderCollapse: "collapse", width: "100%", minWidth: 760, fontFamily: F.body, fontSize: 13 }}>
          <thead><tr>{[["Account", "left"], ["Type", "left"], ["In the period", "right"], ["Since the cleanup", "right"],
                       ["Line", "left"]].map(([h, a]) => <th key={h} style={th(a)}>{h}</th>)}</tr></thead>
          <tbody>{shown.map((a) => (
            <tr key={a.id} style={{ background: a.line == null ? L.flagBg : L.paper }}>
              <td style={{ ...cell, color: L.deep, fontWeight: 600 }}>{a.name}</td>
              <td style={{ ...cell, color: L.muted, fontSize: 12 }}>{a.type}</td>
              <td style={{ ...cell, ...NUM }}>{money(a.in_period)}</td>
              <td style={{ ...cell, ...NUM, color: L.bodyDim }}>{money(a.total)}</td>
              <td style={{ ...cell }}>
                <select value={a.line || ""} disabled={!can} aria-label={`${a.name}: which line`}
                        onChange={(e) => put(a, e.target.value)}
                        style={{ ...inputStyle, fontFamily: F.body, width: 250 }}>
                  {a.line == null ? <option value="">Pick a line…</option> : null}
                  {a.how === "saved" ? <option value="">Back to the cleanup&rsquo;s map</option> : null}
                  <option value="skip">Leave it out of the plan</option>
                  {t.line_choices.map((l) => <option key={l} value={l}>{l}</option>)}
                </select>
                <span style={{ display: "block", fontSize: 12, color: L.ghost, marginTop: 3 }}>
                  {a.how === "saved" ? "picked here" : how[a.how || ""]}</span></td>
            </tr>))}</tbody>
        </table>
      </div>
      {rows.length > shown.length || all ? (
        <div style={{ padding: "8px 16px 12px" }}><Button onClick={() => setAll((x) => !x)}>
          {all ? "Show fewer" : `Show all ${rows.length}`}</Button></div>) : null}
    </Sheet>
  );
}
