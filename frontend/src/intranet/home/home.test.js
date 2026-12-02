import assert from "node:assert/strict";
import test from "node:test";

import {
  continueCourse, experiencedCourse, firstName, greeting, homeRows, homeSectionVisible,
  leadershipPosts, onboardingSteps, onboardingSummary, postDate, quickTools, requiredTraining,
  thisWeekItems, wtdToday,
} from "./home.js";

const at = (h) => new Date(2026, 0, 5, h, 0);

test("the greeting follows the viewer's clock and uses a first name only", () => {
  assert.equal(greeting(at(8)), "Good morning");
  assert.equal(greeting(at(13)), "Good afternoon");
  assert.equal(greeting(at(19)), "Good evening");
  assert.equal(firstName({ name: "Jace Gillies" }), "Jace");
  assert.equal(firstName({ email: "jace@example.test" }), "jace");
  assert.equal(firstName({}), "");
});

test("the default order lays out as the board: two rows of a main column with a side column", () => {
  const rows = homeRows(["continue", "first30", "numbers", "needs_you", "wtd", "quick_launch"]);
  assert.deepEqual(rows.map((r) => r.type), ["group", "wide", "group"]);
  assert.deepEqual(rows[0].columns, [{ kind: "main", keys: ["continue"] }, { kind: "side", keys: ["first30"] }]);
  assert.deepEqual(rows[2].columns, [{ kind: "main", keys: ["needs_you"] }, { kind: "side", keys: ["wtd", "quick_launch"] }]);
});

test("any order lays out: Sunburst takes its own row, and side sections alone sit side by side", () => {
  const rows = homeRows(["continue", "first30", "numbers", "sunburst", "needs_you", "wtd", "quick_launch"]);
  assert.deepEqual(rows.map((r) => r.type === "wide" ? r.key : "group"), ["group", "numbers", "sunburst", "group"]);
  const flat = homeRows(["wtd", "first30", "quick_launch"]);
  assert.equal(flat[0].flat, true);
  assert.deepEqual(flat[0].columns.map((c) => c.keys), [["wtd"], ["first30"], ["quick_launch"]]);
  assert.deepEqual(homeRows([]), []);
});

const course = (id, lessons, extra = {}) => ({ id, title: id, lessons: lessons.map((l) => ({ id: l })), sections: [], ...extra });

test("continue learning: the furthest-along unfinished course, else featured, required, then first", () => {
  const courses = [course("a", ["a1", "a2"]), course("b", ["b1", "b2", "b3"], { required_for_onboarding: true }), course("c", ["c1"])];
  const picked = continueCourse(courses, { b1: true, b2: true, a1: true }, {});
  assert.equal(picked.course.id, "b");
  assert.equal(picked.mode, "resume");
  assert.equal(picked.next.id, "b3");
  assert.equal(continueCourse(courses, {}, { library: { featured_course_id: "c" } }).course.id, "c");
  assert.equal(continueCourse(courses, {}, {}).course.id, "b");
  assert.equal(continueCourse(courses, {}, {}).mode, "start");
  assert.equal(continueCourse([course("a", ["a1"])], { a1: true }, {}), null);
  assert.equal(continueCourse([], {}, {}), null);
});

test("first 30 days: the first step left is singled out, and nothing is until progress has loaded", () => {
  const items = [{ key: "a", title: "A" }, { key: "b", title: "B" }, { key: "c", title: "C" }];
  const steps = onboardingSteps(items, { a: true });
  assert.deepEqual(steps.map((s) => [s.done, s.current, s.note]),
    [[true, false, "Done"], [false, true, "Up next"], [false, false, "Step 3 of 3"]]);
  assert.equal(onboardingSteps(items, {}, false).some((s) => s.current), false);
  const summary = onboardingSummary(items, { a: true });
  assert.deepEqual([summary.count, summary.total, summary.left, summary.next.key], [1, 3, 2, "b"]);
  assert.deepEqual(summary.segments, [true, false, false]);
  assert.equal(onboardingSummary(items, { a: true, b: true, c: true }).next, null);
});

