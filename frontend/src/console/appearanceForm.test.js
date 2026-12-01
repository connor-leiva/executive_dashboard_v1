import assert from "node:assert/strict";
import test from "node:test";

import { homeSections, navGroups, navLabel } from "../intranet/appearance.js";
import { INTRO_DEFAULTS } from "../intranet/constants.js";
import {
  categoryList, changes, dropNav, formFrom, moveCategory, moveHome, moveNav, renameGroup,
  setCardField, setChoice, setCourseField, setIntro, setLabel, setSetting, toggleHome, toggleNav,
  workspacePatch,
} from "./appearanceForm.js";

const WS = { portal_name: "Demo", tagline: "", subdomain: "demo", palette: {}, appearance: {} };

test("a fresh form has nothing to save", () => {
  const saved = formFrom(WS);
  const draft = formFrom(WS);
  assert.deepEqual(changes(draft, saved), []);
  assert.deepEqual(workspacePatch(draft, saved), {});
});

test("flipping a switch and flipping it back is not a change", () => {
  const saved = formFrom(WS);
  const draft = formFrom(WS);
  draft.appearance = toggleNav(toggleNav(draft.appearance, "brand"), "brand");
  draft.appearance = toggleHome(toggleHome(draft.appearance, "wtd"), "wtd");
  assert.deepEqual(changes(draft, saved), []);
  assert.deepEqual(workspacePatch(draft, saved), {});
});

test("Sunburst switched on goes into Home's order, and only that section is sent", () => {
  const saved = formFrom(WS);
  const draft = formFrom(WS);
  draft.appearance = toggleHome(draft.appearance, "sunburst");
  const body = workspacePatch(draft, saved);
  assert.deepEqual(Object.keys(body), ["appearance"]);
  assert.deepEqual(Object.keys(body.appearance), ["home"]);
  assert.equal(body.appearance.home.order.includes("sunburst"), true);
  assert.equal(homeSections(draft.appearance).includes("sunburst"), true);
  assert.equal(changes(draft, saved).length, 1);
});

test("a section put back to the default is sent as null", () => {
  const saved = formFrom({ ...WS, appearance: { shape: { corners: "round" } } });
  const draft = formFrom({ ...WS, appearance: { shape: { corners: "round" } } });
  draft.appearance = setSetting(draft.appearance, "shape", "corners", "");
  assert.deepEqual(workspacePatch(draft, saved), { appearance: { shape: null } });
});

test("a menu renamed and renamed back is stored as nothing, not as the defaults written out", () => {
  const renamed = renameGroup({}, 1, "Grow");
  const saved = formFrom({ ...WS, appearance: renamed });
  const draft = formFrom({ ...WS, appearance: renamed });
  draft.appearance = renameGroup(draft.appearance, 1, "Learn");
  assert.deepEqual(workspacePatch(draft, saved), { appearance: { nav: null } });
});

test("library and defaults set back to the product's are stored as nothing", () => {
  const courses = [{ id: "a", category: "Training" }, { id: "b", category: "Hello Week" }];
  let a = moveCategory({}, courses, "Hello Week", -1);
  a = moveCategory(a, courses, "Hello Week", 1);
  a = setCardField(setCardField(a, "led_by", true), "led_by", false);
  a = setChoice(setChoice(a, "library", "cover_style", "number"), "library", "cover_style", "title");
  a = setChoice(setChoice(a, "defaults", "rail", "collapsed"), "defaults", "rail", "expanded");
  assert.deepEqual(a, {});
});

test("names: a label set back to the product's is the default again; an intro cleared hides", () => {
  let a = setLabel({}, "nav.sops", "Playbooks", "SOPs");
  assert.equal(navLabel(a, "sops"), "Playbooks");
  a = setLabel(a, "nav.sops", "SOPs", "SOPs");
  assert.deepEqual(a, {});
  a = setIntro({}, "intro.home", "");
  assert.equal(a.wording["intro.home"], "");
  assert.deepEqual(setIntro(a, "intro.home", INTRO_DEFAULTS["intro.home"]), {});
});

test("the menu: a step past the top of a group moves into the group above; groups rename", () => {
  let a = moveNav({}, "onboarding", -1);                      // first in Learn
  let groups = navGroups(a);
  assert.deepEqual(groups[0].items.map((i) => i.id), ["home", "wtd", "follow-ups", "onboarding"]);
  a = renameGroup(a, 1, "Grow");
  assert.equal(navGroups(a)[1].label, "Grow");
  a = dropNav(a, "sops", 0, 0);
  assert.equal(navGroups(a)[0].items[0].id, "sops");
  a = toggleNav(a, "home");                                    // never hidden
  assert.equal(navGroups(a)[0].items.some((i) => i.id === "home"), true);
  a = toggleNav(a, "calendar");
  groups = navGroups(a);
  assert.equal(groups.flatMap((g) => g.items).some((i) => i.id === "calendar"), false);
});

test("Home order, categories, card fields and course edits", () => {
  let a = moveHome({}, "numbers", -1);
  assert.deepEqual(homeSections(a).slice(0, 3), ["continue", "numbers", "first30"]);
  const courses = [{ id: "a", category: "Training" }, { id: "b", category: "Hello Week" }];
  assert.deepEqual(categoryList({}, courses), ["Training", "Hello Week"]);
  a = moveCategory({}, courses, "Hello Week", -1);
  assert.deepEqual(categoryList(a, courses), ["Hello Week", "Training"]);
  a = setCardField({}, "led_by", true);
  assert.equal(a.library.card_fields.led_by, true);
  const course = { id: "a", summary: "Old", led_by_member_id: null };
  let edits = setCourseField({}, course, "summary", "New");
  assert.deepEqual(edits, { a: { summary: "New" } });
  edits = setCourseField(edits, course, "summary", "Old");
  assert.deepEqual(edits, {});
});

test("palette and identity changes are counted and sent alongside appearance", () => {
  const saved = formFrom(WS);
  const draft = formFrom(WS);
  draft.portal_name = "Demo Realty";
  draft.palette = { ...draft.palette, brand: "#193056" };
  draft.appearance = setSetting(draft.appearance, "type", "heading", "Archivo");
  const body = workspacePatch(draft, saved);
  assert.equal(body.portal_name, "Demo Realty");
  assert.equal(body.palette.brand, "#193056");
  assert.deepEqual(body.appearance, { type: { heading: "Archivo" } });
  assert.deepEqual(changes(draft, saved).sort(),
    ["appearance.type.heading", "palette.brand", "portal_name"]);
});
