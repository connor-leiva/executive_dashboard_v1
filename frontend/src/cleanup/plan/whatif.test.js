import test from "node:test";
import assert from "node:assert/strict";
import { changes, fresh, lastMembers, ranges, result } from "./whatif.js";

const f = { money: (n) => `$${Math.round(n).toLocaleString("en-US")}`, num: (n) => Math.round(n).toLocaleString("en-US") };
const P = {
  company: "Club Co",
  period: { start: "2027-01", end: "2027-12" },
  settings: { price: { value: 20000 }, renew_pct: { value: 80 } },
  plans: [
    { key: "floor", end_members: 90, milestones: [{ key: "2027-01", members: 90 }] },
    { key: "goal", end_members: 120, milestones: [{ key: "2027-01", members: 90 }, { key: "2027-12", members: 120 }] },
    { key: "bare", end_members: 60, milestones: [] },
  ],
};

test("the sliders start from what is saved", () => {
  assert.deepEqual(fresh(P, "goal"), { price: 20000, renew: 80, end: 120 });
  assert.deepEqual(fresh(P, "floor"), { price: 20000, renew: 80, end: 90 });
  assert.equal(lastMembers(P.plans[2]), 60);              // no milestone: the count it ends on
});

test("how far each slider runs", () => {
  const r = ranges(P, "goal");
  assert.deepEqual(r.price, { min: 10000, max: 35000, step: 250 });
  assert.deepEqual(r.renew, { min: 40, max: 100, step: 1 });
  assert.deepEqual(r.end, { min: 0, max: 240, step: 1 });
  assert.equal(ranges(P, "floor").end.max, 200);          // the larger of 200 and twice the last milestone
  const small = ranges({ ...P, settings: { price: { value: 1500 }, renew_pct: { value: 35.5 } } }, "floor");
  assert.deepEqual(small.price, { min: 750, max: 2625, step: 25 });
  assert.equal(small.renew.min, 35);                      // a saved rate under 40 is still on the slider
  assert.equal(ranges({ ...P, settings: { price: { value: 4000 }, renew_pct: { value: 80 } } }, "floor").price.step, 100);
});

test("a trial changes only the paths that differ", () => {
  assert.deepEqual(changes(P, "goal", null), []);
  assert.deepEqual(changes(P, "goal", fresh(P, "goal")), []);
  assert.deepEqual(changes(P, "goal", { price: 21000, renew: 80, end: 120 }),
    [{ path: ["plan", "Club Co", "price"], value: 21000 }]);
  assert.deepEqual(changes(P, "goal", { price: 20000, renew: 70, end: 120 }),
    [{ path: ["plan", "Club Co", "renew_pct"], value: 70 }]);
  const all = changes(P, "goal", { price: 21000, renew: 70, end: 140 });
  assert.deepEqual(all.map((c) => c.path.slice(2).join("/")), ["price", "renew_pct", "plans/goal"]);
});

test("members by the end moves the last milestone, or adds one on the last month", () => {
  assert.deepEqual(changes(P, "goal", { price: 20000, renew: 80, end: 140 }),
    [{ path: ["plan", "Club Co", "plans", "goal"],
       value: { milestones: [{ key: "2027-01", members: 90 }, { key: "2027-12", members: 140 }] } }]);
  assert.deepEqual(changes(P, "bare", { price: 20000, renew: 80, end: 75 }),
    [{ path: ["plan", "Club Co", "plans", "bare"], value: { milestones: [{ key: "2027-12", members: 75 }] } }]);
});

test("a result says how far it is from the saved figure", () => {
  assert.deepEqual(result(763_200, 817_200, f, "money"), { now: "$817,200", sub: "+$54,000, from $763,200", same: false });
  assert.deepEqual(result(763_200, 700_000, f, "money"), { now: "$700,000", sub: "−$63,200, from $763,200", same: false });
  assert.deepEqual(result(763_200, 763_200.2, f, "money"), { now: "$763,200", sub: "no change", same: true });
  assert.deepEqual(result(47.6, 80.4, f, "about"), { now: "about 80", sub: "+32, from about 48", same: false });
  assert.deepEqual(result(110, 104, f, "count"), { now: "104", sub: "−6, from 110", same: false });
  assert.deepEqual(result(110, null, f, "count"), { now: "Out of reach", sub: "from 110", same: false });
  assert.deepEqual(result(null, null, f, "count"), { now: "Out of reach", sub: "no change", same: true });
});
