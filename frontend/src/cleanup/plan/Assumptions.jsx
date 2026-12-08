/* Step 5: what the plan assumes. Every input on one grid with one field width and its units inside the box (build
   guide §6.5): the basics, how each line grows, costs that start as members grow, one-time costs, and last the two
   settings that only decide what Plan vs actual flags. The target and the owner's share are typed in step 2 only (D7);
   here they are text with a way back. Someone who only reads sees every value as text, with no box (§5.5). */
import { F, L, money } from "../kit.jsx";
import { Btn, Check, Field, IconBtn, MonthSelect, NextLink, PlanStep, Segs, Select, Sub, TextField, jumpTo } from "./controls.jsx";
import { BUCKET, UNIT, num, pct, slug, stampOf } from "./format.js";
import { Icon } from "./icons.jsx";

const GRID = "minmax(200px, 1.1fr) 150px minmax(180px, 1.5fr) 96px";
const LINES = "minmax(150px, 1.1fr) 96px 272px 150px minmax(130px, 1fr) 40px";
const colHead = { display: "grid", gap: "6px 16px", padding: "6px 8px", borderBottom: `1px solid ${L.ruleHeader}`,
                  fontFamily: F.num, fontSize: 12, color: L.bodyDim };
const name = { color: L.deep, fontWeight: 500 };
const small = { fontSize: 12, color: L.bodyDim };

/* "Set by Sam, Dec 4, started at $20,000", or "Starts from what the members on record pay". */
function From({ s, unit }) {
  const started = unit === "$" ? money(s.default) : unit === "%" ? pct(s.default) : num(s.default);
  return <div style={{ fontSize: 12, color: s.set ? L.infoInk : L.bodyDim }}>
    {s.set ? `${stampOf(s.stamp) || "Set here"}, started at ${started}` : `Starts from ${s.source}`}</div>;
}

/* One setting on the grid: its name and a help line, the field, where it comes from, Reset. */
function Setting({ k, label, help, unit, s, can, set, top, after }) {
  return (
    <div id={`a-${k}`} style={{ display: "grid", gridTemplateColumns: GRID, gap: "6px 16px", alignItems: "center",
      padding: "9px 8px", borderRadius: 8, [top ? "borderTop" : "borderBottom"]: `1px solid ${L.ruleGroup}` }}>
      <div style={{ minWidth: 0 }}><div style={name}>{label}</div><div style={small}>{help}</div></div>
      <Field value={s.value} unit={unit} label={label} readOnly={!can} onSave={(v) => set(k, v)} />
      <From s={s} unit={unit} />
      <div style={{ display: "flex", justifyContent: "flex-end" }}>
        {can && s.set ? <Btn quiet icon="undo" onClick={() => set(k, null)} title="Back to where it started" height={32}
                             style={{ padding: "0 9px" }}>Reset</Btn> : null}
      </div>
      {after ? <div style={{ gridColumn: "1 / -1" }}>{after}</div> : null}
    </div>
  );
}

/* A setting typed in step 2, shown here as text with a way back to it. */
function InStepTwo({ label, value }) {
  return (
    <div style={{ display: "grid", gridTemplateColumns: GRID, gap: "6px 16px", alignItems: "center", padding: "9px 8px",
                  borderBottom: `1px solid ${L.ruleGroup}` }}>
      <div style={name}>{label}</div>
      <div style={{ textAlign: "right", paddingRight: 26, fontFamily: F.num, fontSize: 14, color: L.deep,
                    fontVariantNumeric: "tabular-nums" }}>{value}</div>
      <div style={small}>Set in step 2</div>
      <div style={{ display: "flex", justifyContent: "flex-end" }}>
        <Btn quiet icon="arrowUp" href="#s2" onClick={() => jumpTo("s2")} height={32} style={{ padding: "0 9px" }}>Change</Btn>
      </div>
    </div>
  );
}

function Choice({ icon, title, children }) {
  return (
    <div style={{ display: "flex", gap: 10, alignItems: "flex-start", border: `1px solid ${L.ruleInner}`, borderRadius: 10,
                  padding: "10px 12px" }}>
      <span aria-hidden="true" style={{ flex: "none", width: 30, height: 30, borderRadius: "50%", background: L.accentBg,
        color: L.accentInk, display: "flex", alignItems: "center", justifyContent: "center" }}><Icon name={icon} /></span>
      <div><strong style={{ color: L.deep }}>{title}</strong><div style={{ fontSize: 12.5, color: L.body }}>{children}</div></div>
    </div>
  );
}

