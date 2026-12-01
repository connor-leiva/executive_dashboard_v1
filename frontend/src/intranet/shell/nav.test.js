import assert from "node:assert/strict";
import test from "node:test";

import { activeIdForPath, buildNav } from "./nav.js";

test("the default menu is spec 5.3: an unheaded top group, then Learn, Work and Team", () => {
  const groups = buildNav([]);
  assert.deepEqual(groups.map((g) => g.label), ["", "Learn", "Work", "Team"]);
  assert.deepEqual(groups[0].items.map((i) => i.label), ["Home", "Win the Day", "Follow-ups"]);
  assert.deepEqual(groups[1].items.map((i) => i.label),
    ["Your first 30 days", "Training library", "SOPs"]);
  assert.deepEqual(groups[2].items.map((i) => i.label),
    ["Team calendar", "Tool launchpad", "My numbers", "Sunburst coaching"]);
  assert.deepEqual(groups[3].items.map((i) => i.label), ["Who's Who", "Brand kit", "Requests"]);
});

test("Ask and My settings are not in the rail, and no workspace name is compiled in", () => {
  const labels = buildNav([]).flatMap((g) => g.items.map((i) => i.label));
  assert.equal(labels.some((l) => /^Ask\b/.test(l)), false);
  assert.equal(labels.includes("My settings"), false);
  assert.equal(labels.some((l) => /Utah|Sympli/.test(l)), false);
  assert.equal(buildNav([]).flatMap((g) => g.items).every((i) => i.icon), true);
});

test("authored pages follow the old headings to their new groups", () => {
  const groups = buildNav([
    { key: "a", title: "Old workspace page", nav_group: "Workspace" },
    { key: "b", title: "Flyers", nav_group: "Marketing" },
    { key: "c", title: "JV partners", nav_group: "Partners" },
  ]);
  assert.equal(groups[0].items.at(-1).label, "Old workspace page");
  assert.equal(groups.find((g) => g.label === "Team").items.at(-1).label, "Flyers");
  assert.deepEqual(groups.at(-1), { label: "Partners", items: [{ id: "p/c", label: "JV partners", icon: "page" }] });
});

test("a hidden capability removes the item, and an empty group goes with it", () => {
  const groups = buildNav([], (item) => !["calendar", "tools", "numbers", "sunburst"].includes(item.id));
  assert.equal(groups.some((g) => g.label === "Work"), false);
});

test("the active id comes from the path", () => {
  assert.equal(activeIdForPath("/"), "home");
  assert.equal(activeIdForPath("/training/abc/def"), "training");
  assert.equal(activeIdForPath("/p/jv"), "p/jv");
});
