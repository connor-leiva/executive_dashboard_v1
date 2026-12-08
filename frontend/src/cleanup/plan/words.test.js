import assert from "node:assert/strict";
import test from "node:test";
import { about, addedFor, kindOf, today, why } from "./words.js";

const f = {
  money: (n) => (n < 0 ? "−$" : "$") + Math.round(Math.abs(n)).toLocaleString("en-US"),
  num: (n) => Math.round(n).toLocaleString("en-US"),
  one: (n) => (Math.round(n * 10) / 10).toLocaleString("en-US"),
  pct: (n) => `${n}%`,
};

/* A small invented payload: three months, 60 members before the plan, 90 from January, then 90, then 88. */
const P = {
  owner: "Owner", dues_line: "Membership dues",
  today_view: { members: 60, price: 20000, price_books: 18500, revenue_month: 100000, costs_month: 44000, profit_month: 56000 },
  settings: { price: { value: 20000 }, renew_pct: { value: 80 }, refunds_pct: { value: 0 }, owner_share: { value: 60 }, target: { value: 1000000 } },
  lines: [
    { line: "Events and tickets", side: "revenue", bucket: "fixed", amount: 0 },
    { line: "Staff and contractors", side: "cost", bucket: "fixed", amount: 21000 },
    { line: "Payment processing", side: "cost", bucket: "member", amount: 30 },
    { line: "Advertising and marketing", side: "cost", bucket: "new", amount: 100 },
  ],
  steps: [{ on: true, line: "Staff and contractors", amount: 6000, at: 90, label: "A second hire" },
          { on: false, line: "Staff and contractors", amount: 9000, at: 10, label: "Switched off" }],
  once: [{ on: true, line: "Retreat", amount: 12000, key: "2027-02", label: "The retreat" },
         { on: true, line: "Staff and contractors", amount: 1500, key: "2027-02", label: "A bonus" }],
};
const X = {
  label: "Floor", months: 3, start_members: 60, cost_lines: ["Staff and contractors", "Payment processing", "Advertising and marketing", "Retreat"],
  grains: { month: { rows: [
    { key: "2027-01", label: "Jan 2027", members: 90, new: 31, leaving: 1, revenue: 150000, costs: 32800, profit: 117200, take: 70320, target: 83333.33 },
    { key: "2027-02", label: "Feb 2027", members: 90, new: 1.5, leaving: 1.5, revenue: 150000, costs: 43350, profit: 106650, take: 63990, target: 83333.33 },
    { key: "2027-03", label: "Mar 2027", members: 88, new: 0, leaving: 1.5, revenue: 146666.67, costs: 23640, profit: 123026.67, take: 73816, target: 83333.33 },
  ] } },
};
const M = (at) => ({ kind: "month", grain: "month", at, key: X.grains.month.rows[at].key, name: X.grains.month.rows[at].label });
const Q = { kind: "quarter", grain: "quarter", at: 0, key: "2027-Q1", name: "Q1 2027", months: 3 };
const Y = { kind: "year", grain: "year", at: 0, key: "2027", name: "2027", months: 3 };
const T = { kind: "total", key: "total", name: "the whole plan" };
const row = (key, label, o) => ({ key, label, ...o });
const R = {
  members: row("members", "Members"), new: row("new", "New members to sign"), leaving: row("leaving", "Members who leave"),
  dues: row("l-Membership dues", "Membership dues", { line: "Membership dues", to: "a-price" }),
  fixed: row("l-Staff and contractors", "Staff and contractors", { line: "Staff and contractors", to: "a-l-staff-and-contractors" }),
  member: row("l-Payment processing", "Payment processing", { line: "Payment processing", to: "a-l-payment-processing" }),
  newm: row("l-Advertising and marketing", "Advertising and marketing", { line: "Advertising and marketing", to: "a-l-advertising-and-marketing" }),
  added: row("l-Retreat", "Retreat", { line: "Retreat", to: "once" }),
  revenue: row("revenue", "Revenue"), costs: row("costs", "Costs"), profit: row("profit", "Profit"),
  take: row("take", "Owner’s share"), target: row("target", "Target"), over_short: row("over_short", "Over or short"),
};
const say = (d, c, text = "x") => why(P, X, d, c, text, f);
const SUM = "Every month of the plan, added up. ";

