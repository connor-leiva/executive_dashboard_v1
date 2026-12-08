import { ref } from "./palette.js";

/* Spring · Command Center — shared brand tokens + formatting helpers.
   Palette + type from Spring's Visual Identity System:
   Evergreen / Parchment / Poppy, Poppins + Inter, ribbed gradient.
   Copied verbatim from the canonical mockup. */

/* Ramp-native brand tokens (Spring Command Center brand spec, Section 3). */
/* The 30 palette slots. Their VALUES are CSS variable references, not colours — see palette.js.
   Components keep saying `T.ink`; what `T.ink` resolves to is now decided at runtime by whichever
   workspace is signed in, with Axcion's identity as the default. */
export const T = {
  evergreen: ref("evergreen"),
  ink: ref("ink"),          // text 1
  secondary: ref("secondary"),    // text 2
  tertiary: ref("tertiary"),     // text 3
  slate: ref("slate"),        // secondary text
  muted: ref("muted"),        // text 4 / muted
  meadow: ref("meadow"),
  meadowInk: ref("meadowInk"),
  meadowBg: ref("meadowBg"),
  sprout: ref("sprout"),
  parchment: ref("parchment"),    // page surface
  page: ref("page"),
  line: ref("line"),         // hairline
  white: ref("white"),
  petal: ref("petal"),
  petalDeep: ref("petalDeep"),    // deeper petal — pre-window pill, plan accents, focus rings
  poppy: ref("poppy"),
  poppyActive: ref("poppyActive"),
  poppyText: ref("poppyText"),    // gap / danger text
  gapText: ref("gapText"),
  mist: ref("mist"),
  teal: ref("teal"),
  edge: ref("edge"),         // The Edge nav/identity — terracotta, distinct from the other programs
  daffodil: ref("daffodil"),     // flag dot / attention accent
  daffodilBg: ref("daffodilBg"),
  daffodilText: ref("daffodilText"),
  amber: ref("amber"),        // alias → daffodilText (Forum/drawer "watch" text)
  amberBg: ref("amberBg"),      // alias → daffodilBg
  onDark: ref("onDark"),
  onDarkMute: ref("onDarkMute"),
};

/* ── Books Statement ledger palette + type ────────────────────────────────────────────────
   From Connor's design canvas ("Books Statement.dc.html", 2026-08-21), which supersedes the
   brand tokens above FOR THIS SURFACE ONLY — a financial statement wants a warmer, lower
   contrast ground than the dashboard's, and gold rather than daffodil for the composed rows.

   The hexes live here rather than in the component for the usual reason: a palette in a view
   file is a palette nobody can find, and `frontend/src/books/` is grepped for raw hex.

   Type: Archivo on every number and label (it has tabular figures, which is the whole reason
   a ledger column lines up), Outfit on prose. */
