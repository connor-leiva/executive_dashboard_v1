/* Step 4: where each dollar of the plan's revenue goes (build guide §6.4). One bar in parts that grow by their amount:
   the cost lines in stone, the owner's share dark, the rest of the profit green. The parts, their amounts and their
   cents are the server's (`plans[].split`); widths are geometry. */
import { F, L, money } from "../kit.jsx";
import { Sub } from "./controls.jsx";
import { shortMoney } from "./format.js";

const LOOK = {
  cost: { bg: L.outFill, fg: L.deep, edge: `inset 0 0 0 1px ${L.outFillEdge}` },
  take: { bg: L.deep, fg: L.onDeep, edge: "none" },
  rest: { bg: L.restFill, fg: L.deep, edge: `inset 0 0 0 1px ${L.restEdge}` },
};

export default function DollarBar({ x, owner }) {
  const sp = x.split;
  if (!sp || !sp.parts.length) return null;
  const T = x.totals;
  const all = Math.max(T.revenue, T.costs, 1);              // the bar is the larger of revenue and costs
  const parts = sp.parts.map((g) => ({ ...g, label: g.kind === "take" ? `${owner}’s share` : g.label,
                                       w: g.amount / all * 100, ...LOOK[g.kind] }));
  const strong = { color: L.deep };
  return (
    <div style={{ padding: "14px 20px 16px", borderBottom: `1px solid ${L.ruleHeader}`, display: "flex", flexDirection: "column",
                  gap: 10 }}>
      <div style={{ display: "flex", alignItems: "baseline", gap: "6px 14px", flexWrap: "wrap" }}>
        <Sub>Where each dollar goes</Sub>
        {sp.loss
          ? <span style={{ color: L.loss, fontWeight: 600 }}>Costs are {money(sp.over)} more than revenue on this plan, so there
              is no profit to share.</span>
          : <span style={{ color: L.body }}>Of every dollar of revenue, <strong style={strong}>{sp.costs_cents}¢</strong> goes
              to costs, <strong style={strong}>{sp.take_cents}¢</strong> is {owner}&rsquo;s and{" "}
              <strong style={strong}>{sp.rest_cents}¢</strong> is the rest of the profit.</span>}
      </div>
      <div role="img" style={{ display: "flex", gap: 2, height: 46 }}
           aria-label={`How the ${x.label} plan’s revenue of ${money(T.revenue)} splits: ${
             parts.map((g) => `${g.label} ${money(g.amount)}`).join("; ")}.`}>
        {parts.map((g) => (
          <div key={g.kind + g.label} title={`${g.label}: ${money(g.amount)} (${g.cents}¢ of each dollar of revenue)`}
               style={{ flex: `${Math.max(0.3, g.w).toFixed(2)} 1 0%`, minWidth: 0, overflow: "hidden", borderRadius: 5,
                        padding: `0 ${g.w >= 6 ? 9 : 0}px`, display: "flex", flexDirection: "column", justifyContent: "center",
                        lineHeight: 1.3, background: g.bg, color: g.fg, boxShadow: g.edge }}>
            <span style={{ fontSize: 11.5, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }}>
              {g.w >= 12 ? g.label : ""}</span>
            <span style={{ fontFamily: F.num, fontSize: 13, fontWeight: 600, whiteSpace: "nowrap" }}>
              {g.w >= 6 ? shortMoney(g.amount) : ""}</span>
          </div>))}
      </div>
      <div style={{ display: "flex", flexWrap: "wrap", gap: "6px 18px", fontSize: 12.5, color: L.body }}>
        {parts.map((g) => (
          <span key={g.kind + g.label} style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
            <span aria-hidden="true" style={{ flex: "none", width: 12, height: 12, borderRadius: 3, background: g.bg,
                                              boxShadow: g.edge }} />
            {g.label}<strong style={{ fontFamily: F.num, fontWeight: 600, color: L.deep }}>{money(g.amount)}</strong>
            <span>{g.cents}¢</span></span>))}
      </div>
    </div>
  );
}