test("the title names the row and the column, and carries the figure as printed", () => {
  const w = say(R.revenue, M(0), "$150,000");
  assert.equal(w.title, "Revenue, Jan 2027");
  assert.equal(w.value, "$150,000");
  assert.equal(say(R.revenue, T).title, "Revenue, the whole plan");
});

test("people in a sentence are whole", () => {
  assert.equal(about(31, f), "about 31 people");
  assert.equal(about(1.4, f), "about 1 person");
  assert.equal(about(1.5, f), "about 2 people");
  assert.equal(about(0.3, f), "fewer than one person");
  assert.equal(about(0, f), "no one");
});

test("what a row is", () => {
  assert.deepEqual(Object.values(R).map((d) => kindOf(P, d)),
    ["members", "new", "leaving", "dues", "line", "line", "line", "added", "revenue", "costs", "profit", "take", "target", "over_short"]);
});

test("members: a month, and anything wider is the count at the end", () => {
  assert.equal(say(R.members, M(0)).body, "The Floor plan has 90 members at the end of Jan 2027. It moves in a straight line between the milestones you set, starting from 60 today.");
  for (const c of [Q, Y, T]) assert.equal(say(R.members, c).body, "The member count at the end of the last month shown here. Members are a count, so they are not added up.");
  assert.deepEqual(say(R.members, T).button, { text: "Change the milestones (step 3)", to: "s3", flash: null });
});

test("new members to sign: growing, holding, coming down, and summed", () => {
  assert.equal(say(R.new, M(0)).body, "About 31 people to sign: enough to move the count from 60 to 90 and to replace about 1 person who will not renew.");
  assert.equal(say(R.new, M(1)).body, "About 2 people to sign, all to replace members who leave. The count holds at 90.");
  assert.equal(say(R.new, M(2)).body, "No one to sign. The count comes down from 90 to 88, and about 2 people will not renew.");
  assert.equal(say(R.new, T).body, `${SUM}Each month is the growth in members plus the ones needed to replace members who leave.`);
  assert.equal(say(R.new, Q).body, "The 3 months of this quarter, added up. Each month is the growth in members plus the ones needed to replace members who leave.");
  assert.deepEqual(say(R.new, M(0)).button, { text: "Change how many renew", to: "a-renew_pct", flash: "a-renew_pct" });
});

test("members who leave", () => {
  assert.equal(say(R.leaving, M(0)).body, "With 80% renewing, 20% of members leave over a year. Spread evenly, that is about 1 person of the 60 members from the month before.");
  assert.equal(say(R.leaving, M(1)).body, "With 80% renewing, 20% of members leave over a year. Spread evenly, that is about 2 people of the 90 members from the month before.");
  assert.equal(say(R.leaving, T).body, `${SUM}With 80% renewing, 20% of members leave over a year, spread evenly across the months.`);
  assert.equal(say(R.leaving, T).button.to, "a-renew_pct");
});

test("membership dues, with and without refunds", () => {
  assert.equal(say(R.dues, M(0)).body, "90 members × $20,000 a year ÷ 12 months.");
  assert.equal(say(R.dues, T).body, `${SUM}Each month is members × $20,000 a year ÷ 12.`);
  const refunds = { ...P, settings: { ...P.settings, refunds_pct: { value: 2 } } };
  assert.equal(why(refunds, X, R.dues, M(0), "x", f).body, "90 members × $20,000 a year ÷ 12 months, less 2% refunds.");
  assert.equal(why(refunds, X, R.dues, T, "x", f).body, `${SUM}Each month is members × $20,000 a year ÷ 12, less 2% refunds.`);
  assert.deepEqual(say(R.dues, M(0)).button, { text: "Change what a member pays", to: "a-price", flash: "a-price" });
});

test("a fixed line, and the costs added on top of it for a month", () => {
  // January: 90 members reach the second hire's 90. February: the hire and the bonus. March: 88 members, neither.
  assert.equal(say(R.fixed, M(0)).body, "Fixed: the same $21,000 every month, whatever the member count. Plus $6,000 from a cost you added for this month.");
  assert.equal(say(R.fixed, M(1)).body, "Fixed: the same $21,000 every month, whatever the member count. Plus $6,000 and $1,500 from costs you added for this month.");
  assert.equal(say(R.fixed, M(2)).body, "Fixed: the same $21,000 every month, whatever the member count.");
  assert.equal(say(R.fixed, T).body, `${SUM}Fixed: the same $21,000 every month, whatever the member count.`);
  assert.deepEqual(say(R.fixed, M(0)).button, { text: "Change this line", to: "a-l-staff-and-contractors", flash: "a-l-staff-and-contractors" });
  assert.deepEqual(addedFor(P, "Staff and contractors", X.grains.month.rows[1]).map((e) => e.label), ["A second hire", "A bonus"]);
});

