/* Books Cleanup · Plan -- what a membership company costs to run today, what it has to make, and three member plans
   (floor, goal, stretch) over a period the owners pick, with every assumption out in the open: where it starts, who
   changed it, and a way back (GET /cleanup/plan; backend/app/services/cleanup_plan.py).

   Built for the Forum from Spring and Connor's Dec 4 texts: 90 members is the floor, 120 to 150 the goal, and the
   Forum has to make Spring $1,000,000 a year before taxes as her share of the profit. Those are only where the
   settings start. Every figure is the server's; the page sends settings and re-reads. Owners and admins change
   them; anyone with the tab reads them. Nothing here changes the books, QuickBooks or anybody's record. */
import { useEffect, useState } from "react";
import { StatePanel } from "../books/ui.jsx";
import { lockPlan, useCleanupPlan } from "./useCleanup.js";
import { Bar, Button, Chip, Controls, EYEBROW, F, L, Loss, NUM, Note, NumberField, Panel, Pill, SaveLine, Seg, Sheet,
         change, dayLabel, inputStyle, keyLabel, money, reasonOf, shortOf } from "./kit.jsx";
import { CF_CSS, useSaver } from "./CleanupForecast.jsx";

const PLAN_COLOR = { floor: L.series1, goal: L.series2, stretch: L.series3 };
const BUCKET = { fixed: "Fixed", member: "A member", new: "A new member" };
const UNIT = { fixed: "a month", member: "a member a month", new: "each new member" };

const num = (n) => Math.round(Number(n) || 0).toLocaleString("en-US");
const dec1 = (n) => (Math.round((Number(n) || 0) * 10) / 10).toLocaleString("en-US");
const pct = (n) => `${(Math.round((Number(n) || 0) * 10) / 10).toLocaleString("en-US")}%`;

/* Month keys ("2027-01"): n months on, and every month from a to b. */
export const addMonths = (k, n) => {
  const y = Number(k.slice(0, 4)), m = Number(k.slice(5, 7)) - 1 + n;
  return `${y + Math.floor(m / 12)}-${String(((m % 12) + 12) % 12 + 1).padStart(2, "0")}`;
};
export const monthRange = (a, b) => {
  const out = [];
  for (let k = a; k <= b && out.length < 240; k = addMonths(k, 1)) out.push(k);
  return out;
};

/* "Set by Connor, Dec 4": who changed a setting and when. */
export const stampOf = (st) => (st ? `Set by ${st.by}${st.at ? `, ${dayLabel(st.at.slice(0, 10))}` : ""}` : "");

export function Stat({ label, value, sub, loss }) {
  return (
    <div style={{ border: `1px solid ${L.ruleInner}`, borderRadius: 12, background: L.paper, padding: "12px 14px",
                  display: "flex", flexDirection: "column", gap: 4, minWidth: 0 }}>
      <div style={{ ...EYEBROW, color: L.ghost }}>{label}</div>
      <div style={{ fontFamily: F.num, fontVariantNumeric: "tabular-nums", fontSize: 21, color: L.deep,
                    letterSpacing: "-.02em" }}>{value}{loss != null ? <Loss v={loss} size={12} /> : null}</div>
      {sub ? <div style={{ fontFamily: F.body, fontSize: 12, color: L.muted, lineHeight: 1.45 }}>{sub}</div> : null}
    </div>
  );
}

export function MonthSelect({ value, options, onChange, disabled, label, width = 112 }) {
  return (
    <select value={value} disabled={disabled} aria-label={label} onChange={(e) => onChange(e.target.value)}
            style={{ ...inputStyle, fontFamily: F.body, width }}>
      {options.map((k) => <option key={k} value={k}>{keyLabel(k)}</option>)}
    </select>
  );
}

/* Text somebody names a thing with: saved when they leave the field, and only if it changed. */
function TextField({ value, onSave, disabled, label, width = 180, placeholder }) {
  const [draft, setDraft] = useState(value || "");
  useEffect(() => { setDraft(value || ""); }, [value]);
  return (
    <input type="text" value={draft} disabled={disabled} aria-label={label} placeholder={placeholder} maxLength={80}
           onChange={(e) => setDraft(e.target.value)}
           onBlur={() => { if (draft.trim() !== (value || "")) onSave(draft.trim()); }}
           onKeyDown={(e) => { if (e.key === "Enter") e.currentTarget.blur(); }}
           style={{ ...inputStyle, fontFamily: F.body, width }} />
  );
}

