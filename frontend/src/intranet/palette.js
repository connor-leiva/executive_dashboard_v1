/* The workspace's own colours, applied to the portal at runtime.
 *
 * Four swatches (ink, brand, accent, canvas), read live off the workspace row: a save in the
 * console's Brand tab is what members see on their next load, with no publish step (spec 5.1).
 * `gold` is retired (spec 4.1). The server stops serving it, and nothing here reads it.
 *
 * NEUTRAL KEEPS THE STYLESHEET. A workspace with no saved colours, or with the product's own,
 * wears ui.css and tokens.css exactly as written, which are hand-measured. Any other palette
 * gets every token worked out by tokens.js, including the text steps, which are solved for
 * contrast rather than blended by a fixed amount.
 */
// color.js (via tokens.js), NOT ../palette.js: that module paints the dashboard's fonts and
// colours onto the page root the moment it is imported.
import { deriveTokens, isNeutral } from "./tokens.js";

const MANAGED = Object.keys(deriveTokens({}));

export function applyPortalPalette(palette) {
  if (typeof document === "undefined") return;
  const root = document.documentElement;
  MANAGED.forEach((name) => root.style.removeProperty(name));
  if (isNeutral(palette)) return;
  Object.entries(deriveTokens(palette)).forEach(([name, value]) => {
    root.style.setProperty(name, value);
  });
}
