/* The rail's groups, built from the product's registry plus the pages a workspace authored.
   Pure, so it is tested under node (shell/nav.test.js). */
import { navGroups } from "../appearance.js";
import { NAV_GROUP_ALIASES, NAV_GROUPS, ROUTE_ONLY } from "../constants.js";

/* Nothing is gated on a vendor any more. Kept as a map rather than deleted because the nav filter
   reads it, and a page that genuinely needs a precondition later belongs here. */
export const VENDOR_READY = {};

export const ALL_NAV = [...NAV_GROUPS.flatMap((group) => group.items), ...ROUTE_ONLY];

/** Which nav id a path belongs to. An authored page is /p/<key>, identified the same way. */
export function activeIdForPath(pathname) {
  const parts = String(pathname || "").split("/").filter(Boolean);
  if (parts[0] === "p" && parts[1]) return `p/${parts[1]}`;
  return parts[0] || "home";
}

/** The route for a nav id. */
export function routeFor(id) {
  return id === "home" ? "/" : `/${id}`;
}

/* THE RAIL IS PART BUILT-IN, PART THE WORKSPACE'S. The built-in pages come in the workspace's own
   groups, order and names, minus any it hid (appearance.js; spec 5.2). Authored pages join the
   group they name (old headings follow NAV_GROUP_ALIASES). A product heading the workspace renamed
   still finds its group, through the pages that were in it; a heading nobody has becomes a group of
   its own rather than being dropped. `visible(item)` filters by capability; empty groups go. */
export function buildNav(authored, visible = () => true, appearance = {}) {
  const groups = navGroups(appearance).map((group) => ({ ...group, items: [...group.items] }));
  const byLabel = new Map(groups.map((group) => [group.label, group]));
  NAV_GROUPS.forEach((product) => {
    if (byLabel.has(product.label)) return;
    const ids = new Set(product.items.map((i) => i.id));
    const moved = groups.find((group) => group.items.some((i) => ids.has(i.id)));
    if (moved) byLabel.set(product.label, moved);
  });
  [...(authored || [])].sort((a, b) => (a.sort ?? 0) - (b.sort ?? 0)).forEach((page) => {
    const item = { id: `p/${page.key}`, label: page.title, icon: "page" };
    const named = page.nav_group ?? "Workspace";
    const label = Object.prototype.hasOwnProperty.call(NAV_GROUP_ALIASES, named)
      ? NAV_GROUP_ALIASES[named] : named;
    const group = byLabel.get(label);
    if (group) {
      group.items.push(item);
    } else {
      const created = { label, items: [item] };
      byLabel.set(label, created);
      groups.push(created);
    }
  });
  return groups
    .map((group) => ({ ...group, items: group.items.filter(visible) }))
    .filter((group) => group.items.length);
}

/* AI Studio belongs to one workspace. It is not a product page every workspace
   arranges: the menu registry stays the product's, and this item is added beside
   Brand kit when the signed-in workspace is that one. */
const AI_STUDIO = { id: "ai-studio", label: "AI Studio", icon: "studio" };

export function withAiStudio(groups, tenantSlug) {
  if (tenantSlug !== "utah-life") return groups;
  if ((groups || []).some((group) => group.items.some((item) => item.id === AI_STUDIO.id))) {
    return groups;
  }
  const item = { ...AI_STUDIO };
  const host = (groups || []).findIndex((group) => group.items.some((entry) => entry.id === "brand"));
  const index = host === -1
    ? (groups || []).findIndex((group) => group.label === "Team")
    : host;
  if (index === -1) return [...(groups || []), { label: "Team", items: [item] }];
  return groups.map((group, i) => {
    if (i !== index) return group;
    const at = group.items.findIndex((entry) => entry.id === "brand");
    const items = [...group.items];
    items.splice(at === -1 ? items.length : at + 1, 0, item);
    return { ...group, items };
  });
}

/* Our Joint Ventures is that same workspace's page, in a Partners group of its own at the foot of
   the menu (reference/jv-partners-mockup.png). */
const JV_PARTNERS = { id: "jv-partners", label: "JV Partners", icon: "partners" };

export function withJvPartners(groups, tenantSlug) {
  if (tenantSlug !== "utah-life") return groups;
  const list = groups || [];
  if (list.some((group) => group.items.some((item) => item.id === JV_PARTNERS.id))) return list;
  const at = list.findIndex((group) => group.label === "Partners");
  if (at === -1) return [...list, { label: "Partners", items: [{ ...JV_PARTNERS }] }];
  return list.map((group, i) => (i === at ? { ...group, items: [...group.items, { ...JV_PARTNERS }] } : group));
}

/** Everything one workspace's menu gains beyond the product's pages. */
export function withWorkspacePages(groups, tenantSlug) {
  return withJvPartners(withAiStudio(groups, tenantSlug), tenantSlug);
}