test("a line by member and a line by new member", () => {
  assert.equal(say(R.member, M(0)).body, "$30 a member a month × 90 members.");
  assert.equal(say(R.member, T).body, `${SUM}$30 a member a month, times the members in each month.`);
  assert.equal(say(R.newm, M(1)).body, "$100 for each new member × 1.5 new members.");
  assert.equal(say(R.newm, Y).body, "The 3 months of 2027, added up. $100 for each new member, times the new members in each month.");
});

test("a line that only an added cost uses", () => {
  assert.equal(say(R.added, M(1)).body, "$12,000 from a cost you added for this month. Nothing else is on this line.");
  assert.equal(say(R.added, M(0)).body, "Nothing lands on this line this month. It holds only the costs you added in step 5.");
  assert.equal(say(R.added, T).body, `${SUM}This line holds only the costs you added in step 5.`);
  assert.deepEqual(say(R.added, T).button, { text: "Change the costs you added", to: "once", flash: null });
});

test("revenue and costs have no button", () => {
  assert.equal(say(R.revenue, M(0)).body, "Everything coming in: membership dues plus any other revenue lines. Open Revenue to see each one.");
  assert.equal(say(R.revenue, T).body, `${SUM}Everything coming in: membership dues plus any other revenue lines. Open Revenue to see each one.`);
  assert.equal(say(R.costs, M(0)).body, "All 4 cost lines added up. Open Costs to see each one.");
  assert.equal(say(R.costs, T).body, `${SUM}All 4 cost lines added up. Open Costs to see each one.`);
  assert.equal(say(R.revenue, M(0)).button, null);
  assert.equal(say(R.costs, T).button, null);
});

test("profit, the share, the target, over or short", () => {
  assert.equal(say(R.profit, M(0)).body, "Revenue of $150,000 minus costs of $32,800.");
  assert.equal(say(R.profit, T).body, `${SUM}Each month is revenue minus costs.`);
  assert.equal(say(R.take, M(0)).body, "60% of the profit: 60% × $117,200.");
  assert.equal(say(R.take, T).body, `${SUM}Each month is 60% of that month’s profit.`);
  assert.deepEqual(say(R.take, T).button, { text: "Change Owner’s share (step 2)", to: "s2", flash: "f-owner_share" });
  assert.equal(say(R.target, M(0)).body, "$1,000,000 a year ÷ 12 months.");
  assert.equal(say(R.target, T).body, "$1,000,000 a year, for the 3 months shown here.");
  assert.equal(say(R.target, Q).body, "$1,000,000 a year, for the 3 months shown here.");
  assert.deepEqual(say(R.target, M(0)).button, { text: "Change the target (step 2)", to: "s2", flash: "f-target" });
  assert.equal(say(R.over_short, M(0)).body, "Owner’s share of $70,320 minus the target of $83,333.");
  assert.equal(say(R.over_short, T).body, `${SUM}Each month is Owner’s share minus the monthly target.`);
  assert.equal(say(R.over_short, T).button, null);
});

test("step 1's six sentences", () => {
  const t = today(P, f);
  assert.deepEqual(Object.keys(t), ["members", "price", "in", "out", "left", "take"]);
  assert.equal(t.members, "People on the member records who are paying and have a renewal date.");
  assert.equal(t.price, "The average of what members on record pay for a year. The books show less because some members joined partway through these months.");
  assert.equal(t.in, "What the books earned in a normal month: the average of the months picked below.");
  assert.equal(t.out, "The 3 cost lines in a normal month, added up. The bar is on the same scale as money in.");
  assert.equal(t.left, "Money in of $100,000 minus money out of $44,000.");
  assert.equal(t.take, "Twelve months at $56,000, times the 60% share.");
  // when the books show as much as the records, the second sentence about the price has nothing to explain
  assert.equal(today({ ...P, today_view: { ...P.today_view, price_books: null } }, f).price, "The average of what members on record pay for a year.");
});
