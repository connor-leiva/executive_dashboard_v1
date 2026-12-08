/* Step 4: one plan, line by line (build guide §6.4). Rows fold by group and months fold into quarters. Every figure is
   the server's: a month reads the month grain, a folded quarter the quarter grain, the last column the plan's totals.
   Nothing is added up here. */
import { Fragment, useEffect, useState } from "react";
import { F, L, alpha, money } from "../kit.jsx";
import { START, columns, preset, toggleQuarter } from "./columns.js";
import DollarBar from "./DollarBar.jsx";
import { Btn, Figure, IconBtn, NextLink, PlanChip, PlanStep, Segs, jumpTo } from "./controls.jsx";
import { PLAN_COLOR, dec1, num, pct, slug } from "./format.js";
import { Icon } from "./icons.jsx";
import { why } from "./words.js";

/* The three kinds of money, as tones (§3.7): the group's band, the guide beside its child rows, its icon chip and the
   data bar in the last column. */
const TONE = {
  members: { band: L.neutralBand, guide: L.cardEdge, chip: L.ruleInner, ink: L.body, bar: "transparent", icon: "people" },
  revenue: { band: L.inBand, guide: L.inGuide, chip: L.inChip, ink: L.accentDeep, bar: L.inBar, icon: "moneyIn" },
  costs: { band: L.outBand, guide: L.outGuide, chip: L.outEdge, ink: L.outInk, bar: L.outBar, icon: "moneyOut" },
};

const signed = (v) => (Math.abs(v) < 0.5 ? "$0" : (v > 0 ? "+" : "−") + money(Math.abs(v)));
const FMT = { people: num, one: dec1, diff: signed, money };
const WORDS = { money, num, one: dec1, pct };              // how words.js prints the payload's figures

