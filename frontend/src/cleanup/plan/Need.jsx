/* Step: what it has to make. */
import { Bar, Button, Chip, Controls, EYEBROW, F, L, Loss, NUM, Note, NumberField, Panel, Pill, SaveLine, Seg, Sheet,
         change, dayLabel, inputStyle, keyLabel, money, reasonOf, shortOf } from "../kit.jsx";
import { Btn, Field, NextLink, PlanStep } from "./controls.jsx";
import { BUCKET, PLAN_COLOR, UNIT, cell, dec1, head, num, pct, row, stampOf } from "./format.js";

export default function Need({ p, can, set, note }) {
  const f = p.floor;
  const s = p.settings;
  const owner = p.owner;
  const price = s.price.value;
  const meets = !(f.short_at_floor > 0.5);                 // the server says how far short the floor is
  return (
    <PlanStep n={2} title="What it has to make"
              hint={`Type what ${owner} needs to take home. The page works out how many members that takes.`}>
      {note?.("s2")}
      <div style={{ display: "grid", gap: 12, fontFamily: F.body, fontSize: 14, color: L.body,
                    lineHeight: 1.55 }}>
        <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: "8px 10px", fontSize: 15, color: L.body }}>
          <span>{owner} needs</span>
          <Field id="f-target" value={s.target.value} unit="$" width={150} readOnly={!can} label={`What ${owner} needs a year, before taxes`}
                 onSave={(v) => set("target", v)} />
          <span>a year before taxes, as {owner}&rsquo;s</span>
          <Field id="f-owner_share" value={s.owner_share.value} unit="%" width={96} readOnly={!can} label={`${owner}'s share of the profit`}
                 onSave={(v) => set("owner_share", v)} />
          <span>of the profit.</span>
        </div>
        {s.target.set || s.owner_share.set ? (
          <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: "4px 12px", fontSize: 12, color: L.infoInk }}>
            {s.target.set ? <span>The target: {stampOf(s.target.stamp) || "set here"}, started at {money(s.target.default)}.
              {can ? <Btn quiet icon="undo" height={28} style={{ padding: "0 8px", fontSize: 12, marginLeft: 4 }}
                          onClick={() => set("target", null)} title="Back to where it started">Reset</Btn> : null}</span> : null}
            {s.owner_share.set ? <span>The share: {stampOf(s.owner_share.stamp) || "set here"}, started at{" "}
              {pct(s.owner_share.default)}.
              {can ? <Btn quiet icon="undo" height={28} style={{ padding: "0 8px", fontSize: 12, marginLeft: 4 }}
                          onClick={() => set("owner_share", null)} title="Back to where it started">Reset</Btn> : null}</span> : null}
          </div>) : null}
        {f.profit_needed != null ? <div style={{ color: L.body }}>So {p.short} has to make {money(f.profit_needed)} of
          profit a year.</div> : null}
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
            <strong>{money(f.at_floor.take)}</strong> a year{meets ? "." : <>: {money(f.short_at_floor)} short.</>}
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
      <NextLink to={3}>Next: three plans</NextLink>
    </PlanStep>
  );
}
