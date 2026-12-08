/* Step 1: where we sit today (build guide §6.1). Who pays, then a normal month as a sum: money in, less money out, is
   what's left, and the owner's share of a year of it. Each of the six figures opens its sentence (§6.7). */
import { useState } from "react";
import { F, L, Loss, alpha, dayLabel, keyLabel, money } from "../kit.jsx";
import { Btn, IconBtn, NextLink, PlanStep, Sub } from "./controls.jsx";
import { dec1, num, pct, row, stampOf } from "./format.js";
import { Icon } from "./icons.jsx";
import { today } from "./words.js";

const BIG = { fontFamily: F.num, fontSize: 25, fontVariantNumeric: "tabular-nums", letterSpacing: "-.02em", lineHeight: 1.2 };
const SMALL = { fontSize: 12, color: L.body };

/* The round "?" beside a figure. On the dark tile it keeps its own colours, so hover does not turn it light. */
function Ask({ on, onClick, dark }) {
  return <IconBtn round icon="help" label="How this number is worked out" expanded={on} onClick={onClick}
                  style={dark ? { color: L.onDeepPct, background: "transparent" } : undefined} />;
}
function Why({ children, ground = alpha(L.paper, 0.7), color = L.accentDeep }) {
  return <div role="status" style={{ marginTop: 6, fontSize: 12.5, borderRadius: 8, padding: "8px 10px", lineHeight: 1.5,
                                    color, background: ground }}>{children}</div>;
}

/* One of the two "who" blocks: a round icon chip, the figure and its words, a sub-line. */
function Who({ icon, value, words, sub, open, toggle, why }) {
  return (
    <div style={{ display: "flex", alignItems: "flex-start", gap: 12, border: `1px solid ${L.ruleInner}`, borderRadius: 12,
                  padding: "11px 10px 11px 14px" }}>
      <span aria-hidden="true" style={{ flex: "none", width: 38, height: 38, borderRadius: "50%", background: L.accentBg,
        color: L.accentInk, display: "flex", alignItems: "center", justifyContent: "center" }}><Icon name={icon} size={19} /></span>
      <div style={{ flex: 1, minWidth: 0 }}>
        <div style={{ display: "flex", alignItems: "baseline", gap: 8, flexWrap: "wrap" }}>
          <span style={{ ...BIG, color: L.deep }}>{value}</span><span style={{ fontWeight: 600, color: L.deep }}>{words}</span></div>
        {sub ? <div style={SMALL}>{sub}</div> : null}
        {open ? <Why ground={L.accentBg}>{why}</Why> : null}
      </div>
      <Ask on={open} onClick={toggle} />
    </div>
  );
}

/* One tile of the sum. `bar` is the figure's share of the larger of money in and money out (geometry). */
function Tile({ label, icon, value, loss, sub, bar, look, open, toggle, why, basis = 190 }) {
  const dark = !!look.dark;
  return (
    <div style={{ flex: `1 1 ${basis}px`, minWidth: 0, border: `1px solid ${look.edge}`, background: look.bg, borderRadius: 12,
                  padding: "10px 10px 12px 14px", display: "flex", flexDirection: "column", gap: 2 }}>
      <div style={{ display: "flex", alignItems: "center", gap: 7 }}>
        {icon ? <Icon name={icon} style={{ color: look.icon }} /> : null}
        <span style={{ flex: 1, fontFamily: F.num, fontSize: 13, fontWeight: 600, color: look.label }}>{label}</span>
        <Ask on={open} onClick={toggle} dark={dark} />
      </div>
      <div style={{ ...BIG, display: "flex", alignItems: "baseline", gap: 6, color: look.value }}>
        {value}{loss != null ? <Loss v={loss} size={12} color={look.value} /> : null}</div>
      <div style={{ ...SMALL, color: dark ? L.onDeepPct : L.body }}>{sub}</div>
      {bar != null ? <div aria-hidden="true" style={{ marginTop: 7, height: 6, borderRadius: 3, background: alpha(L.deep, 0.1) }}>
        <div style={{ height: 6, borderRadius: 3, background: look.bar, width: `${bar.toFixed(1)}%` }} /></div> : null}
      {open ? <Why ground={dark ? alpha(L.paper, 0.12) : undefined} color={dark ? L.onDeep : undefined}>{why}</Why> : null}
    </div>
  );
}
const Op = ({ children }) => <span aria-hidden="true" style={{ flex: "none", alignSelf: "center", width: 16, display: "flex",
  justifyContent: "center", fontFamily: F.num, fontSize: 24, color: L.body }}>{children}</span>;

