/* Small pieces the library, course and lesson screens share (boards Main, Course, Lesson).
   Colours come from tokens only; nothing here names a tenant. */
import { NavLink } from "react-router-dom";

import { fileUrl } from "../../api.js";
import { Icon } from "../shell/icons.jsx";
import { KINDS } from "../training.js";

export function Crumbs({ items }) {
  return (
    <nav className="ut-crumbs" aria-label="Breadcrumb">
      {items.map((item, i) => (
        <span key={`${item.label}-${i}`} className="ut-crumb-item">
          {i > 0 ? <span aria-hidden="true">/</span> : null}
          {item.to ? <NavLink to={item.to}>{item.label}</NavLink> : <span>{item.label}</span>}
        </span>
      ))}
    </nav>
  );
}

/* A course's cover: its uploaded image when there is one, otherwise a generated brand ground with
   the title as an oversized watermark one step off the ground (spec 4.3). */
export function Cover({ n, mark, imageUrl, className = "", children }) {
  return (
    <div className={`ut-cover c${n} ${className}`}>
      {imageUrl
        ? <img className="ut-cover-img" src={fileUrl(imageUrl)} alt="" />
        : <span className="ut-cover-mark" aria-hidden="true">{mark}</span>}
      {children}
    </div>
  );
}

export function Bar({ pct = 0, className = "" }) {
  const width = Math.max(0, Math.min(100, Number(pct) || 0));
  return (
    <span className={`ut-bar ${className}`} aria-hidden="true">
      <span style={{ width: `${width}%` }} />
    </span>
  );
}

export function KindChip({ kind, tone = "wash" }) {
  if (!kind || !KINDS[kind]) return null;
  return (
    <span className={`ut-kindchip ${tone}`}>
      <Icon name={kind} size={13} stroke={1.9} />
      {KINDS[kind].label}
    </span>
  );
}

/* A lesson's state as a circle: done (filled, ticked), next (outlined, play), locked, or open. */
export function StatusDot({ state = "open", size = 24 }) {
  const icon = { done: "check", next: "play", locked: "lock" }[state];
  return (
    <span className={`ut-dot ${state}`} style={{ width: size, height: size }} aria-hidden="true">
      {icon ? <Icon name={icon} size={Math.round(size * 0.54)} stroke={state === "locked" ? 2 : 3} /> : null}
    </span>
  );
}
