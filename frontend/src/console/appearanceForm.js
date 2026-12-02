/* THE PORTAL APPEARANCE SCREEN'S FORM, as pure functions (tested in appearanceForm.test.js).
 *
 * One draft for all four tabs, so switching tabs never loses an edit, and one Save that sends
 * PATCH /console/workspace with only what changed. The draft's `appearance` is kept in the shape
 * the server stores: only what this workspace chose, never the product's defaults written out. The
 * portal's own resolver (intranet/appearance.js) reads both, so what the console shows and what
 * members see come from the same rules.
 */
import {
  cardFields, coverStyle, homeLayout, homeSetting, navArrangement,
} from "../intranet/appearance.js";
import { CARD_FIELDS, INTRO_DEFAULTS, NAV_GROUPS } from "../intranet/constants.js";
import { BRAND_SWATCHES, DEFAULT_BRAND_PALETTE } from "./constants.js";

export const SECTIONS = ["type", "shape", "wording", "nav", "home", "defaults", "library"];
export const NAV_ITEMS = NAV_GROUPS.flatMap((g) => g.items);
export const LABEL_KEYS = [...NAV_ITEMS.map((i) => `nav.${i.id}`), "assistant"];
export const INTRO_KEYS = Object.keys(INTRO_DEFAULTS);

function obj(value) {
  return value && typeof value === "object" && !Array.isArray(value) ? value : {};
}

function clone(value) {
  return JSON.parse(JSON.stringify(value ?? {}));
}

// Only the four swatches. A retired one (gold) is never shown and never sent back.
export function mergePalette(palette) {
  const out = { ...DEFAULT_BRAND_PALETTE };
  BRAND_SWATCHES.forEach(({ key }) => { if (palette?.[key]) out[key] = palette[key]; });
  return out;
}

export function formFrom(workspace) {
  return {
    portal_name: workspace?.portal_name || "",
    tagline: workspace?.tagline || "",
    subdomain: workspace?.subdomain || "",
    palette: mergePalette(workspace?.palette),
    appearance: clone(workspace?.appearance),
    courses: {},
  };
}

/* What a section MEANS, with the product's defaults filled in, so that switching something off
   and on again is not counted as a change. */
export function effective(appearance) {
  const a = obj(appearance);
  const type = obj(a.type);
  const shape = obj(a.shape);
  const wording = obj(a.wording);
  const defaults = obj(a.defaults);
  const library = obj(a.library);
  const { groups, hidden } = navArrangement(a);
  return {
    type: { heading: type.heading || "", body: type.body || "", label: type.label || "" },
    shape: { corners: shape.corners || "", buttons: shape.buttons || "" },
    wording: Object.fromEntries([
      ...LABEL_KEYS.map((k) => [k, String(wording[k] || "").trim()]),
      ...INTRO_KEYS.map((k) => [k, typeof wording[k] === "string" ? wording[k].trim() : INTRO_DEFAULTS[k]]),
    ]),
    nav: { groups: groups.map((g) => ({ label: g.label.trim(), ids: g.ids })), hidden: [...hidden].sort() },
    home: homeLayout(a).map((s) => [s.key, s.on]),
    defaults: { rail: defaults.rail || "expanded", landing: defaults.landing || "home" },
    library: {
      featured_course_id: library.featured_course_id || "",
      category_order: Array.isArray(library.category_order) ? library.category_order : [],
      cover_style: coverStyle(a),
      card_fields: cardFields(a),
    },
  };
}

function leaves(value, path, out) {
  if (value && typeof value === "object" && !Array.isArray(value)) {
    Object.entries(value).forEach(([k, v]) => leaves(v, path ? `${path}.${k}` : k, out));
  } else {
    out[path] = JSON.stringify(value);
  }
  return out;
}

/** The controls that differ from what is saved, by path. Their count is the "unsaved" pill. */
export function changes(draft, saved) {
  const out = [];
  ["portal_name", "tagline", "subdomain"].forEach((k) => {
    if ((draft[k] || "").trim() !== (saved[k] || "").trim()) out.push(k);
  });
  BRAND_SWATCHES.forEach(({ key }) => {
    if ((draft.palette[key] || "").toUpperCase() !== (saved.palette[key] || "").toUpperCase()) {
      out.push(`palette.${key}`);
    }
  });
  const now = leaves(effective(draft.appearance), "appearance", {});
  const was = leaves(effective(saved.appearance), "appearance", {});
  Object.keys(now).forEach((path) => { if (now[path] !== was[path]) out.push(path); });
  Object.entries(draft.courses || {}).forEach(([id, fields]) => {
    Object.keys(fields).forEach((field) => out.push(`courses.${id}.${field}`));
  });
  return out;
}

