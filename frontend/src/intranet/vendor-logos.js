/* Vendor logos for tool tiles.
 *
 * MATCHED ON THE TOOL'S NAME, because that is all a workspace gives us -- the console's Tool
 * Launchpad has a name and a URL, and asking an admin to also pick a logo from a list only we can
 * see would be a third field to get wrong. Matching is on a squashed form of the name, so "Follow
 * Up Boss", "follow-up-boss" and "FollowUpBoss" all land on the same file.
 *
 * The files are the vendors' own marks (assets/logos/SOURCES.md says where each came from). A tool
 * we have no logo for wears a line icon in the portal's own style (toolIcon below): a missing logo
 * should look deliberate rather than broken, and never like a placeholder box.
 */
import brivity from "./assets/logos/brivity.png";
import canva from "./assets/logos/canva.png";
import expRealty from "./assets/logos/exp-realty.png";
import followUpBoss from "./assets/logos/follow-up-boss.png";
import merakiTitleMark from "./assets/logos/meraki-title-mark.png";
import place from "./assets/logos/place.png";
import sisu from "./assets/logos/sisu.svg";
import skool from "./assets/logos/skool.png";
import skyslope from "./assets/logos/skyslope.svg";
import slack from "./assets/logos/slack.svg";
import sympliMortgage from "./assets/logos/sympli-mortgage.png";
import utahrealestate from "./assets/logos/utahrealestate.png";
import { TOOL_ICON_PATHS, TOOL_ICON_RULES, VENDOR_LOGOS } from "./constants.js";

// The logo files by the name VENDOR_LOGOS uses for them.
const FILES = {
  brivity,
  canva,
  "exp-realty": expRealty,
  "follow-up-boss": followUpBoss,
  "meraki-title-mark": merakiTitleMark,
  place,
  sisu,
  skool,
  skyslope,
  slack,
  "sympli-mortgage": sympliMortgage,
  utahrealestate,
};

/* Keyed by the product's words, because SUBSTRINGS ARE NOT NAMES. The first version matched
   `squash(name).includes(key)`, which handed Canva's logo to a tool called "Canvas" -- an LMS a
   training-heavy team plausibly links to, wearing a design tool's mark.

   A logo matches when its words are a PREFIX of the tool's words, so "Sisu Dashboard" is Sisu and
   "Canvas" is not Canva. The squashed whole name is tried first, which catches "SkySlope" written
   as "Sky Slope" and vice versa. */
const LOGOS = VENDOR_LOGOS
  .map((entry) => ({ words: entry.words, src: FILES[entry.logo], wide: Boolean(entry.wide), exact: Boolean(entry.exact) }))
  // Longest first, so "Sympli Mortgage" beats the bare "Sympli" and "PLACE Academy" the bare
  // "PLACE".
  .sort((a, b) => b.words.length - a.words.length);

const squash = (value) => String(value || "").toLowerCase().replace(/[^a-z0-9]/g, "");
const words = (value) => String(value || "").toLowerCase().split(/[^a-z0-9]+/).filter(Boolean);

function match(name) {
  const flat = squash(name);
  if (!flat) return null;
  const exact = LOGOS.find((l) => squash(l.words.join("")) === flat);
  if (exact) return exact;
  const parts = words(name);
  return LOGOS.find((l) => !l.exact && l.words.every((w, i) => parts[i] === w)) || null;
}

/** The logo for a tool name, or null when we have none. */
export function logoFor(name) {
  const hit = match(name);
  return hit ? hit.src : null;
}

/** The logo and whether it is a wordmark that needs a wide slot; null when we have none. */
export function logoInfo(name) {
  const hit = match(name);
  return hit ? { src: hit.src, wide: hit.wide } : null;
}

/** The line icon (an SVG path on a 24px grid) a tool with no logo wears. Always returns one. */
export function toolIcon(name) {
  const parts = words(name);
  const rule = TOOL_ICON_RULES.find((r) => r.words.some((w) => parts.includes(w)));
  return TOOL_ICON_PATHS[rule ? rule.icon : "tool"];
}
