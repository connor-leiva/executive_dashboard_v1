/* Step: one plan, line by line. */
import { Bar, Button, Chip, Controls, EYEBROW, F, L, Loss, NUM, Note, NumberField, Panel, Pill, SaveLine, Seg, Sheet,
         change, dayLabel, inputStyle, keyLabel, money, reasonOf, shortOf } from "../kit.jsx";
import { useState } from "react";
import { NextLink, PlanChip, PlanStep, Segs } from "./controls.jsx";
import { BUCKET, PLAN_COLOR, UNIT, cell, dec1, head, num, pct, row, stampOf } from "./format.js";

export default function ByLine({ p, pick, setPick }) {
  const [grain, setGrain] = useState("month");
  const x = p.plans.find((y) => y.key === pick) || p.plans[0];
  const g = x.grains[grain];
  const rows = g.rows;
  const bucket = Object.fromEntries(p.lines.map((l) => [l.line, l.bucket]));
  const total = (arr) => arr.reduce((a, v) => a + (Number(v) || 0), 0);
  const line = (label, vals, opts = {}) => ({ label, vals, ...opts });
  const sum = (f) => rows.map((r) => r[f]);
  const body = [
    line("Members, at the end", sum("members"), { fmt: num, end: true }),
    line("New members to sign", sum("new"), { fmt: dec1 }),
    line("Members who leave", sum("leaving"), { fmt: dec1, dim: true }),
    { band: "Revenue" },
    ...x.rev_lines.map((l) => line(l, g.lines[l], { note: l === p.dues_line ? "members × price" : BUCKET[bucket[l]] })),
    line("Total revenue", sum("revenue"), { strong: true }),
    { band: "Costs" },
    ...x.cost_lines.map((l) => line(l, g.lines[l], { note: bucket[l] ? BUCKET[bucket[l]] : "as we grow, one-time" })),
    line("Total costs", sum("costs"), { strong: true }),
    { band: "The bottom line" },
    line("Profit", sum("profit"), { strong: true, loss: true }),
    line(`${p.owner}'s share (${pct(p.settings.owner_share.value)})`, sum("take"), { strong: true }),
    line("Target", sum("target"), { dim: true }),
    line("Over or short", rows.map((r) => r.take - r.target), { diff: true }),
  ];
  const fmt = (r, v) => (r.fmt ? r.fmt(v) : r.diff ? change(v) : money(v));
  return (
    <PlanStep n={4} dot={PLAN_COLOR[x.key]} title={`The ${x.label} plan, line by line`}
              hint="Every month of the plan, in dollars. Close a group or a quarter to see just its total. Click any number to see how it was worked out."
              right={<div role="group" aria-label="Which plan to show" style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                {p.plans.map((y) => <PlanChip key={y.key} big plan={y.key} label={y.label} on={y.key === x.key}
                                              onClick={() => setPick(y.key)} />)}</div>}>
      <div style={{ display: "flex", alignItems: "center", gap: 10, flexWrap: "wrap" }}>
        <span style={{ color: L.bodyDim }}>Show</span>
        <Segs label="How much of the table to show" value={grain} onChange={setGrain}
              options={[["Months", "month"], ["Quarters", "quarter"], ["Year", "year"]]} />
      </div>
      <div style={{ overflowX: "auto", border: `1px solid ${L.ruleInner}`, borderRadius: 10 }}>
        <table style={{ borderCollapse: "collapse", width: "100%", minWidth: Math.max(700, 260 + rows.length * 96),
                        fontFamily: F.body, fontSize: 13 }}>
          <thead><tr>
            <th style={{ ...head(0, 0), position: "sticky", left: 0, zIndex: 1 }}>&nbsp;</th>
            {rows.map((r) => <th key={r.key} style={head(1, -1)}>{r.label}</th>)}
            <th style={head(1, -1)}>{grain === "month" && rows.length === 12 ? "The year" : "Total"}</th>
          </tr></thead>
          <tbody>{body.map((r, i) => (r.band ? (
            <tr key={`b${i}`}><td colSpan={rows.length + 2} style={{ ...cell, ...EYEBROW, background: L.totalBand,
                                                                     color: L.bodyDim, padding: "6px 12px" }}>{r.band}</td></tr>
          ) : (
            <tr key={r.label} style={{ background: r.strong ? L.totalBand : L.paper }}>
              <td style={{ ...cell, position: "sticky", left: 0, background: r.strong ? L.totalBand : L.paper,
                           color: r.dim ? L.bodyDim : L.deep, fontWeight: r.strong ? 700 : 500, whiteSpace: "nowrap" }}>
                {r.label}{r.note ? <span style={{ fontWeight: 400, color: L.bodyDim, fontSize: 12 }}> · {r.note}</span> : null}</td>
              {r.vals.map((v, j) => (
                <td key={j} style={{ ...cell, ...NUM, color: r.diff ? (v < -0.5 ? L.loss : L.accentInk) : r.dim ? L.bodyDim
                  : Math.abs(v) < 0.5 ? L.ghost : L.deep, fontWeight: r.strong ? 700 : 400 }}>{fmt(r, v)}</td>))}
              <td style={{ ...cell, ...NUM, fontWeight: 700, color: r.diff ? (total(r.vals) < -0.5 ? L.loss : L.accentInk) : L.deep }}>
                {r.end ? num(r.vals[r.vals.length - 1]) : fmt(r, total(r.vals))}</td>
            </tr>)))}</tbody>
        </table>
      </div>
      <NextLink to={5}>Next: what the plan assumes</NextLink>
    </PlanStep>
  );
}
