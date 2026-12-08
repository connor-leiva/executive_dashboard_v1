/* Books Cleanup · Plan -- the rail beside the steps on a wide screen: the six steps, the answer for the plan picked,
   and the save state (build guide §5.2). Drawn from useRail.js, as the step strip is. */
import { F, L, alpha, money } from "../kit.jsx";
import { Btn, PlanChip, StatePill } from "./controls.jsx";
import { PLAN_COLOR } from "./format.js";
import { Icon } from "./icons.jsx";

export function StepBadge({ n, on }) {
  return <span aria-hidden="true" style={{ flex: "none", width: 24, height: 24, borderRadius: "50%", display: "flex",
    alignItems: "center", justifyContent: "center", fontFamily: F.num, fontSize: 12.5, fontWeight: 600,
    border: `1px solid ${L.deep}`, background: on ? L.deep : L.paper, color: on ? L.onDeep : L.deep }}>{n}</span>;
}

export default function Rail({ rail, plans }) {
  const x = rail.plan, sv = rail.save;
  const pctOf = x.pct_of_target;                            // the server's whole percent (§7.2)
  return (
    <nav className="pl-rail" aria-label="Steps of the plan"
         style={{ flex: "1 1 220px", minWidth: 0, flexDirection: "column", gap: 12 }}>
      <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
        <div style={{ border: `1px solid ${L.ruleInner}`, borderRadius: 13, background: L.colHead, padding: 8,
                      display: "flex", flexDirection: "column", gap: 2 }}>
          <div style={{ fontFamily: F.num, fontSize: 12, color: L.bodyDim, padding: "4px 8px 6px" }}>Six steps, top to bottom</div>
          {rail.steps.map((st) => (
            <a key={st.n} href={st.href} onClick={(e) => { e.preventDefault(); st.go(); }}
               aria-current={st.current ? "step" : undefined}
               style={{ display: "flex", gap: 10, alignItems: "flex-start", padding: 8, borderRadius: 9,
                        textDecoration: "none", border: `1px solid ${st.current ? L.cardEdge : "transparent"}`,
                        background: st.current ? L.paper : "transparent" }}>
              <StepBadge n={st.n} on={st.current} />
              <span style={{ display: "flex", flexDirection: "column", minWidth: 0, lineHeight: 1.35 }}>
                <span style={{ fontWeight: 600, color: L.deep }}>{st.name}</span>
                <span style={{ fontSize: 12, color: L.bodyDim }}>{st.sum}</span>
              </span>
            </a>))}
        </div>

        <div style={{ borderRadius: 13, background: L.deep, color: L.onDeep, padding: 14, display: "flex",
                      flexDirection: "column", gap: 9 }}>
          <div style={{ display: "flex", alignItems: "center", gap: 7, fontFamily: F.num, fontSize: 12, color: L.onDeepPct }}>
            <span aria-hidden="true" style={{ flex: "none", width: 9, height: 9, borderRadius: "50%",
                                              background: PLAN_COLOR[x.key] }} />
            {rail.owner}&rsquo;s share on the {x.label} plan</div>
          <div style={{ fontFamily: F.num, fontSize: 27, fontWeight: 600, letterSpacing: "-.02em",
                        fontVariantNumeric: "tabular-nums", lineHeight: 1.1 }}>{money(x.totals.take)}</div>
          {pctOf != null ? <>
            <div aria-hidden="true" style={{ height: 6, borderRadius: 3, background: alpha(L.paper, 0.18) }}>
              <div style={{ height: 6, borderRadius: 3, background: PLAN_COLOR[x.key],
                            width: `${Math.max(0, Math.min(100, pctOf))}%` }} /></div>
            <div style={{ fontSize: 12, color: L.onDeepPct }}>{pctOf}% of the {money(x.totals.target)} target</div>
          </> : null}
          <StatePill x={x} dark style={{ alignSelf: "flex-start" }} />
          <div style={{ display: "flex", gap: 4, flexWrap: "wrap", paddingTop: 2 }}>
            {plans.map((y) => <PlanChip key={y.key} dark plan={y.key} label={y.label} on={y.key === x.key}
                                        onClick={() => rail.setPick(y.key)} />)}
          </div>
        </div>

        <div role="status" style={{ border: `1px solid ${L.ruleInner}`, borderRadius: 13, background: L.paper, padding: 12,
                                    display: "flex", flexDirection: "column", gap: 8 }}>
          <div style={{ display: "flex", alignItems: "flex-start", gap: 7, fontWeight: 600,
                        color: sv.error ? L.flagDeep : L.accentInk }}>
            <Icon name={sv.error ? "info" : "check"} style={{ marginTop: 2 }} /><span>{sv.said}</span></div>
          {sv.moved ? <div style={{ fontSize: 12.5, color: L.body }}>{sv.moved}</div> : null}
          {sv.canUndo ? <Btn icon="undo" onClick={sv.undo} height={32} style={{ alignSelf: "flex-start" }}>Undo</Btn> : null}
          {sv.quiet ? <div style={{ fontSize: 12, color: L.bodyDim }}>Every change saves by itself and tells you what
            moved.</div> : null}
        </div>
      </div>
    </nav>
  );
}
