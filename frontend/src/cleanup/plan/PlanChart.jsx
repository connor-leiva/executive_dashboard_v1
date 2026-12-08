/* Step 3's chart (build guide §6.3): the three plans month by month, as members or as the owner's share added up.
   The lines are one stretched svg; the grid, labels, dots and tooltip are HTML placed by percent, so each milestone
   dot is a real button: drag it, or focus it and use the arrow keys. Every figure is the server's
   (`grains.month.rows[].members`, `take_to_date`, `totals.target`); chart.js only places them. */
import { useEffect, useRef, useState } from "react";
import { F, L, alpha, keyLabel, money } from "../kit.jsx";
import { PLAN_COLOR, num, shortMoney } from "./format.js";
import { PLOT_H, fromPointer, nudge, place, preview, sameDot, scale, spread, xOf, yOf } from "./chart.js";
import { Handle } from "./controls.jsx";
import { Icon } from "./icons.jsx";

const NUMS = { fontFamily: F.num, fontVariantNumeric: "tabular-nums" };
const GRID = { display: "grid", gridTemplateColumns: "46px minmax(0, 1fr) 128px", columnGap: 8, paddingTop: 6 };

/* `saved` is the plan as saved while `p` is a What if preview: its lines are drawn dashed behind the previewed ones.
   `still` hides the dots (a trial is open, so nothing on the chart can be moved). */
