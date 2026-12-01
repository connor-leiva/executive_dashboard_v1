/* Portal appearance, Brand tab (board ConsoleBrand): logos, the four colours, type and shape, with
   a preview that wears them. Logos upload at once; everything else waits for Save. */
import { useState } from "react";

import { navLabel } from "../../../intranet/appearance.js";
import {
  APPEARANCE_FONTS, BUTTON_OPTIONS, CORNER_OPTIONS, LABEL_STYLES,
} from "../../../intranet/constants.js";
import { contrastReport } from "../../../intranet/tokens.js";
import { publicUrl } from "../../api.js";
import { setSetting } from "../../appearanceForm.js";
import { APPEARANCE_LOGOS, BRAND_SWATCHES, DEFAULT_BRAND_PALETTE } from "../../constants.js";
import { Card, Segmented, previewStyle, useFontPreview } from "./parts.jsx";


// What a workspace that has chosen nothing wears (the portal's stylesheet), named in each picker.
const PRODUCT_TYPE = { heading: "Space Grotesk", body: "Instrument Sans", label: "Archivo caps" };

function hexValue(value, fallback) {
  return /^#[0-9A-Fa-f]{6}$/.test(value || "") ? value : fallback;
}

function LogoSlot({ slot, workspace, palette, upload }) {
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const url = publicUrl(workspace?.logo_urls?.[slot.kind] || "");
  // A stored key whose file will not load says so, rather than showing a broken image.
  const [broken, setBroken] = useState("");
  const pick = async (file) => {
    setError("");
    setBusy(true);
    try {
      await upload.mutateAsync({ kind: slot.kind, file });
    } catch (err) {
      setError(err.message || "The logo did not upload.");
    } finally {
      setBusy(false);
    }
  };
  return (
    <div className="pa-logo">
      <div className={`pa-logo-ground${slot.ground === "ink" ? " dark" : ""}`}
           style={{ background: hexValue(palette[slot.ground], DEFAULT_BRAND_PALETTE[slot.ground]) }}>
        {url && broken !== url
          ? <img src={url} alt={`${slot.label} logo`} className={slot.kind === "mark" ? "mark" : ""}
                 onError={() => setBroken(url)} />
          : <span>{url ? "Uploaded, but the file did not load" : "Not uploaded"}</span>}
      </div>
      <div className="pa-logo-foot">
        <span className="pa-label">{slot.label}</span>
        <label className={`pa-mini-button${busy ? " busy" : ""}`}>
          {url ? "Replace" : "Upload"}
          <input type="file" accept="image/png,image/jpeg,image/webp,image/svg+xml" hidden
                 onChange={(e) => { const f = e.target.files?.[0]; e.target.value = ""; if (f) pick(f); }} />
        </label>
      </div>
      {error ? <small className="pa-error" role="alert">{error}</small> : null}
    </div>
  );
}

/* The same checks the server runs on save and the portal relies on. A failing line says what fails
   before Save is pressed, rather than after. */
