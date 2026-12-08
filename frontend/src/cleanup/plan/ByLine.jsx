/* Step: one plan, line by line. */
import { Bar, Button, Chip, Controls, EYEBROW, F, L, Loss, NUM, Note, NumberField, Panel, Pill, SaveLine, Seg, Sheet,
         change, dayLabel, inputStyle, keyLabel, money, reasonOf, shortOf } from "../kit.jsx";
import { BUCKET, PLAN_COLOR, UNIT, cell, dec1, head, num, pct, row, stampOf } from "./format.js";

export default function ByLine({ p, grain, pick, setPick }) {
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
    <Sheet title={`The ${x.label.toLowerCase()} plan, line by line`} right={
      <span style={{ display: "inline-flex", gap: 6 }}>{p.plans.map((y) => (
        <Chip key={y.key} on={y.key === x.key} onClick={() => setPick(y.key)}>{y.label}</Chip>))}</span>}>
      <div style={{ overflowX: "auto" }}>
        <table style={{ borderCollapse: "collapse", width: "100%", minWidth: Math.max(700, 260 + rows.length * 96),
                        fontFamily: F.body, fontSize: 13 }}>
          <thead><tr>
            <th style={{ ...head(0, 0), position: "sticky", left: 0, zIndex: 1 }}>&nbsp;</th>
            {rows.map((r) => <th key={r.key} style={head(1, -1)}>{r.label}</th>)}
            <th style={head(1, -1)}>{grain === "month" && rows.length === 12 ? "The year" : "Total"}</th>
          </tr></thead>
          <tbody>{body.map((r, i) => (r.band ? (
            <tr key={`b${i}`}><td colSpan={rows.length + 2} style={{ ...cell, ...EYEBROW, background: L.totalBand,
                                                                     color: L.muted, padding: "6px 12px" }}>{r.band}</td></tr>
          ) : (
            <tr key={r.label} style={{ background: r.strong ? L.totalBand : L.paper }}>
              <td style={{ ...cell, position: "sticky", left: 0, background: r.strong ? L.totalBand : L.paper,
                           color: r.dim ? L.muted : L.deep, fontWeight: r.strong ? 700 : 500, whiteSpace: "nowrap" }}>
                {r.label}{r.note ? <span style={{ fontWeight: 400, color: L.ghost, fontSize: 12 }}> · {r.note}</span> : null}</td>
              {r.vals.map((v, j) => (
                <td key={j} style={{ ...cell, ...NUM, color: r.diff ? (v < -0.5 ? L.loss : L.accentInk) : r.dim ? L.muted
                  : Math.abs(v) < 0.5 ? L.ghost : L.deep, fontWeight: r.strong ? 700 : 400 }}>{fmt(r, v)}</td>))}
              <td style={{ ...cell, ...NUM, fontWeight: 700, color: r.diff ? (total(r.vals) < -0.5 ? L.loss : L.accentInk) : L.deep }}>
                {r.end ? num(r.vals[r.vals.length - 1]) : fmt(r, total(r.vals))}</td>
            </tr>)))}</tbody>
        </table>
      </div>
    </Sheet>
  );
}