test("required training, today's blocks and the first nine tools come from the workspace's own data", () => {
  const courses = [course("a", ["a1", "a2"], { required_for_onboarding: true }), course("b", ["b1"])];
  const req = requiredTraining(courses, { a1: true });
  assert.deepEqual(req.map((r) => [r.course.id, r.p.complete, r.p.total]), [["a", 1, 2]]);
  const tools = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10].map((n) => ({ key: `t${n}` }));
  const config = { content: { wtd: { run: { blocks: [{ key: "x" }, { key: "y" }] } },
    tool_groups: [{ tools: tools.slice(0, 4) }, { tools: tools.slice(4) }] } };
  assert.deepEqual(wtdToday(config, { blocks: { x: true } }),
    { total: 2, done: 1, next: { key: "y" } });
  assert.deepEqual(quickTools(config).map((t) => t.key),
    ["t1", "t2", "t3", "t4", "t5", "t6", "t7", "t8", "t9"]);
  assert.deepEqual(wtdToday({}, {}), { total: 0, done: 0, next: null });
});

test("leadership and this week use real rows only, and disappear when there are none", () => {
  assert.deepEqual(leadershipPosts({}), []);
  assert.deepEqual(leadershipPosts({ content: { leadership_posts: [{ title: " ", body: "Hi" }] } }), []);
  const kept = leadershipPosts({ content: { leadership_posts: [
    { id: "1", title: "Moved", body: "Thursday.", author: "Spring" },
  ] } });
  assert.equal(kept.length, 1);
  assert.equal(postDate("2026-08-20", new Date(2026, 7, 1)), "Aug 20");
  assert.equal(postDate("2025-08-20", new Date(2026, 7, 1)), "Aug 20, 2025");
  assert.equal(postDate(""), "");

  const wednesday = new Date(2026, 11, 2);
  const config = { content: {
    courses: [{ id: "c1", lessons: [
      { id: "l1", kind: "live", title: "Contracts clinic", meets: "Tuesdays and Thursdays, 9am" },
      { id: "l2", kind: "live", title: "No day", meets: "See you there, in the sun" },
      { id: "l3", kind: "video", title: "Recording", meets: "Mondays, 8am" },
    ] }],
    wtd: { run: { blocks: [{ key: "b1", title: "Prospecting", minutes: 25 }, { key: "b2", title: " " }] } },
  } };
  const week = thisWeekItems(config, wednesday);
  assert.deepEqual(week.map((item) => [item.day, item.title, item.time]), [
    ["Tue", "Contracts clinic", "9:00am"],
    ["Wed", "Prospecting", "25 min"],
    ["Thu", "Contracts clinic", "9:00am"],
  ]);
  assert.equal(week[0].href, "/training/c1/l1");
  assert.equal(week[1].href, "/wtd");
  assert.deepEqual(thisWeekItems({ content: {} }, wednesday), []);
  assert.equal(homeSectionVisible("leadership", {}), false);
  assert.equal(homeSectionVisible("this_week", { content: {} }, wednesday), false);
  assert.equal(homeSectionVisible("quick_launch", {}), true);
  assert.equal(homeSectionVisible("this_week", config, wednesday), true);
});

test("an experienced home offers the course in progress, not an unstarted onboarding course", () => {
  const courses = [
    course("camp", ["c1"], { required_for_onboarding: true, published_at: "2026-01-01" }),
    course("new", ["n1"], { published_at: "2026-11-01" }),
    course("old", ["o1", "o2"], { published_at: "2026-02-01" }),
  ];
  assert.equal(experiencedCourse(courses, {}).course.id, "new");
  assert.equal(experiencedCourse(courses, {}).mode, "new");
  assert.equal(experiencedCourse(courses, { o1: true }).course.id, "old");
  assert.equal(experiencedCourse(courses, { o1: true }).mode, "resume");
  assert.equal(experiencedCourse(courses, { n1: true, o1: true, o2: true }), null);
});
