/* Step: what it has to make. */
import { Bar, Button, Chip, Controls, EYEBROW, F, L, Loss, NUM, Note, NumberField, Panel, Pill, SaveLine, Seg, Sheet,
         change, dayLabel, inputStyle, keyLabel, money, reasonOf, shortOf } from "../kit.jsx";
import { NextLink, PlanStep } from "./controls.jsx";
import { BUCKET, PLAN_COLOR, UNIT, cell, dec1, head, num, pct, row, stampOf } from "./format.js";

export default function Need({ p, can, set }) {
  const f = p.floor;
  const s = p.settings;
  const owner = p.owner;
  const price = s.price.value;
  const meets = f.at_floor.take >= f.target - 0.5;
  return (
    <PlanStep n={2} title="What it has to make"
              hint={`Type what ${owner} needs to take home. The page works out how many members that takes.`}>
      <div style={{ display: "grid", gap: 12, fontFamily: F.body, fontSize: 14, color: L.body,
                    lineHeight: 1.55 }}>
        <div style={row}>
          {owner} needs
          <NumberField value={s.target.value} prefix="$" width={120} disabled={!can} label="What it has to make a year"
                       onSave={(v) => set("target", v)} />
          a year before taxes, as {owner}&rsquo;s
          <NumberField value={s.owner_share.value} suffix="%" width={64} disabled={!can} label={`${owner}'s share`}
                       onSave={(v) => set("owner_share", v)} />
          of the profit.
          {f.profit_needed != null ? <span style={{ color: L.bodyDim }}>So {p.short} has to make {money(f.profit_needed)} of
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
      <NextLink to={3}>Next: three plans</NextLink>
    </PlanStep>
  );
}