const cell = { padding: "7px 12px", borderTop: `1px solid ${L.ruleLine}` };
const head = (i, n) => ({ ...EYEBROW, textAlign: i === 0 || i === n ? "left" : "right", padding: "9px 12px",
                          background: L.colHead, whiteSpace: "nowrap" });
const row = { display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" };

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
              <Floor p={p} can={can} set={set} />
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

/* ── where it sits today ─────────────────────────────────────────────────────────────────────── */

function Today({ p, can, set }) {
  const t = p.today_view;
  const lb = p.settings.lookback;
  const picked = new Set(lb.value);
  const toggle = (k) => {
    const next = picked.has(k) ? lb.value.filter((x) => x !== k) : [...lb.value, k].sort();
    if (next.length) set("lookback", next);
  };
  const qb = p.quickbooks;
  const share = p.settings.owner_share.value;
  return (
    <Sheet title="Where we sit today" right={<span style={{ fontFamily: F.body, fontSize: 12, color: L.muted }}>
      the average of {t.label}</span>}>
      <div style={{ padding: "14px 18px", display: "grid", gap: 12 }}>
        <div className="cp-tiles5">
          <Stat label="Members today" value={num(t.members)}
                sub={t.left_out ? `${t.left_out} more on the records with no renewal date, not counted` : "on the records, paying"} />
          <Stat label="What a member pays a year" value={money(t.price)}
                sub={t.price_books != null ? `the books earned ${money(t.price_books)} a member over these months` : null} />
          <Stat label="Costs a month" value={money(t.costs_month)}
                sub={t.cost_member_month != null ? `${money(t.cost_member_month)} a member` : null} />
          <Stat label="Profit a month" value={money(t.profit_month)} loss={t.profit_month}
                sub={`revenue ${money(t.revenue_month)} a month`} />
          <Stat label={`${p.owner}'s share at this pace`} value={money(t.take_year)} loss={t.take_year}
                sub={`${pct(share)} of a year's profit, before taxes`} />
        </div>
        <div style={{ display: "grid", gap: 6 }}>
          <span style={{ fontFamily: F.body, fontSize: 13, color: L.body }}>
            Which months are a normal month? Pick them; leave out one with a one-time cost, like a retreat.
            {lb.set ? <span style={{ color: L.ghost }}> {stampOf(lb.stamp)}.</span> : <span style={{ color: L.ghost }}> To
              start: the last three full months.</span>}</span>
          <div style={{ ...row, gap: 6 }}>
            {p.history.months.map((h) => (
              <Chip key={h.key} on={h.in_lookback} onClick={can ? () => toggle(h.key) : undefined}
                    title={`${h.source === "books" ? "The corrected books" : "QuickBooks, as booked"}${h.partial
                      ? (h.through ? `, through ${dayLabel(h.through)}` : ", so far this month") : ""}: revenue ${
                      money(h.revenue)}, costs ${money(h.costs)}${h.unplaced ? `, and ${money(h.unplaced)} not on a line yet` : ""}`}>
                {keyLabel(h.key)}{h.source === "quickbooks" ? " · QB" : ""}{h.partial ? " · so far" : ""}</Chip>))}
            {can && lb.set ? <Button onClick={() => set("lookback", null)}>Reset</Button> : null}
          </div>
          <span style={{ fontFamily: F.body, fontSize: 12, color: L.ghost }}>
            {p.history.months.some((h) => h.source === "books") ? "Months from the cleanup are the corrected books. " : ""}
            {qb.connected ? `Months marked QB are ${qb.business || "this company"}'s QuickBooks, as booked${qb.as_of
              ? ` (pulled ${dayLabel(qb.as_of.slice(0, 10))})` : ""}.` : "QuickBooks isn't connected for this company, so only the cleanup's months are here."}
            {qb.unplaced ? ` ${qb.unplaced} QuickBooks ${qb.unplaced === 1 ? "account isn't" : "accounts aren't"} on a line yet: see Plan vs actual.` : ""}
          </span>
        </div>
      </div>
    </Sheet>
  );
}

/* ── what it has to make ─────────────────────────────────────────────────────────────────────── */

function Floor({ p, can, set }) {
  const f = p.floor;
  const s = p.settings;
  const owner = p.owner;
  const price = s.price.value;
  const meets = f.at_floor.take >= f.target - 0.5;
  return (
    <Sheet title="What it has to make">
      <div style={{ padding: "14px 18px", display: "grid", gap: 12, fontFamily: F.body, fontSize: 14, color: L.body,
                    lineHeight: 1.55 }}>
        <div style={row}>
          {owner} needs
          <NumberField value={s.target.value} prefix="$" width={120} disabled={!can} label="What it has to make a year"
                       onSave={(v) => set("target", v)} />
          a year before taxes, as {owner}&rsquo;s
          <NumberField value={s.owner_share.value} suffix="%" width={64} disabled={!can} label={`${owner}'s share`}
                       onSave={(v) => set("owner_share", v)} />
          of the profit.
          {f.profit_needed != null ? <span style={{ color: L.muted }}>So {p.short} has to make {money(f.profit_needed)} of
            profit a year.</span> : null}
        </div>
        <div style={{ background: L.totalBand, border: `1px solid ${L.ruleInner}`, borderRadius: 10, padding: "12px 14px",
                      fontSize: 16, color: L.deep }}>
          {f.members_needed != null
            ? <>That takes <strong>{num(f.members_needed)} members</strong>, at {money(price)} a year each and today&rsquo;s
                costs, held for a year.</>
            : <>No number of members gets there at these prices and costs: each member adds {money(f.per_member)} to a
                year&rsquo;s profit.</>}
        </div>
        <ul style={{ margin: 0, paddingLeft: 18, display: "grid", gap: 4, fontSize: 13 }}>
          <li>At <strong>{num(f.floor_members)} members</strong> (the Floor plan&rsquo;s), {owner} takes home{" "}
            <strong>{money(f.at_floor.take)}</strong> a year{meets ? "." : <>: {money(f.target - f.at_floor.take)} short.</>}
            {!meets && f.price_needed != null ? <> For {num(f.floor_members)} members to get there, each would have to
              pay {money(f.price_needed)} a year.</> : null}</li>
          <li>Today, at {num(f.members_now)} members: {money(f.at_today.take)} a year<Loss v={f.at_today.take} />.</li>
          <li>Each member adds {money(f.per_member)} to a year&rsquo;s profit, after what it costs to serve them and to
            replace the ones who leave. The year costs {money(f.base)} before the first member.</li>
        </ul>
        {p.partner ? (
          <Note tone={p.partner.over ? "gold" : "plain"}>The books also give {p.partner.name} {pct(p.partner.rate)} of this
            company&rsquo;s profit (Decisions). With {owner} at {pct(s.owner_share.value)}, that&rsquo;s{" "}
            {pct(p.partner.rate + s.owner_share.value)}{p.partner.over ? ": more than all of it. Check the two agree." : "."}</Note>
        ) : null}
      </div>
    </Sheet>
  );
}

/* ── the three plans ─────────────────────────────────────────────────────────────────────────── */

function Plans({ p, can, save, at, pick, setPick, months }) {
  const owner = p.owner;
  const ms = months.filter((k) => k >= p.today.slice(0, 7));
  const heads = ["Plan", "Members", "New members", "Revenue", "Costs", "Profit", `${owner}'s share`, "Target", ""];
  return (
    <Sheet title="Three plans" right={<span style={{ fontFamily: F.body, fontSize: 12, color: L.muted }}>
      {p.period.label} · click a plan to see it line by line</span>}>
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
                <td style={{ ...cell, ...NUM }} title={`${dec1(t.leaving)} leave over the period, by the renewal rate`}>{dec1(t.new)}</td>
                <td style={{ ...cell, ...NUM }}>{money(t.revenue)}</td>
                <td style={{ ...cell, ...NUM }}>{money(t.costs)}</td>
                <td style={{ ...cell, ...NUM, color: L.deep }}>{money(t.profit)}<Loss v={t.profit} /></td>
                <td style={{ ...cell, ...NUM, color: L.deep, fontWeight: 700 }}>{money(t.take)}</td>
                <td style={{ ...cell, ...NUM, color: L.muted }}>{money(t.target)}</td>
                <td style={{ ...cell }}>{x.meets ? <Pill tone="green">Gets there</Pill>
                  : <Pill tone="gold">Short {money(x.short_by)}</Pill>}</td>
              </tr>);
          })}</tbody>
        </table>
      </div>
      <div style={{ padding: "10px 16px 4px", fontFamily: F.body, fontSize: 12, color: L.muted }}>
        New members are what it takes to reach each month&rsquo;s count, plus replacing those who don&rsquo;t renew
        ({pct(p.settings.renew_pct.value)} renew). Members starts from {num(p.plans[0].start_members)} the month before the plan.
      </div>
      <div className="cp-three" style={{ padding: "10px 14px 14px" }}>
        {p.plans.map((x) => <Milestones key={x.key} x={x} can={can} months={ms}
                                        onSave={(value) => save([{ path: at("plans", x.key), value }])} />)}
      </div>
    </Sheet>
  );
}

