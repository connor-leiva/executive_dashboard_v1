import assert from "node:assert/strict";
import test from "node:test";

import {
  appearanceTokens, assistantName, cardFields, coverMark, coverStyle, featuredCourse, fontHref,
  homeLayout, homeSections, homeSetting, introFor, landingRoute, navArrangement, navGroups,
  navLabel, orderCategories, railStartsCollapsed,
} from "./appearance.js";
import { INTRO_DEFAULTS } from "./constants.js";
import { buildNav } from "./shell/nav.js";

test("an empty appearance is the product's defaults, and Sunburst is not on Home", () => {
  assert.deepEqual(homeSections({}),
    ["continue", "first30", "numbers", "needs_you", "wtd", "quick_launch", "leadership", "this_week"]);
  assert.equal(homeLayout({}).find((s) => s.key === "sunburst").on, false);
  assert.equal(navLabel({}, "sops"), "SOPs");
  assert.equal(introFor({}, "intro.training"), INTRO_DEFAULTS["intro.training"]);
  assert.equal(assistantName({}, "Acme"), "Ask Acme");
  assert.equal(railStartsCollapsed({}), false);
  assert.equal(landingRoute({}), "/");
  assert.deepEqual(cardFields({}), { summary: true, meta: true, required: true, led_by: false });
  assert.equal(coverStyle({}), "title");
  assert.deepEqual(appearanceTokens({}), {});
  assert.equal(fontHref({}), "");
});

test("Sunburst shows only where a workspace put it in its order, and hidden beats order", () => {
  const on = { home: { order: ["continue", "first30", "numbers", "sunburst", "needs_you", "wtd", "quick_launch"], hidden: [] } };
  assert.deepEqual(homeSections(on),
    ["continue", "first30", "numbers", "sunburst", "needs_you", "wtd", "quick_launch", "leadership", "this_week"]);
  assert.equal(homeSections({ home: { order: on.home.order, hidden: ["sunburst"] } }).includes("sunburst"), false);
  // A workspace that reordered its Home but never added Sunburst does not get it.
  assert.equal(homeSections({ home: { order: ["numbers", "continue"] } }).includes("sunburst"), false);
});

test("Home keeps the workspace's order and fills in sections it never placed", () => {
  const layout = homeLayout({ home: { order: ["quick_launch", "numbers"], hidden: ["wtd"] } });
  assert.deepEqual(layout.map((s) => s.key),
    ["quick_launch", "numbers", "continue", "first30", "needs_you", "wtd", "leadership", "this_week", "sunburst"]);
  assert.deepEqual(layout.filter((s) => !s.on).map((s) => s.key), ["wtd", "sunburst"]);
  assert.deepEqual(homeSections({ home: { order: ["nope", "numbers", "numbers"] } })[0], "numbers");
});

test("the console's switches save as order and hidden, and read back the same", () => {
  const rows = homeLayout({}).map((r) => ({ ...r, on: r.key === "sunburst" ? true : r.key !== "wtd" }));
  const saved = homeSetting(rows);
  assert.equal(saved.order.includes("sunburst"), true);
  assert.deepEqual(saved.hidden, ["wtd"]);
  assert.deepEqual(homeLayout({ home: saved }).map((r) => [r.key, r.on]), rows.map((r) => [r.key, r.on]));
  // Switching Sunburst off takes it out of the order rather than hiding it.
  const off = homeSetting(rows.map((r) => (r.key === "sunburst" ? { ...r, on: false } : r)));
  assert.equal(off.order.includes("sunburst"), false);
  assert.equal(off.hidden.includes("sunburst"), false);
});

test("wording renames a page, an intro can be hidden with an empty string, and the assistant renamed", () => {
  const a = { wording: { "nav.sops": "Playbooks", "intro.home": "", assistant: "Ask the desk" } };
  assert.equal(navLabel(a, "sops"), "Playbooks");
  assert.equal(introFor(a, "intro.home"), "");
  assert.equal(introFor(a, "intro.onboarding"), INTRO_DEFAULTS["intro.onboarding"]);
  assert.equal(assistantName(a, "Acme"), "Ask the desk");
  const labels = buildNav([], () => true, a).flatMap((g) => g.items.map((i) => i.label));
  assert.equal(labels.includes("Playbooks"), true);
  assert.equal(labels.includes("SOPs"), false);
});

