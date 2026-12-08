/* Books Cleanup · Plan -- this page's own controls: 36 high, units inside the box, an icon beside the word. Every
   button, input and select on the page is drawn here (build guide §8.1, check C3), so kit.jsx and the other tabs do
   not move (D14). Hover and focus need CSS: the classes are in PLAN_CSS, built from theme.js tokens. */
import { useEffect, useRef, useState } from "react";
import { F, L, alpha, keyLabel, money } from "../kit.jsx";
import { PLAN_COLOR, PLAN_TINT } from "./format.js";
import { Icon } from "./icons.jsx";

/* ── the page's CSS ─────────────────────────────────────────────────────────────────────────────
   The layout switch is a container query on the page's root, so it answers to the width the Panel gives the page and
   not to the window (§4.1). `display` for the rail and the strip lives in these classes, never in an inline style. */
export const PLAN_CSS = `
  .pl-root { container: plan / inline-size; font-family: ${F.body}; font-size: 13px; line-height: 1.5; color: ${L.body}; }
  .pl-root *, .pl-root *::before, .pl-root *::after { box-sizing: border-box; }
  .pl-root a { color: ${L.accentInk}; }
  .pl-root a:hover { color: ${L.deep}; }
  .pl-root button, .pl-root input, .pl-root select { font: inherit; color: inherit; }
  .pl-root button { cursor: pointer; }
  .pl-root button:disabled { cursor: default; }
  .pl-bare { font: inherit; color: inherit; margin: 0; }
  .pl-root :focus-visible { outline: 2px solid ${L.deep}; outline-offset: 2px; }
  .pl-root h2, .pl-root h3, .pl-root p { margin: 0; }

  .pl-strip { display: none; }
  .pl-cols { --pl-jump: 14px; }
  .pl-cols [id] { scroll-margin-top: var(--pl-jump); }
  @container plan (max-width: 1347px) { .pl-rail { display: none; } .pl-strip { display: flex; } .pl-cols { --pl-jump: 66px; } }
  @container plan (max-width: 1099px) { .pl-strip .pl-step-name { display: none; } }
  @container plan (max-width: 939px) { .pl-cols { --pl-jump: 96px; } }
  @container plan (min-width: 1348px) { .pl-rail { position: sticky; top: 14px; max-height: calc(100vh - 28px); overflow: auto; } }

  .pl-b { display: inline-flex; align-items: center; gap: 7px; height: 36px; padding: 0 13px; border-radius: 8px;
          border: 1px solid ${L.ruleSection}; background: ${L.paper}; color: ${L.body}; font-weight: 600; font-size: 13px;
          white-space: nowrap; text-decoration: none; }
  .pl-b:hover { background: ${L.colHead}; border-color: ${L.fieldEdge}; color: ${L.deep}; }
  .pl-b.p { background: ${L.deep}; border-color: ${L.deep}; color: ${L.onDeep}; }
  .pl-b.p:hover { background: ${L.deepHover}; color: ${L.paper}; }
  .pl-b.q { border-color: transparent; background: transparent; color: ${L.body}; }
  .pl-b.q:hover { background: ${L.track}; }
  .pl-root a.pl-b { color: ${L.body}; }
  .pl-root a.pl-b:hover { color: ${L.deep}; }
  .pl-b[aria-pressed=true], .pl-b[aria-pressed=true]:hover { background: ${L.deep}; border-color: ${L.deep}; color: ${L.onDeep}; }
  .pl-b:disabled { opacity: .45; }
  .pl-b:disabled:hover { background: ${L.paper}; border-color: ${L.ruleSection}; color: ${L.body}; }
  .pl-b.p:disabled:hover { background: ${L.deep}; border-color: ${L.deep}; color: ${L.onDeep}; }
  .pl-b.q:disabled:hover { background: transparent; border-color: transparent; }

  .pl-f { height: 36px; width: 100%; border: 1px solid ${L.fieldEdge}; border-radius: 8px; background: ${L.paper};
          color: ${L.deep}; font-family: ${F.num}; font-size: 14px; font-variant-numeric: tabular-nums; text-align: right;
          padding: 0 26px 0 24px; min-width: 0; }
  .pl-root .pl-f { font-family: ${F.num}; font-size: 14px; color: ${L.deep}; }
  .pl-f:hover { border-color: ${L.deep}; }
  .pl-f::placeholder { color: ${L.muted}; }
  .pl-root select.pl-f, .pl-root .pl-f.t { text-align: left; padding: 0 10px; font-family: ${F.body}; font-size: 13px; }
  .pl-u { position: absolute; top: 0; height: 36px; display: flex; align-items: center; color: ${L.bodyDim};
          font-family: ${F.num}; font-size: 13px; pointer-events: none; }
  .pl-root input[type=range] { width: 100%; height: 24px; margin: 0; accent-color: ${L.deep}; }
  .pl-root input[type=checkbox] { accent-color: ${L.deep}; width: 16px; height: 16px; margin: 0; }

  .pl-x { border: 0; background: none; padding: 0 6px; min-height: 33px; width: 100%; text-align: right; cursor: help;
          border-radius: 4px; white-space: nowrap; }
  .pl-x:hover { background: ${L.accentBg}; box-shadow: inset 0 0 0 1px ${L.accentMuted}; }
  .pl-x.d:hover { background: ${alpha(L.paper, 0.14)}; box-shadow: inset 0 0 0 1px ${L.onDeepPillEdge}; }
  .pl-s { position: sticky; left: 0; z-index: 1; }
  .pl-h { position: absolute; transform: translate(-50%, -50%); border-radius: 50%; border: 2px solid ${L.paper};
          padding: 0; cursor: grab; touch-action: none; box-shadow: 0 1px 3px ${alpha(L.deep, 0.4)}; }
  .pl-h:active { cursor: grabbing; }

  @keyframes pl-fl { from { background: ${L.flagBgHover}; } to { background: transparent; } }
  @media (prefers-reduced-motion: no-preference) { .pl-fl { animation: pl-fl 2.4s ease-out; } }
`;