/* One plan's members by month: "90 by Jan 2027", a straight line between them from today's count. */
function Milestones({ x, can, months, onSave }) {
  const list = x.milestones;
  const put = (next) => onSave({ milestones: next });
  const last = list.length ? list[list.length - 1] : null;
  return (
    <div style={{ border: `1px solid ${L.ruleInner}`, borderRadius: 10, padding: "10px 12px", display: "grid", gap: 7,
                  fontFamily: F.body, fontSize: 13, color: L.body }}>
      <div style={{ ...row, justifyContent: "space-between" }}>
        <span style={{ fontWeight: 600, color: L.deep }}>
          <span aria-hidden="true" style={{ display: "inline-block", width: 14, height: 2, borderRadius: 2,
            background: PLAN_COLOR[x.key], verticalAlign: "middle", marginRight: 8 }} />{x.label}: members by month</span>
        {can && x.set ? <Button onClick={() => onSave(null)} title="Back to where it starts">Reset</Button> : null}
      </div>
      {list.length ? list.map((m, i) => (
        <div key={i} style={row}>
          <NumberField value={m.members} width={70} disabled={!can} label={`${x.label}: members`}
                       onSave={(v) => put(list.map((y, j) => (j === i ? { ...y, members: v } : y)))} />
          by
          <MonthSelect value={m.key} options={months.includes(m.key) ? months : [m.key, ...months]} disabled={!can}
                       label={`${x.label}: by which month`}
                       onChange={(v) => put(list.map((y, j) => (j === i ? { ...y, key: v } : y)))} />
          {can ? <Button onClick={() => put(list.filter((_, j) => j !== i))} title="Take this one out">Remove</Button> : null}
        </div>)) : <span style={{ color: L.ghost }}>No milestones: today&rsquo;s count, held.</span>}
      {can && list.length < 12 ? (
        <div><Button onClick={() => {
          const key = last ? (months.find((k) => k > last.key) || last.key) : months[1] || months[0];
          put([...list, { key, members: last ? last.members : 90 }]);
        }}>Add a milestone</Button></div>) : null}
      <span style={{ fontSize: 12, color: L.ghost }}>{x.set ? stampOf(x.stamp) : "Where it starts: Dec 4's numbers."}</span>
    </div>
  );
}

