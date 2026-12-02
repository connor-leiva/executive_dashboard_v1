/* Portal appearance, Layout and modules tab (board ConsoleLayout): the menu's groups, order and
   switches, Home's sections, and where a member starts. Who can see a page still follows Roles and
   permissions; this only arranges what the product offers. Drag a row, or use its arrows. */
import { useState } from "react";

import { homeLayout, navLabel } from "../../../intranet/appearance.js";
import { LANDING_OPTIONS, RAIL_DEFAULTS } from "../../../intranet/constants.js";
import {
  NAV_ITEMS, dropHome, dropNav, moveHome, moveNav, navDraft, renameGroup, setChoice, toggleHome,
  toggleNav,
} from "../../appearanceForm.js";
import { Card, Grip, MoveButtons, Switch, dragProps, dropProps, previewStyle } from "./parts.jsx";

const BY_ID = Object.fromEntries(NAV_ITEMS.map((i) => [i.id, i]));

function GroupHead({ label, onRename }) {
  const [editing, setEditing] = useState(false);
  return (
    <div className="pa-group-head">
      {editing ? (
        <input type="text" value={label} autoFocus maxLength={60} aria-label="Group heading"
               placeholder="No heading" onChange={(e) => onRename(e.target.value)}
               onBlur={() => setEditing(false)}
               onKeyDown={(e) => { if (e.key === "Enter" || e.key === "Escape") setEditing(false); }} />
      ) : (
        <span className="pa-group-label">{label || "Top of menu (no heading)"}</span>
      )}
      <button type="button" className="pa-link" onClick={() => setEditing((v) => !v)}>
        {editing ? "Done" : "Rename group"}
      </button>
    </div>
  );
}

function MenuCard({ draft, setDraft }) {
  const a = draft.appearance;
  const { groups, hidden } = navDraft(a);
  const apply = (fn) => setDraft((d) => ({ ...d, appearance: fn(d.appearance) }));
  const flat = groups.flatMap((g) => g.ids);
  return (
    <Card title="Menu" help="Turn pages on or off and drag to reorder. Who can see a page still follows Roles and permissions.">
      {groups.map((group, gi) => (
        <div key={gi} className="pa-group" {...dropProps((id) => apply((x) => dropNav(x, id, gi, group.ids.length)))}>
          <GroupHead label={group.label} onRename={(label) => apply((x) => renameGroup(x, gi, label))} />
          {group.ids.map((id, ii) => {
            const on = !hidden.has(id);
            const name = navLabel(a, id);
            return (
              <div key={id} className={`pa-row${on ? "" : " off"}`} {...dragProps(id)}
                   {...dropProps((dragged) => apply((x) => dropNav(x, dragged, gi, ii)))}>
                <Grip />
                <strong>{name}</strong>
                <span className="pa-row-who">{BY_ID[id]?.capability ? "By role" : "Everyone"}</span>
                <MoveButtons name={name} first={flat[0] === id} last={flat.at(-1) === id}
                             onMove={(step) => apply((x) => moveNav(x, id, step))} />
                <Switch on={on} label={`Show ${name}`} disabled={id === "home"}
                        title={id === "home" ? "Home is always in the menu" : undefined}
                        onChange={() => apply((x) => toggleNav(x, id))} />
              </div>
            );
          })}
          {!group.ids.length ? <p className="pa-empty-group">Empty. Drop a page here, or this group goes when you save.</p> : null}
        </div>
      ))}
    </Card>
  );
}

function HomeCard({ draft, setDraft }) {
  const rows = homeLayout(draft.appearance);
  const apply = (fn) => setDraft((d) => ({ ...d, appearance: fn(d.appearance) }));
  return (
    <Card title="Home sections" help="What members see when they land, top to bottom.">
      <div className="pa-rows">
        {rows.map((row, i) => (
          <div key={row.key} className={`pa-row${row.on ? "" : " off"}`} {...dragProps(row.key)}
               {...dropProps((dragged) => apply((x) => dropHome(x, dragged, i)))}>
            <Grip />
            <strong>{row.label}</strong>
            <span className="pa-row-who">
              {row.optIn ? (row.on ? "Vendor panel, on for this workspace" : "Vendor panel, off unless you switch it on") : row.source}
            </span>
            <MoveButtons name={row.label} first={i === 0} last={i === rows.length - 1}
                         onMove={(step) => apply((x) => moveHome(x, row.key, step))} />
            <Switch on={row.on} label={`Show ${row.label}`} onChange={() => apply((x) => toggleHome(x, row.key))} />
          </div>
        ))}
      </div>
    </Card>
  );
}

function HomePreview({ draft }) {
  const shown = homeLayout(draft.appearance).filter((r) => r.on);
  return (
    <div className="pa-preview pa-preview-home" style={previewStyle(draft.palette, draft.appearance)}>
      <strong className="pa-pv-title">Good day</strong>
      {shown.map((row, i) => (
        <div key={row.key} className={`pa-home-block${i === 0 ? " first" : ""}`}>
          <span>{row.label}</span>
          <span aria-hidden="true" className="pa-home-bar" />
        </div>
      ))}
      {!shown.length ? <p className="pa-note">Every section is off: Home shows only its greeting.</p> : null}
    </div>
  );
}

export default function LayoutTab({ draft, setDraft }) {
  const a = draft.appearance;
  const defaults = a.defaults || {};
  const set = (key) => (e) => setDraft((d) => ({ ...d, appearance: setChoice(d.appearance, "defaults", key, e.target.value) }));
  return (
    <div className="pa-layout">
      <div className="pa-column">
        <MenuCard draft={draft} setDraft={setDraft} />
        <HomeCard draft={draft} setDraft={setDraft} />
        <Card title="Defaults" help="Starting points. Each member can still collapse or expand the menu for themselves.">
          <div className="pa-fields">
            <label className="pa-field">
              <span className="pa-label">Menu starts</span>
              <select value={defaults.rail || "expanded"} onChange={set("rail")}>
                {RAIL_DEFAULTS.map((o) => <option key={o.key} value={o.key}>{o.label}</option>)}
              </select>
            </label>
            <label className="pa-field">
              <span className="pa-label">After sign-in, open</span>
              <select value={defaults.landing || "home"} onChange={set("landing")}>
                {LANDING_OPTIONS.map((id) => <option key={id} value={id}>{navLabel(a, id)}</option>)}
              </select>
            </label>
            <label className="pa-field">
              <span className="pa-label">New-agent home, days</span>
              <input type="number" min={0} max={365} value={defaults.onboarding_days ?? 90}
                     onChange={(e) => {
                       const days = Math.max(0, Math.min(365, Number(e.target.value) || 0));
                       setDraft((d) => ({ ...d, appearance: setChoice(d.appearance, "defaults", "onboarding_days", days) }));
                     }} />
              <span className="pa-hint">Automatic shows Start learning and Your first 30 days only with evidence someone is new: an on-ramp or Sisu start date inside this window, or no closed production on file, and onboarding still open. A roster date from go-live or a bulk import does not count, and a closed Sisu sale counts as experienced. 0 turns automatic off. Each person can override it under Win the Day.</span>
            </label>
          </div>
        </Card>
      </div>

      <aside className="pa-aside">
        <span className="pa-label">Home, as members will see it</span>
        <HomePreview draft={draft} />
        <span className="pa-note">Flip a switch on the left and this updates.</span>
      </aside>
    </div>
  );
}