/* Smooth scrolling only for someone who has not asked for less motion. */
export const calm = () => typeof window !== "undefined" && window.matchMedia
  && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

/* Scroll to a step or a setting's row, and flash the row once (the flash is CSS, and only without reduced motion). */
export function jumpTo(id, flash) {
  const el = typeof document !== "undefined" ? document.getElementById(id) : null;
  if (!el) return;
  el.scrollIntoView({ behavior: calm() ? "auto" : "smooth", block: "start" });
  // a step takes the focus with it (its section can hold it), so a keyboard carries on from where it jumped to and
  // can pass over step 4's table of figures; a row inside a step cannot hold focus, and nothing moves
  if (el.tabIndex === -1 && el.tagName === "SECTION") { try { el.focus({ preventScroll: true }); } catch { /* old browser */ } }
  // `flash` is true for the row landed on, or the id of something inside it (step 2's field, from the table)
  const lit = flash === true ? el : typeof flash === "string" ? document.getElementById(flash) : null;
  if (lit) {
    lit.classList.remove("pl-fl");
    void lit.offsetWidth;                                  // restart the animation when the same row is hit twice
    lit.classList.add("pl-fl");
  }
}

/* ── buttons ──────────────────────────────────────────────────────────────────────────────────── */

export function Btn({ children, onClick, primary, quiet, icon, iconAfter, iconSize = 16, disabled, title, pressed, href,
                      height, style, label, expanded, bare, id, type = "button" }) {
  // `bare` is a button that draws itself (a lock option, a table's group row): no class, only what `style` says
  const cls = bare ? "pl-bare" : `pl-b${primary ? " p" : ""}${quiet ? " q" : ""}`;
  const st = { ...(height ? { height } : null), ...style };
  const inner = <>{icon ? <Icon name={icon} size={iconSize} /> : null}{children}
    {iconAfter ? <Icon name={iconAfter} size={iconSize} /> : null}</>;
  if (href) {
    return <a className={cls} href={href} title={title} aria-label={label} style={st}
              onClick={(e) => { if (onClick) { e.preventDefault(); onClick(e); } }}>{inner}</a>;
  }
  return (
    <button id={id} type={type} className={cls} onClick={onClick} disabled={disabled} title={title} aria-label={label}
            aria-pressed={pressed == null ? undefined : !!pressed} aria-expanded={expanded == null ? undefined : !!expanded}
            style={st}>{inner}</button>
  );
}

