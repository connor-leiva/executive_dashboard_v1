/* Step 3's What if (build guide §6.3): three sliders tried on the plan picked. Nothing is saved until "Keep these
   numbers": each movement asks the server for a preview (POST /cleanup/plan/preview, which writes nothing) and the
   page prints what comes back. Anyone who reads the plan may try; only an owner or admin keeps (D16). */
import { useEffect, useRef, useState } from "react";
import { F, L, alpha, money, reasonOf } from "../kit.jsx";
import { previewPlan } from "../useCleanup.js";
import { num } from "./format.js";
import { Btn, Range, StatePill } from "./controls.jsx";
import { Icon } from "./icons.jsx";
import { changes, fresh, lastMembers, planOf, ranges, result } from "./whatif.js";

const FMT = { money, num };

/* The trial and its preview. One request at a time: a movement made while one is out waits for it, and only the
   newest waits. The last preview stays on screen while the next loads. */
export function useWhatIf({ p, pick }) {
  const [wi, setWi] = useState(null);                      // null: closed. { price, renew, end }
  const [view, setView] = useState(null);                  // the previewed plan payload
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  const flight = useRef(false), queued = useRef(null), timer = useRef(null), gen = useRef(0), co = useRef(p.company);
  co.current = p.company;

  const run = async (list) => {
    flight.current = true;
    setBusy(true);
    const g = gen.current;
    try {
      const res = await previewPlan(co.current, list);
      if (g === gen.current) { setView(res); setError(null); }
    } catch (e) {
      // refused: the server's sentence, in the panel. The last preview stays.
      if (g === gen.current) setError(reasonOf(e));
    } finally {
      flight.current = false;
      const next = queued.current;
      queued.current = null;
      if (next) run(next); else setBusy(false);
    }
  };

  const list = changes(p, pick, wi);
  const key = JSON.stringify(list);
  useEffect(() => {
    clearTimeout(timer.current);
    if (!list.length) {
      // closed, or put back: whatever is still out is no longer wanted
      gen.current += 1;
      queued.current = null;
      setView(null);
      setError(null);
      return undefined;
    }
    timer.current = setTimeout(() => { if (flight.current) queued.current = list; else run(list); }, 150);
    return () => clearTimeout(timer.current);
  }, [key]);                                               // eslint-disable-line react-hooks/exhaustive-deps

  // another plan picked while it is open: "Members by the end" is that plan's
  useEffect(() => { setWi((w) => (w ? { ...w, end: lastMembers(planOf(p, pick)) } : w)); }, [pick]);   // eslint-disable-line react-hooks/exhaustive-deps

  return {
    open: !!wi, wi, list, differs: list.length > 0, view: list.length ? view : null, error, busy,
    start: () => setWi(fresh(p, pick)),
    close: () => setWi(null),
    reset: () => setWi(fresh(p, pick)),
    set: (patch) => setWi((w) => (w ? { ...w, ...patch } : w)),
  };
}

function Slider({ id, label, value, said, range, onChange }) {
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 2 }}>
      <label htmlFor={id} style={{ display: "flex", justifyContent: "space-between", gap: 8, color: L.body }}>
        {label}
        <strong style={{ fontFamily: F.num, fontSize: 14, color: L.deep, fontVariantNumeric: "tabular-nums" }}>{said}</strong>
      </label>
      <Range id={id} value={value} min={range.min} max={range.max} step={range.step} onChange={onChange} label={label} />
    </div>
  );
}

export default function WhatIf({ p, w, pick, can, onKeep }) {
  const wi = w.wi;
  if (!wi) return null;
  const owner = p.owner;
  const saved = planOf(p, pick);
  const now = w.view || p;                                 // until the first preview lands, the plan as saved
  const tried = planOf(now, pick);
  const r = ranges(p, pick);
  const results = [
    [`${owner}’s share`, result(saved.totals.take, tried.totals.take, FMT, "money")],
    ["New members to sign", result(saved.totals.new, tried.totals.new, FMT, "about")],
    ["Members it takes to hit the target", result(p.floor.members_needed, now.floor.members_needed, FMT, "count")],
  ];
  const grid = { display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(min(220px, 100%), 1fr))" };
  return (
    <div id="pl-whatif" style={{ border: `1px solid ${L.flagEdge}`, background: L.flagBg, borderRadius: 12,
                                 padding: "14px 16px", display: "flex", flexDirection: "column", gap: 12 }}>
      <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap", color: L.flagDeep }}>
        <Icon name="sliders" />
        <strong style={{ color: L.deep }}>Trying it out on the {saved.label} plan.</strong>
        <span>Nothing is saved until you keep it.</span>
        <span style={{ flex: 1 }} />
        <Btn quiet icon="close" height={30} onClick={w.close}>Close</Btn>
      </div>
      <div style={{ ...grid, gap: "14px 28px" }}>
        <Slider id="wi-price" label="What a member pays a year" value={wi.price} said={money(wi.price)} range={r.price}
                onChange={(v) => w.set({ price: v })} />
        <Slider id="wi-renew" label="Members who renew" value={wi.renew} said={`${num(wi.renew)}%`} range={r.renew}
                onChange={(v) => w.set({ renew: v })} />
        <Slider id="wi-end" label="Members by the end" value={wi.end} said={`${num(wi.end)} members`} range={r.end}
                onChange={(v) => w.set({ end: v })} />
      </div>
      {w.error ? (
        <div role="alert" style={{ display: "flex", alignItems: "center", gap: 8, color: L.flagDeep }}>
          <Icon name="info" style={{ flex: "none" }} /><span><strong>That can&rsquo;t be tried.</strong> {w.error}</span>
        </div>) : null}
      <div aria-live="polite" style={{ ...grid, gap: "10px 28px", borderTop: `1px solid ${alpha(L.flagEdge, 0.55)}`,
                                       paddingTop: 12 }}>
        {results.map(([label, x]) => (
          <div key={label} style={{ display: "flex", flexDirection: "column", gap: 1 }}>
            <span style={{ fontSize: 12, color: L.flagDeep }}>{label}</span>
            <span style={{ fontFamily: F.num, fontSize: 19, color: L.deep, fontVariantNumeric: "tabular-nums" }}>{x.now}</span>
            <span style={{ fontSize: 12.5, color: x.same ? L.flagDeep : L.body }}>{x.sub}</span>
          </div>))}
      </div>
      <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
        {can ? <Btn primary icon="check" disabled={!w.differs || !!w.error} onClick={onKeep}>Keep these numbers</Btn> : null}
        <Btn icon="undo" disabled={!w.differs} onClick={w.reset}>Put them back</Btn>
        {can ? null : <span style={{ color: L.flagDeep }}>Only an owner or admin can keep these numbers.</span>}
        <span style={{ flex: 1 }} />
        <StatePill x={tried} style={tried.meets ? null : { background: L.paper }} />
      </div>
    </div>
  );
}