test("the menu follows the workspace's groups, order and hidden pages; Home cannot be hidden", () => {
  const a = {
    nav: {
      groups: [
        { label: "", items: ["home", "training"] },
        { label: "Grow", items: ["onboarding", "sops"] },
      ],
      hidden: ["home", "brand"],
    },
  };
  const groups = navGroups(a);
  assert.deepEqual(groups[0].items.map((i) => i.id), ["home", "training", "wtd", "follow-ups"]);
  assert.deepEqual(groups[1].items.map((i) => i.id), ["onboarding", "sops"]);
  // Pages the workspace never placed come back beside their default neighbours.
  assert.deepEqual(groups.map((g) => g.label), ["", "Grow", "Work", "Team"]);
  assert.equal(groups.flatMap((g) => g.items).some((i) => i.id === "brand"), false);
  assert.equal(navArrangement(a).hidden.has("home"), false);
  // Every item keeps its registry entry: route id, icon and the capability that gates it.
  assert.equal(groups[0].items[1].capability, "training_library");
});

test("an authored page filed under a renamed product heading finds the renamed group", () => {
  const a = { nav: { groups: [{ label: "People", items: ["directory", "brand", "marketing"] }] } };
  const groups = buildNav([{ key: "jv", title: "JV partners", nav_group: "Team" }], () => true, a);
  const people = groups.find((g) => g.label === "People");
  assert.equal(people.items.at(-1).label, "JV partners");
  assert.equal(groups.some((g) => g.label === "Team"), false);
});

test("type and shape become tokens, and only the chosen fonts are fetched", () => {
  const a = { type: { heading: "Poppins", body: "DM Sans", label: "mono-caps" },
              shape: { corners: "square", buttons: "pill" } };
  const tokens = appearanceTokens(a);
  assert.match(tokens["--font-display"], /^"Poppins"/);
  assert.match(tokens["--font-text"], /^"DM Sans"/);
  assert.match(tokens["--font-label"], /DM Mono/);
  assert.equal(tokens["--label-case"], "uppercase");
  assert.equal(tokens["--r"], "0px");
  assert.equal(tokens["--rb"], "999px");
  const href = fontHref(a);
  assert.match(href, /family=Poppins:wght/);
  assert.match(href, /family=DM\+Sans:wght/);
  assert.match(href, /family=DM\+Mono/);
  assert.deepEqual(appearanceTokens({ type: { heading: "Comic Sans" }, shape: { corners: "blob" } }), {});
  assert.equal(appearanceTokens({ type: { label: "body" } })["--label-case"], "none");
});

test("defaults: the rail can start collapsed and sign-in can land somewhere else", () => {
  assert.equal(railStartsCollapsed({ defaults: { rail: "collapsed" } }), true);
  assert.equal(landingRoute({ defaults: { landing: "training" } }), "/training");
  assert.equal(landingRoute({ defaults: { landing: "onboarding" } }), "/onboarding");
  assert.equal(landingRoute({ defaults: { landing: "wherever" } }), "/");
});

test("library: featured course, category order, cover style and card fields", () => {
  const courses = [{ id: "a", title: "Base Camp" }, { id: "b", title: "Onboarding" }];
  assert.equal(featuredCourse({ library: { featured_course_id: "b" } }, courses).title, "Onboarding");
  assert.equal(featuredCourse({ library: { featured_course_id: "gone" } }, courses), null);
  assert.deepEqual(orderCategories(["Training", "Hello Week", "Admin"],
    { library: { category_order: ["Hello Week", "Training"] } }), ["Hello Week", "Training", "Admin"]);
  assert.equal(coverMark("title", "Base Camp", 1), "Base Camp");
  assert.equal(coverMark("number", "Base Camp", 3), "03");
  assert.equal(coverMark("plain", "Base Camp", 3), "");
  assert.deepEqual(cardFields({ library: { card_fields: { led_by: true, summary: false } } }),
    { summary: false, meta: true, required: true, led_by: true });
});