/* Icon only: remove, close, explain, a line's Reset. `label` is both the accessible name and the tooltip. */
export function IconBtn({ icon, label, onClick, round, quiet = true, disabled, expanded, size, style, title }) {
  const d = round ? 26 : 36;
  return (
    <button type="button" className={`pl-b${quiet ? " q" : ""}`} onClick={onClick} disabled={disabled} aria-label={label}
            title={title || label} aria-expanded={expanded == null ? undefined : !!expanded}
            style={{ width: d, height: d, padding: 0, justifyContent: "center", flex: "none",
                     borderRadius: round ? "50%" : 8, ...style }}>
      <Icon name={icon} size={size || 16} />
    </button>
  );
}

/* A figure in step 4's table: pressing it opens how it was worked out, under its row (§6.7). `dark` is the share row,
   whose hover must not turn the cell light. `on` draws the ring of the one being explained. */
export function Figure({ children, label, on, dark, onClick, style }) {
  return (
    <button type="button" className={`pl-x${dark ? " d" : ""}`} aria-label={label} aria-expanded={!!on} onClick={onClick}
            style={{ position: "relative", fontFamily: F.num, fontSize: 12, fontVariantNumeric: "tabular-nums",
                     ...(on ? { boxShadow: `inset 0 0 0 2px ${dark ? L.onDeep : L.deep}` } : null), ...style }}>{children}</button>
  );
}

/* A milestone on the chart: a dot that is a real button, so it can be dragged and reached by keyboard (§6.3). The
   chart places it and hands it the pointer and key handlers. */
export function Handle({ plan, label, size, left, top, z, ...on }) {
  return <button type="button" className="pl-h" data-dot={plan} aria-label={label} {...on}
                 style={{ left, top, width: size, height: size, background: PLAN_COLOR[plan], zIndex: z }} />;
}

/* The segmented control: a tray of 32 high cells. `options` is [[label, value, icon?]]. `cols` gives the cells fixed
   proportions (a grid), so they line up down a list. */
export function Segs({ options, value, onChange, disabled, label, cols, style, cell }) {
  return (
    <div role="group" aria-label={label} style={{ display: cols ? "grid" : "inline-flex", gridTemplateColumns: cols,
      alignItems: "center", gap: 2, background: L.sectionBand, borderRadius: 10, padding: 3, ...style }}>
      {options.map(([text, v, icon]) => (
        <button key={String(v)} type="button" className="pl-b q" aria-pressed={v === value} disabled={disabled}
                onClick={() => { if (v !== value) onChange(v); }}
                style={{ height: 32, justifyContent: "center", ...(cols ? { padding: "0 6px", minWidth: 0 } : null), ...cell }}>
          {icon ? <Icon name={icon} /> : null}{text}</button>))}
    </div>
  );
}

