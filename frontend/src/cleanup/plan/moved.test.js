import assert from "node:assert/strict";
import test from "node:test";
import { moved, snap } from "./moved.js";

const f = {
  money: (n) => (n < 0 ? "−$" : "$") + Math.round(Math.abs(n)).toLocaleString("en-US"),
  num: (n) => Math.round(n).toLocaleString("en-US"),
};
const plan = (key, label, take, nw, target = 1000000) => ({
  key, label, totals: { take, new: nw, target }, meets: take >= target - 0.5, short_by: Math.max(0, target - take) });
const P = (...plans) => ({ plans });
const say = (a, b, key = "floor", note) => moved(snap(a), snap(b), key, "Owner", f, note);

test("snap keeps the five server figures of each plan", () => {
  assert.deepEqual(snap(P(plan("floor", "Floor", 763200, 47.5))), {
    floor: { label: "Floor", take: 763200, new: 47.5, target: 1000000, meets: false, short_by: 236800 } });
  assert.deepEqual(snap(null), {});
});

test("1: the take moved, and the plan is still short (the price from $20,000 to $21,000)", () => {
  assert.equal(say(P(plan("floor", "Floor", 763200, 47.5)), P(plan("floor", "Floor", 817200, 47.5))),
    "Owner’s share on the Floor plan: +$54,000. It is short $182,800.");
});

test("1: the take fell, with a true minus sign, and the plan stopped getting there", () => {
  assert.equal(say(P(plan("floor", "Floor", 1010000, 48)), P(plan("floor", "Floor", 956000, 48))),
    "Owner’s share on the Floor plan: −$54,000. It is now short $44,000.");
});

test("2: the new members changed too, and the plan now gets there", () => {
  assert.equal(say(P(plan("goal", "Goal", 943200, 79.6)), P(plan("goal", "Goal", 1123200, 113.2)), "goal"),
    "Owner’s share on the Goal plan: +$180,000. New members to sign: 80 → 113. It now gets there.");
});

test("2: new members alone, and it still gets there", () => {
  assert.equal(say(P(plan("goal", "Goal", 1200000, 48.2)), P(plan("goal", "Goal", 1200000.3, 55.4)), "goal"),
    "New members to sign: 48 → 55. It still gets there.");
});

test("3: nothing moved", () => {
  assert.equal(say(P(plan("floor", "Floor", 763200, 47.5)), P(plan("floor", "Floor", 763200.2, 47.6))),
    "Nothing in the Floor plan moved.");
});

test("4: a target change alone starts with the plan's name", () => {
  assert.equal(say(P(plan("floor", "Floor", 763200, 47.5)), P(plan("floor", "Floor", 763200, 47.5, 700000))),
    "The Floor plan now gets there.");
  assert.equal(say(P(plan("floor", "Floor", 763200, 47.5)), P(plan("floor", "Floor", 763200, 47.5, 900000))),
    "The Floor plan is short $136,800.");
  assert.equal(say(P(plan("floor", "Floor", 763200, 47.5, 700000)), P(plan("floor", "Floor", 763200, 47.5, 600000))),
    "The Floor plan still gets there.");
  assert.equal(say(P(plan("floor", "Floor", 763200, 47.5, 700000)), P(plan("floor", "Floor", 763200, 47.5, 800000))),
    "The Floor plan is now short $36,800.");
});

test("the sentence is about the plan asked for, not the first one", () => {
  const a = P(plan("floor", "Floor", 763200, 47.5), plan("stretch", "Stretch", 1123200, 113));
  const b = P(plan("floor", "Floor", 763200, 47.5), plan("stretch", "Stretch", 1150200, 113));
  assert.equal(say(a, b, "stretch"), "Owner’s share on the Stretch plan: +$27,000. It still gets there.");
  assert.equal(say(a, b, "floor"), "Nothing in the Floor plan moved.");
});

test("a note passed in is the sentence", () => {
  assert.equal(say(P(plan("floor", "Floor", 1, 1)), P(plan("floor", "Floor", 99999, 50)), "floor",
    "This only changes what Plan vs actual flags. The plans did not move."),
    "This only changes what Plan vs actual flags. The plans did not move.");
});

test("a plan that is not in the payload says nothing", () => {
  assert.equal(say(P(), P(plan("floor", "Floor", 1, 1))), "");
});