export default function ByLine({ p, pick, setPick }) {
  const [cols, setColsRaw] = useState(START);
  const [shutG, setShutG] = useState({});                  // which of Members, Revenue, Costs are folded
  const [explain, setExplain] = useState(null);            // the one figure being explained: { row, col }
  // folding a row or a column, or picking another plan, shuts the explanation; so does Escape
  const setCols = (v) => { setExplain(null); setColsRaw(v); };
  const setShut = (v) => { setExplain(null); setShutG(v); };
  const shut = shutG;
  useEffect(() => { setExplain(null); }, [pick]);
  useEffect(() => {
    if (!explain) return undefined;
    const esc = (e) => { if (e.key === "Escape") setExplain(null); };
    document.addEventListener("keydown", esc);
    return () => document.removeEventListener("keydown", esc);
  }, [explain]);
  const x = p.plans.find((y) => y.key === pick) || p.plans[0];
  const T = x.totals;
  const view = columns(x.grains, cols);
  const inStep5 = new Set(p.lines.map((l) => l.line));
  const added = (l) => (p.steps.some((s) => s.line === l) ? "steps" : "once");   // a cost line that only an added cost uses

  /* Each row says where its figures are; the columns say which grain. */
  const defs = [];
  const add = (key, label, o) => defs.push({ key, label, fmt: "money", ...o });
  const lineRow = (l, tone, of) => add(`l-${l}`, l, {
    line: l, total: x.line_totals?.[l], child: tone, share: of,
    to: l === p.dues_line ? "a-price" : inStep5.has(l) ? `a-l-${slug(l)}` : added(l) });
  add("members", "Members", { field: "members", total: x.end_members, fmt: "people", group: "members", hint: "at month end" });
  if (!shut.members) {
    add("new", "New members to sign", { field: "new", total: T.new, fmt: "one", child: "members", to: "a-renew_pct" });
    add("leaving", "Members who leave", { field: "leaving", total: T.leaving, fmt: "one", child: "members", to: "a-renew_pct" });
  }
  add("revenue", "Revenue", { field: "revenue", total: T.revenue, group: "revenue", hint: "money in" });
  if (!shut.revenue) x.rev_lines.forEach((l) => lineRow(l, "revenue", T.revenue));
  add("costs", "Costs", { field: "costs", total: T.costs, group: "costs", hint: "money out" });
  if (!shut.costs) x.cost_lines.forEach((l) => lineRow(l, "costs", T.costs));
  add("profit", "Profit", { field: "profit", total: T.profit, band: "profit", loss: true, hint: "what’s left" });
  add("take", `${p.owner}’s share`, { field: "take", total: T.take, band: "take", loss: true,
                                      hint: `${pct(p.settings.owner_share.value)} of the profit` });
  add("target", "Target", { field: "target", total: T.target, dim: true });
  add("over_short", "Over or short", { field: "over_short", total: T.over_short, fmt: "diff", diff: true });

  const figure = (d, c) => (c.kind === "total" ? d.total
    : d.line ? x.grains[c.grain].lines[d.line]?.[c.at] : x.grains[c.grain].rows[c.at]?.[d.field]);
  const allShut = !!(shut.members && shut.revenue && shut.costs);
  // the tallest month of the plan, for the bars over the columns (geometry)
  const peak = Math.max(1, ...x.grains.month.rows.map((r) => Math.max(r.revenue, r.costs)));
  const edge = (c, dark) => (c.kind === "month" ? "transparent" : dark ? alpha(L.paper, 0.2) : L.ruleHeader);

  return (
    <PlanStep n={4} dot={PLAN_COLOR[x.key]} title={`The ${x.label} plan, line by line`} pad={0} gap={0}
              hint="Every month of the plan, in dollars. Close a group or a quarter to see just its total. Click any number to see how it was worked out."
              right={<div role="group" aria-label="Which plan to show" style={{ display: "inline-flex", gap: 4, flexWrap: "wrap" }}>
                {p.plans.map((y) => <PlanChip key={y.key} big plan={y.key} label={y.label} on={y.key === x.key}
                                              onClick={() => setPick(y.key)} />)}</div>}>
      <DollarBar x={x} owner={p.owner} />
      <div style={{ display: "flex", alignItems: "center", gap: "10px 14px", flexWrap: "wrap", padding: "10px 20px",
                    borderBottom: `1px solid ${L.ruleHeader}`, color: L.body }}>
        <span>Show</span>
        <Segs label="How much time each column covers" style={{ gap: 3 }}
              value={view.pressed.months ? "months" : view.pressed.quarters ? "quarters" : view.pressed.year ? "year" : null}
              onChange={(m) => setCols(preset(m))}
              options={[["Months", "months"], ["Quarters", "quarters"], ["Year", "year"]]} />
        <span style={{ flex: 1 }} />
        {allShut
          ? <Btn icon="rowsOpen" height={32} onClick={() => setShut({})}>Open all groups</Btn>
          : <Btn icon="rowsClose" height={32} onClick={() => setShut({ members: true, revenue: true, costs: true })}>
              Close all groups</Btn>}
      </div>

      <div style={{ overflowX: "auto" }}>
        <div role="table" aria-label={`The ${x.label} plan, line by line`} style={{ minWidth: view.minWidth }}>
          {/* one stacked bar over each column: costs in stone, what is left in green on top, costs beyond revenue in
              red. Heights are a month's worth of each column over the largest month, so a folded quarter compares. */}
          <div aria-hidden="true" style={{ display: "grid", gridTemplateColumns: view.template, background: L.colHead }}>
            <div className="pl-s" style={{ background: L.colHead, padding: "8px 14px 0", fontSize: 12, lineHeight: 1.45, color: L.body }}>
              Each bar is a month&rsquo;s revenue.<br />
              <span style={{ display: "inline-block", width: 9, height: 9, borderRadius: 2, background: L.outGuide, marginRight: 5 }} />costs
              <span style={{ display: "inline-block", width: 9, height: 9, borderRadius: 2, background: L.sparkLeft, margin: "0 5px 0 12px" }} />what&rsquo;s left</div>
            {view.cols.map((c) => {
              const r = c.kind === "total" ? T : x.grains[c.grain].rows[c.at];
              const n = Math.max(1, c.kind === "month" ? 1 : c.kind === "total" ? x.months : r.months);
              const px = (v) => `${(Math.max(0, v) / n / peak * 36).toFixed(1)}px`;
              const bar = { flex: "none", width: "58%" };
              return (
                <div key={c.key} title={`${c.name}: revenue ${money(r.revenue)}, costs ${money(r.costs)}`}
                     style={{ display: "flex", flexDirection: "column-reverse", alignItems: "center", height: 46, paddingTop: 8,
                              borderLeft: `1px solid ${edge(c)}`, background: c.kind === "total" ? L.totalBand : "transparent" }}>
                  <span style={{ ...bar, background: L.outGuide, height: px(Math.min(r.costs, r.revenue)) }} />
                  <span style={{ ...bar, background: L.sparkLeft, borderRadius: "3px 3px 0 0", height: px(r.revenue - r.costs) }} />
                  <span style={{ ...bar, background: L.sparkLoss, borderRadius: "3px 3px 0 0", height: px(r.costs - r.revenue) }} />
                </div>);
            })}
          </div>
          {view.quarters.length ? (
            <div style={{ display: "grid", gridTemplateColumns: view.template, background: L.colHead }}>
              <div className="pl-s" style={{ background: L.colHead, padding: "9px 14px 0", fontSize: 12, color: L.bodyDim }}>
                Close a quarter into one total</div>
              {view.quarters.map((q) => (
                <div key={q.key} style={{ gridColumn: `span ${q.span}`, padding: "5px 3px 0", borderLeft: `1px solid ${L.ruleHeader}` }}>
                  <Btn expanded={q.open} title={q.title} onClick={() => setCols(toggleQuarter(cols, q.key))}
                       style={{ width: "100%", height: 26, justifyContent: "center", gap: 4, fontSize: 12, padding: "0 4px" }}>
                    <Icon name="expand" size={13} style={{ transform: `rotate(${q.open ? 90 : 0}deg)` }} />{q.label}</Btn>
                </div>))}
              <div style={{ borderLeft: `1px solid ${L.ruleHeader}`, background: L.totalBand }} />
            </div>) : null}
          <div role="row" style={{ display: "grid", gridTemplateColumns: view.template, background: L.colHead,
                                   borderBottom: `1px solid ${L.ruleHeader}` }}>
            <div className="pl-s" role="columnheader" style={{ background: L.colHead, padding: "8px 14px", fontFamily: F.num,
                                                               fontSize: 12, color: L.body }}>Line</div>
            {view.cols.map((c) => (
              <div key={c.key} role="columnheader" title={c.kind === "total" ? undefined : c.name}
                   style={{ padding: "8px 6px", textAlign: "right", whiteSpace: "nowrap", fontFamily: F.num, fontSize: 12,
                            color: L.body, borderLeft: `1px solid ${edge(c)}`,
                            background: c.kind === "total" ? L.totalBand : "transparent" }}>{c.label}</div>))}
          </div>

          {defs.map((d) => {
            const tone = TONE[d.group || d.child];
            const dark = d.band === "take";
            const banded = !!d.group || !!d.band;
            const open = d.group ? !shut[d.group] : null;
            const bg = d.group ? tone.band : dark ? L.deep : d.band === "profit" ? (T.profit < -0.5 ? L.lossBg : L.leftBand) : L.paper;
            const at = explain && explain.row === d.key ? view.cols.find((c) => c.key === explain.col) : null;
            const ex = at ? why(p, x, d, at, FMT[d.fmt](Number(figure(d, at)) || 0), WORDS) : null;
            return (<Fragment key={d.key}>
              <div role="row" style={{ display: "grid", gridTemplateColumns: view.template, minHeight: banded ? 38 : 34,
                                                   borderTop: `1px solid ${dark ? L.deep : L.ruleGroup}`, background: bg }}>
                <div className="pl-s" role="rowheader" style={{
                  display: "flex", alignItems: "center", gap: 7, minWidth: 0, background: bg,
                  padding: `0 6px 0 ${d.child ? 34 : d.group ? 6 : 14}px`,
                  borderRight: `1px solid ${dark ? L.deep : banded ? "transparent" : L.track}`,
                  boxShadow: d.child ? `inset 3px 0 0 ${tone.guide}` : "none" }}>
                  {d.group ? (
                    <Btn quiet expanded={open} onClick={() => setShut({ ...shut, [d.group]: !shut[d.group] })}
                         style={{ height: 30, padding: "0 8px 0 4px", gap: 6, fontWeight: 600, color: L.deep }}>
                      <Icon name="expand" style={{ transform: `rotate(${open ? 90 : 0}deg)` }} />
                      <span aria-hidden="true" style={{ flex: "none", width: 20, height: 20, borderRadius: "50%", display: "flex",
                        alignItems: "center", justifyContent: "center", background: tone.chip, color: tone.ink }}>
                        <Icon name={tone.icon} size={13} /></span>
                      {d.label}<span style={{ fontWeight: 400, fontSize: 12, color: L.body }}>{d.hint}</span>
                    </Btn>
                  ) : d.child ? (
                    <a href={`#${d.to}`} title={`${d.label}: see what drives it`}
                       onClick={(e) => { e.preventDefault(); jumpTo(d.to, true); }}
                       style={{ minWidth: 0, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap", fontSize: 12.5,
                                color: L.body, textDecoration: "underline", textDecorationColor: L.outGuide,
                                textUnderlineOffset: 3 }}>{d.label}</a>
                  ) : (<>
                    <span style={{ whiteSpace: "nowrap", fontWeight: d.band ? 600 : 400,
                                   color: dark ? L.onDeep : d.dim ? L.bodyDim : L.deep }}>{d.label}</span>
                    {d.hint ? <span style={{ whiteSpace: "nowrap", fontSize: 12, color: dark ? L.onDeepPct : L.body }}>{d.hint}</span>
                      : null}
                  </>)}
                </div>
                {view.cols.map((c) => {
                  const v = Number(figure(d, c)) || 0;
                  const last = c.kind === "total";
                  let fg = dark ? L.onDeep : L.deep;
                  let cbg = last ? (dark ? alpha(L.paper, 0.1) : alpha(L.deep, 0.045)) : "transparent";
                  if (d.diff) {
                    fg = v < -0.5 ? L.flagDeep : v > 0.5 ? L.accentDeep : L.bodyDim;
                    cbg = v < -0.5 ? L.shortCell : v > 0.5 ? L.overCell : cbg;
                  } else if (d.loss && v < -0.5) fg = dark ? L.onDeepLoss : L.loss;
                  else if (!dark && (d.dim || Math.abs(v) < 0.05)) fg = L.bodyDim;
                  // geometry from two server figures: the line's total over its group's
                  const share = last && d.share > 0 && v > 0 ? Math.min(100, v / d.share * 100) : 0;
                  const text = FMT[d.fmt](v);
                  const sel = !!explain && explain.row === d.key && explain.col === c.key;
                  return (
                    <div key={c.key} role="cell" style={{ position: "relative", display: "flex",
                                                         borderLeft: `1px solid ${edge(c, dark)}`, background: cbg }}>
                      {share > 0.5 ? <span aria-hidden="true" style={{ position: "absolute", right: 0, top: 7, bottom: 7,
                        borderRadius: "3px 0 0 3px", width: `${share.toFixed(1)}%`, background: tone.bar }} /> : null}
                      <Figure dark={dark} on={sel} label={`${d.label}, ${c.name}: ${text}. How it was worked out.`}
                              onClick={() => setExplain(sel ? null : { row: d.key, col: c.key })}
                              style={{ color: fg, fontWeight: banded || last || d.diff ? 600 : 400 }}>{text}</Figure>
                    </div>);
                })}
              </div>
              {ex ? (
                <div style={{ borderTop: `1px solid ${L.accentEdge}`, background: L.accentBg }}>
                  <div className="pl-s" role="status" style={{ display: "flex", gap: 12, alignItems: "flex-start",
                                                              padding: "12px 16px", maxWidth: 820 }}>
                    <Icon name="help" style={{ color: L.accentInk, marginTop: 3 }} />
                    <div style={{ flex: 1, minWidth: 0, display: "flex", flexDirection: "column", gap: 3 }}>
                      <div style={{ fontFamily: F.num, fontSize: 14, color: L.deep }}>
                        <strong style={{ fontWeight: 600 }}>{ex.title}:</strong> {ex.value}</div>
                      <div style={{ color: L.accentDeep }}>{ex.body}</div>
                      {ex.button ? <Btn href={`#${ex.button.to}`} iconAfter="arrow" height={30}
                                        onClick={() => jumpTo(ex.button.to, ex.button.flash === ex.button.to ? true : ex.button.flash)}
                                        style={{ alignSelf: "flex-start", marginTop: 5 }}>{ex.button.text}</Btn> : null}
                    </div>
                    <IconBtn icon="close" label="Close this explanation" onClick={() => setExplain(null)}
                             style={{ width: 30, height: 30 }} />
                  </div>
                </div>) : null}
            </Fragment>);
          })}
        </div>
      </div>

      <div style={{ display: "flex", alignItems: "center", gap: 10, flexWrap: "wrap", padding: "10px 20px 12px",
                    borderTop: `1px solid ${L.ruleHeader}` }}>
        <span style={{ flex: 1, minWidth: 240, fontSize: 12.5, color: L.body }}>
          Click a line&rsquo;s name to jump to the assumption behind it.</span>
        <NextLink to={5} style={{ marginLeft: 0 }}>Next: what the plan assumes</NextLink>
      </div>
    </PlanStep>
  );
}