/* The plans' members, month by month: one line each, labelled at its end, with a crosshair that reads every plan's
   month at once. The plans' table under it is the same figures as a table. */
function MembersChart({ p }) {
  const [hover, setHover] = useState(null);
  const series = p.plans.map((x) => ({ key: x.key, label: x.label, rows: x.grains.month.rows }));
  const rows = series[0].rows;
  if (!rows.length) return null;
  const W = 900, H = 230, PL = 46, PR = 116, PT = 16, PB = 30;
  const max = Math.max(1, ...series.flatMap((s) => s.rows.map((r) => r.members)));
  const step = [5, 10, 20, 25, 50, 100, 200, 250, 500, 1000].find((s) => max / s <= 5) || 2000;
  const top = Math.ceil(max / step) * step;
  const n = rows.length;
  const x = (i) => PL + (n === 1 ? (W - PL - PR) / 2 : (i * (W - PL - PR)) / (n - 1));
  const y = (v) => PT + (1 - v / top) * (H - PT - PB);
  const ticks = [];
  for (let v = 0; v <= top; v += step) ticks.push(v);
  const every = n > 24 ? 6 : n > 12 ? 3 : 1;
  // end labels, nudged apart when two plans end close together, each with a leader to its line
  const ends = series.map((s) => ({ ...s, v: s.rows[n - 1].members, y0: y(s.rows[n - 1].members) }))
    .sort((a, b) => a.y0 - b.y0);
  for (let i = 1; i < ends.length; i++) ends[i].ly = Math.max(ends[i].y0, (ends[i - 1].ly ?? ends[i - 1].y0) + 15);
  ends[0].ly = ends[0].y0;
  const move = (e) => {
    const box = e.currentTarget.getBoundingClientRect();
    const px = ((e.clientX - box.left) / box.width) * W;
    const i = Math.max(0, Math.min(n - 1, Math.round(((px - PL) / (W - PL - PR)) * (n - 1))));
    setHover(i);
  };
  const hv = hover != null ? hover : null;
  return (
    <div style={{ padding: "12px 16px 4px" }}>
      <div style={{ ...row, gap: 16, fontFamily: F.body, fontSize: 12, color: L.body, marginBottom: 4 }}>
        <span style={{ color: L.muted }}>Members, month by month</span>
        {series.map((s) => (
          <span key={s.key} style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
            <span aria-hidden="true" style={{ width: 16, height: 2, borderRadius: 2, background: PLAN_COLOR[s.key] }} />{s.label}</span>))}
      </div>
      <div style={{ position: "relative" }}>
        <svg viewBox={`0 0 ${W} ${H}`} style={{ width: "100%", height: "auto", display: "block" }} role="img"
             aria-label={`Members by month for each plan, ${p.period.label}: ${series.map((s) =>
               `${s.label} from ${s.rows[0].members} to ${s.rows[n - 1].members}`).join("; ")}.`}
             onMouseMove={move} onMouseLeave={() => setHover(null)}>
          {ticks.map((v) => (
            <g key={v}>
              <line x1={PL} x2={W - PR} y1={y(v)} y2={y(v)} stroke={L.ruleHeader} strokeWidth="1" />
              <text x={PL - 8} y={y(v) + 4} textAnchor="end" fontSize="11" fontFamily={F.num} fill={L.faint}>{num(v)}</text>
            </g>))}
          {rows.map((r, i) => (i % every === 0 || i === n - 1 ? (
            <text key={r.key} x={x(i)} y={H - 10} textAnchor="middle" fontSize="11" fontFamily={F.num} fill={L.faint}>
              {n > 12 ? r.label.replace(" 20", " ’") : r.label.slice(0, 3)}</text>) : null))}
          {hv != null ? <line x1={x(hv)} x2={x(hv)} y1={PT} y2={H - PB} stroke={L.muted} strokeWidth="1" /> : null}
          {series.map((s) => (
            <polyline key={s.key} fill="none" stroke={PLAN_COLOR[s.key]} strokeWidth="2" strokeLinejoin="round"
                      strokeLinecap="round" points={s.rows.map((r, i) => `${x(i)},${y(r.members)}`).join(" ")} />))}
          {ends.map((s) => (
            <g key={s.key}>
              <circle cx={x(n - 1)} cy={s.y0} r="4.5" fill={PLAN_COLOR[s.key]} stroke={L.paper} strokeWidth="2" />
              {Math.abs(s.ly - s.y0) > 1 ? <line x1={x(n - 1) + 6} y1={s.y0} x2={x(n - 1) + 14} y2={s.ly - 4}
                                                 stroke={L.ghost} strokeWidth="1" /> : null}
              <text x={x(n - 1) + 16} y={s.ly + 4} fontSize="12" fontFamily={F.body} fill={L.body}>
                {s.label} <tspan fontFamily={F.num} fill={L.deep}>{num(s.v)}</tspan></text>
            </g>))}
          {hv != null ? series.map((s) => (
            <circle key={s.key} cx={x(hv)} cy={y(s.rows[hv].members)} r="4.5" fill={PLAN_COLOR[s.key]} stroke={L.paper}
                    strokeWidth="2" />)) : null}
        </svg>
        {hv != null ? (
          <div role="status" style={{ position: "absolute", top: 4, left: `${(x(hv) / W) * 100}%`,
                        transform: x(hv) > W / 2 ? "translateX(calc(-100% - 12px))" : "translateX(12px)",
                        background: L.paper, border: `1px solid ${L.ruleInner}`, borderRadius: 10, padding: "8px 10px",
                        boxShadow: `0 10px 24px -16px ${L.deep}`, fontFamily: F.body, fontSize: 12, color: L.body,
                        pointerEvents: "none", whiteSpace: "nowrap", zIndex: 2 }}>
            <div style={{ fontWeight: 600, color: L.deep, marginBottom: 4 }}>{rows[hv].label}</div>
            {series.map((s) => (
              <div key={s.key} style={{ display: "flex", alignItems: "center", gap: 6 }}>
                <span aria-hidden="true" style={{ width: 12, height: 2, borderRadius: 2, background: PLAN_COLOR[s.key] }} />
                {s.label}: <span style={{ fontFamily: F.num, color: L.deep }}>{num(s.rows[hv].members)}</span> members
                <span style={{ color: L.muted }}>· {p.owner} {money(s.rows[hv].take)}</span>
              </div>))}
          </div>) : null}
      </div>
    </div>
  );
}

