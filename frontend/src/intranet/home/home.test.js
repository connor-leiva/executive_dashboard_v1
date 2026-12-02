import assert from "node:assert/strict";
import test from "node:test";

import {
  continueCourse, experiencedCourse, firstName, greeting, homeRows, homeSectionVisible,
  leadershipPosts, onboardingSteps, onboardingSummary, postDate, quickTools, requiredTraining,
  eventTitle, normalizeTitle, thisWeek, thisWeekItems, wtdBlocks, wtdToday,
} from "./home.js";

const at = (h) => new Date(2026, 0, 5, h, 0);

test("the greeting follows the viewer's clock and uses a first name only", () => {
  assert.equal(greeting(at(8)), "Good Morning");
  assert.equal(greeting(at(13)), "Good Afternoon");
  assert.equal(greeting(at(19)), "Good Evening");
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
  const week = thisWeekItems(config);
  // Team events only: today's Win the Day blocks are the member's own day, shown in their section.
  assert.deepEqual(week.map((item) => [item.day, item.title, item.time]), [
    ["Tue", "Contracts clinic", "9:00am"],
    ["Thu", "Contracts clinic", "9:00am"],
  ]);
  assert.equal(week[0].href, "/training/c1/l1");
  assert.deepEqual(wtdBlocks(config, { blocks: { b1: true } }), {
    blocks: [{ key: "b1", title: "Prospecting", minutes: 25, done: true }], planned: 25,
  });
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

/* ─── this week: dedupe, days, caps ───────────────────────────────────────────────────────── */

const live = (id, title, meets) => ({ id, kind: "live", title, meets });
const weekConfig = (...courses) => ({ content: { courses: courses.map((lessons, i) => ({ id: `c${i + 1}`, lessons })) } });

test("a title is normalized: the verb, case, punctuation and '&' for 'and' do not make a new event", () => {
  assert.equal(eventTitle("Attend: Growth Circle"), "Growth Circle");
  assert.equal(eventTitle("Participate: Team Led Role-Play"), "Team Led Role-Play");
  assert.equal(eventTitle("Attendance Policy"), "Attendance Policy");
  assert.equal(normalizeTitle("Attend: Script & Role Play"), normalizeTitle("attend: script and role-play"));
  assert.equal(normalizeTitle("Script & Role Play"), "scriptandroleplay");
  assert.notEqual(normalizeTitle("Team Led Role-Play"), normalizeTitle("Script & Role Play"));
});

test("a recurring event listed in two courses is one event: same day, same time, same title", () => {
  // The week from the screenshot that prompted this (reference/this-week-too-long.png).
  const config = weekConfig(
    [
      live("a1", "Attend: Growth Circle", "Mondays and Fridays at 9:15am"),
      live("a2", "Attend: Winners Circle", "Mondays and Fridays at 9:15am"),
      live("a3", "Attend: Script & Role Play", "Tuesdays at 9:30am"),
      live("a4", "Participate: Team Led Role-Play", "Tuesdays at 9:30am"),
      live("a5", "Attend: High Performance Sales Training", "Wednesdays at 8:30am"),
      live("a6", "Attend: Team Meeting", "Wednesdays at 11:00am"),
      live("a7", "Attend: PLACE All Partner Call", "Fridays at 10:00am"),
    ],
    [
      live("b1", "Attend: Winners Circle", "Mondays and Fridays at 9:15am"),
      live("b2", "Attend: Script and Role Play", "Tuesdays at 9:30am"),
      live("b3", "Attend: Team Meeting", "Wednesdays at 11:00am"),
      live("b4", "Attend: PLACE All Partner Call", "Fridays at 10:00am"),
    ],
  );
  const items = thisWeekItems(config);
  assert.deepEqual(items.map((item) => [item.day, item.title, item.time]), [
    ["Mon", "Growth Circle", "9:15am"],
    ["Mon", "Winners Circle", "9:15am"],
    ["Tue", "Script & Role Play", "9:30am"],
    ["Tue", "Team Led Role-Play", "9:30am"],
    ["Wed", "High Performance Sales Training", "8:30am"],
    ["Wed", "Team Meeting", "11:00am"],
    ["Fri", "Growth Circle", "9:15am"],
    ["Fri", "Winners Circle", "9:15am"],
    ["Fri", "PLACE All Partner Call", "10:00am"],
  ]);
  // The first copy keeps its link.
  assert.equal(items.find((item) => item.title === "Team Meeting").href, "/training/c1/a6");
});

test("the same title at another time, or on another day, is a different event", () => {
  const items = thisWeekItems(weekConfig([
    live("x1", "Team Meeting", "Wednesdays at 11:00am"),
    live("x2", "Team Meeting", "Wednesdays at 2:00pm"),
    live("x3", "Team Meeting", "Thursdays at 11:00am"),
    live("x4", "Team Meeting", "Wednesdays"),
    live("x5", "TEAM MEETING", "Wednesdays"),
  ]));
  assert.deepEqual(items.map((item) => [item.day, item.time]), [
    ["Wed", "11:00am"], ["Wed", "2:00pm"], ["Wed", ""], ["Thu", "11:00am"],
  ]);
});

test("the week is grouped by day, capped per day with the rest counted, and today is marked", () => {
  const config = weekConfig([
    live("m1", "One", "Mondays at 8am"), live("m2", "Two", "Mondays at 9am"),
    live("m3", "Three", "Mondays at 10am"), live("m4", "Four", "Mondays at 11am"),
    live("m5", "Five", "Mondays at 1pm"),
    live("f1", "Friday Call", "Fridays at 10am"),
  ]);
  const wednesday = new Date(2026, 11, 2, 9, 0);
  const week = thisWeek(config, wednesday);
  assert.deepEqual(week.days.map((day) => day.label), ["Mon 30", "Tue 1", "Wed 2", "Thu 3", "Fri 4"]);
  assert.equal(week.range, "Nov 30 to Dec 4");
  assert.equal(week.total, 6);
  const [mon, tue, wed, , fri] = week.days;
  assert.deepEqual(mon.events.map((event) => event.title), ["One", "Two", "Three"]);
  assert.equal(mon.more, 2);
  assert.equal(mon.past, true);
  assert.equal(tue.count, 0);
  assert.equal(tue.more, 0);
  assert.equal(wed.today, true);
  assert.equal(fri.more, 0);
  // A phone shows today and what is next: Monday has passed, so Friday is all there is.
  assert.deepEqual(week.days.filter((day) => day.mobile).map((day) => day.key), ["Fri"]);
  // The cap is a setting, and never below one.
  assert.equal(thisWeek(config, wednesday, 1).days[0].more, 4);
  assert.equal(thisWeek(config, wednesday, 0).days[0].events.length, 3);
});

test("a weekend day has a column only when something is on it", () => {
  const sunday = new Date(2026, 11, 6, 9, 0);
  const none = thisWeek(weekConfig([live("w1", "Team Meeting", "Wednesdays at 11am")]), sunday);
  assert.deepEqual(none.days.map((day) => day.key), ["Mon", "Tue", "Wed", "Thu", "Fri"]);
  // The week Sunday closes is the one that began the Monday before.
  assert.equal(none.days[0].label, "Mon 30");
  const open = thisWeek(weekConfig([live("s1", "Open House Tour", "Saturdays at 10am")]), sunday);
  assert.deepEqual(open.days.map((day) => day.key), ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat"]);
  assert.equal(open.range, "Nov 30 to Dec 5");
  // Nothing is left this week, so a phone shows the last days that had something.
  assert.deepEqual(open.days.filter((day) => day.mobile).map((day) => day.key), ["Sat"]);
});
