/* Step: the three plans. */
import { Bar, Button, Chip, Controls, EYEBROW, F, L, Loss, NUM, Note, NumberField, Panel, Pill, SaveLine, Seg, Sheet,
         change, dayLabel, inputStyle, keyLabel, money, reasonOf, shortOf } from "../kit.jsx";
import { BUCKET, PLAN_COLOR, UNIT, cell, dec1, head, num, pct, row, stampOf } from "./format.js";
import { Stat } from "./parts.jsx";
import { Btn, Field, IconBtn, MonthSelect, PlanStep } from "./controls.jsx";
import MembersChart from "./PlanChart.jsx";

export default function Plans({ p, can, save, at, pick, setPick, months, note }) {
  const owner = p.owner;
  const ms = months.filter((k) => k >= p.today.slice(0, 7));
  const heads = ["Plan", "Members", "New members", "Revenue", "Costs", "Profit", `${owner}'s share`, "Target", ""];
  return (
    <PlanStep n={3} title="Three plans"
              hint="Three ways the year could go. Drag a dot on the chart, or type the numbers underneath."
              right={<span style={{ fontSize: 12, color: L.bodyDim, paddingTop: 5, textAlign: "right" }}>
                {p.period.label} · click a plan to see it line by line</span>}>
      {note?.("s3")}
      <MembersChart p={p} />
      <div style={{ overflowX: "auto" }}>
        <table style={{ borderCollapse: "collapse", width: "100%", minWidth: 880, fontFamily: F.body, fontSize: 13 }}>
          <thead><tr>{heads.map((h, i) => <th key={h + i} style={head(i, heads.length - 1)}>{h}</th>)}</tr></thead>
          <tbody>{p.plans.map((x) => {
            const t = x.totals;
            const on = x.key === pick;
            return (
              <tr key={x.key} onClick={() => setPick(x.key)} aria-selected={on}
                  style={{ cursor: "pointer", background: on ? L.colHead : L.paper }}>
                <td style={{ ...cell, fontWeight: 600, color: L.deep, whiteSpace: "nowrap" }}>
                  <span aria-hidden="true" style={{ display: "inline-block", width: 14, height: 2, borderRadius: 2,
                    background: PLAN_COLOR[x.key], verticalAlign: "middle", marginRight: 8 }} />{x.label}</td>
                <td style={{ ...cell, ...NUM, color: L.deep }}>{num(x.first_members)} → {num(x.end_members)}</td>
                <td style={{ ...cell, ...NUM }} title={`About ${num(t.leaving)} leave over the period, by the renewal rate`}>{num(t.new)}</td>
                <td style={{ ...cell, ...NUM }}>{money(t.revenue)}</td>
                <td style={{ ...cell, ...NUM }}>{money(t.costs)}</td>
                <td style={{ ...cell, ...NUM, color: L.deep }}>{money(t.profit)}<Loss v={t.profit} /></td>
                <td style={{ ...cell, ...NUM, color: L.deep, fontWeight: 700 }}>{money(t.take)}</td>
                <td style={{ ...cell, ...NUM, color: L.bodyDim }}>{money(t.target)}</td>
                <td style={{ ...cell }}>{x.meets ? <Pill tone="green">Gets there</Pill>
                  : <Pill tone="gold">Short {money(x.short_by)}</Pill>}</td>
              </tr>);
          })}</tbody>
        </table>
      </div>
      <div style={{ fontFamily: F.body, fontSize: 12, color: L.bodyDim }}>
        New members are what it takes to reach each month&rsquo;s count, plus replacing those who don&rsquo;t renew
        ({pct(p.settings.renew_pct.value)} renew). Members start from {num(p.plans[0].start_members)} the month before the plan.
      </div>
      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(min(280px, 100%), 1fr))", gap: 12 }}>
        {p.plans.map((x) => <Milestones key={x.key} x={x} can={can} months={ms}
                                        onSave={(value, o) => save([{ path: at("plans", x.key), value }], { where: "s3", planKey: x.key, ...o })} />)}
      </div>
    </PlanStep>
  );
}

/* One plan's members by month: "90 by Jan 2027", a straight line between them from today's count. */
function Milestones({ x, can, months, onSave }) {
  const list = x.milestones;
  const put = (next, o) => onSave({ milestones: next }, o);
  const last = list.length ? list[list.length - 1] : null;
  return (
    <div style={{ border: `1px solid ${L.ruleInner}`, borderRadius: 10, padding: "10px 12px", display: "grid", gap: 7,
                  fontFamily: F.body, fontSize: 13, color: L.body }}>
      <div style={{ ...row, justifyContent: "space-between" }}>
        <span style={{ fontWeight: 600, color: L.deep }}>
          <span aria-hidden="true" style={{ display: "inline-block", width: 14, height: 2, borderRadius: 2,
            background: PLAN_COLOR[x.key], verticalAlign: "middle", marginRight: 8 }} />{x.label}: members by month</span>
        {can && x.set ? <Btn quiet icon="undo" height={32} onClick={() => onSave(null)} title="Back to where it starts">Reset</Btn> : null}
      </div>
      {list.length ? list.map((m, i) => (
        <div key={i} style={row}>
          <Field value={m.members} width={72} plain readOnly={!can} label={`${x.label}: members`}
                       onSave={(v) => put(list.map((y, j) => (j === i ? { ...y, members: v } : y)))} />
          by
          <MonthSelect value={m.key} options={months.includes(m.key) ? months : [m.key, ...months]} disabled={!can}
                       label={`${x.label}: by which month`}
                       onChange={(v) => put(list.map((y, j) => (j === i ? { ...y, key: v } : y)))} />
          {can ? <IconBtn icon="bin" label="Remove this milestone" onClick={() => put(list.filter((_, j) => j !== i))} /> : null}
        </div>)) : <span style={{ color: L.bodyDim }}>No milestones: today&rsquo;s count, held.</span>}
      {can && list.length < 12 ? (
        <div><Btn icon="plus" height={32} onClick={() => {
          const key = last ? (months.find((k) => k > last.key) || last.key) : months[1] || months[0];
          put([...list, { key, members: last ? last.members : 90 }],
              { note: `Added a milestone to the ${x.label} plan. Set its members and month.` });
        }}>Add a milestone</Btn></div>) : null}
      <span style={{ fontSize: 12, color: L.bodyDim }}>{x.set ? stampOf(x.stamp) : "Where it starts: Dec 4's numbers."}</span>
    </div>
  );
}