/* The band that splits the lines: money in, then money out. */
function Band({ side }) {
  const inn = side === "revenue";
  return (
    <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap", marginTop: inn ? 8 : 10,
      padding: "7px 10px", borderRadius: 8, background: inn ? L.inBand : L.outBand, color: inn ? L.accentDeep : L.outInk,
      fontWeight: 600 }}>
      <span aria-hidden="true" style={{ flex: "none", width: 22, height: 22, borderRadius: "50%", display: "flex",
        alignItems: "center", justifyContent: "center", background: inn ? L.inChip : L.outEdge,
        color: inn ? L.accentDeep : L.outInk }}><Icon name={inn ? "moneyIn" : "moneyOut"} size={14} /></span>
      {inn ? "Money in" : "Money out"}
      <span style={{ fontWeight: 400, color: L.body }}>{inn ? "other revenue, on top of membership dues"
        : "the cost lines from the books. The bar under each amount is its share of today's costs."}</span>
    </div>
  );
}

export default function Assumptions({ p, can, save, set, at, months, note }) {
  const s = p.settings;
  const owner = p.owner;
  const t = p.today_view;
  const putLine = (l, value) => save([{ path: at("lines", l.line), value }], { where: `a-l-${slug(l.line)}` });
  const from = (l) => {
    if (l.set) return stampOf(l.stamp) || "set here";
    if (l.bucket === "fixed") return `today's pace (${t.label})`;
    if (l.bucket === "member") return `today's pace over ${num(t.members)} members`;
    return t.joins_month >= 1 ? `today's pace over about ${num(t.joins_month)} new members a month`
      : "today's pace, with fewer than one new member a month";
  };
  /* Under a line's name: its share of today's costs (the server's `share_today`), or what the books hold of it. */
  const under = (l) => {
    if (l.uncertain) return "Not identified in the books yet";
    if (l.side === "revenue") return l.avg ? "on the books today" : "nothing on the books yet";
    if (l.share_today == null) return "";
    if (!l.avg) return "nothing spent today";
    return l.share_today < 1 ? "under 1% of today's costs" : `${num(l.share_today)}% of today's costs`;
  };
  const costLines = p.lines_all.costs;
  const firstOf = (side) => p.lines.findIndex((l) => l.side === side);
  const iRev = firstOf("revenue"), iCost = firstOf("cost");
  return (
    <PlanStep n={5} title="What the plan assumes" pad="14px 12px 18px" gap={22}
              hint="Every number above comes from these. Change one and the page tells you what moved.">

      <div style={{ display: "flex", flexDirection: "column" }}>
        <Sub style={{ margin: "0 8px 6px" }}>The basics</Sub>
        <div aria-hidden="true" style={{ ...colHead, gridTemplateColumns: GRID }}>
          <span>Assumption</span><span style={{ textAlign: "right", paddingRight: 26 }}>Value</span>
          <span>Where it comes from</span><span /></div>
        <Setting k="price" label="What a member pays a year" help="The yearly price of one membership." unit="$"
                 s={s.price} can={can} set={set} after={note?.("a-price")} />
        <Setting k="renew_pct" label="Members who renew" help="Of the members due to renew, how many stay." unit="%"
                 s={s.renew_pct} can={can} set={set} after={note?.("a-renew_pct")} />
        <Setting k="refunds_pct" label="Refunds" help="How much of the dues gets refunded." unit="%"
                 s={s.refunds_pct} can={can} set={set} after={note?.("a-refunds_pct")} />
        <InStepTwo label={`What ${owner} needs a year, before taxes`} value={money(s.target.value)} />
        <InStepTwo label={`${owner}'s share of the profit`} value={pct(s.owner_share.value)} />
      </div>

      <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
        <div style={{ margin: "0 8px" }}>
          <Sub>How each line grows</Sub>
          <p style={{ margin: "2px 0 0", color: L.body, maxWidth: "78ch" }}>Every line starts as fixed, the same each month
            at today&rsquo;s pace, which is how the books spend today. Move the ones that grow with members.</p>
        </div>
        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(min(240px, 100%), 1fr))", gap: 10,
                      margin: "0 8px" }}>
          <Choice icon="equals" title="Fixed">The same every month, however many members. Salaries, software, the
            office.</Choice>
          <Choice icon="person" title="A member">That much a month for every member. Card fees, gifts, seats.</Choice>
          <Choice icon="personPlus" title="A new member">That much once, when each one joins. Commissions,
            onboarding.</Choice>
        </div>
        <div style={{ overflowX: "auto" }}>
          <div style={{ minWidth: 898 }}>
            <div aria-hidden="true" style={{ ...colHead, gridTemplateColumns: LINES, gap: "6px 12px" }}>
              <span>Line</span><span style={{ textAlign: "right" }}>Today, a month</span><span>How it grows</span>
              <span style={{ textAlign: "right", paddingRight: 26 }}>Amount</span><span>What that means</span><span /></div>
            {p.lines.map((l, i) => {
              const sub = under(l);
              const choices = (l.side === "revenue" ? ["fixed", "member"] : ["fixed", "member", "new"])
                .map((b) => [BUCKET[b], b]);
              return (
                <div key={l.line}>
                  {i === iRev ? <Band side="revenue" /> : null}
                  {i === iCost ? <Band side="cost" /> : null}
                  <div id={`a-l-${slug(l.line)}`} style={{ display: "grid", gridTemplateColumns: LINES, gap: "6px 12px",
                    alignItems: "center", padding: 8, borderBottom: `1px solid ${L.ruleGroup}`, borderRadius: 8,
                    background: l.flag ? L.flagBg : undefined }}>
                    <div style={{ minWidth: 0 }}>
                      <div style={name}>{l.line}</div>
                      {sub ? <div style={{ fontSize: 12, color: l.uncertain ? L.flagDeep : L.bodyDim }}>{sub}</div> : null}
                    </div>
                    <div>
                      <div style={{ textAlign: "right", fontFamily: F.num, fontVariantNumeric: "tabular-nums",
                                    color: L.body }}>{money(l.avg)}</div>
                      {l.side === "cost" && l.share_today != null ? (
                        <div aria-hidden="true" style={{ display: "flex", justifyContent: "flex-end", marginTop: 4, height: 5,
                                                         borderRadius: 3, background: L.track }}>
                          <div style={{ height: 5, borderRadius: 3, background: L.outMark,
                                        width: `${Math.max(0, Math.min(100, l.share_today))}%` }} /></div>) : null}
                    </div>
                    {can ? <Segs label={`${l.line}: how it grows`} value={l.bucket} cols="0.75fr 1fr 1.3fr" options={choices}
                                 onChange={(b) => putLine(l, { bucket: b, amount: null })} cell={{ height: 30, fontSize: 12.5 }} />
                      : <div style={{ color: L.deep }}>{BUCKET[l.bucket]}</div>}
                    <Field value={l.amount} unit="$" label={`${l.line}: amount`} readOnly={!can}
                           onSave={(v) => putLine(l, { bucket: l.bucket, amount: v })} />
                    <div style={{ minWidth: 0 }}>
                      <div style={{ color: L.body }}>{UNIT[l.bucket]}</div>
                      <div style={{ fontSize: 12, color: l.set ? L.infoInk : L.bodyDim }}>{from(l)}</div>
                      {l.flag ? <div style={{ fontSize: 12, color: L.flagDeep }}>{l.flag}</div> : null}
                    </div>
                    <div style={{ display: "flex", justifyContent: "flex-end" }}>
                      {can && l.set ? <IconBtn icon="undo" label="Reset this line" title="Reset: back to fixed, at today's pace"
                                               onClick={() => putLine(l, null)} /> : null}
                    </div>
                    {note?.(`a-l-${slug(l.line)}`, { gridColumn: "1 / -1" })}
                  </div>
                </div>);
            })}
          </div>
        </div>
        {p.refund_lines.length ? <div style={{ ...small, margin: "0 8px" }}>
          {p.refund_lines.join(" and ")} {p.refund_lines.length === 1 ? "is" : "are"} the refunds rate above, not a
          line.</div> : null}
      </div>

      <CostList id="steps" title="Costs that start as members grow" can={can} list={p.steps} lines={costLines} max={12}
                said="A cost that begins once a plan reaches a member count. A second hire at 120 members, say: it costs nothing until the plan gets there."
                placeholder="A second hire" add="Add a cost that starts later" note={note?.("steps")}
                cols="22px minmax(140px, 1.2fr) minmax(170px, 1fr) 150px auto 84px auto 36px"
                blank={{ label: "", line: costLines[0], amount: 0, at: 120, on: true }}
                onSave={(v, o) => set("steps", v, o)}
                tail={(x, put) => <>
                  <span>a month, from</span>
                  <Field value={x.at} width={84} label={`${x.label || "This cost"}: from how many members`} readOnly={!can}
                         onSave={(v) => put({ at: v })} plain />
                  <span>members</span></>} />

      <CostList id="once" title="One-time costs" can={can} list={p.once} lines={costLines} max={24}
                said="A cost that lands on one month. A retreat, a launch, a new website."
                placeholder="The summer retreat" add="Add a one-time cost" note={note?.("once")}
                cols="22px minmax(140px, 1.2fr) minmax(170px, 1fr) 150px auto 130px 36px"
                blank={{ label: "", line: costLines[0], amount: 0, key: p.period.start, on: true }}
                onSave={(v, o) => set("once", v, o)}
                tail={(x, put) => <>
                  <span>in</span>
                  <MonthSelect value={x.key} options={months.includes(x.key) ? months : [x.key, ...months]} readOnly={!can}
                               width="100%" label={`${x.label || "This cost"}: which month`} onChange={(v) => put({ key: v })} /></>} />

      <div style={{ display: "flex", flexDirection: "column" }}>
        <div style={{ margin: "0 8px 6px" }}>
          <Sub>When Plan vs actual raises a flag</Sub>
          <p style={{ margin: "2px 0 0", color: L.body, maxWidth: "78ch" }}>These two do not change the plan. They decide how
            far off a line has to be before it gets marked.</p>
        </div>
        <Setting top k="over_pct" label="Flag a line that runs over by more than" unit="%" s={s.over_pct} can={can} set={set}
                 help="Plan vs actual marks a line once it is this far over." after={note?.("a-over_pct")} />
        <Setting top k="over_min" label="and by at least" unit="$" s={s.over_min} can={can} set={set}
                 help="So small lines do not raise a flag over a few dollars." after={note?.("a-over_min")} />
      </div>
      <NextLink to={6} style={{ marginLeft: 0 }}>Next: lock it as the budget</NextLink>
    </PlanStep>
  );
}

