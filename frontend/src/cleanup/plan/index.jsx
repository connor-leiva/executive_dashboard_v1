/* Books Cleanup · Plan -- what a membership company costs to run today, what it has to make, and three member plans
   (floor, goal, stretch) over a period the owners pick, with every assumption out in the open: where it starts, who
   changed it, and a way back (GET /cleanup/plan; backend/app/services/cleanup_plan.py).

   Built for the Forum from Spring and Connor's Dec 4 texts: 90 members is the floor, 120 to 150 the goal, and the
   Forum has to make Spring $1,000,000 a year before taxes as her share of the profit. Those are only where the
   settings start. Every figure is the server's; the page sends settings and re-reads. Owners and admins change
   them; anyone with the tab reads them. Nothing here changes the books, QuickBooks or anybody's record. */
import { useState } from "react";
import { StatePanel } from "../../books/ui.jsx";
import { useCleanupPlan } from "../useCleanup.js";
import { Bar, Chip, L, Panel, keyLabel, shortOf } from "../kit.jsx";
import { useSaver } from "../CleanupForecast.jsx";
import { Btn, MonthSelect, PLAN_CSS, Say } from "./controls.jsx";
import { monthRange } from "./format.js";
import { Icon } from "./icons.jsx";
import { useRail } from "./useRail.js";
import Rail from "./Rail.jsx";
import StepStrip from "./StepStrip.jsx";
import Today from "./Today.jsx";
import Need from "./Need.jsx";
import Plans from "./Plans.jsx";
import ByLine from "./ByLine.jsx";
import Assumptions from "./Assumptions.jsx";
import Lock from "./Lock.jsx";

export { addMonths, monthRange, stampOf } from "./format.js";
export { MonthSelect } from "./controls.jsx";
export { Stat } from "./parts.jsx";

export default function CleanupPlan({ ov, rev, onSaved, goto }) {
  const list = ov.plan_companies || [];
  const [co, setCo] = useState(list[0] || null);
  const plan = useCleanupPlan(co, rev);
  const p = plan.data;
  return (
    // clip, not hidden: `overflow: hidden` makes the Panel a scroll container, and nothing inside it could stick
    <Panel style={{ overflow: "clip" }}>
      <Bar label="Plan" right={p ? `${p.short} · ${p.period.label}` : ""}>
        {list.map((c) => <Chip key={c} dark on={c === co} onClick={list.length > 1 ? () => setCo(c) : undefined}
                               title="Planned from its books, QuickBooks and its members' records">{shortOf(ov, c)}</Chip>)}
      </Bar>
      <StatePanel loading={plan.loading} error={plan.error} retry={plan.retry}>
        {p && <Page p={p} onSaved={onSaved} goto={goto} />}
      </StatePanel>
      <style>{PLAN_CSS}</style>
    </Panel>
  );
}

/* The page under the dark bar: the period, the step strip (a laptop) or the rail (a wide screen), and the six steps. */
function Page({ p, onSaved, goto }) {
  const [pick, setPick] = useState("floor");
  const [state, save] = useSaver(onSaved);
  const can = !!p.can_decide;
  const at = (...rest) => ["plan", p.company, ...rest];
  const set = (field, value) => save([{ path: at(field), value }]);
  const months = monthRange(p.history.months[0]?.key || p.period.start, `${Number(p.today.slice(0, 4)) + 5}-12`);
  const rail = useRail({ p, pick, setPick, save: state });
  const sp = p.settings.period;
  return (
    <div className="pl-root">
      <div style={{ background: L.controls, borderBottom: `1px solid ${L.ruleHeader}`, padding: "10px 20px",
                    display: "flex", alignItems: "center", gap: 10, flexWrap: "wrap", color: L.body }}>
        <Icon name="calendar" style={{ color: L.bodyDim }} />
        <label htmlFor="pl-from">Plan from</label>
        <MonthSelect id="pl-from" value={p.period.start} options={months} readOnly={!can} label="The plan's first month"
                     onChange={(v) => set("period", { start: v, end: v > p.period.end ? v : p.period.end })} />
        <label htmlFor="pl-to">through</label>
        <MonthSelect id="pl-to" value={p.period.end} options={months.filter((k) => k >= p.period.start).slice(0, 60)}
                     readOnly={!can} label="The plan's last month"
                     onChange={(v) => set("period", { start: p.period.start, end: v })} />
        <span style={{ color: L.bodyDim }}>{p.period.months} months</span>
        {can && sp.set ? <Btn quiet icon="undo" onClick={() => set("period", null)}
          title={`Back to ${keyLabel(sp.default.start)} – ${keyLabel(sp.default.end)}`}>Reset</Btn> : null}
      </div>
      <StepStrip rail={rail} plans={p.plans} />
      <div className="pl-cols" style={{ display: "flex", flexWrap: "wrap", alignItems: "flex-start", gap: 18, padding: 18 }}>
        <Rail rail={rail} plans={p.plans} />
        <main style={{ flex: "999 1 560px", minWidth: 0, display: "flex", flexDirection: "column", gap: 16 }}>
          <Today p={p} can={can} set={set} />
          <Need p={p} can={can} set={set} />
          <Plans p={p} can={can} save={save} at={at} pick={pick} setPick={setPick} months={months} />
          <ByLine p={p} pick={pick} setPick={setPick} />
          <Assumptions p={p} can={can} save={save} set={set} at={at} months={months} />
          <Lock p={p} can={can} onSaved={onSaved} pick={pick} goto={goto} />
          {!can ? <Say>Only an owner or admin changes the plan. Everything on it is a setting, and each says where it
            starts.</Say> : null}
        </main>
      </div>
    </div>
  );
}
