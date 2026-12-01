/* The workspace's appearance, for any portal screen that names a page or shows an intro.
   Provided once by the shell from `config.workspace.appearance`; see appearance.js. */
import { createContext, useContext } from "react";

import { introFor, navGroups, navLabel } from "./appearance.js";

export const AppearanceContext = createContext({});

export function useAppearance() {
  return useContext(AppearanceContext) || {};
}

/** A page's name: the workspace's own, else the product's menu label. */
export function useLabel(id) {
  return navLabel(useAppearance(), id);
}

/** The workspace's own name for a page, or null when it kept the product's. A page whose title
    is longer than its menu label ("Standard Operating Procedures") keeps that title until then. */
export function useOwnLabel(id) {
  const own = (useAppearance().wording || {})[`nav.${id}`];
  return typeof own === "string" && own.trim() ? own.trim() : null;
}

/** The heading of the menu group a page sits in, for its eyebrow; "" in the unheaded group. */
export function useGroupLabel(id) {
  const group = navGroups(useAppearance()).find((g) => g.items.some((i) => i.id === id));
  return group ? group.label : "";
}

/** The line under a page title; "" when the workspace hid it. */
export function useIntro(key) {
  return introFor(useAppearance(), key);
}
