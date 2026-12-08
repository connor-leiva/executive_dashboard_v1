import test from "node:test";
import assert from "node:assert/strict";
import { PLOT_H, fromPointer, limits, nudge, place, preview, sameDot, scale, spread, vsFloor, xOf, yOf } from "./chart.js";
import { monthRange } from "./months.js";

const PERIOD = { start: "2027-01", end: "2027-12" };
const TODAY = "2026-12-04";
const MONTHS = monthRange(PERIOD.start, PERIOD.end);
const GOAL = [{ key: "2027-03", members: 90 }, { key: "2027-12", members: 120 }];
const f = { money: (n) => `$${Math.round(n).toLocaleString("en-US")}`, num: (n) => Math.round(n).toLocaleString("en-US") };

test("the members scale starts at zero and keeps half a step of headroom", () => {
  const s = scale([60, 90, 120, 150]);
  assert.equal(s.bot, 0);
  assert.equal(s.step, 50);
  assert.equal(s.top, 200);                               // 150 + 25 rounds up to 200
  assert.deepEqual(s.ticks, [0, 50, 100, 150, 200]);
  assert.equal(yOf(200, s), 0);
  assert.equal(yOf(0, s), PLOT_H);
  assert.equal(yOf(100, s), PLOT_H / 2);
});

test("the share scale holds zero and the target, and goes below zero for a plan that loses money", () => {
  const s = scale([40_000, 763_200], { share: true, target: 1_000_000 });
  assert.equal(s.bot, 0);
  assert.equal(s.top, 1_000_000);
  assert.equal(s.step, 200_000);
  const loss = scale([-30_000, 80_000], { share: true, target: 100_000 });
  assert.ok(loss.bot <= -30_000 && loss.top >= 100_000);
  assert.ok(loss.ticks.length <= 8);
  const none = scale([0, 0], { share: true, target: 0 });
  assert.ok(none.top > none.bot);
});

test("months run edge to edge, and one month sits in the middle", () => {
  assert.equal(xOf(0, 12), 0);
  assert.equal(xOf(11, 12), 100);
  assert.equal(xOf(0, 1), 50);
});

test("end labels that land together are pushed apart, in order", () => {
  const out = spread([{ k: "a", y: 100 }, { k: "b", y: 104 }, { k: "c", y: 20 }]);
  assert.deepEqual(out.map((e) => e.k), ["c", "a", "b"]);
  assert.equal(out[1].ly, 100);
  assert.equal(out[2].ly, 118);
});

test("a dot stays inside the period and strictly between its neighbours", () => {
  assert.deepEqual(limits(GOAL, 1, PERIOD, TODAY), { lo: "2027-04", hi: "2027-12" });
  assert.deepEqual(limits(GOAL, 0, PERIOD, TODAY), { lo: "2027-01", hi: "2027-11" });
  // dropped on the other milestone's month: it stops one month short
  assert.deepEqual(place(GOAL, 1, { key: "2027-03", members: 130 }, PERIOD, TODAY), { key: "2027-04", members: 130 });
  assert.deepEqual(place(GOAL, 0, { key: "2027-12", members: 95 }, PERIOD, TODAY), { key: "2027-11", members: 95 });
  // outside the period: the period's edge
  assert.deepEqual(place(GOAL, 1, { key: "2028-06", members: 130 }, PERIOD, TODAY), { key: "2027-12", members: 130 });
  assert.deepEqual(place(GOAL, 0, { key: "2026-06", members: 95 }, PERIOD, TODAY), { key: "2027-01", members: 95 });
  // whole members, never below zero
  assert.deepEqual(place(GOAL, 1, { key: "2027-12", members: -4.2 }, PERIOD, TODAY), { key: "2027-12", members: 0 });
  assert.deepEqual(place(GOAL, 1, { key: "2027-12", members: 129.6 }, PERIOD, TODAY), { key: "2027-12", members: 130 });
});