export const LEDGER = {
  // surfaces, lightest to darkest
  card: "#F7F2EA",
  cardEdge: "#D8CDBC",
  paper: "#FFFFFF",
  controls: "#FDFBF7",
  colHead: "#FBF7F1",
  totalBand: "#FBF8F2",
  sectionBand: "#EFE8DC",
  track: "#F0E9DD",

  // rules, faintest to strongest
  ruleLine: "#F7F1E7",       // between account lines
  ruleGroup: "#F4EDE2",      // under a bucket heading
  ruleInner: "#E2D9CA",      // around blocks
  ruleHeader: "#E8E0D3",
  ruleSection: "#DCD2C2",
  pillEdge: "#E0D7C9",

  // ink, darkest to faintest
  deep: "#0E2B22",           // dark rows, active chips, the strongest rule
  // The primary button's hover fill. A TOKEN rather than an inline hex because the
  // allocations folder is grepped for raw hex (check B1), and the obvious substitute --
  // `alpha(deep, .92)` -- is both off-hue and translucent where the design is opaque. This
  // is the one colour in `Allocation Rules v2.dc.html` that was not already in this palette.
  deepHover: "#17402F",
  onDeep: "#F3EFE6",
  body: "#40564B",           // an account name
  bodyDim: "#5C7367",
  tab: "#6D8579",
  muted: "#7C8F85",
  faint: "#8B9C92",          // column headers
  code: "#9AA9A0",           // the account-code column
  ghost: "#A4B1A8",          // footnotes, zero-signal figures

  // on the dark entity bar
  onDeepEyebrow: "#7D9A8D",
  onDeepPill: "#A7C0B4",
  onDeepPillEdge: "#2F5044",
  onDeepPct: "#9DBDAE",

  // accents
  accent: "#5F9C82",         // title tick, summary fill
  accentMuted: "#8FAE9F",    // the operating-expenses fill — a quieter green, not a tint
  accentInk: "#3F7A63",      // "ties to QuickBooks" text
  accentBg: "#EEF4F0",

  // composed (allocated) rows — gold, softer than the dashboard's daffodil
  flagBg: "#FEFAEE",
  flagBgHover: "#FBF3DE",    // hover on a composed row: deeper gold, never neutral
  flagEdge: "#E0C476",
  flagRing: "#D4B45F",
  flagInk: "#93854F",

  // a loss, and something that needs a person (Books Cleanup's "Needs you")
  loss: "#93413A",
  lossBg: "#F7EDEB",
  lossEdge: "#E8C9C4",
  // an explanation of what a change will do, before it is saved
  infoInk: "#2F5D7C",
  infoBg: "#E6EFF5",
  infoEdge: "#C9DCE9",
  accentEdge: "#CFE2D8",
  onDeepLoss: "#F2B8AE",     // "loss", on the dark net-income band

  // Three lines on one chart (Books Cleanup's Plan: the floor, the goal, the stretch). The dataviz reference's first
  // three categorical slots, which validate all-pairs on white (CVD worst 12.6, normal-vision worst 23.0). Two sit
  // under 3:1 against the sheet, so every line carries its own label and the plans' table sits under the chart.
  series1: "#257DE0",
  series2: "#F47230",
  series3: "#00B894",

  // ── Books Cleanup's Plan (docs/books-cleanup-plan-build-guide.md §9.1). Colour has three jobs there: which plan
  // (the three series hues above), which kind of money (the tones below), which state (gold, red, green, always with
  // a word or a sign). No hue was added to the palette: these are tints and shades of the ones above.
  accentDeep: "#1F4A39",     // ink on mint and on green notes (4.5:1 where accentInk is not)
  flagDeep: "#5E5220",       // ink on gold (in place of flagInk on the Plan)
  fieldEdge: "#82948A",      // the edge of a box a person types in, 3:1 on paper
  // a plan's own surface, behind its name
  series1Tint: "#E8F2FD",
  series2Tint: "#FEEFE6",
  series3Tint: "#DFF6EF",
  series1Soft: "#8EBEF2",    // the members bar: what the Floor plan adds
  series1Faint: "#D6E8FB",   // the members bar: members to spare
  // money in: a group band, a tile, an icon chip, a data bar, the guide beside child rows
  inBand: "#E3F1EA",
  inSoft: "#EAF4EE",
  inChip: "#C6E2D3",
  inBar: "#CBE5D8",
  inGuide: "#8CC3A9",
  // money out: the same five
  outBand: "#EDE6DA",
  outSoft: "#F1EBE0",
  outEdge: "#DDD3C2",
  outBar: "#E4DACA",
  outGuide: "#CFC4B1",
  outFill: "#D6CBB8",        // a cost part on the dollar bar
  outFillEdge: "#C3B7A2",    // and its edge
  outMark: "#8A7F6C",        // a cost's share bar
  outInk: "#3D372B",         // ink on stone
  // what's left: the Profit row and tile
  leftBand: "#D5EADF",
  leftEdge: "#B9D9C8",
  restFill: "#7CC6A6",       // the rest of the profit on the dollar bar
  restEdge: "#5FAE8C",
  sparkLeft: "#6FBF9D",      // the bars over the months: what's left
  sparkLoss: "#D98A80",      // and costs beyond revenue
  neutralBand: "#F3EEE4",    // the Members group
  shortCell: "#FBF1D0",      // short of the target, as a cell
  shortHatch: "#F6E3A1",     // and as the hatched segment of the members bar
  overCell: "#DDEFE6",       // over the target
};

