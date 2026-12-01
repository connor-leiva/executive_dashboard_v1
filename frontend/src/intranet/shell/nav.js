/* The rail's groups, built from the product's registry plus the pages a workspace authored.
   Pure, so it is tested under node (shell/nav.test.js). */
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

/* THE RAIL IS PART BUILT-IN, PART THE WORKSPACE'S. Authored pages join the group they name (old
   headings follow NAV_GROUP_ALIASES); a heading nobody built in becomes a group of its own rather
   than being dropped. `visible(item)` filters by capability; empty groups disappear. */
export function buildNav(authored, visible = () => true) {
  const groups = NAV_GROUPS.map((group) => ({ ...group, items: [...group.items] }));
  const byLabel = new Map(groups.map((group) => [group.label, group]));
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
