/* THE PORTAL'S TOKENS, worked out from a workspace's four colours. Pure: no DOM, so it can be
 * tested under node and read by the console's Brand tab as well as applied by palette.js.
 *
 * Four inputs (ink, brand, accent, canvas) and nothing tenant-specific in here. NEUTRAL is the
 * product's own default, Axcion evergreen, the values the stylesheet ships with. A workspace's
 * colours are data, saved from the console's Brand tab (spec 4.3).
 *
 * TEXT TOKENS ARE SOLVED, NOT BLENDED BY A FIXED AMOUNT. A fixed 40% blend toward the canvas is
 * readable on one palette and grey-on-grey on the next, so body and secondary text step away
 * from the ink only as far as a contrast target allows. Accent never carries small text
 * (spec 4.3): it fills bars, the rail's active marker and cover blocks, and nothing else.
 */
import { WHITE, BLACK, contrast, luminance, mix, onBrand } from "../color.js";

export const NEUTRAL = { ink: "#16201F", brand: "#3F6B66", accent: "#BDD5D0", canvas: "#F5F6F3" };
export const SWATCHES = ["ink", "brand", "accent", "canvas"];

// Targets. 4.5 is the floor for text; the steps sit above it so a rounding error never lands below.
const BODY_CONTRAST = 7.5;
const MUTE_CONTRAST = 4.8;
const DEEP_CONTRAST = 7;            // chip text on the soft fill
const RAIL_TEXT_CONTRAST = 9.5;
const RAIL_DIM_CONTRAST = 5.5;      // group labels on the rail are small text
const NON_TEXT_CONTRAST = 3;        // WCAG 1.4.11: bars and indicators
const SOFT_LUMINANCE = 0.84;

const HEX = /^#[0-9A-Fa-f]{6}$/;

/** The four swatches, upper-cased, with NEUTRAL filling anything missing or malformed. */
export function paletteOf(raw) {
  const out = { ...NEUTRAL };
  SWATCHES.forEach((key) => {
    const value = raw?.[key];
    if (HEX.test(value || "")) out[key] = value.toUpperCase();
  });
  return out;
}

/** True when a stored palette is the product default, so the stylesheet's own values apply. */
export function isNeutral(raw) {
  const p = paletteOf(raw);
  return SWATCHES.every((key) => p[key] === NEUTRAL[key]);
}

/* The first blend from `from` toward `to`, in 1% steps, that `ok` accepts. `to` if none does. */
function seek(from, to, ok) {
  for (let i = 0; i <= 100; i += 1) {
    const candidate = mix(from, to, i / 100);
    if (ok(candidate)) return candidate;
  }
  return to;
}

/** Every derived token as {"--name": "#RRGGBB"}. */
export function deriveTokens(raw) {
  const p = paletteOf(raw);
  const card = WHITE;
  const page = p.canvas;
  const reads = (c) => Math.min(contrast(c, page), contrast(c, card));

  // The rail is the ink. A dark ink gets lighter steps on it; a light one (only possible on a
  // dark canvas, see console.py) gets darker ones.
  const rail = p.ink;
  const away = luminance(rail) < 0.4 ? WHITE : BLACK;
  const railStep = (t) => mix(rail, away, t);
  const onRail = (target) => (c) => contrast(c, rail) >= target;

  const soft = luminance(p.accent) >= SOFT_LUMINANCE
    ? p.accent
    : seek(p.accent, WHITE, (c) => luminance(c) >= SOFT_LUMINANCE);
  const deep = seek(p.brand, BLACK, (c) => contrast(c, soft) >= DEEP_CONTRAST);
  const railText = seek(railStep(0.5), away, onRail(RAIL_TEXT_CONTRAST));
  const body = seek(mix(p.ink, page, 0.3), p.ink, (c) => reads(c) >= BODY_CONTRAST);

  // GENERATED COVERS (spec 4.3): four brand grounds, each with its watermark one step off the
  // ground and a text colour checked at 4.5:1 for the course hero that sits on it.
  const covers = {};
  [p.brand, p.ink, p.accent, body].forEach((ground, i) => {
    const n = i + 1;
    covers[`--c${n}`] = ground;
    covers[`--c${n}w`] = luminance(ground) < 0.03 ? mix(ground, WHITE, 0.07) : mix(ground, BLACK, 0.16);
    covers[`--c${n}on`] = contrast(WHITE, ground) >= 4.5 ? WHITE : p.ink;
  });
  const railDim = seek(railStep(0.35), away, onRail(RAIL_DIM_CONTRAST));

  return {
    "--ink": p.ink,
    "--brand": p.brand,
    "--primary": p.brand,
    "--onbrand": onBrand(p.brand, p.ink) || WHITE,
    // Text on an ink fill (the Ask button): white when it reads, else black.
    "--onink": contrast(WHITE, p.ink) >= 4.5 ? WHITE : BLACK,
    "--accent": p.accent,
    "--page": page,
    "--card": card,
    "--soft": soft,
    "--deep": deep,
    // Progress fill: the accent when it stands out from a white card, else the brand.
    "--bar": contrast(p.accent, card) >= NON_TEXT_CONTRAST ? p.accent : p.brand,
    "--body": body,
    "--muted": seek(mix(p.ink, page, 0.6), p.ink, (c) => reads(c) >= MUTE_CONTRAST),
    "--faint": seek(mix(p.ink, page, 0.6), p.ink, (c) => reads(c) >= MUTE_CONTRAST),
    "--line": mix(page, p.ink, 0.11),
    "--rail": rail,
    "--rail-hover": railStep(0.035),
    "--rail-active": railStep(0.055),
    "--rail-line": railStep(0.075),
    "--dark-line": railStep(0.10),
    "--rail-text": railText,
    "--rail-dim": railDim,
    "--rail-label": railDim,
    // The active marker on the rail: the accent when it shows against the rail, else rail text.
    "--rail-hi": contrast(p.accent, rail) >= NON_TEXT_CONTRAST ? p.accent : railText,
    // Who's Who and Win the Day steps, the same blends palette.js has always used.
    "--hair": mix(page, WHITE, 0.43),
    "--line-done": mix(page, p.ink, 0.038),
    "--input-line": mix(page, p.ink, 0.176),
    "--steel": mix(p.brand, WHITE, 0.206),
    "--accent-line": mix(p.accent, WHITE, 0.275),
    "--avatar": mix(p.accent, WHITE, 0.54),
    "--photo": mix(p.ink, BLACK, 0.334),
    "--dark-edge": mix(p.ink, WHITE, 0.17),
    // One step off the card, for nested fills: the next-lesson row, the outline's here.
    "--wash": mix(card, page, 0.45),
    ...covers,
  };
}

/** The checks the Brand tab shows, from the same rules the portal and the server use. */
export function contrastReport(raw) {
  const p = paletteOf(raw);
  const t = deriveTokens(p);
  const button = contrast(t["--onbrand"], p.brand);
  return [
    { key: "button", label: "Button text on Brand", ratio: button, min: 4.5,
      ok: button >= 4.5 },
    { key: "text", label: "Ink on Canvas", ratio: contrast(p.ink, p.canvas), min: 4.5,
      ok: contrast(p.ink, p.canvas) >= 4.5 },
    { key: "rail", label: "Rail labels on Ink", ratio: contrast(t["--rail-dim"], p.ink), min: 4.5,
      ok: contrast(t["--rail-dim"], p.ink) >= 4.5 },
    { key: "muted", label: "Secondary text on Canvas", ratio: contrast(t["--muted"], p.canvas),
      min: 4.5, ok: contrast(t["--muted"], p.canvas) >= 4.5 },
  ];
}