/* ── one plan, line by line ──────────────────────────────────────────────────────────────────── */

function ByLine({ p, grain, pick, setPick }) {
  const x = p.plans.find((y) => y.key === pick) || p.plans[0];
  const g = x.grains[grain];
  const rows = g.rows;
  const bucket = Object.fromEntries(p.lines.map((l) => [l.line, l.bucket]));
  const total = (arr) => arr.reduce((a, v) => a + (Number(v) || 0), 0);
  const line = (label, vals, opts = {}) => ({ label, vals, ...opts });
  const sum = (f) => rows.map((r) => r[f]);
  const body = [
    line("Members, at the end", sum("members"), { fmt: num, end: true }),
    line("New members to sign", sum("new"), { fmt: dec1 }),
    line("Members who leave", sum("leaving"), { fmt: dec1, dim: true }),
    { band: "Revenue" },
    ...x.rev_lines.map((l) => line(l, g.lines[l], { note: l === p.dues_line ? "members × price" : BUCKET[bucket[l]] })),
    line("Total revenue", sum("revenue"), { strong: true }),
    { band: "Costs" },
    ...x.cost_lines.map((l) => line(l, g.lines[l], { note: bucket[l] ? BUCKET[bucket[l]] : "as we grow, one-time" })),
    line("Total costs", sum("costs"), { strong: true }),
    { band: "The bottom line" },
    line("Profit", sum("profit"), { strong: true, loss: true }),
    line(`${p.owner}'s share (${pct(p.settings.owner_share.value)})`, sum("take"), { strong: true }),
    line("Target", sum("target"), { dim: true }),
    line("Over or short", rows.map((r) => r.take - r.target), { diff: true }),
  ];
  const fmt = (r, v) => (r.fmt ? r.fmt(v) : r.diff ? change(v) : money(v));
  return (
    <Sheet title={`The ${x.label.toLowerCase()} plan, line by line`} right={
      <span style={{ display: "inline-flex", gap: 6 }}>{p.plans.map((y) => (
        <Chip key={y.key} on={y.key === x.key} onClick={() => setPick(y.key)}>{y.label}</Chip>))}</span>}>
      <div style={{ overflowX: "auto" }}>
        <table style={{ borderCollapse: "collapse", width: "100%", minWidth: Math.max(700, 260 + rows.length * 96),
                        fontFamily: F.body, fontSize: 13 }}>
          <thead><tr>
            <th style={{ ...head(0, 0), position: "sticky", left: 0, zIndex: 1 }}>&nbsp;</th>
            {rows.map((r) => <th key={r.key} style={head(1, -1)}>{r.label}</th>)}
            <th style={head(1, -1)}>{grain === "month" && rows.length === 12 ? "The year" : "Total"}</th>
          </tr></thead>
          <tbody>{body.map((r, i) => (r.band ? (
            <tr key={`b${i}`}><td colSpan={rows.length + 2} style={{ ...cell, ...EYEBROW, background: L.totalBand,
                                                                     color: L.muted, padding: "6px 12px" }}>{r.band}</td></tr>
          ) : (
            <tr key={r.label} style={{ background: r.strong ? L.totalBand : L.paper }}>
              <td style={{ ...cell, position: "sticky", left: 0, background: r.strong ? L.totalBand : L.paper,
                           color: r.dim ? L.muted : L.deep, fontWeight: r.strong ? 700 : 500, whiteSpace: "nowrap" }}>
                {r.label}{r.note ? <span style={{ fontWeight: 400, color: L.ghost, fontSize: 12 }}> · {r.note}</span> : null}</td>
              {r.vals.map((v, j) => (
                <td key={j} style={{ ...cell, ...NUM, color: r.diff ? (v < -0.5 ? L.loss : L.accentInk) : r.dim ? L.muted
                  : Math.abs(v) < 0.5 ? L.ghost : L.deep, fontWeight: r.strong ? 700 : 400 }}>{fmt(r, v)}</td>))}
              <td style={{ ...cell, ...NUM, fontWeight: 700, color: r.diff ? (total(r.vals) < -0.5 ? L.loss : L.accentInk) : L.deep }}>
                {r.end ? num(r.vals[r.vals.length - 1]) : fmt(r, total(r.vals))}</td>
            </tr>)))}</tbody>
        </table>
      </div>
    </Sheet>
  );
}