export default function Today({ p, can, set, note }) {
  const t = p.today_view;
  const lb = p.settings.lookback;
  const picked = new Set(lb.value);
  const toggle = (k) => {
    const next = picked.has(k) ? lb.value.filter((x) => x !== k) : [...lb.value, k].sort();
    if (next.length) set("lookback", next);
  };
  const qb = p.quickbooks;
  const share = p.settings.owner_share.value;
  const [open, setOpen] = useState({});                    // which of the six sentences are showing
  const ask = (k) => ({ open: !!open[k], toggle: () => setOpen({ ...open, [k]: !open[k] }), why: says[k] });
  const says = today(p, { money, num, one: dec1, pct });
  const top = Math.max(t.revenue_month, t.costs_month, 1);                     // the two bars share one scale
  const width = (v) => Math.max(0, Math.min(100, v / top * 100));
  const lossMonth = Math.round(t.profit_month) < 0, lossYear = Math.round(t.take_year) < 0;
  return (
    <PlanStep n={1} title="Where we sit today"
              hint="A normal month right now, taken from the books. Every plan starts from these numbers."
              right={<span style={{ fontSize: 12, color: L.bodyDim, paddingTop: 5, textAlign: "right" }}>
                The average of {t.label}</span>}>
      {note?.("s1")}
      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(min(320px, 100%), 1fr))", gap: 12 }}>
        <Who icon="people" value={num(t.members)} words="members today" {...ask("members")}
             sub={t.left_out ? `${t.left_out} more on the records with no renewal date, not counted` : "on the records, paying"} />
        <Who icon="tag" value={money(t.price)} words="is what a member pays a year" {...ask("price")}
             sub={t.price_books != null ? `the books earned ${money(t.price_books)} a member over these months` : null} />
      </div>
      <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
        <Sub>A normal month, as a sum</Sub>
        <div style={{ display: "flex", flexWrap: "wrap", alignItems: "stretch", gap: 10 }}>
          <Tile label="Money in" icon="moneyIn" value={money(t.revenue_month)} sub="revenue a month" bar={width(t.revenue_month)}
                look={{ edge: L.accentEdge, bg: L.inSoft, icon: L.accentInk, label: L.accentDeep, value: L.deep, bar: L.accentInk }}
                {...ask("in")} />
          <Op>&minus;</Op>
          <Tile label="Money out" icon="moneyOut" value={money(t.costs_month)} bar={width(t.costs_month)}
                sub={`costs a month${t.cost_member_month != null ? `, ${money(t.cost_member_month)} a member` : ""}`}
                look={{ edge: L.outEdge, bg: L.outSoft, icon: L.outInk, label: L.outInk, value: L.deep, bar: L.outMark }}
                {...ask("out")} />
          <Op>=</Op>
          <Tile label="What’s left" value={money(t.profit_month)} loss={t.profit_month} sub="profit a month"
                look={lossMonth ? { edge: L.lossEdge, bg: L.lossBg, label: L.deep, value: L.loss }
                  : { edge: L.leftEdge, bg: L.leftBand, label: L.deep, value: L.deep }} {...ask("left")} />
          <Op><Icon name="arrow" /></Op>
          <Tile basis={210} label={`${p.owner}’s share, over a year`} value={money(t.take_year)} loss={t.take_year}
                sub={`${pct(share)} of a year’s profit, before taxes`}
                look={{ dark: true, edge: L.deep, bg: L.deep, label: L.onDeepPct, value: lossYear ? L.onDeepLoss : L.onDeep }}
                {...ask("take")} />
        </div>
      </div>
      <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
          <span style={{ color: L.body }}>
          <strong style={{ color: L.deep }}>Which months are a normal month?</strong> Pick them. Leave out a month with a
          one-time cost, like a retreat.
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
      <NextLink to={2}>Next: what it has to make</NextLink>
    </PlanStep>
  );
}