export default function PlanChart({ p, can, pick, setPick, measure, onMove, saved, still }) {
  const share = measure === "share";
  const [hover, setHover] = useState(null);
  // a dot being moved: { key, j, m, from, mode: "drag" | "keys" | "sent", scale? }. Nothing is saved until it lands.
  const [held, setHeld] = useState(null);
  const plot = useRef(null), timer = useRef(null), live = useRef(null);
  live.current = held;
  // the payload after a save: the saved line is now where the dot was left
  useEffect(() => { setHeld((d) => (d && d.mode === "sent" ? null : d)); }, [p]);
  useEffect(() => () => clearTimeout(timer.current), []);

  const plans = p.plans;
  const rows = plans[0]?.grains.month.rows || [];
  const n = rows.length;
  if (!n) return null;
  const owner = p.owner;
  const months = rows.map((r) => r.key);
  const period = p.period, today = p.today;
  const vals = Object.fromEntries(plans.map((x) => [x.key,
    x.grains.month.rows.map((r) => (share ? r.take_to_date : r.members))]));
  const target = plans[0].totals.target;
  const dragging = held && held.mode === "drag";
  const was = saved ? Object.fromEntries(saved.plans.map((x) => [x.key,
    x.grains.month.rows.map((r) => (share ? r.take_to_date : r.members))])) : null;
  const all = plans.flatMap((x) => vals[x.key].concat(was && was[x.key] && was[x.key].length === n ? was[x.key] : []));
  if (held && !share) all.push(held.m.members);
  const sc = (dragging && held.scale) || scale(all, { share, target });
  const X = (i) => xOf(i, n), Y = (v) => yOf(v, sc);
  const line = (pts) => pts.map(([i, v]) => `${(X(i) * 10).toFixed(1)},${Y(v).toFixed(1)}`).join(" ");
  const series = (arr) => line(arr.map((v, i) => [i, v]));
  const every = n > 24 ? 6 : n > 12 ? 3 : 1;
  const say = (v) => (share ? money(v) : num(v));

  const ends = spread(plans.map((x) => ({ key: x.key, label: x.label, v: vals[x.key][n - 1], y: Y(vals[x.key][n - 1]) })));
  const first = plans[0], lastPlan = plans[plans.length - 1];
  const band = `${series(vals[first.key])} ${vals[lastPlan.key].map((v, i) => [i, v]).reverse()
    .map(([i, v]) => `${(X(i) * 10).toFixed(1)},${Y(v).toFixed(1)}`).join(" ")}`;

  /* ── the dots ── */
  const thisMonth = String(today).slice(0, 7);
  const dots = [];
  if (!share && !still) {
    plans.forEach((x) => x.milestones.forEach((m, j) => {
      const mine = held && held.key === x.key && held.j === j;
      const at = mine ? held.m : m;
      const i = months.indexOf(at.key);
      if (i < 0 || m.key <= thisMonth) return;
      dots.push({ x, j, m, at, i, on: x.key === pick });
    }));
  }

  const send = (d) => {
    const x = plans.find((y) => y.key === d.key);
    if (!x) { setHeld(null); return; }
    setHeld({ ...d, mode: "sent" });
    Promise.resolve(onMove(d.key, x.milestones.map((m, k) => (k === d.j ? { ...m, ...d.m } : m))))
      .then((ok) => { if (ok === false) setHeld(null); });
  };
  // the arrow keys' draft: saved once, on blur or 800 ms after the last key
  const flush = () => {
    clearTimeout(timer.current);
    const d = live.current;
    if (!d || d.mode !== "keys") return;
    if (sameDot(d.m, d.from)) setHeld(null); else send(d);
  };
  const cancel = () => { clearTimeout(timer.current); setHeld(null); };

  const down = (d) => (e) => {
    if (e.button) return;
    flush();
    try { e.currentTarget.setPointerCapture(e.pointerId); } catch { /* no capture: the drag still ends on release */ }
    e.currentTarget.focus();
    setPick(d.x.key);
    setHover(null);
    setHeld({ key: d.x.key, j: d.j, m: { key: d.m.key, members: d.m.members }, from: { key: d.m.key, members: d.m.members },
              mode: "drag", scale: sc });
  };
  const drag = (e) => {
    const d = live.current;
    if (!d || d.mode !== "drag" || !plot.current) return;
    const box = plot.current.getBoundingClientRect();
    if (!box.width || !box.height) return;
    const x = plans.find((y) => y.key === d.key);
    const want = fromPointer((e.clientX - box.left) / box.width, (e.clientY - box.top) / box.height, d.scale, months);
    const next = place(x.milestones, d.j, want, period, today);
    if (!sameDot(next, d.m)) setHeld({ ...d, m: next });
  };
  const up = () => {
    const d = live.current;
    if (!d || d.mode !== "drag") return;
    if (sameDot(d.m, d.from)) setHeld(null); else send(d);      // no movement, no save
  };
  const key = (d) => (e) => {
    const cur = live.current;
    if (e.key === "Escape") { if (cur && cur.mode !== "sent") { e.preventDefault(); cancel(); } return; }
    if (!e.key.startsWith("Arrow") || (cur && cur.mode === "drag")) return;
    e.preventDefault();
    const mine = cur && cur.key === d.x.key && cur.j === d.j;
    if (cur && !mine) flush();
    const base = mine ? cur.m : { key: d.m.key, members: d.m.members };
    const next = nudge(d.x.milestones, d.j, base, e.key, period, today);
    if (sameDot(next, base)) return;
    setPick(d.x.key);
    setHeld({ key: d.x.key, j: d.j, m: next, from: mine ? cur.from : base, mode: "keys" });
    clearTimeout(timer.current);
    timer.current = setTimeout(flush, 800);
  };

  /* ── the dot held: dashed to its neighbours, and a dark tip beside it ── */
  let ghost = null, tip = null;
  if (held && !share) {
    const x = plans.find((y) => y.key === held.key);
    const i = months.indexOf(held.m.key);
    if (x && i >= 0) {
      ghost = { color: PLAN_COLOR[x.key], points: line(preview(x.milestones, held.j, held.m, months, vals[x.key][0])) };
      if (held.mode !== "sent") {
        tip = { left: `${X(i).toFixed(2)}%`, top: Y(held.m.members),
                shift: X(i) > 55 ? "translate(calc(-100% - 16px), -50%)" : "translate(16px, -50%)",
                text: `${x.label}: ${num(held.m.members)} members by ${keyLabel(held.m.key)}` };
      }
    }
  }
  const hv = hover != null && !held && hover < n ? hover : null;
  const move = (e) => {
    if (live.current) return;
    const box = e.currentTarget.getBoundingClientRect();
    if (!box.width) return;
    const i = Math.max(0, Math.min(n - 1, Math.round(((e.clientX - box.left) / box.width) * (n - 1))));
    if (i !== hover) setHover(i);
  };

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
      <div style={{ fontSize: 12, color: L.bodyDim }}>
        {share ? `${owner}’s share, added up month by month` : "Members at the end of each month"}</div>
      <div style={GRID}>
        <div aria-hidden="true" style={{ position: "relative", height: PLOT_H }}>
          {sc.ticks.map((v) => (
            <span key={v} style={{ position: "absolute", right: 0, top: Y(v), transform: "translateY(-50%)", ...NUMS,
              fontSize: 11.5, color: L.bodyDim }}>{share ? shortMoney(v) : num(v)}</span>))}
        </div>
        <div ref={plot} data-plot="1" onMouseMove={move} onMouseLeave={() => setHover(null)}
             style={{ position: "relative", height: PLOT_H }}>
          {sc.ticks.map((v) => (
            <div key={v} style={{ position: "absolute", left: 0, right: 0, top: Y(v), height: 1,
              background: Math.abs(v) < 1e-6 ? L.outGuide : L.sectionBand }} />))}
          {share ? (
            <div data-target="1" style={{ position: "absolute", left: 0, right: 0, top: Y(target),
                                          borderTop: `2px dashed ${L.deep}` }}>
              <span style={{ position: "absolute", left: 8, bottom: 4, fontSize: 11.5, fontWeight: 600, color: L.deep,
                background: L.paper, padding: "0 5px", borderRadius: 3, whiteSpace: "nowrap" }}>Target {money(target)}</span>
            </div>) : null}
          <svg viewBox={`0 0 1000 ${PLOT_H}`} preserveAspectRatio="none" role="img"
               aria-label={`${share ? `${owner}’s share added up by month` : "Members by month"} for each plan, ${
                 p.period.label}: ${plans.map((x) => `${x.label} ends at ${say(vals[x.key][n - 1])}`).join("; ")}.`}
               style={{ position: "absolute", left: 0, top: 0, width: "100%", height: "100%", overflow: "visible" }}>
            <polygon points={band} style={{ fill: L.accent, opacity: 0.11, stroke: "none" }} />
            {was ? plans.map((x) => (was[x.key] && was[x.key].length === n ? (
              <polyline key={x.key} data-saved={x.key} points={series(was[x.key])} style={{ fill: "none",
                stroke: PLAN_COLOR[x.key], strokeWidth: 1.5, strokeDasharray: "5 4", opacity: 0.6,
                vectorEffect: "non-scaling-stroke" }} />) : null)) : null}
            {plans.map((x) => (
              <polyline key={x.key} data-line={x.key} points={series(vals[x.key])} style={{ fill: "none", stroke: PLAN_COLOR[x.key],
                strokeWidth: 2, strokeLinejoin: "round", strokeLinecap: "round", vectorEffect: "non-scaling-stroke" }} />))}
            {ghost ? <polyline data-ghost="1" points={ghost.points} style={{ fill: "none", stroke: ghost.color,
              strokeWidth: 2, strokeDasharray: "5 4", strokeLinejoin: "round", vectorEffect: "non-scaling-stroke" }} /> : null}
          </svg>
          {ends.map((e) => (
            <span key={e.key} aria-hidden="true" style={{ position: "absolute", left: "100%", top: e.y, width: 10,
              height: 10, borderRadius: "50%", border: `2px solid ${L.paper}`, transform: "translate(-50%, -50%)",
              pointerEvents: "none", background: PLAN_COLOR[e.key] }} />))}
          {hv != null ? <div aria-hidden="true" style={{ position: "absolute", top: 0, bottom: 0, width: 1,
            background: L.muted, pointerEvents: "none", left: `${X(hv).toFixed(2)}%` }} /> : null}
          {hv != null ? plans.map((x) => (
            <span key={x.key} aria-hidden="true" style={{ position: "absolute", width: 11, height: 11, borderRadius: "50%",
              border: `2px solid ${L.paper}`, transform: "translate(-50%, -50%)", pointerEvents: "none",
              background: PLAN_COLOR[x.key], left: `${X(hv).toFixed(2)}%`, top: Y(vals[x.key][hv]) }} />)) : null}
          {dots.map((d) => {
            const size = d.on ? 18 : 13;
            const at = { left: `${X(d.i).toFixed(2)}%`, top: Y(d.at.members) };
            const label = `${d.x.label} plan: ${num(d.at.members)} members by ${keyLabel(d.at.key)}.`;
            if (!can) {
              // someone who only reads sees where the milestones are, and cannot hold one
              return <span key={`${d.x.key}-${d.j}`} data-dot={d.x.key} role="img" aria-label={label} title={label}
                           style={{ position: "absolute", ...at, width: size, height: size, borderRadius: "50%",
                             border: `2px solid ${L.paper}`, transform: "translate(-50%, -50%)", zIndex: d.on ? 3 : 2,
                             background: PLAN_COLOR[d.x.key], boxShadow: `0 1px 3px ${alpha(L.deep, 0.4)}` }} />;
            }
            return <Handle key={`${d.x.key}-${d.j}`} plan={d.x.key} size={size} z={d.on ? 3 : 2} {...at}
                           label={`${label} Drag to move it, or use the arrow keys.`}
                           onPointerDown={down(d)} onPointerMove={drag} onPointerUp={up} onPointerCancel={cancel}
                           onKeyDown={key(d)} onBlur={flush} />;
          })}
          {hv != null ? (
            <div style={{ position: "absolute", top: 6, zIndex: 5, pointerEvents: "none", whiteSpace: "nowrap",
              background: L.paper, border: `1px solid ${L.ruleInner}`, borderRadius: 10, padding: "8px 10px",
              boxShadow: `0 10px 24px -14px ${alpha(L.deep, 0.55)}`, fontSize: 12, color: L.body,
              left: `${X(hv).toFixed(2)}%`, transform: X(hv) > 55 ? "translateX(calc(-100% - 14px))" : "translateX(14px)" }}>
              <div style={{ fontWeight: 600, color: L.deep, marginBottom: 4 }}>{keyLabel(months[hv])}</div>
              {plans.map((x) => (
                <div key={x.key} style={{ display: "flex", alignItems: "center", gap: 6 }}>
                  <span aria-hidden="true" style={{ width: 12, height: 3, borderRadius: 2, background: PLAN_COLOR[x.key] }} />
                  <span>{x.label}</span>
                  <span style={{ ...NUMS, color: L.deep }}>
                    {share ? `${money(vals[x.key][hv])} so far` : `${num(vals[x.key][hv])} members`}</span>
                  {share ? null : <span style={{ color: L.bodyDim }}>{owner} {money(x.grains.month.rows[hv].take)}</span>}
                </div>))}
            </div>) : null}
          {tip ? (
            <div role="status" style={{ position: "absolute", zIndex: 6, pointerEvents: "none", whiteSpace: "nowrap",
              background: L.deep, color: L.onDeep, borderRadius: 8, padding: "6px 10px", fontSize: 12.5, fontWeight: 600,
              left: tip.left, top: tip.top, transform: tip.shift }}>{tip.text}</div>) : null}
        </div>
        <div aria-hidden="true" style={{ position: "relative", height: PLOT_H }}>
          {ends.map((e) => (
            <span key={e.key} style={{ position: "absolute", left: 10, top: e.ly, transform: "translateY(-50%)",
              whiteSpace: "nowrap", fontSize: 12, color: L.body }}>
              {e.label} <strong style={{ ...NUMS, fontWeight: 600, color: L.deep }}>{share ? shortMoney(e.v) : num(e.v)}</strong>
            </span>))}
        </div>
        <div />
        <div aria-hidden="true" style={{ position: "relative", height: 24 }}>
          {rows.map((r, i) => (i % every === 0 ? (
            <span key={r.key} style={{ position: "absolute", top: 7, left: `${X(i).toFixed(2)}%`,
              transform: "translateX(-50%)", ...NUMS, fontSize: 11.5, color: L.bodyDim, whiteSpace: "nowrap" }}>
              {n > 12 ? r.label.replace(" 20", " ’") : r.label.slice(0, 3)}</span>) : null))}
        </div>
        <div />
      </div>
      {share ? (
        <div style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 12.5, color: L.body }}>
          <Icon name="info" style={{ flex: "none" }} />{owner}’s share added up month by month. A plan gets there when
          its line ends on or above the dashed target.{was ? " The thin dashed lines are the plans as saved." : ""}</div>
      ) : dots.length ? (
        <div style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 12.5, color: L.body }}>
          <Icon name={can ? "move" : "info"} style={{ flex: "none" }} />
          {can ? "Drag a dot to move a target. " : ""}Each dot is a milestone: a member count by a month. The line runs
          straight between them.</div>) : null}
    </div>
  );
}