/** The PATCH /console/workspace body: only the fields and appearance sections that changed. */
export function workspacePatch(draft, saved) {
  const body = {};
  if (draft.portal_name.trim() !== saved.portal_name.trim()) body.portal_name = draft.portal_name.trim();
  if (draft.tagline.trim() !== saved.tagline.trim()) body.tagline = draft.tagline.trim() || null;
  if (draft.subdomain.trim() !== saved.subdomain.trim()) body.subdomain = draft.subdomain.trim();
  if (BRAND_SWATCHES.some(({ key }) => (draft.palette[key] || "").toUpperCase()
      !== (saved.palette[key] || "").toUpperCase())) {
    body.palette = Object.fromEntries(BRAND_SWATCHES.map(({ key }) => [key, draft.palette[key]]));
  }
  const now = effective(draft.appearance);
  const was = effective(saved.appearance);
  const product = effective({});
  const appearance = {};
  SECTIONS.forEach((section) => {
    if (JSON.stringify(now[section]) !== JSON.stringify(was[section])) {
      // A section put back to exactly the product's default is stored as nothing, so a revert
      // leaves the row as it was rather than holding a written-out copy of the defaults.
      const isDefault = JSON.stringify(now[section]) === JSON.stringify(product[section]);
      appearance[section] = isDefault ? null : (draft.appearance[section] ?? null);
    }
  });
  if (Object.keys(appearance).length) body.appearance = appearance;
  return body;
}

/* ─── edits, each returning a new appearance ──────────────────────────────────────────────── */

/** Sets one setting; an empty value takes it back to the product default. */
export function setSetting(appearance, section, key, value) {
  const next = clone(appearance);
  const part = obj(next[section]);
  if (value === null || value === undefined || value === "") delete part[key];
  else part[key] = value;
  if (Object.keys(part).length) next[section] = part;
  else delete next[section];
  return next;
}

/** A page or assistant name. Cleared, or set back to the product's, it is the default again. */
export function setLabel(appearance, key, value, productLabel) {
  const text = String(value || "");
  const keep = text.trim() && text.trim() !== productLabel;
  return setSetting(appearance, "wording", key, keep ? text : null);
}

/** A page introduction. Cleared, it is "" and hides the line; set back to the product's, default. */
export function setIntro(appearance, key, value) {
  const next = clone(appearance);
  const wording = obj(next.wording);
  if (value === null || value === INTRO_DEFAULTS[key]) delete wording[key];
  else wording[key] = value;
  if (Object.keys(wording).length) next.wording = wording;
  else delete next.wording;
  return next;
}

function withNav(appearance, groups, hidden) {
  const next = clone(appearance);
  next.nav = { groups: groups.map((g) => ({ label: g.label, items: g.ids })), hidden: [...hidden] };
  return next;
}

/** The menu as the Layout tab edits it: groups of ids, and the hidden ones. */
export function navDraft(appearance) {
  const { groups, hidden } = navArrangement(appearance);
  return { groups: groups.map((g) => ({ label: g.label, ids: [...g.ids] })), hidden: new Set(hidden) };
}

/** One step up or down; past the end of a group, into the next one. */
export function moveNav(appearance, id, step) {
  const { groups, hidden } = navDraft(appearance);
  const gi = groups.findIndex((g) => g.ids.includes(id));
  if (gi === -1) return appearance;
  const ids = groups[gi].ids;
  const ii = ids.indexOf(id);
  if (step < 0 && ii > 0) [ids[ii - 1], ids[ii]] = [ids[ii], ids[ii - 1]];
  else if (step > 0 && ii < ids.length - 1) [ids[ii + 1], ids[ii]] = [ids[ii], ids[ii + 1]];
  else if (step < 0 && gi > 0) { ids.splice(ii, 1); groups[gi - 1].ids.push(id); }
  else if (step > 0 && gi < groups.length - 1) { ids.splice(ii, 1); groups[gi + 1].ids.unshift(id); }
  else return appearance;
  return withNav(appearance, groups, hidden);
}

