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
import { Btn, MonthSelect, MovedNote, PLAN_CSS, Say } from "./controls.jsx";
import { monthRange } from "./format.js";
import { Icon } from "./icons.jsx";
import { useRail } from "./useRail.js";
import Rail from "./Rail.jsx";
import StepStrip from "./StepStrip.jsx";
import Today from "./Today.jsx";
import Need from "./Need.jsx";
import Plans from "./Plans.jsx";
import ByLine from "./ByLine.jsx";
import { usePlanSaver } from "./usePlanSaver.js";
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

const WHERE = { target: "s2", owner_share: "s2", lookback: "s1", period: "top", steps: "steps", once: "once" };
const FLAGS = new Set(["over_pct", "over_min"]);

/* The page under the dark bar: the period, the step strip (a laptop) or the rail (a wide screen), and the six steps. */
function Page({ p, onSaved, goto }) {
  const [pick, setPick] = useState("floor");
  const saver = usePlanSaver({ p, pick, onSaved });
  const save = saver.save;
  const can = !!p.can_decide;
  const at = (...rest) => ["plan", p.company, ...rest];
  // where a setting's answer shows (§5.3): under its row in step 5, or at the top of the step it is typed in
  const set = (field, value, opts) => save([{ path: at(field), value }], {
    where: WHERE[field] || `a-${field}`,
    ...(FLAGS.has(field) ? { note: "This only changes what Plan vs actual flags. The plans did not move." } : null),
    ...(field === "period" ? { note: (q) => `The plan now runs ${q.period.label}.` } : null), ...opts });
  const note = (where, style) => (saver.note && saver.note.where === where
    ? <MovedNote note={saver.note} onUndo={can ? saver.undo : null} style={style} /> : null);
  const months = monthRange(p.history.months[0]?.key || p.period.start, `${Number(p.today.slice(0, 4)) + 5}-12`);
  const sn = saver.note;
  const rail = useRail({ p, pick, setPick, save: sn ? { busy: sn.busy, error: sn.error, saved: sn.saved, moved: sn.text,
                                                        canUndo: can && sn.canUndo, undo: saver.undo } : null });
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
      {note("top", { margin: "12px 18px 0" })}
      <StepStrip rail={rail} plans={p.plans} />
      <div className="pl-cols" style={{ display: "flex", flexWrap: "wrap", alignItems: "flex-start", gap: 18, padding: 18 }}>
        <Rail rail={rail} plans={p.plans} />
        <main style={{ flex: "999 1 560px", minWidth: 0, display: "flex", flexDirection: "column", gap: 16 }}>
          <Today p={p} can={can} set={set} note={note} />
          <Need p={p} can={can} set={set} note={note} />
          <Plans p={p} can={can} save={save} at={at} pick={pick} setPick={setPick} months={months} note={note} />
          <ByLine p={p} pick={pick} setPick={setPick} />
          <Assumptions p={p} can={can} save={save} set={set} at={at} months={months} note={note} />
          <Lock p={p} can={can} onSaved={onSaved} pick={pick} goto={goto} />
          {!can ? <Say>Only an owner or admin changes the plan. Everything on it is a setting, and each says where it
            starts.</Say> : null}
        </main>
      </div>
    </div>
  );
}