/* Costs added on top of the lines: the tick, the name, the cost line it sits on, the amount, when, a remove button. */
function CostList({ id, title, said, can, list, lines, blank, onSave, tail, cols, placeholder, add, max, note }) {
  const put = (i, patch) => onSave(list.map((x, j) => (j === i ? { ...x, ...patch } : x)));
  return (
    <div id={id} style={{ display: "flex", flexDirection: "column", gap: 8, margin: "0 8px" }}>
      <div>
        <Sub>{title}</Sub>
        <p style={{ margin: "2px 0 0", color: L.body, maxWidth: "78ch" }}>{said}</p>
      </div>
      {note}
      {list.length ? (
        <div style={{ overflowX: "auto", display: "flex", flexDirection: "column", gap: 8, padding: 3, margin: -3 }}>
          {list.map((x, i) => (
            <div key={i} style={{ display: "grid", gridTemplateColumns: cols, gap: 10, alignItems: "center", minWidth: 760 }}>
              <Check checked={x.on} disabled={!can} label={`Count ${x.label || "this cost"} in the plan`}
                     onChange={(on) => put(i, { on })} />
              <TextField value={x.label} readOnly={!can} label="What it is" width="100%" placeholder={placeholder}
                         onSave={(v) => put(i, { label: v })} />
              <Select value={x.line} options={lines.map((l) => [l, l])} readOnly={!can} width="100%"
                      label={`${x.label || "This cost"}: which cost line it sits on`} onChange={(v) => put(i, { line: v })} />
              <Field value={x.amount} unit="$" width="100%" label={`${x.label || "This cost"}: amount`} readOnly={!can}
                     onSave={(v) => put(i, { amount: v })} />
              {tail(x, (patch) => put(i, patch))}
              {can ? <IconBtn icon="bin" label="Remove this cost" onClick={() => onSave(list.filter((_, j) => j !== i))} />
                : <span />}
            </div>))}
        </div>) : <div style={{ fontSize: 12.5, color: L.bodyDim }}>None yet.</div>}
      {can && list.length < max ? <Btn icon="plus" style={{ alignSelf: "flex-start" }}
        onClick={() => onSave([...list, blank], { note: "Added. Give it a name and an amount." })}>{add}</Btn> : null}
    </div>
  );
}
