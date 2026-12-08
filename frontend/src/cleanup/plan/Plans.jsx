/* Step 3: the three plans (build guide §6.3). The chart or Side by side, then one card a plan with its milestones. */
import { useState } from "react";
import { F, L, money } from "../kit.jsx";
import { PLAN_COLOR, PLAN_TINT, num, pct, stampOf } from "./format.js";
import { Btn, Field, IconBtn, MonthSelect, PlanStep, Segs, StatePill, jumpTo } from "./controls.jsx";
import PlanChart from "./PlanChart.jsx";
import SideBySide from "./SideBySide.jsx";

export default function Plans({ p, can, save, at, pick, setPick, months, note }) {
  const owner = p.owner;
  const [view, setView] = useState("chart");
  const [measure, setMeasure] = useState("members");
  const ms = months.filter((k) => k >= p.today.slice(0, 7));
  const put = (key, value, o) => save([{ path: at("plans", key), value }], { where: "s3", planKey: key, ...o });
  return (
    <PlanStep n={3} title="Three plans" pad="14px 20px 18px" gap={14}
              hint={can ? "Three ways the year could go. Drag a dot on the chart, or type the numbers underneath."
                : "Three ways the year could go."}>
      {note?.("s3")}
      <div style={{ display: "flex", alignItems: "center", gap: "10px 16px", flexWrap: "wrap" }}>
        <Segs label="How to look at the plans" value={view} onChange={setView}
              options={[["Chart", "chart", "chartLine"], ["Side by side", "compare", "columns"]]} />
        {view === "chart" ? <Segs label="What the chart shows" value={measure} onChange={setMeasure}
                                  options={[["Members", "members"], [`${owner}’s share`, "share"]]} /> : null}
        <span style={{ flex: 1 }} />
        <div style={{ display: "flex", alignItems: "center", gap: 14, fontSize: 12, color: L.body }}>
          {p.plans.map((x) => (
            <span key={x.key} style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
              <span aria-hidden="true" style={{ width: 16, height: 3, borderRadius: 2, background: PLAN_COLOR[x.key] }} />
              {x.label}</span>))}
        </div>
      </div>
      {view === "chart"
        ? <PlanChart p={p} can={can} pick={pick} setPick={setPick} measure={measure}
                     onMove={(key, milestones) => put(key, { milestones })} />
        : <SideBySide p={p} />}
      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(min(280px, 100%), 1fr))", gap: 12 }}>
        {p.plans.map((x) => <Card key={x.key} x={x} owner={owner} can={can} months={ms} on={x.key === pick}
                                  onSave={(value, o) => put(x.key, value, o)}
                                  onSee={() => { setPick(x.key); jumpTo("s4"); }} />)}
      </div>
      <div style={{ fontSize: 12, color: L.bodyDim }}>
        New members are what it takes to reach each month&rsquo;s count, plus replacing those who don&rsquo;t renew
        ({pct(p.settings.renew_pct.value)} renew). Members start from {num(p.plans[0].start_members)} the month before the plan.
      </div>
    </PlanStep>
  );
}

/* One plan: what it makes the owner, and its milestones ("90 by Jan 2027"), a straight line between them from today's
   count. The card of the plan picked has the dark edge. */
function Card({ x, owner, can, months, on, onSave, onSee }) {
  const list = x.milestones;
  const set = (next, o) => onSave({ milestones: next }, o);
  const last = list.length ? list[list.length - 1] : null;
  return (
    <div data-card={x.key} style={{ border: `1px solid ${on ? L.deep : L.ruleInner}`, boxShadow: on ? `0 0 0 1px ${L.deep}` : "none",
      borderRadius: 12, padding: "0 0 12px", overflow: "hidden", display: "flex", flexDirection: "column", gap: 10, minWidth: 0 }}>
      <div style={{ display: "flex", alignItems: "center", gap: 8, padding: "10px 14px", background: PLAN_TINT[x.key] }}>
        <span aria-hidden="true" style={{ flex: "none", width: 10, height: 10, borderRadius: "50%", background: PLAN_COLOR[x.key] }} />
        <h3 style={{ flex: 1, fontFamily: F.num, fontSize: 15, fontWeight: 600, color: L.deep }}>{x.label}</h3>
        <StatePill x={x} />
      </div>
      <div style={{ padding: "0 14px" }}>
        <div style={{ fontFamily: F.num, fontSize: 23, color: L.deep, fontVariantNumeric: "tabular-nums",
                      letterSpacing: "-.02em", lineHeight: 1.2 }}>{money(x.totals.take)}</div>
        <div style={{ fontSize: 12, color: L.bodyDim }}>
          {owner}&rsquo;s share over the plan. {num(x.first_members)} to {num(x.end_members)} members, about {num(x.totals.new)} new
          members to sign.</div>
      </div>
      <div style={{ display: "flex", flexDirection: "column", gap: 6, margin: "0 14px", borderTop: `1px solid ${L.track}`,
                    paddingTop: 10 }}>
        <div style={{ fontSize: 12, color: L.bodyDim }}>Milestones: members, by month</div>
        {list.map((m, i) => (
          <div key={i} style={{ display: "grid", gridTemplateColumns: "72px auto minmax(96px, 1fr) 36px", gap: 8,
                                alignItems: "center" }}>
            <Field value={m.members} width="100%" plain readOnly={!can} label={`${x.label} plan, members`}
                   onSave={(v) => set(list.map((y, j) => (j === i ? { ...y, members: v } : y)))} />
            <span>by</span>
            <MonthSelect value={m.key} options={months.includes(m.key) ? months : [m.key, ...months]} readOnly={!can}
                         width="100%" label={`${x.label} plan, by which month`}
                         onChange={(v) => set(list.map((y, j) => (j === i ? { ...y, key: v } : y)))} />
            {can ? <IconBtn icon="bin" label="Remove this milestone" onClick={() => set(list.filter((_, j) => j !== i))} />
              : <span />}
          </div>))}
        {list.length ? null
          : <div style={{ fontSize: 12.5, color: L.bodyDim }}>No milestones, so today&rsquo;s count holds the whole way.</div>}
        {can ? (
          <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap", paddingTop: 2 }}>
            {list.length < 12 ? <Btn icon="plus" height={32} onClick={() => {
              const key = last ? (months.find((k) => k > last.key) || last.key) : months[1] || months[0];
              set([...list, { key, members: last ? last.members : 90 }],
                  { note: `Added a milestone to the ${x.label} plan. Set its members and month.` });
            }}>Add a milestone</Btn> : null}
            <span style={{ flex: 1 }} />
            {x.set ? <Btn quiet icon="undo" height={32} onClick={() => onSave(null)} title="Back to the starting numbers">
              Reset</Btn> : null}
          </div>) : null}
        <div style={{ fontSize: 12, color: L.bodyDim }}>{x.set ? stampOf(x.stamp) : "Starting numbers"}</div>
      </div>
      <Btn quiet href="#s4" onClick={onSee} iconAfter="arrowDown" height={32}
           style={{ alignSelf: "flex-start", margin: "0 0 0 6px" }}>See it line by line</Btn>
    </div>
  );
}
