/* Step: every assumption. */
import { Bar, Button, Chip, Controls, EYEBROW, F, L, Loss, NUM, Note, NumberField, Panel, Pill, SaveLine, Seg, Sheet,
         change, dayLabel, inputStyle, keyLabel, money, reasonOf, shortOf } from "../kit.jsx";
import { BUCKET, PLAN_COLOR, UNIT, cell, dec1, head, num, pct, row, stampOf } from "./format.js";
import { MonthSelect, Stat, TextField } from "./parts.jsx";
import { NextLink, PlanStep } from "./controls.jsx";

export default function Assumptions({ p, can, save, set, at, months }) {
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
    return t.joins_month >= 1 ? `today's pace over about ${num(t.joins_month)} new members a month`
      : "today's pace, with fewer than one new member a month";
  };
  const costLines = p.lines_all.costs;
  return (
    <PlanStep n={5} title="What the plan assumes"
              hint="Every number above comes from these. Change one and the page tells you what moved.">
      <div style={{ display: "grid", gap: 8, fontFamily: F.body, fontSize: 13, color: L.body }}>
        {items.map(([k, label, prefix, suffix, width]) => (
          <div key={k} style={{ ...row, justifyContent: "space-between", borderBottom: `1px solid ${L.ruleLine}`,
                                paddingBottom: 7 }}>
            <span style={{ minWidth: 240, flex: "1 1 240px" }}>{label}</span>
            <NumberField value={s[k].value} prefix={prefix} suffix={suffix} width={width} disabled={!can} label={label}
                         onSave={(v) => set(k, v)} />
            <span style={{ flex: "1 1 260px", fontSize: 12, color: s[k].set ? L.infoInk : L.bodyDim }}>
              {s[k].set ? `${stampOf(s[k].stamp) || "Set here"} · started at ${prefix || ""}${num(s[k].default)}${suffix || ""}`
                : `Starts from ${s[k].source}`}</span>
            {can && s[k].set ? <Button onClick={() => set(k, null)}>Reset</Button> : <span style={{ width: 58 }} />}
          </div>))}
      </div>

      <div style={{ fontFamily: F.body, fontSize: 13, color: L.body }}>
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
                <span style={{ fontWeight: 400, color: L.bodyDim, fontSize: 12 }}> · {l.side === "revenue" ? "revenue" : "cost"}</span>
                {l.uncertain ? <span style={{ display: "block", fontWeight: 400, fontSize: 12, color: L.flagDeep }}>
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
                <span style={{ marginLeft: 6, fontSize: 12, color: L.bodyDim }}>{UNIT[l.bucket]}</span></td>
              <td style={{ ...cell, fontSize: 12, color: l.set ? L.infoInk : L.bodyDim }}>{from(l)}
                {l.flag ? <span style={{ display: "block", color: L.flagDeep }}>{l.flag}</span> : null}</td>
              <td style={{ ...cell, textAlign: "right" }}>{can && l.set ? <Button onClick={() => putLine(l, null)}>Reset</Button> : null}</td>
            </tr>))}</tbody>
        </table>
      </div>
      {p.refund_lines.length ? <div style={{ fontFamily: F.body, fontSize: 12, color: L.bodyDim }}>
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
      <NextLink to={6}>Next: lock it as the budget</NextLink>
    </PlanStep>
  );
}

function ItemList({ title, can, list, lines, blank, onSave, said, field, empty }) {
  const put = (i, patch) => onSave(list.map((x, j) => (j === i ? { ...x, ...patch } : x)));
  return (
    <div style={{ paddingTop: 12, borderTop: `1px solid ${L.ruleInner}`, display: "grid", gap: 7,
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
        </div>)) : <span style={{ color: L.bodyDim }}>{empty}</span>}
      {can && list.length < 12 ? <div><Button onClick={() => onSave([...list, blank])}>Add one</Button></div> : null}
    </div>
  );
}
