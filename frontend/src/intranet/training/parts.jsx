/* Small pieces the library, course and lesson screens share (boards Main, Course, Lesson).
   Colours come from tokens only; nothing here names a tenant. */
import { NavLink } from "react-router-dom";

import { getBlob } from "../../api.js";
import { useAuthedImage } from "../../useAuthedImage.js";
import { coverMark, coverStyle } from "../appearance.js";
import { initials } from "../people.js";
import { Icon } from "../shell/icons.jsx";
import { KINDS } from "../training.js";
import { useAppearance } from "../useAppearance.js";

export function Crumbs({ items }) {
  // On a phone the trail is one link back to the nearest page above this one (board MobileCourse).
  const parent = [...items].reverse().find((item) => item.to);
  return (
    <nav className="ut-crumbs" aria-label="Breadcrumb">
      {parent ? (
        <NavLink className="ut-crumb-back" to={parent.to}>
          <Icon name="arrow" size={16} stroke={2} className="ut-crumb-back-icon" />
          {parent.label}
        </NavLink>
      ) : null}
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
export function Cover({ n, mark, number, imageUrl, compact = false, className = "", children }) {
  // Behind the session, like a colleague's photo: an <img> sends no Authorization header, so the
  // bytes are fetched with the member's own session. The generated cover shows until they arrive.
  const src = useAuthedImage(imageUrl || null, getBlob);
  const style = coverStyle(useAppearance());
  const text = coverMark(style, mark, number);
  // A cover small enough to sit beside a card on a phone carries initials ("BC"), not a title cut
  // off at the edge (board MobileLibrary). The stylesheet shows one or the other by width.
  const short = compact && style === "title" ? initials(mark) : text;
  return (
    <div className={`ut-cover c${n} ${className}`}>
      {src
        ? <img className="ut-cover-img" src={src} alt="" />
        : text ? (
          <>
            {/* DECORATION, NOT TEXT. The watermark is drawn from data-mark by CSS (::before), so it
                is not in the page's text at all: a screen reader does not read the title twice, and a
                contrast check does not measure a mark that is one step off its ground on purpose
                (spec 4.3). The title itself is always written out beside the cover. */}
            <span className={`ut-cover-mark${compact ? " ut-cover-long" : ""}`} data-mark={text} aria-hidden="true" />
            {compact ? <span className="ut-cover-mark ut-cover-short" data-mark={short} aria-hidden="true" /> : null}
          </>
        ) : null}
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