/* ── every assumption ───────────────────────────────────────────────────────────────────────── */

function Assumptions({ p, can, save, set, at, months }) {
  const s = p.settings;
  const owner = p.owner;
  const t = p.today_view;
  const items = [
    ["price", "What a member pays a year", "$", null, 110],
    ["renew_pct", "Members who renew, of those due", null, "%", 70],
    ["refunds_pct", "Refunds, of dues", null, "%", 70],
    ["owner_share", `${owner}'s share of the profit`, null, "%", 70],
    ["target", `What ${owner} needs a year, before taxes`, "$", null, 120],
    ["over_pct", "Plan vs actual flags a line more than this over", null, "%", 70],
    ["over_min", "…and by at least", "$", null, 90],
  ];
  const putLine = (l, value) => save([{ path: at("lines", l.line), value }]);
  const from = (l) => {
    if (l.set) return stampOf(l.stamp) || "set here";
    if (l.bucket === "fixed") return `today's pace (${t.label})`;
    if (l.bucket === "member") return `today's pace over ${num(t.members)} members`;
    return `today's pace over ${dec1(t.joins_month)} new members a month`;
  };
  const costLines = p.lines_all.costs;
  return (
    <Sheet title="Everything the plan assumes">
      <div style={{ padding: "12px 18px", display: "grid", gap: 8, fontFamily: F.body, fontSize: 13, color: L.body }}>
        {items.map(([k, label, prefix, suffix, width]) => (
          <div key={k} style={{ ...row, justifyContent: "space-between", borderBottom: `1px solid ${L.ruleLine}`,
                                paddingBottom: 7 }}>
            <span style={{ minWidth: 240, flex: "1 1 240px" }}>{label}</span>
            <NumberField value={s[k].value} prefix={prefix} suffix={suffix} width={width} disabled={!can} label={label}
                         onSave={(v) => set(k, v)} />
            <span style={{ flex: "1 1 260px", fontSize: 12, color: s[k].set ? L.infoInk : L.ghost }}>
              {s[k].set ? `${stampOf(s[k].stamp) || "Set here"} · started at ${prefix || ""}${num(s[k].default)}${suffix || ""}`
                : `Starts from ${s[k].source}`}</span>
            {can && s[k].set ? <Button onClick={() => set(k, null)}>Reset</Button> : <span style={{ width: 58 }} />}
          </div>))}
      </div>

      <div style={{ padding: "4px 18px 8px", fontFamily: F.body, fontSize: 13, color: L.body }}>
        <strong style={{ color: L.deep }}>How each line grows.</strong> Every line starts as <em>fixed</em>, the same each
        month at today&rsquo;s pace, which is how the books spend today. Move the ones that grow: <em>a member</em> costs
        that much a month for every member (card fees, gifts, seats); <em>a new member</em> costs that much once, when
        each one joins (commissions, onboarding).
      </div>
      <div style={{ overflowX: "auto" }}>
        <table style={{ borderCollapse: "collapse", width: "100%", minWidth: 900, fontFamily: F.body, fontSize: 13 }}>
          <thead><tr>{[["Line", "left"], ["Today, a month", "right"], ["How it grows", "left"], ["Amount", "left"],
                       ["Where it's from", "left"], ["", "right"]].map(([h, align], i) => (
            <th key={h + i} style={{ ...head(1, -1), textAlign: align }}>{h}</th>))}</tr></thead>
          <tbody>{p.lines.map((l) => (
            <tr key={l.line} style={{ background: l.flag ? L.flagBg : L.paper }}>
              <td style={{ ...cell, color: L.deep, fontWeight: 600 }}>{l.line}
                <span style={{ fontWeight: 400, color: L.ghost, fontSize: 12 }}> · {l.side === "revenue" ? "revenue" : "cost"}</span>
                {l.uncertain ? <span style={{ display: "block", fontWeight: 400, fontSize: 12, color: L.flagInk }}>
                  Not identified in the books yet</span> : null}</td>
              <td style={{ ...cell, ...NUM }}>{money(l.avg)}</td>
              <td style={{ ...cell }}>
                <span style={{ display: "inline-flex", gap: 4, flexWrap: "wrap" }}>
                  {(l.side === "revenue" ? ["fixed", "member"] : ["fixed", "member", "new"]).map((b) => (
                    <Chip key={b} on={l.bucket === b} onClick={can && l.bucket !== b ? () => putLine(l, { bucket: b, amount: null })
                      : undefined}>{BUCKET[b]}</Chip>))}</span></td>
              <td style={{ ...cell, whiteSpace: "nowrap" }}>
                <NumberField value={l.amount} prefix="$" width={96} disabled={!can} label={`${l.line}: amount`}
                             onSave={(v) => putLine(l, { bucket: l.bucket, amount: v })} />
                <span style={{ marginLeft: 6, fontSize: 12, color: L.muted }}>{UNIT[l.bucket]}</span></td>
              <td style={{ ...cell, fontSize: 12, color: l.set ? L.infoInk : L.ghost }}>{from(l)}
                {l.flag ? <span style={{ display: "block", color: L.flagInk }}>{l.flag}</span> : null}</td>
              <td style={{ ...cell, textAlign: "right" }}>{can && l.set ? <Button onClick={() => putLine(l, null)}>Reset</Button> : null}</td>
            </tr>))}</tbody>
        </table>
      </div>
      {p.refund_lines.length ? <div style={{ padding: "8px 18px 0", fontFamily: F.body, fontSize: 12, color: L.ghost }}>
        {p.refund_lines.join(" and ")} {p.refund_lines.length === 1 ? "is" : "are"} the refunds rate above, not a line.</div> : null}

      <ItemList title="Costs that start as members grow" can={can} list={p.steps} lines={costLines}
                blank={{ label: "", line: costLines[0], amount: 0, at: 120, on: true }}
                onSave={(v) => set("steps", v)} said="a month, once members reach"
                field={(x, put) => <NumberField value={x.at} width={70} disabled={!can} label={`${x.label}: from how many members`}
                                                onSave={(v) => put({ at: v })} />}
                empty="None yet. A second hire at 120 members, say: it costs nothing until the plan gets there." />
      <ItemList title="One-time costs" can={can} list={p.once} lines={costLines}
                blank={{ label: "", line: costLines[0], amount: 0, key: p.period.start, on: true }}
                onSave={(v) => set("once", v)} said="in"
                field={(x, put) => <MonthSelect value={x.key} options={months.includes(x.key) ? months : [x.key, ...months]}
                                                disabled={!can} label={`${x.label}: which month`} onChange={(v) => put({ key: v })} />}
                empty="None yet. A retreat, a launch, a new website: a cost on one month." />
    </Sheet>
  );
}