test("a dot never moves to this month or earlier, and one with nowhere to go keeps its month", () => {
  const during = { start: "2026-10", end: "2027-09" };
  assert.deepEqual(limits([{ key: "2027-02", members: 90 }], 0, during, TODAY), { lo: "2027-01", hi: "2027-09" });
  const tight = [{ key: "2027-01", members: 80 }, { key: "2027-02", members: 90 }, { key: "2027-03", members: 95 }];
  assert.deepEqual(limits(tight, 1, PERIOD, TODAY), { lo: "2027-02", hi: "2027-02" });
  const one = { start: "2027-01", end: "2027-01" };
  const pair = [{ key: "2026-12", members: 80 }, { key: "2027-01", members: 90 }, { key: "2027-02", members: 95 }];
  assert.deepEqual(place(pair, 1, { key: "2027-01", members: 91 }, one, "2027-01-15"), { key: "2027-01", members: 91 });
});

test("the pointer snaps to a whole month and a whole member on the frozen scale", () => {
  const s = scale([60, 90, 120, 150]);
  assert.deepEqual(fromPointer(1, 0.35, s, MONTHS), { key: "2027-12", members: 130 });
  assert.deepEqual(fromPointer(0, 1, s, MONTHS), { key: "2027-01", members: 0 });
  assert.deepEqual(fromPointer(0.5, 0, s, MONTHS), { key: "2027-07", members: 200 });
  assert.deepEqual(fromPointer(7, -3, s, MONTHS), { key: "2027-12", members: 200 });   // outside the plot: its edge
});

test("arrow keys move one member or one month, inside the same limits", () => {
  const cur = GOAL[1];
  assert.deepEqual(nudge(GOAL, 1, cur, "ArrowUp", PERIOD, TODAY), { key: "2027-12", members: 121 });
  assert.deepEqual(nudge(GOAL, 1, cur, "ArrowDown", PERIOD, TODAY), { key: "2027-12", members: 119 });
  assert.deepEqual(nudge(GOAL, 1, cur, "ArrowLeft", PERIOD, TODAY), { key: "2027-11", members: 120 });
  assert.ok(sameDot(nudge(GOAL, 1, cur, "ArrowRight", PERIOD, TODAY), cur));           // the period ends there
  const next = { key: "2027-04", members: 120 };
  assert.ok(sameDot(nudge(GOAL, 1, next, "ArrowLeft", PERIOD, TODAY), next));          // March is the other milestone's
  assert.deepEqual(nudge(GOAL, 1, { key: "2027-12", members: 0 }, "ArrowDown", PERIOD, TODAY), { key: "2027-12", members: 0 });
  assert.ok(sameDot(nudge(GOAL, 1, cur, "Enter", PERIOD, TODAY), cur));
});

test("the dashed preview runs from the dot to its neighbours", () => {
  // the last dot: back to the milestone before it, and nothing after December
  assert.deepEqual(preview(GOAL, 1, { key: "2027-12", members: 130 }, MONTHS, 70), [[2, 90], [11, 130]]);
  // pulled in to October: level from there to the end, because the last count holds
  assert.deepEqual(preview(GOAL, 1, { key: "2027-10", members: 130 }, MONTHS, 70), [[2, 90], [9, 130], [11, 130]]);
  // the first dot: from where the saved line starts, on to the next milestone
  assert.deepEqual(preview(GOAL, 0, { key: "2027-05", members: 100 }, MONTHS, 70), [[0, 70], [4, 100], [11, 120]]);
  assert.deepEqual(preview(GOAL, 0, { key: "2027-01", members: 100 }, MONTHS, 70), [[0, 100], [11, 120]]);
});

test("Side by side says each figure against Floor's", () => {
  assert.deepEqual(vsFloor(763_200, 763_200, true, f, true), { text: "the baseline", quiet: true });
  assert.deepEqual(vsFloor(1_063_200, 763_200, false, f, true), { text: "+$300,000 vs Floor", quiet: false });
  assert.deepEqual(vsFloor(700_000, 763_200, false, f, true), { text: "−$63,200 vs Floor", quiet: false });
  assert.deepEqual(vsFloor(120, 90, false, f, false), { text: "+30 vs Floor", quiet: false });
  assert.deepEqual(vsFloor(90.2, 90, false, f, false), { text: "same as Floor", quiet: true });
  assert.deepEqual(vsFloor(80.4, 47.6, false, f, false), { text: "+32 vs Floor", quiet: false });   // 80 and 48 as shown
});
