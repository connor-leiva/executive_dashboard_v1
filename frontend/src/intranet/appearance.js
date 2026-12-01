/* A WORKSPACE'S PORTAL APPEARANCE, as the portal draws it (spec 5.1, 5.2).
 *
 * The workspace row carries only what its admins chose in the console's Portal appearance screen
 * (`config.workspace.appearance`). Everything they left alone is the product default, filled in
 * here from the registries in constants.js. Live on save: there is no draft, so the next load is
 * what a save looks like.
 *
 * Pure functions, tested under node (appearance.test.js), apart from applyAppearance(), which
 * paints the type and shape tokens onto the page. Nothing here names a tenant: a workspace's look
 * is its own data, never a branch in code.
 */
import {
  APPEARANCE_FONTS, BUTTON_OPTIONS, CARD_FIELDS, CORNER_OPTIONS, COVER_STYLES, HOME_SECTIONS,
  INTRO_DEFAULTS, LANDING_OPTIONS, NAV_GROUPS,
} from "./constants.js";

const NAV_ITEMS = NAV_GROUPS.flatMap((group) => group.items);
const NAV_BY_ID = Object.fromEntries(NAV_ITEMS.map((item) => [item.id, item]));
const HOME_BY_KEY = Object.fromEntries(HOME_SECTIONS.map((section) => [section.key, section]));

function obj(value) {
  return value && typeof value === "object" && !Array.isArray(value) ? value : {};
}

function list(value) {
  return Array.isArray(value) ? value : [];
}

function section(appearance, key) {
  return obj(obj(appearance)[key]);
}

/* ─── wording ─────────────────────────────────────────────────────────────────────────────── */

/** A menu page's name: the workspace's own, else the product's. Also its page title. */
export function navLabel(appearance, id) {
  const own = section(appearance, "wording")[`nav.${id}`];
  return (typeof own === "string" && own.trim()) || NAV_BY_ID[id]?.label || id;
}

/** The line under a page title. "" is the workspace hiding it; missing is the product's line. */
export function introFor(appearance, key) {
  const own = section(appearance, "wording")[key];
  if (typeof own === "string") return own.trim();
  return INTRO_DEFAULTS[key] || "";
}

/** The assistant's name, on the top-bar button and the Ask page. */
export function assistantName(appearance, workspaceName) {
  const own = section(appearance, "wording").assistant;
  if (typeof own === "string" && own.trim()) return own.trim();
  if (!workspaceName || workspaceName === "Your workspace") return "Ask your workspace";
  return `Ask ${workspaceName}`;
}

/* ─── menu ────────────────────────────────────────────────────────────────────────────────── */

/* The menu as ids: the workspace's groups and order, or the product's. A page the product adds
   after a workspace saved its menu still appears, beside its default neighbours, so a new page is
   never lost to an old save. Home can never be hidden. */
export function navArrangement(appearance) {
  const nav = section(appearance, "nav");
  const hidden = new Set(list(nav.hidden).filter((id) => NAV_BY_ID[id] && id !== "home"));
  if (!Array.isArray(nav.groups)) {
    return { groups: NAV_GROUPS.map((g) => ({ label: g.label, ids: g.items.map((i) => i.id) })), hidden };
  }
  const placed = new Set();
  const groups = nav.groups.map((group) => {
    const ids = [];
    list(obj(group).items).forEach((id) => {
      if (NAV_BY_ID[id] && !placed.has(id)) {
        placed.add(id);
        ids.push(id);
      }
    });
    return { label: typeof group?.label === "string" ? group.label : "", ids };
  });
  NAV_ITEMS.forEach((item) => {
    if (placed.has(item.id)) return;
    const own = NAV_GROUPS.find((g) => g.items.some((i) => i.id === item.id));
    const siblings = new Set(own.items.map((i) => i.id));
    let target = groups.find((g) => g.ids.some((id) => siblings.has(id)))
      || groups.find((g) => g.label === own.label);
    if (!target) {
      target = { label: own.label, ids: [] };
      groups.push(target);
    }
    target.ids.push(item.id);
    placed.add(item.id);
  });
  return { groups, hidden };
}

