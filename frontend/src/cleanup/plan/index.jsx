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
import { Bar, Button, Chip, Controls, F, L, Note, Panel, SaveLine, Seg, keyLabel, shortOf } from "../kit.jsx";
import { CF_CSS, useSaver } from "../CleanupForecast.jsx";
import { monthRange, row } from "./format.js";
import { MonthSelect } from "./parts.jsx";
import Today from "./Today.jsx";
import Need from "./Need.jsx";
import Plans from "./Plans.jsx";
import ByLine from "./ByLine.jsx";
import Assumptions from "./Assumptions.jsx";
import Lock from "./Lock.jsx";

export { addMonths, monthRange, stampOf } from "./format.js";
export { MonthSelect, Stat } from "./parts.jsx";

export default function CleanupPlan({ ov, rev, onSaved, goto }) {
  const list = ov.plan_companies || [];
  const [co, setCo] = useState(list[0] || null);
  const plan = useCleanupPlan(co, rev);
  const [grain, setGrain] = useState("month");
  const [pick, setPick] = useState("floor");
  const [state, save] = useSaver(onSaved);
  const p = plan.data;
  const can = !!p?.can_decide;
  const at = (...rest) => ["plan", p.company, ...rest];
  const set = (field, value) => save([{ path: at(field), value }]);
  const months = p ? monthRange(p.history.months[0]?.key || p.period.start,
                                `${Number(p.today.slice(0, 4)) + 5}-12`) : [];
  return (
    <Panel>
      <Bar label="Plan" right={p ? `${p.short} · ${p.period.label}` : ""}>
        {list.map((c) => <Chip key={c} dark on={c === co} onClick={list.length > 1 ? () => setCo(c) : undefined}
                               title="Planned from its books, QuickBooks and its members' records">{shortOf(ov, c)}</Chip>)}
      </Bar>
      <StatePanel loading={plan.loading} error={plan.error} retry={plan.retry}>
        {p && (
          <>
            <Controls>
              <span style={{ ...row, fontFamily: F.body, fontSize: 13, color: L.body }}>
                Plan from
                <MonthSelect value={p.period.start} options={months} disabled={!can} label="The plan's first month"
                             onChange={(v) => set("period", { start: v, end: v > p.period.end ? v : p.period.end })} />
                through
                <MonthSelect value={p.period.end} options={months.filter((k) => k >= p.period.start).slice(0, 60)}
                             disabled={!can} label="The plan's last month"
                             onChange={(v) => set("period", { start: p.period.start, end: v })} />
                <span style={{ color: L.muted }}>{p.period.months} months</span>
                {can && p.settings.period.set ? <Button onClick={() => set("period", null)}
                  title={`Back to ${keyLabel(p.settings.period.default.start)} – ${keyLabel(p.settings.period.default.end)}`}>
                  Reset</Button> : null}
              </span>
              <div style={{ flex: 1 }} />
              <span style={{ ...row, fontFamily: F.body, fontSize: 13, color: L.body }}>Show by
                <Seg options={[["Month", "month"], ["Quarter", "quarter"], ["Year", "year"]]} value={grain} onChange={setGrain} />
              </span>
              <SaveLine state={state} />
            </Controls>
            <div className="cf-page" style={{ padding: "18px 26px 26px", display: "grid", gap: 14 }}>
              <Today p={p} can={can} set={set} />
              <Need p={p} can={can} set={set} />
              <Plans p={p} can={can} save={save} at={at} pick={pick} setPick={setPick} months={months} />
              <ByLine p={p} grain={grain} pick={pick} setPick={setPick} />
              <Assumptions p={p} can={can} save={save} set={set} at={at} months={months} />
              <Lock p={p} can={can} onSaved={onSaved} pick={pick} goto={goto} />
              {!can ? <Note>Only an owner or admin changes the plan. Everything on it is a setting, and each says where it
                starts.</Note> : null}
            </div>
          </>
        )}
      </StatePanel>
      <style>{CF_CSS + PLAN_CSS}</style>
    </Panel>
  );
}

const PLAN_CSS = `
  .cp-three { display:grid; grid-template-columns: repeat(3, minmax(0,1fr)); gap:12px; }
  .cp-tiles5 { display:grid; grid-template-columns: repeat(5, minmax(0,1fr)); gap:12px; }
  @media (max-width: 1080px) { .cp-three { grid-template-columns: minmax(0,1fr); }
                               .cp-tiles5 { grid-template-columns: repeat(2, minmax(0,1fr)); } }
  @media (max-width: 560px) { .cp-tiles5 { grid-template-columns: minmax(0,1fr); } }
`;
