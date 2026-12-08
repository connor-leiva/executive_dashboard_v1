/* Step 2: what it has to make (build guide §6.2). The sentence with its two fields, the answer as a band with the
   members bar, three facts, and the partner note. Every figure is the server's (floor, partner). */
import { F, L, Loss, alpha, money } from "../kit.jsx";
import { Btn, Field, NextLink, PlanStep, Say } from "./controls.jsx";
import { PLAN_COLOR, num, pct, stampOf } from "./format.js";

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
      </div>
      <div style={{ background: L.totalBand, border: `1px solid ${L.ruleInner}`, borderRadius: 12, padding: "18px 20px 16px",
                    display: "flex", flexDirection: "column", gap: 6 }}>
        {f.members_needed != null ? (<>
          <div style={{ color: L.body }}>So {p.short} has to make <strong style={{ color: L.deep }}>
            {money(f.profit_needed)}</strong> of profit a year. That takes</div>
          <div style={{ display: "flex", alignItems: "baseline", gap: 12, flexWrap: "wrap" }}>
            <span style={{ fontFamily: F.num, fontSize: 38, fontWeight: 600, letterSpacing: "-.025em", color: L.deep,
                           lineHeight: 1.1, fontVariantNumeric: "tabular-nums" }}>{num(f.members_needed)} members</span>
            <span style={{ color: L.body }}>at {money(price)} a year each, with today&rsquo;s costs, held for a year.</span>
          </div>
          {f.bar ? <MembersBar f={f} /> : null}
        </>) : (
          <div style={{ fontSize: 15, color: L.deep }}>No number of members gets there at these prices and costs. Each
            member adds {money(f.per_member)} to a year&rsquo;s profit.</div>)}
      </div>
      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(min(250px, 100%), 1fr))", gap: 12 }}>
        <Fact ground={L.series1Tint} dot={PLAN_COLOR.floor} label={`At ${num(f.floor_members)} members, the Floor plan`}
              value={<>{money(f.at_floor.take)} a year<Loss v={f.at_floor.take} /></>}>
          {meets ? <span style={{ color: L.accentDeep }}>That gets {owner} to the number.</span>
            : <>That is {money(f.short_at_floor)} short.{f.price_needed != null ? <> For {num(f.floor_members)} members to
                get there, each would pay {money(f.price_needed)} a year.</> : null}</>}
        </Fact>
        <Fact ground={L.inSoft} dot={L.accentInk} label={`Today, at ${num(f.members_now)} members`}
              value={<span style={{ color: Math.round(f.at_today.take) < 0 ? L.loss : L.deep }}>
                {money(f.at_today.take)} a year<Loss v={f.at_today.take} /></span>}>
          What {owner} would take home if nothing changed, at the plan&rsquo;s price.
        </Fact>
        <Fact ground={L.totalBand} label="Each member adds" value={`${money(f.per_member)} to a year’s profit`}>
          After serving them and replacing the ones who leave. The year costs {money(f.base)} before the first member.
        </Fact>
      </div>
      {p.partner ? (
        <Say>The books also give {p.partner.name} {pct(p.partner.rate)} of this company&rsquo;s profit (see Decisions). With{" "}
          {owner} at {pct(s.owner_share.value)}, that is {pct(p.partner.with_owner)} spoken for.
          {p.partner.over ? <strong style={{ color: L.loss }}> That is more than all of it. Check the two agree.</strong> : null}
        </Say>) : null}
      <NextLink to={3}>Next: three plans</NextLink>
    </PlanStep>
  );
}

/* One of the three facts under the answer: a tinted panel with a dot, a figure and a sentence. */
function Fact({ ground, dot, label, value, children }) {
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 2, padding: "11px 14px", borderRadius: 10, background: ground }}>
      <div style={{ display: "flex", alignItems: "center", gap: 7, fontSize: 12, color: L.body }}>
        {dot ? <span aria-hidden="true" style={{ width: 9, height: 9, borderRadius: "50%", background: dot }} /> : null}{label}</div>
      <div style={{ fontFamily: F.num, fontSize: 19, color: L.deep, fontVariantNumeric: "tabular-nums" }}>{value}</div>
      <div style={{ fontSize: 12.5, color: L.body }}>{children}</div>
    </div>
  );
}