/** The rail's groups, each item carrying its registry entry (route, icon, capability) and name. */
export function navGroups(appearance) {
  const { groups, hidden } = navArrangement(appearance);
  return groups.map((group) => ({
    label: group.label,
    items: group.ids
      .filter((id) => !hidden.has(id))
      .map((id) => ({ ...NAV_BY_ID[id], label: navLabel(appearance, id) })),
  }));
}

/* ─── Home ────────────────────────────────────────────────────────────────────────────────── */

/* Every Home section, in this workspace's order, and whether it shows. A section shows when it is
   in `home.order` and not in `home.hidden`. An opt-in section (Sunburst) is out of the product's
   default order, so it shows only once a workspace switches it on; any other section the product
   adds after a workspace saved its order shows by default. */
export function homeLayout(appearance) {
  const home = section(appearance, "home");
  const hidden = new Set(list(home.hidden));
  const stored = Array.isArray(home.order) ? home.order : null;
  const order = [];
  (stored || HOME_SECTIONS.filter((s) => !s.optIn).map((s) => s.key)).forEach((key) => {
    if (HOME_BY_KEY[key] && !order.includes(key)) order.push(key);
  });
  const listed = new Set(order);
  HOME_SECTIONS.filter((s) => !s.optIn && !listed.has(s.key)).forEach((s) => order.push(s.key));
  HOME_SECTIONS.filter((s) => s.optIn && !listed.has(s.key)).forEach((s) => order.push(s.key));
  return order.map((key) => ({
    ...HOME_BY_KEY[key],
    on: !hidden.has(key) && (listed.has(key) || !HOME_BY_KEY[key].optIn),
  }));
}

/** The keys of the Home sections that show, top to bottom. A section not here makes no request. */
export function homeSections(appearance) {
  return homeLayout(appearance).filter((s) => s.on).map((s) => s.key);
}

/* What the console saves from its list of switches: on sections in order, an opt-in section only
   while it is on, and the product's own sections that are off as hidden. */
export function homeSetting(rows) {
  return {
    order: rows.filter((r) => r.on || !HOME_BY_KEY[r.key]?.optIn).map((r) => r.key),
    hidden: rows.filter((r) => !r.on && !HOME_BY_KEY[r.key]?.optIn).map((r) => r.key),
  };
}

/* ─── defaults ────────────────────────────────────────────────────────────────────────────── */

/** Whether the rail starts collapsed for a member who has not chosen for themselves. */
export function railStartsCollapsed(appearance) {
  return section(appearance, "defaults").rail === "collapsed";
}

/** Where a member lands after signing in: a route. Home unless the workspace picked another. */
export function landingRoute(appearance) {
  const landing = section(appearance, "defaults").landing;
  if (!LANDING_OPTIONS.includes(landing) || landing === "home") return "/";
  return `/${landing}`;
}

/* ─── library ─────────────────────────────────────────────────────────────────────────────── */

export function cardFields(appearance) {
  const own = obj(section(appearance, "library").card_fields);
  return Object.fromEntries(CARD_FIELDS.map((f) => [f.key, typeof own[f.key] === "boolean" ? own[f.key] : f.on]));
}

export function coverStyle(appearance) {
  const style = section(appearance, "library").cover_style;
  return COVER_STYLES.some((s) => s.key === style) ? style : "title";
}

/** A generated cover's watermark: the course's title, its number in the library, or nothing. */
export function coverMark(style, title, number) {
  if (style === "plain") return "";
  if (style === "number") return String(number || 0).padStart(2, "0");
  return title || "";
}