/* A chip with the plan's dot. `dark` is the rail's (on the dark card). */
export function PlanChip({ plan, label, on, onClick, dark, big }) {
  const dot = <span aria-hidden="true" style={{ width: 8, height: 8, borderRadius: "50%", background: PLAN_COLOR[plan],
                                                flex: "none" }} />;
  if (dark) {
    return (
      <button type="button" onClick={onClick} aria-pressed={!!on} style={{
        display: "inline-flex", alignItems: "center", gap: 5, height: 28, padding: "0 8px", borderRadius: 999,
        fontSize: 12, fontWeight: 600, border: `1px solid ${on ? L.onDeep : L.onDeepPillEdge}`,
        background: on ? L.onDeep : "transparent", color: on ? L.deep : L.onDeepPct }}>{dot}{label}</button>
    );
  }
  return (
    <button type="button" className="pl-b" aria-pressed={!!on} onClick={onClick}
            style={big ? { height: 32, padding: "0 12px", borderRadius: 999, gap: 6 }
              : { height: 28, padding: "0 9px", borderRadius: 999, fontSize: 12, gap: 5 }}>{dot}{label}</button>
  );
}

export const planTint = (k) => PLAN_TINT[k];

/* "Gets there" with a check (green), or "Short $X" (gold). A state always carries its word. `dark` sits on the rail. */
export function StatePill({ x, dark, style }) {
  const base = { display: "inline-flex", alignItems: "center", gap: dark ? 6 : 5, borderRadius: 999, fontSize: 12,
                 fontWeight: 600, whiteSpace: "nowrap", padding: dark ? "3px 10px" : "2px 10px", ...style };
  if (x.meets) {
    return <span style={{ ...base, color: L.accentDeep, ...(dark ? { background: L.overCell }
      : { background: L.accentBg, border: `1px solid ${L.accentEdge}` }) }}>
      <Icon name="check" size={dark ? 14 : 13} />Gets there</span>;
  }
  return <span style={{ ...base, color: L.flagDeep, ...(dark ? { background: L.flagBgHover }
    : { background: L.flagBg, border: `1px solid ${L.flagEdge}` }) }}>Short {money(x.short_by)}</span>;
}

/* ── fields ───────────────────────────────────────────────────────────────────────────────────── */

const grouped = (v) => {
  if (v === null || v === undefined || v === "") return "";
  const n = Number(v);
  return Number.isFinite(n) ? n.toLocaleString("en-US", { maximumFractionDigits: 2 }) : String(v);
};

/* A number somebody plans with. Units sit inside the box ($ at the left, % at the right) with the same padding either
   way, so every figure ends on the same x. Thousands separators when it is not being typed in, everything selected on
   focus, saved on blur or Enter and only if the number changed (kit.jsx NumberField's contract). `readOnly` is the
   value as text in the same box size, with no box. */
export function Field({ value, onSave, unit, width = 150, label, readOnly, id, style, plain }) {
  const [draft, setDraft] = useState(null);                // null: not being typed in
  const skip = useRef(false);
  useEffect(() => { setDraft(null); }, [value]);
  const wrap = { position: "relative", display: "inline-block", width, maxWidth: "100%", flex: "none",
                 verticalAlign: "middle", ...style };
  const units = <>
    {unit === "$" ? <span className="pl-u" style={{ left: 10 }}>$</span> : null}
    {unit === "%" ? <span className="pl-u" style={{ right: 10 }}>%</span> : null}</>;
  if (readOnly) {
    return (
      <span style={wrap} aria-label={label} role="group">
        {units}
        <span id={id} style={{ display: "flex", alignItems: "center", justifyContent: "flex-end", height: 36,
          padding: plain ? "0 10px" : "0 26px 0 24px", fontFamily: F.num, fontSize: 14, fontVariantNumeric: "tabular-nums",
          color: L.deep }}>{grouped(value)}</span>
      </span>
    );
  }
  const commit = () => {
    if (skip.current) { skip.current = false; setDraft(null); return; }
    if (draft === null) return;
    const text = draft.replace(/[,\s$%]/g, "");
    const v = Number(text);
    setDraft(null);
    if (text !== "" && !Number.isNaN(v) && v !== Number(value)) onSave(v);
  };
  return (
    <span style={wrap}>
      {units}
      <input id={id} className="pl-f" type="text" inputMode="decimal" aria-label={label}
             style={plain ? { padding: "0 10px" } : undefined}
             value={draft === null ? grouped(value) : draft}
             onFocus={(e) => { setDraft(value === null || value === undefined ? "" : String(value)); const el = e.currentTarget;
                               // only while it still has focus: select() takes focus back in Chromium, which would trap a quick Tab
                               requestAnimationFrame(() => { try { if (document.activeElement === el) el.select(); } catch { /* gone */ } }); }}
             onChange={(e) => setDraft(e.target.value)} onBlur={commit}
             onKeyDown={(e) => { if (e.key === "Enter") e.currentTarget.blur();
                                 if (e.key === "Escape") { skip.current = true; e.currentTarget.blur(); } }} />
    </span>
  );
}