/* The members bar (floor.bar, counted on the server): today's members, what the Floor plan adds, and either what is
   still to find or what the Floor plan has to spare, with a marker where the need sits. Widths are geometry. */
const HATCH = { backgroundColor: L.shortHatch, boxShadow: `inset 0 0 0 1px ${L.flagRing}`,
                backgroundImage: `repeating-linear-gradient(135deg, ${alpha(L.flagDeep, 0.32)} 0 2px, transparent 2px 8px)` };
function MembersBar({ f }) {
  const b = f.bar, all = Math.max(1, b.today + b.gain + b.gap + b.spare);
  const at = Math.max(0, Math.min(100, f.members_needed / all * 100));
  const segs = [
    { n: b.today, text: num(b.today), legend: `${num(b.today)} members today`, look: { background: L.accentInk, color: L.paper } },
    { n: b.gain, text: `+${num(b.gain)}`, legend: `+${num(b.gain)} on the Floor plan`, look: { background: L.series1Soft, color: L.deep } },
    { n: b.gap, text: num(b.gap), legend: `${num(b.gap)} still to find`, look: { ...HATCH, color: L.flagDeep } },
    { n: b.spare, text: `+${num(b.spare)}`, legend: `${num(b.spare)} to spare on the Floor plan`,
      look: { background: L.series1Faint, boxShadow: `inset 0 0 0 1px ${L.series1Soft}`, color: L.deep } },
  ].filter((x) => x.n > 0);
  const swatch = (look) => { const { color, ...ground } = look; return ground; };
  return (
    <div style={{ marginTop: 8, display: "flex", flexDirection: "column", gap: 7 }}>
      <div aria-hidden="true" style={{ position: "relative", height: 19 }}>
        <span style={{ position: "absolute", bottom: 0, whiteSpace: "nowrap", fontSize: 12, fontWeight: 600, color: L.deep,
                       left: `${at.toFixed(2)}%`, transform: at > 90 ? "translateX(-100%)" : at < 8 ? "none" : "translateX(-50%)" }}>
          It takes {num(f.members_needed)}</span></div>
      <div role="img" style={{ position: "relative", display: "flex", gap: 2, height: 30 }}
           aria-label={`${num(b.today)} members today. The Floor plan reaches ${num(f.floor_members)}. It takes ${num(f.members_needed)}.`}>
        {segs.map((x, i) => (
          <div key={x.legend} style={{ flex: `${x.n} 1 0%`, minWidth: 0, display: "flex", alignItems: "center",
            justifyContent: "center", fontFamily: F.num, fontSize: 13, fontWeight: 600, overflow: "hidden",
            borderRadius: `${i === 0 ? 8 : 3}px ${i === segs.length - 1 ? "8px 8px" : "3px 3px"} ${i === 0 ? 8 : 3}px`, ...x.look }}>
            {x.n / all >= 0.05 ? x.text : ""}</div>))}
        <span aria-hidden="true" style={{ position: "absolute", top: -5, bottom: -5, width: 2, marginLeft: -1, borderRadius: 1,
                                          background: L.deep, left: `${at.toFixed(2)}%` }} />
      </div>
      <div style={{ display: "flex", flexWrap: "wrap", gap: "6px 18px", fontSize: 12.5, color: L.body }}>
        {segs.map((x) => (
          <span key={x.legend} style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
            <span aria-hidden="true" style={{ flex: "none", width: 12, height: 12, borderRadius: 3, ...swatch(x.look) }} />
            {x.legend}</span>))}
      </div>
    </div>
  );
}
