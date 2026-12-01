/* Portal appearance, Wording tab (board ConsoleWording): what the portal, its assistant and its
   pages are called, and the line under three page titles. Renaming a page changes its menu label,
   its page title and its breadcrumbs; links keep working, because the address does not change. */
import { assistantName, introFor, navGroups } from "../../../intranet/appearance.js";
import { INTRO_LABELS } from "../../../intranet/constants.js";
import { INTRO_KEYS, NAV_ITEMS, setIntro, setLabel } from "../../appearanceForm.js";
import { Card, previewStyle } from "./parts.jsx";

// Where each page's name shows, beyond the menu.
const WHERE = {
  home: "Menu, page title",
  onboarding: "Menu, page title, Home",
  training: "Menu, page title, breadcrumbs",
  sops: "Menu, page title",
};

function Row({ label, where, value, productValue, placeholder, onChange, max = 60 }) {
  const changed = Boolean(value.trim()) && value.trim() !== productValue;
  return (
    <label className={`pa-word${changed ? " changed" : ""}`}>
      <span className="pa-word-key"><strong>{label}</strong><span>{where}</span></span>
      <input type="text" value={value} placeholder={placeholder || productValue} maxLength={max}
             onChange={(e) => onChange(e.target.value)} />
      <span className="pa-word-note">{changed ? `Changed from ${productValue}` : "Default"}</span>
    </label>
  );
}

function RailPreview({ draft }) {
  const a = draft.appearance;
  const groups = navGroups(a);
  const renamed = new Set(NAV_ITEMS.filter((i) => (a.wording || {})[`nav.${i.id}`]).map((i) => i.id));
  return (
    <div className="pa-preview pa-preview-rail" style={previewStyle(draft.palette, a)}>
      <strong className="pa-rail-name">{draft.portal_name || "Your portal"}</strong>
      {groups.map((g) => (
        <div key={g.label || "top"} className="pa-rail-group">
          {g.label ? <span className="pa-rail-label">{g.label}</span> : null}
          {g.items.map((item) => (
            <span key={item.id} className={`pa-rail-item${renamed.has(item.id) ? " renamed" : ""}`}>
              {item.label}
              {renamed.has(item.id) ? <em>Renamed</em> : null}
            </span>
          ))}
        </div>
      ))}
    </div>
  );
}

export default function WordingTab({ draft, setDraft }) {
  const a = draft.appearance;
  const wording = a.wording || {};
  const label = (key, productLabel) => (value) => setDraft((d) => ({
    ...d, appearance: setLabel(d.appearance, key, value, productLabel),
  }));
  const productAssistant = assistantName({}, draft.portal_name);

  return (
    <div className="pa-layout">
      <div className="pa-column">
        <Card title="Names" help="What your portal and its assistant are called.">
          <div className="pa-words">
            <label className={`pa-word${draft.portal_name.trim() ? "" : " invalid"}`}>
              <span className="pa-word-key"><strong>Portal name</strong><span>Menu, browser tab</span></span>
              <input type="text" value={draft.portal_name} required maxLength={120}
                     onChange={(e) => setDraft((d) => ({ ...d, portal_name: e.target.value }))} />
              <span className="pa-word-note">{draft.portal_name.trim() ? "" : "Required"}</span>
            </label>
            <Row label="Assistant" where="Top bar, Ask page" value={wording.assistant || ""}
                 productValue={productAssistant} onChange={label("assistant", productAssistant)} />
          </div>
        </Card>

        <Card title="Menu and page titles" help="Rename any page to match the words your team already uses.">
          <div className="pa-words">
            {NAV_ITEMS.map((item) => (
              <Row key={item.id} label={item.label} where={WHERE[item.id] || "Menu, page title"}
                   value={wording[`nav.${item.id}`] || ""} productValue={item.label}
                   onChange={label(`nav.${item.id}`, item.label)} />
            ))}
          </div>
        </Card>

        <Card title="Page introductions" help="The line under each page title. Leave one empty to hide it.">
          <div className="pa-intros">
            {INTRO_KEYS.map((key) => {
              const value = introFor(a, key);
              const custom = typeof wording[key] === "string";
              const id = `pa-${key.replace(".", "-")}`;
              // The reset button sits beside the label, not inside it: a label names the first
              // control inside it, and that must be the textarea.
              return (
                <div key={key} className="pa-field">
                  <span className="pa-label">
                    <label htmlFor={id}>{INTRO_LABELS[key]}</label>
                    {custom ? (
                      <button type="button" className="pa-link"
                              onClick={() => setDraft((d) => ({ ...d, appearance: setIntro(d.appearance, key, null) }))}>
                        Use the default
                      </button>
                    ) : null}
                  </span>
                  <textarea id={id} rows={2} maxLength={200} value={value}
                            onChange={(e) => setDraft((d) => ({ ...d, appearance: setIntro(d.appearance, key, e.target.value) }))} />
                  {custom && !value.trim() ? <small>Hidden: this page shows no introduction.</small> : null}
                </div>
              );
            })}
          </div>
        </Card>
      </div>

      <aside className="pa-aside">
        <span className="pa-label">Where these show</span>
        <RailPreview draft={draft} />
        <span className="pa-note">
          Renaming a page changes its title, its menu label and its breadcrumbs. Links keep working.
        </span>
      </aside>
    </div>
  );
}