/* Text somebody names a thing with: saved when they leave the field, and only if it changed. */
export function TextField({ value, onSave, readOnly, label, width = 180, placeholder, id, live, style }) {
  const [draft, setDraft] = useState(value || "");
  useEffect(() => { setDraft(value || ""); }, [value]);
  if (readOnly) {
    return <span aria-label={label} style={{ display: "inline-flex", alignItems: "center", height: 36, width,
      maxWidth: "100%", padding: "0 10px", color: L.deep, overflow: "hidden", textOverflow: "ellipsis",
      whiteSpace: "nowrap", ...style }}>{value || ""}</span>;
  }
  return (
    <input id={id} className="pl-f t" type="text" value={draft} aria-label={label} placeholder={placeholder} maxLength={80}
           onChange={(e) => { setDraft(e.target.value); if (live) onSave(e.target.value); }}
           onBlur={() => { if (!live && draft.trim() !== (value || "")) onSave(draft.trim()); }}
           onKeyDown={(e) => { if (e.key === "Enter") e.currentTarget.blur(); }}
           style={{ width, maxWidth: "100%", ...style }} />
  );
}

/* A pick from a list. `options` is [[value, label]]. */
export function Select({ value, options, onChange, readOnly, label, width = 124, id, style }) {
  if (readOnly) {
    const said = (options.find(([v]) => v === value) || [null, value])[1];
    return <span aria-label={label} style={{ display: "inline-flex", alignItems: "center", height: 36, width,
      maxWidth: "100%", padding: "0 10px", color: L.deep, whiteSpace: "nowrap", overflow: "hidden",
      textOverflow: "ellipsis", ...style }}>{said}</span>;
  }
  return (
    <select id={id} className="pl-f" value={value} aria-label={label} onChange={(e) => onChange(e.target.value)}
            style={{ width, maxWidth: "100%", ...style }}>
      {options.map(([v, text]) => <option key={v} value={v}>{text}</option>)}
    </select>
  );
}

export function MonthSelect({ value, options, onChange, readOnly, disabled, label, width = 124, id, style }) {
  return <Select value={value} options={options.map((k) => [k, keyLabel(k)])} onChange={onChange}
                 readOnly={readOnly || disabled} label={label} width={width} id={id} style={style} />;
}

/* A tick: whether a cost counts. Stays, disabled, for someone who only reads. */
export function Check({ checked, onChange, disabled, label }) {
  return <input type="checkbox" checked={!!checked} disabled={disabled} aria-label={label}
                onChange={(e) => onChange(e.target.checked)} />;
}

/* A slider (What if). */
export function Range({ value, min, max, step, onChange, label, id }) {
  return <input id={id} type="range" value={value} min={min} max={max} step={step} aria-label={label}
                onChange={(e) => onChange(Number(e.target.value))} />;
}

/* ── notes ────────────────────────────────────────────────────────────────────────────────────── */

