/* Step 6: lock a plan as the budget. Which plan, what to call it, and a button that asks before it locks, in place
   and not in a modal (build guide §6.6). The calls are the ones the page always made: lockPlan({company, plan, label})
   and lockPlan({company, clear: true}). Someone who only reads sees the state and the three facts. */
import { useEffect, useRef, useState } from "react";
import { lockPlan } from "../useCleanup.js";
import { F, L, dayLabel, keyLabel, money, reasonOf } from "../kit.jsx";
import { Btn, PlanStep, Say, StatePill, TextField, planTint } from "./controls.jsx";
import { PLAN_COLOR } from "./format.js";
import { Icon } from "./icons.jsx";

function Ask({ icon, title, lines, yes, onYes, onNo, busy }) {
  // the button that asked is gone once this shows, so the question takes the focus it held: a keyboard lands on the
  // question, and Tab goes to its two answers
  const box = useRef(null);
  useEffect(() => { box.current?.focus(); }, []);
  return (
    <div ref={box} tabIndex={-1} role="group" aria-label={title} style={{ border: `1px solid ${L.deep}`, borderRadius: 12,
      background: L.totalBand, padding: "14px 16px", display: "flex", flexDirection: "column", gap: 12 }}>
      <div style={{ display: "flex", gap: 10, alignItems: "flex-start" }}>
        <Icon name={icon} style={{ marginTop: 3, color: L.deep }} />
        <div style={{ display: "flex", flexDirection: "column", gap: 2 }}>
          <strong style={{ fontSize: 14, color: L.deep }}>{title}</strong>
          {lines.filter(Boolean).map((t) => <span key={t} style={{ color: L.body }}>{t}</span>)}
        </div>
      </div>
      <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
        <Btn primary icon={icon} disabled={busy} onClick={onYes}>{yes}</Btn>
        <Btn disabled={busy} onClick={onNo}>Not yet</Btn>
      </div>
    </div>
  );
}

