import assert from "node:assert/strict";
import test from "node:test";

import { activeIdForPath, buildNav, withAiStudio, withJvPartners, withWorkspacePages } from "./nav.js";

test("the default menu is spec 5.3: an unheaded top group, then Learn, Work and Team", () => {
  const groups = buildNav([]);
  assert.deepEqual(groups.map((g) => g.label), ["", "Learn", "Work", "Team"]);
  assert.deepEqual(groups[0].items.map((i) => i.label), ["Home", "Win the Day", "Follow-Ups"]);
  assert.deepEqual(groups[1].items.map((i) => i.label),
    ["Your First 30 Days", "Training Library", "SOPs"]);
  assert.deepEqual(groups[2].items.map((i) => i.label),
    ["Team Calendar", "Tool Launchpad", "My Numbers", "Sunburst Coaching"]);
  assert.deepEqual(groups[3].items.map((i) => i.label), ["Who's Who", "Brand Kit", "Requests"]);
});

test("Ask and My settings are not in the rail, and no workspace name is compiled in", () => {
  const labels = buildNav([]).flatMap((g) => g.items.map((i) => i.label));
  assert.equal(labels.some((l) => /^Ask\b/.test(l)), false);
  assert.equal(labels.includes("My Settings"), false);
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
  assert.equal(activeIdForPath("/ai-studio"), "ai-studio");
});

test("AI Studio sits beside Brand kit for one workspace and nowhere else", () => {
  const plain = buildNav([]);
  assert.equal(plain.flatMap((g) => g.items).some((i) => i.id === "ai-studio"), false);
  assert.equal(withAiStudio(plain, "other").flatMap((g) => g.items).some((i) => i.id === "ai-studio"), false);
  const team = withAiStudio(plain, "utah-life").find((g) => g.label === "Team");
  assert.deepEqual(team.items.map((i) => i.id), ["directory", "brand", "ai-studio", "marketing"]);
  assert.equal(team.items.find((i) => i.id === "ai-studio").label, "AI Studio");
  const again = withAiStudio(withAiStudio(plain, "utah-life"), "utah-life");
  assert.equal(again.flatMap((g) => g.items).filter((i) => i.id === "ai-studio").length, 1);
});

test("JV Partners is one workspace's page, in a Partners group of its own, added once", () => {
  const plain = buildNav([], () => true, {});
  assert.equal(withJvPartners(plain, "other").some((g) => g.label === "Partners"), false);
  const menu = withWorkspacePages(plain, "utah-life");
  const partners = menu[menu.length - 1];
  assert.equal(partners.label, "Partners");
  assert.deepEqual(partners.items.map((i) => i.id), ["jv-partners"]);
  assert.equal(activeIdForPath("/jv-partners"), "jv-partners");
  const again = withWorkspacePages(menu, "utah-life").flatMap((g) => g.items).filter((i) => i.id === "jv-partners");
  assert.equal(again.length, 1);
  // A workspace that already has a Partners group (an authored page) gains the item there.
  const authored = buildNav([{ key: "vendors", title: "Vendors", nav_group: "Partners" }], () => true, {});
  const merged = withJvPartners(authored, "utah-life").filter((g) => g.label === "Partners");
  assert.equal(merged.length, 1);
  assert.deepEqual(merged[0].items.map((i) => i.id), ["p/vendors", "jv-partners"]);
});
