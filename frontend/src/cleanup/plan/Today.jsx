/* Step: where it sits today. */
import { Bar, Button, Chip, Controls, EYEBROW, F, L, Loss, NUM, Note, NumberField, Panel, Pill, SaveLine, Seg, Sheet,
         change, dayLabel, inputStyle, keyLabel, money, reasonOf, shortOf } from "../kit.jsx";
import { BUCKET, PLAN_COLOR, UNIT, cell, dec1, head, num, pct, row, stampOf } from "./format.js";
import { Stat } from "./parts.jsx";
import { Btn, NextLink, PlanStep } from "./controls.jsx";

export default function Today({ p, can, set }) {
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
    <PlanStep n={1} title="Where we sit today"
              hint="A normal month right now, taken from the books. Every plan starts from these numbers."
              right={<span style={{ fontSize: 12, color: L.bodyDim, paddingTop: 5, textAlign: "right" }}>
                The average of {t.label}</span>}>
      <div style={{ display: "grid", gap: 12 }}>
        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(min(170px, 100%), 1fr))", gap: 12 }}>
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
            {lb.set ? <span style={{ color: L.bodyDim }}> {stampOf(lb.stamp)}.</span> : <span style={{ color: L.bodyDim }}> To
              start: the last three full months.</span>}</span>
          <div style={{ ...row, gap: 6 }}>
            {p.history.months.map((h) => (
              <Btn key={h.key} pressed={h.in_lookback} onClick={can ? () => toggle(h.key) : undefined} disabled={!can}
                   icon={h.in_lookback ? "check" : undefined} iconSize={14} height={30}
                   style={{ borderRadius: 999, fontWeight: 500, padding: "0 12px", gap: 5, opacity: 1 }}
                   title={`${h.source === "books" ? "The corrected books" : "QuickBooks, as booked"}${h.partial
                     ? (h.through ? `, through ${dayLabel(h.through)}` : ", so far this month") : ""}: revenue ${
                     money(h.revenue)}, costs ${money(h.costs)}${h.unplaced ? `, and ${money(h.unplaced)} not on a line yet` : ""}`}>
                {keyLabel(h.key)}{h.source === "quickbooks" || h.partial ? <span style={{ fontSize: 11.5, fontWeight: 400 }}>
                  ({[h.source === "quickbooks" ? "QuickBooks" : null, h.partial ? "so far" : null].filter(Boolean).join(", ")})
                </span> : null}</Btn>))}
            {can && lb.set ? <Btn quiet icon="undo" height={30} onClick={() => set("lookback", null)}>Reset</Btn> : null}
          </div>
          <span style={{ fontFamily: F.body, fontSize: 12, color: L.bodyDim }}>
            {p.history.months.some((h) => h.source === "books") ? "Months from the cleanup are the corrected books. " : ""}
            {qb.connected ? `Months marked QuickBooks are ${qb.business || "this company"}'s, as booked${qb.as_of
              ? ` (pulled ${dayLabel(qb.as_of.slice(0, 10))})` : ""}.` : "QuickBooks isn't connected for this company, so only the cleanup's months are here."}
            {qb.unplaced ? ` ${qb.unplaced} QuickBooks ${qb.unplaced === 1 ? "account isn't" : "accounts aren't"} on a line yet: see Plan vs actual.` : ""}
          </span>
        </div>
      </div>
      <NextLink to={2}>Next: what it has to make</NextLink>
    </PlanStep>
  );
}
