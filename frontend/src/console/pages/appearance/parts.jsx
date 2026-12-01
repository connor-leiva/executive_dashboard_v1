/* Pieces the four Portal appearance tabs share (boards ConsoleBrand, ConsoleWording, ConsoleLayout,
   ConsoleCourses): a card, a switch, a segmented choice, move buttons for keyboard reordering, and
   the themed frame every live preview sits in. */
import { useEffect } from "react";

import { appearanceTokens, fontHref } from "../../../intranet/appearance.js";
import { deriveTokens } from "../../../intranet/tokens.js";

export function Card({ title, help, action, children }) {
  return (
    <section className="pa-card">
      <div className="pa-card-head">
        <div>
          <h2>{title}</h2>
          {help ? <p>{help}</p> : null}
        </div>
        {action}
      </div>
      {children}
    </section>
  );
}

export function Switch({ on, onChange, label, disabled = false, title }) {
  return (
    <button type="button" role="switch" aria-checked={on} aria-label={label} title={title}
            className={`pa-switch${on ? " on" : ""}`} disabled={disabled} onClick={() => onChange(!on)}>
      <span aria-hidden="true" />
    </button>
  );
}

/* One of a few, as a row of buttons. `value` "" is the product's default, offered first so a
   workspace can always go back to it. */
export function Segmented({ label, value, options, onChange, withDefault = true }) {
  const all = withDefault ? [{ key: "", label: "Default" }, ...options] : options;
  return (
    <div className="pa-seg" role="group" aria-label={label}>
      {all.map((o) => (
        <button key={o.key || "default"} type="button" aria-pressed={(value || "") === o.key}
                className={(value || "") === o.key ? "on" : ""} onClick={() => onChange(o.key)}>
          {o.label}
        </button>
      ))}
    </div>
  );
}

/* Up and down, for a keyboard or a hand that would rather not drag. */
export function MoveButtons({ name, onMove, first, last }) {
  return (
    <span className="pa-move">
      <button type="button" aria-label={`Move ${name} up`} disabled={first} onClick={() => onMove(-1)}>↑</button>
      <button type="button" aria-label={`Move ${name} down`} disabled={last} onClick={() => onMove(1)}>↓</button>
    </span>
  );
}

export function Grip() {
  return (
    <svg className="pa-grip" width="16" height="16" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
      <path d="M9 6a1.5 1.5 0 1 1-3 0 1.5 1.5 0 0 1 3 0zm9 0a1.5 1.5 0 1 1-3 0 1.5 1.5 0 0 1 3 0zM9 12a1.5 1.5 0 1 1-3 0 1.5 1.5 0 0 1 3 0zm9 0a1.5 1.5 0 1 1-3 0 1.5 1.5 0 0 1 3 0zM9 18a1.5 1.5 0 1 1-3 0 1.5 1.5 0 0 1 3 0zm9 0a1.5 1.5 0 1 1-3 0 1.5 1.5 0 0 1 3 0z" />
    </svg>
  );
}

/* THE PREVIEW WEARS WHAT MEMBERS WILL. The portal's own token rules (intranet/tokens.js and
   intranet/appearance.js) set the variables on the preview's frame, so a colour, a font or a corner
   shows here exactly as it will in the portal once saved. */
export function previewStyle(palette, appearance) {
  const valid = Object.values(palette || {}).every((v) => /^#[0-9A-Fa-f]{6}$/.test(v || ""));
  return { ...(valid ? deriveTokens(palette) : {}), ...appearanceTokens(appearance) };
}

/* The fonts a draft picked, fetched for the preview the same way the portal fetches them. */
export function useFontPreview(appearance) {
  const href = fontHref(appearance);
  useEffect(() => {
    if (typeof document === "undefined") return;
    let link = document.getElementById("pa-preview-fonts");
    if (!href) {
      if (link) link.remove();
      return;
    }
    if (!link) {
      link = document.createElement("link");
      link.id = "pa-preview-fonts";
      link.rel = "stylesheet";
      document.head.appendChild(link);
    }
    if (link.getAttribute("href") !== href) link.setAttribute("href", href);
  }, [href]);
}

/* Native drag and drop for a reorderable list. `onDrop(id, index)` gets where it landed. */
export function dragProps(id) {
  return {
    draggable: true,
    onDragStart: (event) => {
      event.dataTransfer.setData("text/plain", id);
      event.dataTransfer.effectAllowed = "move";
    },
  };
}

export function dropProps(onDrop) {
  return {
    onDragOver: (event) => { event.preventDefault(); event.dataTransfer.dropEffect = "move"; },
    onDrop: (event) => {
      event.preventDefault();
      const id = event.dataTransfer.getData("text/plain");
      if (id) onDrop(id);
    },
  };
}
