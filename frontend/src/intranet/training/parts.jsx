/* Small pieces the library, course and lesson screens share (boards Main, Course, Lesson).
   Colours come from tokens only; nothing here names a tenant. */
import { NavLink } from "react-router-dom";

import { getBlob } from "../../api.js";
import { useAuthedImage } from "../../useAuthedImage.js";
import { coverMark, coverStyle } from "../appearance.js";
import { Icon } from "../shell/icons.jsx";
import { KINDS } from "../training.js";
import { useAppearance } from "../useAppearance.js";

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
   a watermark one step off the ground (spec 4.3). The watermark is the course's title, its number
   in the library, or nothing, as the workspace chose in the console's Courses tab. */
export function Cover({ n, mark, number, imageUrl, className = "", children }) {
  // Behind the session, like a colleague's photo: an <img> sends no Authorization header, so the
  // bytes are fetched with the member's own session. The generated cover shows until they arrive.
  const src = useAuthedImage(imageUrl || null, getBlob);
  const text = coverMark(coverStyle(useAppearance()), mark, number);
  return (
    <div className={`ut-cover c${n} ${className}`}>
      {src
        ? <img className="ut-cover-img" src={src} alt="" />
        : text ? <span className="ut-cover-mark" aria-hidden="true">{text}</span> : null}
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
