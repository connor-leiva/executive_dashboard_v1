/* Books Cleanup · Plan -- the step strip: the rail's three blocks in one row, for a laptop, where the rail would cost
   the table its twelve months (build guide §4.1, §5.2, D21). Drawn in place of the rail, never beside it: the switch
   is the container query in controls.jsx PLAN_CSS. */
import { F, L, money } from "../kit.jsx";
import { Btn, PlanChip, StatePill } from "./controls.jsx";
import { Icon } from "./icons.jsx";
import { StepBadge } from "./Rail.jsx";

export default function StepStrip({ rail, plans }) {
  const x = rail.plan, sv = rail.save;
  return (
    <div className="pl-strip" style={{ position: "sticky", top: 0, zIndex: 5, alignItems: "center", gap: "8px 16px",
      flexWrap: "wrap", padding: "8px 18px", background: L.card, borderBottom: `1px solid ${L.ruleInner}` }}>
      <nav aria-label="Steps of the plan" style={{ display: "flex", alignItems: "center", gap: 4, flexWrap: "wrap" }}>
        {rail.steps.map((st) => (
          <a key={st.n} href={st.href} onClick={(e) => { e.preventDefault(); st.go(); }} title={st.name}
             aria-label={`Step ${st.n}: ${st.name}`} aria-current={st.current ? "step" : undefined}
             style={{ display: "inline-flex", alignItems: "center", gap: 7, height: 32, padding: "0 3px",
                      borderRadius: 999, textDecoration: "none",
                      border: `1px solid ${st.current ? L.cardEdge : "transparent"}`,
                      background: st.current ? L.paper : "transparent" }}>
            <StepBadge n={st.n} on={st.current} />
            {st.current ? <span className="pl-step-name" style={{ paddingRight: 8, fontWeight: 600, color: L.deep,
                                                                  whiteSpace: "nowrap" }}>{st.name}</span> : null}
          </a>))}
      </nav>
      <span style={{ flex: 1 }} />
      <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
        {plans.map((y) => <PlanChip key={y.key} plan={y.key} label={y.label} on={y.key === x.key}
                                    onClick={() => rail.setPick(y.key)} />)}
        <span style={{ fontSize: 12, color: L.body }}>{rail.owner}&rsquo;s share</span>
        <strong style={{ fontFamily: F.num, fontSize: 17, fontWeight: 600, color: L.deep,
                         fontVariantNumeric: "tabular-nums" }}>{money(x.totals.take)}</strong>
        <StatePill x={x} />
      </div>
      <div role="status" title={sv.moved ? `${sv.said}. ${sv.moved}` : sv.said}
           style={{ display: "flex", alignItems: "center", gap: 6, fontWeight: 600,
                    color: sv.error ? L.flagDeep : L.accentInk }}>
        <Icon name={sv.error ? "info" : "check"} />{sv.word}
        {sv.canUndo ? <Btn onClick={sv.undo} height={28} style={{ padding: "0 10px", fontSize: 12 }}>Undo</Btn> : null}
      </div>
    </div>
  );
}