/* Archivo everywhere a figure or a label appears; Outfit for prose. Both loaded in
   index.html. The fallbacks matter — a ledger that reflows when a webfont lands is worse
   than one that never had it. */
export const LEDGER_FONT = {
  // The ledger's figures are the data slot by definition — tabular figures are why a column
  // lines up, which is the same reason no pairing lets that slot change.
  num: "var(--font-data)",
  // Was Outfit, a face NO pairing offers. It happened to load because index.html still fetched
  // it, so the Statement read in a fifth family that no workspace could ever change.
  body: "var(--font-text)",
};

export const STATUS = {
  healthy: { dot: T.meadow, text: T.tertiary, label: "Healthy" },
  watch: { dot: T.daffodil, text: T.daffodilText, label: "Watch" },
  opportunity: { dot: T.teal, text: T.teal, label: "Opportunity" },
};

// A brand token (or any #rrggbb) as an rgba() string — lets translucent overlays derive
// from the palette instead of hardcoding rgb triples.
export const alpha = (value, a) => {
  // A token is now `var(--t-poppy)`. JavaScript cannot read what that resolves to — only the
  // browser can — so rewrite it to the rgb triple palette.js emits alongside every token.
  // Everything else (any literal) still takes the hex path unchanged.
  const v = String(value);
  const m = v.match(/^var\((--[\w-]+)\)$/);
  if (m) return `rgba(var(${m[1]}-rgb), ${a})`;
  const h = v.replace("#", "");
  const n = parseInt(h.length === 3 ? h.replace(/./g, "$&$&") : h, 16);
  if (Number.isNaN(n)) return v;                  // unknown shape: hand it back untouched
  return `rgba(${(n >> 16) & 255}, ${(n >> 8) & 255}, ${n & 255}, ${a})`;
};

export const usd = (n) => "$" + Math.abs(Math.round(n)).toLocaleString("en-US");
export const signed = (n) => (n < 0 ? `(${usd(n)})` : usd(n));
// A figure too wide for its tile, the way the loan pipeline and the transactions panel write it:
// $6.5M, $412K, $950.
export function compactUsd(n) {
  if (n == null) return "—";
  const a = Math.abs(n);
  if (a >= 1e9) return `$${(n / 1e9).toFixed(1)}B`;
  if (a >= 1e6) return `$${(n / 1e6).toFixed(1)}M`;
  if (a >= 1e3) return `$${Math.round(n / 1e3)}K`;
  return `$${Math.round(n)}`;
}

// "4 minutes ago" from an ISO timestamp; null-safe.
export function relativeTime(iso) {
  if (!iso) return null;
  const then = new Date(iso).getTime();
  if (Number.isNaN(then)) return null;
  const s = Math.max(0, Math.round((Date.now() - then) / 1000));
  if (s < 60) return "just now";
  const m = Math.round(s / 60);
  if (m < 60) return `${m} minute${m === 1 ? "" : "s"} ago`;
  const h = Math.round(m / 60);
  if (h < 24) return `${h} hour${h === 1 ? "" : "s"} ago`;
  const d = Math.round(h / 24);
  return `${d} day${d === 1 ? "" : "s"} ago`;
}

// Provider key → display name.
export const PROVIDER_NAME = {
  qbo: "QuickBooks",
  sisu: "Sisu",
  fub: "Follow Up Boss",
  ghl: "Go High Level",
  arive: "Arive",
  meta_ads: "Meta Ads",
};

