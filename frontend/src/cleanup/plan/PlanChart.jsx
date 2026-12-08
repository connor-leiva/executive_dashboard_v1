import { useState } from "react";
import { Bar, Button, Chip, Controls, EYEBROW, F, L, Loss, NUM, Note, NumberField, Panel, Pill, SaveLine, Seg, Sheet,
         change, dayLabel, inputStyle, keyLabel, money, reasonOf, shortOf } from "../kit.jsx";
import { BUCKET, PLAN_COLOR, UNIT, cell, dec1, head, num, pct, row, stampOf } from "./format.js";

/* The plans' members, month by month: one line each, labelled at its end, with a crosshair that reads every plan's
   month at once. The plans' table under it is the same figures as a table. */
export default function MembersChart({ p }) {
  const [hover, setHover] = useState(null);
  const series = p.plans.map((x) => ({ key: x.key, label: x.label, rows: x.grains.month.rows }));
  const rows = series[0].rows;
  if (!rows.length) return null;
  const W = 900, H = 230, PL = 46, PR = 116, PT = 16, PB = 30;
  const max = Math.max(1, ...series.flatMap((s) => s.rows.map((r) => r.members)));
  const step = [5, 10, 20, 25, 50, 100, 200, 250, 500, 1000].find((s) => max / s <= 5) || 2000;
  const top = Math.ceil(max / step) * step;
  const n = rows.length;
  const x = (i) => PL + (n === 1 ? (W - PL - PR) / 2 : (i * (W - PL - PR)) / (n - 1));
  const y = (v) => PT + (1 - v / top) * (H - PT - PB);
  const ticks = [];
  for (let v = 0; v <= top; v += step) ticks.push(v);
  const every = n > 24 ? 6 : n > 12 ? 3 : 1;
  // end labels, nudged apart when two plans end close together, each with a leader to its line
  const ends = series.map((s) => ({ ...s, v: s.rows[n - 1].members, y0: y(s.rows[n - 1].members) }))
    .sort((a, b) => a.y0 - b.y0);
  for (let i = 1; i < ends.length; i++) ends[i].ly = Math.max(ends[i].y0, (ends[i - 1].ly ?? ends[i - 1].y0) + 15);
  ends[0].ly = ends[0].y0;
  const move = (e) => {
    const box = e.currentTarget.getBoundingClientRect();
    const px = ((e.clientX - box.left) / box.width) * W;
    const i = Math.max(0, Math.min(n - 1, Math.round(((px - PL) / (W - PL - PR)) * (n - 1))));
    setHover(i);
  };
  const hv = hover != null ? hover : null;
  return (
    <div style={{ padding: "12px 16px 4px" }}>
      <div style={{ ...row, gap: 16, fontFamily: F.body, fontSize: 12, color: L.body, marginBottom: 4 }}>
        <span style={{ color: L.muted }}>Members, month by month</span>
        {series.map((s) => (
          <span key={s.key} style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
            <span aria-hidden="true" style={{ width: 16, height: 2, borderRadius: 2, background: PLAN_COLOR[s.key] }} />{s.label}</span>))}
      </div>
      <div style={{ position: "relative" }}>
        <svg viewBox={`0 0 ${W} ${H}`} style={{ width: "100%", height: "auto", display: "block" }} role="img"
             aria-label={`Members by month for each plan, ${p.period.label}: ${series.map((s) =>
               `${s.label} from ${s.rows[0].members} to ${s.rows[n - 1].members}`).join("; ")}.`}
             onMouseMove={move} onMouseLeave={() => setHover(null)}>
          {ticks.map((v) => (
            <g key={v}>
              <line x1={PL} x2={W - PR} y1={y(v)} y2={y(v)} stroke={L.ruleHeader} strokeWidth="1" />
              <text x={PL - 8} y={y(v) + 4} textAnchor="end" fontSize="11" fontFamily={F.num} fill={L.faint}>{num(v)}</text>
            </g>))}
          {rows.map((r, i) => (i % every === 0 || i === n - 1 ? (
            <text key={r.key} x={x(i)} y={H - 10} textAnchor="middle" fontSize="11" fontFamily={F.num} fill={L.faint}>
              {n > 12 ? r.label.replace(" 20", " ’") : r.label.slice(0, 3)}</text>) : null))}
          {hv != null ? <line x1={x(hv)} x2={x(hv)} y1={PT} y2={H - PB} stroke={L.muted} strokeWidth="1" /> : null}
          {series.map((s) => (
            <polyline key={s.key} fill="none" stroke={PLAN_COLOR[s.key]} strokeWidth="2" strokeLinejoin="round"
                      strokeLinecap="round" points={s.rows.map((r, i) => `${x(i)},${y(r.members)}`).join(" ")} />))}
          {ends.map((s) => (
            <g key={s.key}>
              <circle cx={x(n - 1)} cy={s.y0} r="4.5" fill={PLAN_COLOR[s.key]} stroke={L.paper} strokeWidth="2" />
              {Math.abs(s.ly - s.y0) > 1 ? <line x1={x(n - 1) + 6} y1={s.y0} x2={x(n - 1) + 14} y2={s.ly - 4}
                                                 stroke={L.ghost} strokeWidth="1" /> : null}
              <text x={x(n - 1) + 16} y={s.ly + 4} fontSize="12" fontFamily={F.body} fill={L.body}>
                {s.label} <tspan fontFamily={F.num} fill={L.deep}>{num(s.v)}</tspan></text>
            </g>))}
          {hv != null ? series.map((s) => (
            <circle key={s.key} cx={x(hv)} cy={y(s.rows[hv].members)} r="4.5" fill={PLAN_COLOR[s.key]} stroke={L.paper}
                    strokeWidth="2" />)) : null}
        </svg>
        {hv != null ? (
          <div role="status" style={{ position: "absolute", top: 4, left: `${(x(hv) / W) * 100}%`,
                        transform: x(hv) > W / 2 ? "translateX(calc(-100% - 12px))" : "translateX(12px)",
                        background: L.paper, border: `1px solid ${L.ruleInner}`, borderRadius: 10, padding: "8px 10px",
                        boxShadow: `0 10px 24px -16px ${L.deep}`, fontFamily: F.body, fontSize: 12, color: L.body,
                        pointerEvents: "none", whiteSpace: "nowrap", zIndex: 2 }}>
            <div style={{ fontWeight: 600, color: L.deep, marginBottom: 4 }}>{rows[hv].label}</div>
            {series.map((s) => (
              <div key={s.key} style={{ display: "flex", alignItems: "center", gap: 6 }}>
                <span aria-hidden="true" style={{ width: 12, height: 2, borderRadius: 2, background: PLAN_COLOR[s.key] }} />
                {s.label}: <span style={{ fontFamily: F.num, color: L.deep }}>{num(s.rows[hv].members)}</span> members
                <span style={{ color: L.muted }}>· {p.owner} {money(s.rows[hv].take)}</span>
              </div>))}
          </div>) : null}
      </div>
    </div>
  );
}
