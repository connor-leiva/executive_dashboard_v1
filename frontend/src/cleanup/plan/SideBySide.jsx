/* Step 3, Side by side (build guide §6.3): the three plans' totals turned on their side, one column a plan. Under each
   Goal and Stretch figure, how far it is from Floor's: a comparison of two server figures shown together. */
import { F, L, money } from "../kit.jsx";
import { PLAN_COLOR, PLAN_TINT, num } from "./format.js";
import { vsFloor } from "./chart.js";
import { StatePill } from "./controls.jsx";

const COLS = "minmax(180px, 1fr) repeat(3, minmax(140px, 1fr))";
const FMT = { money, num };

export default function SideBySide({ p }) {
  const plans = p.plans;
  const floor = plans[0];
  // label, the figure, how it reads, money or a count, the band
  const rows = [
    ["Members at the end", (x) => x.end_members, num, false],
    ["New members to sign", (x) => x.totals.new, (v) => `about ${num(v)}`, false],
    ["Revenue", (x) => x.totals.revenue, money, true],
    ["Costs", (x) => x.totals.costs, money, true],
    ["Profit", (x) => x.totals.profit, money, true],
    [`${p.owner}’s share`, (x) => x.totals.take, money, true, true],
  ];
  return (
    <div style={{ border: `1px solid ${L.ruleInner}`, borderRadius: 12, overflowX: "auto" }}>
      <div role="table" aria-label={`The three plans side by side, ${p.period.label}`} style={{ minWidth: 640 }}>
        <div role="row" style={{ display: "grid", gridTemplateColumns: COLS, background: L.colHead,
                                 borderBottom: `1px solid ${L.ruleHeader}`, borderRadius: "12px 12px 0 0" }}>
          <div role="columnheader" style={{ padding: "10px 14px", fontSize: 12, color: L.bodyDim }}>{p.period.label}</div>
          {plans.map((x) => (
            <div key={x.key} role="columnheader" style={{ padding: "10px 14px", display: "flex", alignItems: "center",
              justifyContent: "flex-end", gap: 8, fontFamily: F.num, fontSize: 14, fontWeight: 600, color: L.deep,
              background: PLAN_TINT[x.key] }}>
              <span aria-hidden="true" style={{ width: 10, height: 10, borderRadius: "50%", background: PLAN_COLOR[x.key] }} />
              {x.label}</div>))}
        </div>
        {rows.map(([label, get, fmt, isMoney, band]) => (
          <div key={label} role="row" style={{ display: "grid", gridTemplateColumns: COLS,
            borderBottom: `1px solid ${L.ruleGroup}`, background: band ? L.totalBand : L.paper }}>
            <div role="rowheader" style={{ padding: "10px 14px", alignSelf: "center", color: L.deep,
                                           fontWeight: band ? 600 : 400 }}>{label}</div>
            {plans.map((x) => {
              const sub = vsFloor(get(x), get(floor), x.key === floor.key, FMT, isMoney);
              return (
                <div key={x.key} role="cell" style={{ padding: "8px 14px", textAlign: "right" }}>
                  <div style={{ fontFamily: F.num, fontVariantNumeric: "tabular-nums", color: L.deep,
                                fontWeight: band ? 600 : 400, fontSize: band ? 17 : 14 }}>{fmt(get(x))}</div>
                  <div style={{ fontSize: 12, color: sub.quiet ? L.bodyDim : L.body }}>{sub.text}</div>
                </div>);
            })}
          </div>))}
        <div role="row" style={{ display: "grid", gridTemplateColumns: COLS }}>
          <div role="rowheader" style={{ padding: "12px 14px", color: L.deep, fontWeight: 600 }}>
            Against the {money(floor.totals.target)} target</div>
          {plans.map((x) => (
            <div key={x.key} role="cell" style={{ padding: "11px 14px", display: "flex", justifyContent: "flex-end" }}>
              <StatePill x={x} /></div>))}
        </div>
      </div>
    </div>
  );
}