export default function Lock({ p, can, onSaved, pick, goto }) {
  const [which, setWhich] = useState(pick);
  const [words, setWords] = useState("");
  const [asking, setAsking] = useState(null);              // "lock" | "clear" | null
  const [state, setState] = useState(null);
  useEffect(() => { setWhich(pick); setAsking(null); }, [pick]);
  const lk = p.locked;
  // "Not yet" hands the focus back to the button that asked, once it is on the page again
  const back = (id) => { setAsking(null); requestAnimationFrame(() => document.getElementById(id)?.focus()); };
  const go = async (body) => {
    setState({ busy: true });
    try {
      await lockPlan({ company: p.company, ...body });
      setState({ saved: body.clear ? "The budget is cleared." : "Locked." });
      setAsking(null);
      requestAnimationFrame(() => document.getElementById("pl-lock")?.focus());    // the answer is gone: focus stays in the step
      onSaved();
    } catch (e) { setState({ error: reasonOf(e) }); }
  };
  const x = p.plans.find((y) => y.key === which) || p.plans[0];
  const fallback = `${x.label} plan, ${p.period.label}`;
  const lines = x.rev_lines.length + x.cost_lines.length;
  return (
    <PlanStep n={6} title="Lock it as the budget" pad="16px 20px 20px"
              hint="When a plan looks right, lock it. Plan vs actual then measures every month against it."
              right={goto ? <Btn iconAfter="arrow" onClick={() => goto("track")}>Plan vs actual</Btn> : null}>
      {lk ? (
        <div role="status" style={{ display: "flex", alignItems: "center", gap: 10, flexWrap: "wrap", background: L.accentBg,
          border: `1px solid ${L.accentEdge}`, borderRadius: 10, padding: "10px 13px", color: L.accentDeep }}>
          <Icon name="lock" />
          <span style={{ flex: "1 1 240px", minWidth: 0 }}><strong>The budget now: {lk.label}</strong> ({keyLabel(lk.start)} –{" "}
            {keyLabel(lk.end)}), locked by {lk.by} on {dayLabel(lk.at.slice(0, 10))}. Plan vs actual measures every month
            against it.</span>
          {can && asking !== "clear" ? <Btn id="pl-clear" height={32} disabled={state?.busy} onClick={() => setAsking("clear")}>Clear the
            budget</Btn> : null}
        </div>
      ) : <Say icon="lockOpen" style={{ alignItems: "center" }}>No budget is locked yet. Until one is, Plan vs actual only
        shows what was earned and spent.</Say>}
      {can && asking === "clear" ? (
        <Ask icon="lockOpen" title="Clear the budget?" yes="Yes, clear it" busy={state?.busy}
             lines={["Plan vs actual goes back to showing only what was earned and spent.", "The budget locked now is kept."]}
             onYes={() => go({ clear: true })} onNo={() => back("pl-clear")} />) : null}

      {can ? <>
        <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
          <div style={{ color: L.deep, fontWeight: 600 }}>Which plan becomes the budget?</div>
          <div role="group" aria-label="Which plan becomes the budget"
               style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(min(240px, 100%), 1fr))", gap: 10 }}>
            {p.plans.map((y) => {
              const on = y.key === x.key;
              return (
                <Btn key={y.key} pressed={on} onClick={() => { setWhich(y.key); setAsking(null); }} bare style={{
                  display: "flex", alignItems: "center", gap: 12, textAlign: "left", padding: "12px 14px", borderRadius: 12,
                  background: on ? planTint(y.key) : L.paper, border: `1px solid ${on ? L.deep : L.ruleSection}`,
                  boxShadow: on ? `0 0 0 1px ${L.deep}` : "none" }}>
                  <span aria-hidden="true" style={{ flex: "none", width: 18, height: 18, borderRadius: "50%",
                    border: `1.5px solid ${L.deep}`, display: "flex", alignItems: "center", justifyContent: "center" }}>
                    <span style={{ width: 9, height: 9, borderRadius: "50%", background: on ? L.deep : L.paper }} /></span>
                  <span style={{ flex: 1, minWidth: 0, display: "flex", flexDirection: "column" }}>
                    <span style={{ display: "flex", alignItems: "center", gap: 7, fontFamily: F.num, fontSize: 14,
                                   fontWeight: 600, color: L.deep }}>
                      <span style={{ width: 9, height: 9, borderRadius: "50%", background: PLAN_COLOR[y.key] }} />{y.label}</span>
                    <span style={{ fontFamily: F.num, fontSize: 17, color: L.deep, fontVariantNumeric: "tabular-nums" }}>
                      {money(y.totals.take)}</span>
                  </span>
                  <StatePill x={y} />
                </Btn>);
            })}
          </div>
        </div>
        <div style={{ display: "flex", alignItems: "flex-end", gap: 12, flexWrap: "wrap" }}>
          <label style={{ display: "flex", flexDirection: "column", gap: 4, flex: "1 1 280px", maxWidth: 440 }}>
            <span style={{ color: L.deep, fontWeight: 600 }}>What to call it</span>
            <TextField live value={words} onSave={setWords} width="100%" placeholder={fallback} />
          </label>
          {asking !== "lock" ? <Btn id="pl-lock" primary icon="lock" height={40} disabled={state?.busy} onClick={() => setAsking("lock")}
            style={{ padding: "0 16px", fontSize: 14 }}>Lock the {x.label} plan</Btn> : null}
        </div>
        {asking === "lock" ? (
          <Ask icon="lock" title={`Lock the ${x.label} plan as the budget?`} yes="Yes, lock it" busy={state?.busy}
               lines={[`The ${x.label} plan as it stands now: ${p.period.months} months, ${lines} lines, ${p.owner}'s share ${
                         money(x.totals.take)}.`,
                       lk ? "It replaces the budget locked now. The one before is kept." : null]}
               onYes={() => go({ plan: x.key, label: words.trim() || fallback })} onNo={() => back("pl-lock")} />) : null}
        {state?.error ? <Say tone="gold">{state.error}</Say> : null}
      </> : null}

      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(min(240px, 100%), 1fr))", gap: "10px 24px",
                    borderTop: `1px solid ${L.track}`, paddingTop: 14, fontSize: 12.5, color: L.body }}>
        {[["lock", "Locking keeps the plan exactly as it stands now, month by month and line by line."],
          ["studio", "Changing the plan afterwards does not move the budget."],
          ["clock", "Lock again to replace it. The one before is kept."]].map(([icon, text]) => (
          <div key={icon} style={{ display: "flex", gap: 9, alignItems: "flex-start" }}>
            <Icon name={icon} style={{ marginTop: 2 }} /><span>{text}</span></div>))}
      </div>
    </PlanStep>
  );
}
