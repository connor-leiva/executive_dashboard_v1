/* BRAND KIT (board Brand Kit).
 *
 * Every workspace gets its mark and the type it actually loads. The Utah Life workspace also gets
 * its design system: colours you can copy, type, logo usage, spacing and radius, and components,
 * with the way into AI Studio, where posts are made. That section is the brand guide's content
 * (utah-life/constants.js) and is shown to that workspace only.
 */
import { useEffect, useState } from "react";
import { NavLink } from "react-router-dom";

import { fileUrl } from "../api.js";
import { PageHead, Panel } from "./ui.jsx";
import { useGroupLabel, useLabel } from "./useAppearance.js";
import {
  BRAND_COLORS, BRAND_DONTS, BRAND_DOS, BRAND_FOLDER_URL, BRAND_LOGO_GROUNDS, BRAND_RADII,
  BRAND_SECTIONS, BRAND_SPACES, BRAND_SUPPORT, BRAND_TYPE,
} from "./utah-life/constants.js";

/* The first family of a font stack variable, as the browser resolved it: the name of what this
   workspace actually loads, rather than a note about which face it stands in for. */
function familyOf(variable) {
  if (typeof window === "undefined") return "";
  const stack = getComputedStyle(document.documentElement).getPropertyValue(variable) || "";
  return stack.split(",")[0].replace(/["']/g, "").trim();
}

function External() {
  return (
    <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9"
         strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M8 16 18 6M10 6h8v8" /></svg>
  );
}

/* One hex at a time says "Copied" where its value was, for a moment. */
function useCopied() {
  const [copied, setCopied] = useState("");
  useEffect(() => {
    if (!copied) return undefined;
    const id = window.setTimeout(() => setCopied(""), 1600);
    return () => window.clearTimeout(id);
  }, [copied]);
  async function copy(hex) {
    try {
      await navigator.clipboard.writeText(hex);
      setCopied(hex);
    } catch {
      setCopied("");
    }
  }
  return [copied, copy];
}

function Colors() {
  const [copied, copy] = useCopied();
  return (
    <section id="ds-colors" className="ut-rf-card ut-bk-card" aria-labelledby="ds-colors-h">
      <div className="ut-bk-head">
        <h2 id="ds-colors-h">Colors</h2>
        <span>Select a color to copy its hex.</span>
      </div>
      <div className="ut-bk-swatches">
        {BRAND_COLORS.map((color) => (
          <button key={color.hex} type="button" className="ut-bk-swatch ut-cd" onClick={() => copy(color.hex)}
                  aria-label={`Copy ${color.name}, ${color.hex}`}>
            <span className="ut-bk-chip" style={{ background: color.hex }} aria-hidden="true" />
            <span className="ut-bk-swatch-text">
              <strong>{color.name}</strong>
              <code aria-live="polite">{copied === color.hex ? "Copied" : color.hex}</code>
              <span>{color.use}</span>
            </span>
          </button>
        ))}
      </div>
      <span className="ut-eb">Supporting tones</span>
      <div className="ut-bk-tones">
        {BRAND_SUPPORT.map((color) => (
          <button key={color.hex} type="button" className="ut-bk-tone ut-cd" onClick={() => copy(color.hex)}
                  aria-label={`Copy ${color.name}, ${color.hex}`}>
            <span className="ut-bk-dot" style={{ background: color.hex }} aria-hidden="true" />
            <span>
              <span><strong>{color.name}</strong><code aria-live="polite">{copied === color.hex ? "Copied" : color.hex}</code></span>
              <span>{color.use}</span>
            </span>
          </button>
        ))}
      </div>
    </section>
  );
}

function Typography() {
  const [heads, text, labels] = BRAND_TYPE;
  const row = (face, specimen) => (
    <div className="ut-bk-type-row">
      <div>
        <span className="ut-eb">{face.role}</span>
        <strong>{face.face}</strong>
        {face.specs.map((spec) => <span key={spec}>{spec}</span>)}
      </div>
      {specimen}
    </div>
  );
  return (
    <section id="ds-type" className="ut-rf-card ut-bk-type" aria-labelledby="ds-type-h">
      <div className="ut-bk-type-head"><h2 id="ds-type-h">Typography</h2></div>
      {row(heads, (
        <div className="ut-bk-specimen" style={{ fontFamily: heads.stack }}>
          <span className="h1">886 South Winter Lane</span>
          <span className="h4">Offered at $1,234,567</span>
        </div>
      ))}
      {row(text, (
        <p className="ut-bk-specimen body" style={{ fontFamily: text.stack }}>
          Meticulously maintained home at the top of Alta Heights in a quiet &amp; serene neighborhood.
        </p>
      ))}
      {row(labels, (
        <span className="ut-bk-specimen eyebrow" style={{ fontFamily: labels.stack }}>Property Preview</span>
      ))}
      <div className="ut-bk-type-foot">
        <span>Regular and Italic only. Where the TT fonts are not installed, use DM Sans and DM Mono from Google Fonts.</span>
        <span>Eyebrows are ALL CAPS. Headlines and body copy are sentence case. Signs are Title Case.</span>
      </div>
    </section>
  );
}

function Logos({ workspace }) {
  // The workspace's own uploaded lockups: the dark-ink one for light grounds, the light for dark.
  const inks = { dark: fileUrl(workspace?.logo_dark_url || ""), light: fileUrl(workspace?.logo_light_url || "") };
  const grounds = BRAND_LOGO_GROUNDS.filter((ground) => inks[ground.ink]);
  return (
    <section id="ds-logos" className="ut-rf-card ut-bk-card" aria-labelledby="ds-logos-h">
      <div className="ut-bk-head">
        <h2 id="ds-logos-h">Logo Usage</h2>
        <a className="ut-lk" href={BRAND_FOLDER_URL} target="_blank" rel="noreferrer noopener">Download Logos →</a>
      </div>
      {grounds.length ? (
        <div className="ut-bk-grounds">
          {grounds.map((ground) => (
            <figure key={`${ground.ink}-${ground.ground}`}>
              <div style={{ background: ground.ground }}>
                <img src={inks[ground.ink]} alt={`${workspace?.name || "Workspace"} lockup in ${ground.name}`} />
              </div>
              <figcaption><strong>{ground.name}</strong> {ground.on}</figcaption>
            </figure>
          ))}
        </div>
      ) : null}
      <div className="ut-bk-rules">
        <div>
          <span className="ut-eb">Do</span>
          {BRAND_DOS.map((rule) => (
            <div key={rule}>
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4"
                   strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" className="do"><path d="M5 12l5 5 9-10" /></svg>
              <span>{rule}</span>
            </div>
          ))}
        </div>
        <div>
          <span className="ut-eb">Do not</span>
          {BRAND_DONTS.map((rule) => (
            <div key={rule}>
              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2"
                   strokeLinecap="round" aria-hidden="true"><path d="M6 6l12 12M18 6 6 18" /></svg>
              <span>{rule}</span>
            </div>
          ))}
        </div>
      </div>
      <p className="ut-bk-note">Four marks in the brand folder: Primary Wordmark, Stacked Wordmark, UL Monogram and Circle Badge.</p>
    </section>
  );
}

function Spacing() {
  const cell = (item, shape) => (
    <div key={item.name} className="ut-bk-measure">
      <div aria-hidden="true">{shape}</div>
      <div>
        <span><strong>{item.name}</strong><code>{item.px}</code></span>
        <span>{item.use}</span>
      </div>
    </div>
  );
  return (
    <section id="ds-space" className="ut-rf-card ut-bk-card" aria-labelledby="ds-space-h">
      <h2 id="ds-space-h">Spacing And Radius</h2>
      <div className="ut-bk-measures">
        {BRAND_SPACES.map((item) => cell(item, <span className="space" style={{ width: item.px, height: item.px }} />))}
      </div>
      <div className="ut-bk-measures">
        {BRAND_RADII.map((item) => cell(item, <span className="radius" style={{ borderRadius: item.px }} />))}
      </div>
    </section>
  );
}

function Components() {
  const [heads, text, labels] = BRAND_TYPE;
  return (
    <section id="ds-comp" className="ut-bk-comp" aria-labelledby="ds-comp-h">
      <h2 id="ds-comp-h">Components</h2>
      <div>
        <article className="ut-rf-card">
          <div className="ut-bk-demo paper">
            <span className="ut-bk-pill" style={{ fontFamily: text.stack }}>Get started</span>
          </div>
          <div className="ut-bk-cap"><strong>Button</strong><span>The Accent pill. Text on it is Navy, never White.</span></div>
        </article>
        <article className="ut-rf-card">
          <div className="ut-bk-demo preview">
            <span className="eyebrow" style={{ fontFamily: labels.stack }}>Property Preview</span>
            <span className="address" style={{ fontFamily: heads.stack }}>886 South Winter Lane</span>
            <i aria-hidden="true" />
            <span className="price" style={{ fontFamily: heads.stack }}>Offered at $1,234,567</span>
          </div>
          <div className="ut-bk-cap"><strong>Property Preview</strong><span>Eyebrow, address, hairline, price. Centered, with room around it.</span></div>
        </article>
        <article className="ut-rf-card">
          <div className="ut-bk-demo signs" style={{ fontFamily: heads.stack }}>
            <span>Just Listed</span>
            <span>Under Contract</span>
            <span className="accent">Special Financing</span>
          </div>
          <div className="ut-bk-cap"><strong>Status Signs</strong><span>Navy with Sky lettering, or Accent with Navy. SOLD has its own band on physical signs only.</span></div>
        </article>
      </div>
    </section>
  );
}

function DesignSystem({ workspace }) {
  return (
    <>
      <div className="ut-bk-nav">
        <h2>Design System</h2>
        <nav className="ut-rf-jump" aria-label="Design system sections">
          {BRAND_SECTIONS.map((section) => (
            <a key={section.id} className="ut-rf-pill" href={`#${section.id}`}
               onClick={(event) => {
                 event.preventDefault();
                 document.getElementById(section.id)?.scrollIntoView({ behavior: "smooth", block: "start" });
               }}>{section.label}</a>
          ))}
        </nav>
      </div>
      <Colors />
      <Typography />
      <Logos workspace={workspace} />
      <Spacing />
      <Components />
      <section className="ut-bk-studio" aria-labelledby="ut-bk-studio-h">
        <div>
          <span className="ut-eb">AI Studio</span>
          <h2 id="ut-bk-studio-h">Make Posts In AI Studio</h2>
          <p>Get the skill, set up your Content Studio project, and paste in your profile.</p>
        </div>
        <NavLink className="ut-button inverse rf" to="/ai-studio">Open AI Studio<span className="ut-go" aria-hidden="true">→</span></NavLink>
      </section>
    </>
  );
}

function WorkspaceMark({ config }) {
  const brand = config.brand || {};
  const faces = [
    ["--font-display", "Headings"],
    ["--font-text", "Text"],
    ["--font-ui", "Figures And Labels"],
  ];
  return (
    <div className="ut-two-grid">
      <Panel title="Brand Mark">
        {brand.mark_url
          ? <img className="ut-brand-preview" src={brand.mark_url} alt="Brand mark" />
          : (
            <div className="ut-empty">
              <strong>No Mark Uploaded</strong>
              <p>An admin adds the workspace mark in the console under Portal Appearance.</p>
            </div>
          )}
      </Panel>
      <Panel title="Type">
        <div className="ut-type-samples">
          {faces.map(([variable, role]) => (
            <div key={variable} style={{ fontFamily: `var(${variable})`, display: "flex", flexDirection: "column", alignItems: "flex-start", gap: 4, padding: "12px 0" }}>
              {familyOf(variable) || role}
              <small style={{ fontFamily: "var(--font-text)", fontSize: 12, color: "var(--muted)" }}>{role}</small>
            </div>
          ))}
        </div>
      </Panel>
    </div>
  );
}

export default function BrandKit({ config, designSystem }) {
  const eyebrow = useGroupLabel("brand");
  const title = useLabel("brand");
  return (
    <div className="ut-rf ut-bk">
      <PageHead eyebrow={eyebrow} title={title}
                sub={designSystem
                  ? `The ${config?.workspace?.name || "brand"} look in one place: colors, type, logos, spacing and components.`
                  : "Marks, colors and type for this workspace."}
                actions={designSystem ? (
                  <>
                    <a className="ut-button secondary rf" href={BRAND_FOLDER_URL} target="_blank" rel="noreferrer noopener">
                      Brand Guide &amp; Logos <External />
                    </a>
                    <NavLink className="ut-button primary rf" to="/ai-studio">Make A Post In AI Studio</NavLink>
                  </>
                ) : null} />
      {designSystem ? <DesignSystem workspace={config?.workspace} /> : <WorkspaceMark config={config} />}
    </div>
  );
}
