/* Step: lock a plan as the budget. */
import { useEffect, useState } from "react";
import { lockPlan } from "../useCleanup.js";
import { Bar, Button, Chip, Controls, EYEBROW, F, L, Loss, NUM, Note, NumberField, Panel, Pill, SaveLine, Seg, Sheet,
         change, dayLabel, inputStyle, keyLabel, money, reasonOf, shortOf } from "../kit.jsx";
import { BUCKET, PLAN_COLOR, UNIT, cell, dec1, head, num, pct, row, stampOf } from "./format.js";
import { MonthSelect, Stat, TextField } from "./parts.jsx";
import { PlanStep } from "./controls.jsx";

export default function Lock({ p, can, onSaved, pick, goto }) {
  const [which, setWhich] = useState(pick);
  const [words, setWords] = useState("");
  const [state, setState] = useState(null);
  useEffect(() => { setWhich(pick); }, [pick]);
  const lk = p.locked;
  const go = async (body) => {
    setState({ busy: true });
    try {
      await lockPlan({ company: p.company, ...body });
      setState({ saved: body.clear ? "The budget is cleared." : "Locked." });
      onSaved();
    } catch (e) { setState({ error: reasonOf(e) }); }
  };
  const name = p.plans.find((x) => x.key === which)?.label || "";
  return (
    <PlanStep n={6} title="Lock it as the budget"
              hint="When a plan looks right, lock it. Plan vs actual then measures every month against it."
              right={goto ? <Button onClick={() => goto("track")}>Plan vs actual</Button> : null}>
      <div style={{ display: "grid", gap: 10, fontFamily: F.body, fontSize: 13, color: L.body }}>
        {lk ? <Note tone="green">The budget now: <strong>{lk.label}</strong> ({keyLabel(lk.start)} – {keyLabel(lk.end)}),
          locked by {lk.by} on {dayLabel(lk.at.slice(0, 10))}. Plan vs actual measures every month against it.</Note>
          : <Note>No budget is locked yet. Plan vs actual shows what was earned and spent; lock a plan to measure it.</Note>}
        {can ? (
          <div style={row}>
            <Seg options={p.plans.map((x) => [x.label, x.key])} value={which} onChange={setWhich} />
            <TextField value={words} onSave={setWords} label="What to call it" width={220}
                       placeholder={`${name} plan, ${p.period.label}`} />
            <Button primary disabled={state?.busy} onClick={() => go({ plan: which, label: words || `${name} plan, ${p.period.label}` })}>
              Lock the {name.toLowerCase()} plan</Button>
            {lk ? <Button disabled={state?.busy} onClick={() => go({ clear: true })}>Clear the budget</Button> : null}
            <SaveLine state={state} />
          </div>) : null}
        <span style={{ fontSize: 12, color: L.bodyDim }}>Locking keeps the plan exactly as it stands now, month by month and
          line by line. Changing the plan afterwards doesn&rsquo;t move the budget; lock again to replace it (the one before
          is kept).</span>
      </div>
    </PlanStep>
  );
}