/** Dropped onto a group at a position (drag and drop). */
export function dropNav(appearance, id, groupIndex, index) {
  const { groups, hidden } = navDraft(appearance);
  const from = groups.findIndex((g) => g.ids.includes(id));
  if (from === -1 || !groups[groupIndex]) return appearance;
  const at = groups[from].ids.indexOf(id);
  groups[from].ids.splice(at, 1);
  let to = index;
  if (from === groupIndex && at < index) to -= 1;
  groups[groupIndex].ids.splice(Math.max(0, Math.min(to, groups[groupIndex].ids.length)), 0, id);
  return withNav(appearance, groups, hidden);
}

export function renameGroup(appearance, groupIndex, label) {
  const { groups, hidden } = navDraft(appearance);
  if (!groups[groupIndex]) return appearance;
  groups[groupIndex].label = label;
  return withNav(appearance, groups, hidden);
}

/** Shows or hides a page. Home always shows. */
export function toggleNav(appearance, id) {
  if (id === "home") return appearance;
  const { groups, hidden } = navDraft(appearance);
  if (hidden.has(id)) hidden.delete(id);
  else hidden.add(id);
  return withNav(appearance, groups, hidden);
}

/** Home's sections: a step up or down, or a switch flipped. */
export function moveHome(appearance, key, step) {
  const rows = homeLayout(appearance);
  const at = rows.findIndex((r) => r.key === key);
  const to = at + step;
  if (at === -1 || to < 0 || to >= rows.length) return appearance;
  [rows[at], rows[to]] = [rows[to], rows[at]];
  return { ...clone(appearance), home: homeSetting(rows) };
}

export function dropHome(appearance, key, index) {
  const rows = homeLayout(appearance);
  const at = rows.findIndex((r) => r.key === key);
  if (at === -1) return appearance;
  const [row] = rows.splice(at, 1);
  rows.splice(Math.max(0, Math.min(at < index ? index - 1 : index, rows.length)), 0, row);
  return { ...clone(appearance), home: homeSetting(rows) };
}

export function toggleHome(appearance, key) {
  const rows = homeLayout(appearance).map((r) => (r.key === key ? { ...r, on: !r.on } : r));
  return { ...clone(appearance), home: homeSetting(rows) };
}

/** The library's categories in this workspace's order: those it placed, then the rest. */
export function categoryList(appearance, courses) {
  const names = [];
  (courses || []).forEach((c) => {
    const name = (c.category || "").trim();
    if (name && !names.includes(name)) names.push(name);
  });
  const order = obj(appearance.library).category_order || [];
  const rank = (n) => (order.indexOf(n) === -1 ? order.length : order.indexOf(n));
  return names.map((n, i) => ({ n, i })).sort((a, b) => rank(a.n) - rank(b.n) || a.i - b.i).map((x) => x.n);
}

/* Moved back into the courses' own order, the setting is removed rather than stored. */
export function moveCategory(appearance, courses, name, step) {
  const names = categoryList(appearance, courses);
  const at = names.indexOf(name);
  const to = at + step;
  if (at === -1 || to < 0 || to >= names.length) return appearance;
  [names[at], names[to]] = [names[to], names[at]];
  const natural = categoryList({}, courses);
  const same = names.every((n, i) => n === natural[i]);
  return setSetting(appearance, "library", "category_order", same ? null : names);
}

/* Every switch back at the product's default removes the setting. */
export function setCardField(appearance, key, on) {
  const fields = { ...cardFields(appearance), [key]: on };
  const same = CARD_FIELDS.every((f) => fields[f.key] === f.on);
  return setSetting(appearance, "library", "card_fields", same ? null : fields);
}

/* A choice that IS the product's default is stored as nothing. */
export const PRODUCT_DEFAULTS = { rail: "expanded", landing: "home", cover_style: "title", onboarding_days: 90 };

export function setChoice(appearance, section, key, value) {
  return setSetting(appearance, section, key, value === PRODUCT_DEFAULTS[key] ? null : value);
}

/** A course's summary or lead, edited on the Courses tab and saved to the course with Save. */
export function setCourseField(edits, course, field, value) {
  const next = clone(edits);
  const row = { ...(next[course.id] || {}) };
  const was = field === "summary" ? (course.summary || "") : (course.led_by_member_id || "");
  if ((value || "") === was) delete row[field];
  else row[field] = value;
  if (Object.keys(row).length) next[course.id] = row;
  else delete next[course.id];
  return next;
}