function ItemList({ title, can, list, lines, blank, onSave, said, field, empty }) {
  const put = (i, patch) => onSave(list.map((x, j) => (j === i ? { ...x, ...patch } : x)));
  return (
    <div style={{ padding: "12px 18px", borderTop: `1px solid ${L.ruleInner}`, display: "grid", gap: 7,
                  fontFamily: F.body, fontSize: 13, color: L.body }}>
      <strong style={{ color: L.deep }}>{title}</strong>
      {list.length ? list.map((x, i) => (
        <div key={i} style={row}>
          <input type="checkbox" checked={!!x.on} disabled={!can} aria-label={`Count ${x.label}`}
                 onChange={(e) => put(i, { on: e.target.checked })} />
          <TextField value={x.label} disabled={!can} label="What it is" width={200} onSave={(v) => put(i, { label: v })} />
          on
          <select value={x.line} disabled={!can} aria-label={`${x.label}: which line`} onChange={(e) => put(i, { line: e.target.value })}
                  style={{ ...inputStyle, fontFamily: F.body, width: 200 }}>
            {lines.map((l) => <option key={l} value={l}>{l}</option>)}</select>
          <NumberField value={x.amount} prefix="$" width={96} disabled={!can} label={`${x.label}: amount`}
                       onSave={(v) => put(i, { amount: v })} />
          {said} {field(x, (patch) => put(i, patch))}
          {can ? <Button onClick={() => onSave(list.filter((_, j) => j !== i))}>Remove</Button> : null}
        </div>)) : <span style={{ color: L.ghost }}>{empty}</span>}
      {can && list.length < 12 ? <div><Button onClick={() => onSave([...list, blank])}>Add one</Button></div> : null}
    </div>
  );
}

/* ── lock a plan as the budget ──────────────────────────────────────────────────────────────── */

function Lock({ p, can, onSaved, pick, goto }) {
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
    <Sheet title="Lock a plan as the budget" right={goto ? <Button onClick={() => goto("track")}>Plan vs actual</Button> : null}>
      <div style={{ padding: "12px 18px", display: "grid", gap: 10, fontFamily: F.body, fontSize: 13, color: L.body }}>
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
        <span style={{ fontSize: 12, color: L.ghost }}>Locking keeps the plan exactly as it stands now, month by month and
          line by line. Changing the plan afterwards doesn&rsquo;t move the budget; lock again to replace it (the one before
          is kept).</span>
      </div>
    </Sheet>
  );
}