/* What a change did, where it was made: a check, "Saved.", the sentence, Undo. Gold when the save was refused. */
export function MovedNote({ note, onUndo, style }) {
  if (!note) return null;
  const bad = !!note.error;
  return (
    <div role="status" style={{ display: "flex", alignItems: "center", gap: 10, flexWrap: "wrap", borderRadius: 10,
      padding: "8px 12px", background: bad ? L.flagBg : L.accentBg, border: `1px solid ${bad ? L.flagEdge : L.accentEdge}`,
      color: bad ? L.flagDeep : L.accentDeep, ...style }}>
      <Icon name={bad ? "info" : "check"} />
      <span style={{ flex: "1 1 240px", minWidth: 0 }}>
        {note.busy ? "Saving..." : bad ? <><strong>Not saved.</strong> {note.error}</> : <><strong>Saved.</strong> {note.text}</>}
      </span>
      {onUndo && note.canUndo ? <Btn icon="undo" onClick={onUndo} height={30} style={{ padding: "0 10px" }}>Undo</Btn> : null}
    </div>
  );
}

/* A boxed sentence with an icon: plain, green or gold. */
export function Say({ icon = "info", tone = "plain", children, style }) {
  const t = { plain: [L.totalBand, L.ruleInner, L.body], green: [L.accentBg, L.accentEdge, L.accentDeep],
              gold: [L.flagBg, L.flagEdge, L.flagDeep], red: [L.lossBg, L.lossEdge, L.loss] }[tone];
  return (
    <div style={{ display: "flex", gap: 10, alignItems: "flex-start", background: t[0], border: `1px solid ${t[1]}`,
                  borderRadius: 10, padding: "10px 13px", color: t[2], ...style }}>
      <Icon name={icon} style={{ marginTop: 2 }} />
      <span style={{ flex: 1, minWidth: 0 }}>{children}</span>
    </div>
  );
}

/* ── a step ───────────────────────────────────────────────────────────────────────────────────── */

export function PlanStep({ n, id, title, hint, right, dot, children, pad = "16px 20px 18px", gap = 16 }) {
  return (
    <section id={id || `s${n}`} aria-labelledby={`pl-h${n}`} tabIndex={-1}
             style={{ border: `1px solid ${L.ruleInner}`, borderRadius: 13, background: L.paper }}>
      <header style={{ display: "flex", gap: 12, alignItems: "flex-start", padding: "15px 20px 13px", flexWrap: "wrap",
                       borderBottom: `1px solid ${L.ruleHeader}`, background: L.colHead, borderRadius: "13px 13px 0 0" }}>
        <span aria-hidden="true" style={{ flex: "none", width: 28, height: 28, borderRadius: "50%", background: L.deep,
          color: L.onDeep, display: "flex", alignItems: "center", justifyContent: "center", fontFamily: F.num,
          fontSize: 14, fontWeight: 600 }}>{n}</span>
        <div style={{ flex: "1 1 260px", minWidth: 0 }}>
          <h2 id={`pl-h${n}`} style={{ fontFamily: F.num, fontSize: 17, fontWeight: 600, color: L.deep, lineHeight: 1.3,
                                       display: "flex", alignItems: "center", gap: 8 }}>
            {dot ? <span aria-hidden="true" style={{ flex: "none", width: 10, height: 10, borderRadius: "50%",
                                                     background: dot }} /> : null}
            <span><span style={{ position: "absolute", width: 1, height: 1, overflow: "hidden", clip: "rect(0 0 0 0)" }}>
              Step {n}: </span>{title}</span></h2>
          <p style={{ margin: "2px 0 0", fontSize: 13.5, color: L.body, maxWidth: "70ch" }}>{hint}</p>
        </div>
        {right}
      </header>
      <div style={{ padding: pad, display: "flex", flexDirection: "column", gap }}>{children}</div>
    </section>
  );
}

/* The quiet "Next: ..." link that closes steps 1, 2, 4 and 5. */
export function NextLink({ to, children, style }) {
  return <Btn quiet href={`#s${to}`} onClick={() => jumpTo(`s${to}`)} iconAfter="arrowDown" height={32}
              style={{ alignSelf: "flex-start", marginLeft: -8, ...style }}>{children}</Btn>;
}

/* A small heading inside a step. */
export function Sub({ children, style }) {
  return <h3 style={{ fontFamily: F.num, fontSize: 14, fontWeight: 600, color: L.deep, ...style }}>{children}</h3>;
}