export function contrastRows(palette) {
  const valid = Object.values(palette).every((v) => /^#[0-9A-Fa-f]{6}$/.test(v || ""));
  return valid ? contrastReport(palette) : null;
}

function ContrastChecks({ palette }) {
  const rows = contrastRows(palette);
  if (!rows) return <p className="pa-contrast fail">Enter all four colours as #RRGGBB to check them.</p>;
  const failing = rows.filter((row) => !row.ok);
  return (
    <div className={`pa-contrast${failing.length ? " fail" : ""}`} role="status">
      <strong>{failing.length ? "Not readable yet" : "Every check passes"}</strong>
      <ul>
        {rows.map((row) => (
          <li key={row.key} className={row.ok ? "ok" : "fail"}>
            {/* Rounded down, so a 4.48 never displays as a passing 4.5. */}
            {row.label} reads at {(Math.floor(row.ratio * 100) / 100).toFixed(row.ok ? 1 : 2)} : 1
            {row.ok ? "" : ` (needs ${row.min} : 1)`}
          </li>
        ))}
      </ul>
    </div>
  );
}

function Preview({ draft, workspace, courses }) {
  const a = draft.appearance;
  const mark = publicUrl(workspace?.logo_urls?.mark || "");
  const course = (courses || []).find((c) => !c.archived_at);
  const title = course?.title || "Your first course";
  return (
    <div className="pa-preview pa-preview-brand" style={previewStyle(draft.palette, a)}>
      <div className="pa-pv-rail">
        {mark ? <img src={mark} alt="" /> : <span className="pa-pv-mono">{(draft.portal_name || "W").slice(0, 1)}</span>}
        <span /><span className="hi" /><span /><span />
      </div>
      <div className="pa-pv-main">
        <span className="pa-pv-label">Learn</span>
        <strong className="pa-pv-title">{navLabel(a, "training")}</strong>
        <div className="pa-pv-card">
          <div className="pa-pv-cover"><span className="pa-mark" data-mark={title} aria-hidden="true" /></div>
          <div className="pa-pv-body">
            <strong>{title}</strong>
            <div className="pa-pv-bar"><span /></div>
            <span className="pa-pv-button">Resume lesson</span>
          </div>
        </div>
      </div>
    </div>
  );
}

export default function BrandTab({ draft, setDraft, workspace, courses, upload }) {
  const a = draft.appearance;
  useFontPreview(a);
  const type = a.type || {};
  const shape = a.shape || {};
  const set = (section, key) => (value) => setDraft((d) => ({
    ...d, appearance: setSetting(d.appearance, section, key, value),
  }));
  const setSwatch = (key, value) => setDraft((d) => ({ ...d, palette: { ...d.palette, [key]: value } }));
  const domain = workspace?.custom_domain || `${draft.subdomain || workspace?.subdomain || "workspace"}.axcion.io`;

  return (
    <div className="pa-layout">
      <div className="pa-column">
        <Card title="Logos"
              help="SVG or PNG. The dark logo sits on light surfaces, the light one on the navigation rail; the mark is used when the rail is collapsed and on phones. Uploads save at once.">
          <div className="pa-logos">
            {APPEARANCE_LOGOS.map((slot) => (
              <LogoSlot key={slot.kind} slot={slot} workspace={workspace} palette={draft.palette} upload={upload} />
            ))}
          </div>
        </Card>

        <Card title="Colours"
              help="Four colours drive the whole portal. Everything else, including hover states, soft fills and course covers, is worked out from these.">
          <div className="pa-swatches">
            {BRAND_SWATCHES.map((s) => (
              <label key={s.key} className="pa-swatch">
                <span className="pa-swatch-chip" style={{ background: hexValue(draft.palette[s.key], DEFAULT_BRAND_PALETTE[s.key]) }}>
                  <input type="color" aria-label={`${s.label} colour picker`}
                         value={hexValue(draft.palette[s.key], DEFAULT_BRAND_PALETTE[s.key])}
                         onChange={(e) => setSwatch(s.key, e.target.value.toUpperCase())} />
                </span>
                <span className="pa-swatch-text"><strong>{s.label}</strong><span>{s.role}</span></span>
                <input type="text" value={draft.palette[s.key] || ""} aria-label={`${s.label} hex`}
                       spellCheck={false} onChange={(e) => setSwatch(s.key, e.target.value.trim())} />
              </label>
            ))}
          </div>
          <ContrastChecks palette={draft.palette} />
        </Card>

        <Card title="Type" help="Pick from the built-in families. No uploads.">
          <div className="pa-fields three">
            <label className="pa-field">
              <span className="pa-label">Headings</span>
              <select value={type.heading || ""} onChange={(e) => set("type", "heading")(e.target.value)}
                      style={{ fontFamily: type.heading ? `"${type.heading}"` : undefined }}>
                <option value="">{`Default: ${PRODUCT_TYPE.heading}`}</option>
                {APPEARANCE_FONTS.map((f) => <option key={f} value={f}>{f}</option>)}
              </select>
            </label>
            <label className="pa-field">
              <span className="pa-label">Body text</span>
              <select value={type.body || ""} onChange={(e) => set("type", "body")(e.target.value)}
                      style={{ fontFamily: type.body ? `"${type.body}"` : undefined }}>
                <option value="">{`Default: ${PRODUCT_TYPE.body}`}</option>
                {APPEARANCE_FONTS.map((f) => <option key={f} value={f}>{f}</option>)}
              </select>
            </label>
            <label className="pa-field">
              <span className="pa-label">Small labels</span>
              <select value={type.label || ""} onChange={(e) => set("type", "label")(e.target.value)}>
                <option value="">{`Default: ${PRODUCT_TYPE.label}`}</option>
                {LABEL_STYLES.map((s) => <option key={s.key} value={s.key}>{s.label}</option>)}
              </select>
            </label>
          </div>
        </Card>

        <Card title="Shape" help="Try these: the preview updates as you click.">
          <div className="pa-shape">
            <div>
              <span className="pa-label">Cards and panels</span>
              <Segmented label="Cards and panels" value={shape.corners} options={CORNER_OPTIONS}
                         onChange={set("shape", "corners")} />
            </div>
            <div>
              <span className="pa-label">Buttons</span>
              <Segmented label="Buttons" value={shape.buttons} options={BUTTON_OPTIONS}
                         onChange={set("shape", "buttons")} />
            </div>
          </div>
        </Card>

        <Card title="Address" help="Where members open the portal.">
          <div className="pa-fields">
            <label className="pa-field">
              <span className="pa-label">Tagline</span>
              <input value={draft.tagline} onChange={(e) => setDraft((d) => ({ ...d, tagline: e.target.value }))} />
            </label>
            <label className="pa-field">
              <span className="pa-label">Subdomain</span>
              <input value={draft.subdomain} required
                     onChange={(e) => setDraft((d) => ({ ...d, subdomain: e.target.value }))} />
            </label>
            <label className="pa-field">
              <span className="pa-label">Address</span>
              <input value={domain} readOnly />
              <small>{workspace?.custom_domain_verified_at ? "Custom domain verified" : "Custom domain not verified"}</small>
            </label>
          </div>
        </Card>
      </div>

      <aside className="pa-aside">
        <span className="pa-label">Live preview</span>
        <Preview draft={draft} workspace={workspace} courses={courses} />
        <span className="pa-note">Members see this as soon as you save.</span>
      </aside>
    </div>
  );
}