/** Categories in the workspace's order; any it has not placed follow in their own order. */
export function orderCategories(names, appearance) {
  const order = list(section(appearance, "library").category_order);
  const rank = (name) => {
    const at = order.indexOf(name);
    return at === -1 ? order.length : at;
  };
  return names
    .map((name, i) => ({ name, i }))
    .sort((a, b) => rank(a.name) - rank(b.name) || a.i - b.i)
    .map((x) => x.name);
}

/** The featured course, if the workspace set one and this member can see it. */
export function featuredCourse(appearance, courses) {
  const id = section(appearance, "library").featured_course_id;
  if (!id) return null;
  return list(courses).find((course) => course.id === id) || null;
}

/* ─── type and shape ──────────────────────────────────────────────────────────────────────── */

const FALLBACK = '"Helvetica Neue", Arial, sans-serif';
const MONO = '"DM Mono", ui-monospace, SFMono-Regular, Consolas, monospace';

function stack(family) {
  return `"${family}", ${FALLBACK}`;
}

/* The CSS variables a workspace's type and shape set. Anything it left alone is absent, so the
   stylesheet's own value stands (tokens.css, ui.css). */
export function appearanceTokens(appearance) {
  const type = section(appearance, "type");
  const shape = section(appearance, "shape");
  const out = {};
  if (APPEARANCE_FONTS.includes(type.heading)) out["--font-display"] = stack(type.heading);
  if (APPEARANCE_FONTS.includes(type.body)) {
    out["--font-text"] = stack(type.body);
    out["--font-ui"] = stack(type.body);
  }
  if (type.label === "mono-caps") {
    out["--font-label"] = MONO;
    out["--label-case"] = "uppercase";
  } else if (type.label === "body-caps") {
    out["--font-label"] = "var(--font-text)";
    out["--label-case"] = "uppercase";
  } else if (type.label === "body") {
    out["--font-label"] = "var(--font-text)";
    out["--label-case"] = "none";
    out["--label-track"] = "0";
  }
  const corners = CORNER_OPTIONS.find((c) => c.key === shape.corners);
  if (corners) {
    out["--r"] = corners.r;
    out["--rs"] = corners.rs;
    out["--r-panel"] = corners.r;     // the older panels (ui.css), which keep 14px until a choice
  }
  const buttons = BUTTON_OPTIONS.find((b) => b.key === shape.buttons);
  if (buttons) out["--rb"] = buttons.rb;
  return out;
}

/** The families to fetch for this appearance, and the one stylesheet URL that fetches them. */
export function fontHref(appearance) {
  const type = section(appearance, "type");
  const families = [];
  [type.heading, type.body].forEach((f) => {
    if (APPEARANCE_FONTS.includes(f) && !families.includes(f)) families.push(f);
  });
  const params = families.map((f) => `family=${f.replace(/ /g, "+")}:wght@400;500;600;700`);
  if (type.label === "mono-caps") params.push("family=DM+Mono:wght@400;500");
  return params.length ? `https://fonts.googleapis.com/css2?${params.join("&")}&display=swap` : "";
}

const MANAGED = [
  "--font-display", "--font-text", "--font-ui", "--font-label", "--label-case", "--label-track",
  "--r", "--rs", "--rb", "--r-panel",
];

/** Paints a workspace's type and shape onto the page, and fetches the fonts it chose. */
export function applyAppearance(appearance) {
  if (typeof document === "undefined") return;
  const root = document.documentElement;
  MANAGED.forEach((name) => root.style.removeProperty(name));
  Object.entries(appearanceTokens(appearance)).forEach(([name, value]) => {
    root.style.setProperty(name, value);
  });
  const href = fontHref(appearance);
  let link = document.getElementById("ut-appearance-fonts");
  if (!href) {
    if (link) link.remove();
    return;
  }
  if (!link) {
    link = document.createElement("link");
    link.id = "ut-appearance-fonts";
    link.rel = "stylesheet";
    document.head.appendChild(link);
  }
  if (link.getAttribute("href") !== href) link.setAttribute("href", href);
}
