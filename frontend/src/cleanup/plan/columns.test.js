import assert from "node:assert/strict";
import test from "node:test";
import { START, columns, preset, quarterOf, toggleQuarter } from "./columns.js";

const MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const add = (k, n) => {
  const m = Number(k.slice(0, 4)) * 12 + Number(k.slice(5, 7)) - 1 + n;
  return `${Math.floor(m / 12)}-${String((m % 12) + 1).padStart(2, "0")}`;
};
/* The three grains as the server rolls them: only the keys and labels matter here. */
function grains(start, n) {
  const keys = Array.from({ length: n }, (_, i) => add(start, i));
  const uniq = (f) => [...new Set(keys.map(f))];
  return {
    month: { rows: keys.map((k) => ({ key: k, label: `${MON[Number(k.slice(5, 7)) - 1]} ${k.slice(0, 4)}` })) },
    quarter: { rows: uniq(quarterOf).map((k) => ({ key: k, label: `Q${k.slice(-1)} ${k.slice(0, 4)}` })) },
    year: { rows: uniq((k) => k.slice(0, 4)).map((k) => ({ key: k, label: k, months: keys.filter((x) => x.startsWith(k)).length })) },
  };
}
const labels = (c) => c.cols.map((x) => x.label);

test("the page opens on twelve months and the year", () => {
  const c = columns(grains("2027-01", 12), START);
  assert.deepEqual(labels(c), [...MON, "The year"]);
  assert.deepEqual(c.cols.slice(0, 12).map((x) => [x.grain, x.at]), MON.map((_, i) => ["month", i]));
  assert.deepEqual(c.quarters.map((q) => [q.label, q.span, q.open]), [["Q1", 3, true], ["Q2", 3, true], ["Q3", 3, true], ["Q4", 3, true]]);
  assert.equal(c.quarters[0].title, "Close Q1 2027 into one total");
  assert.deepEqual(c.pressed, { months: true, quarters: false, year: false });
  // 212 + 12 x 64 + 88: what a 1440 laptop gives with the side nav open
  assert.equal(c.minWidth, 1068);
  assert.equal(c.template.match(/minmax/g).length, 13);
  assert.ok(c.template.startsWith("212px minmax(64px, 1fr)") && c.template.endsWith("minmax(88px, 1.3fr)"));
  assert.equal(c.cols.at(-1).name, "the year");
});

test("the Quarters preset folds every quarter into one column that reads the quarter grain", () => {
  const c = columns(grains("2027-01", 12), preset("quarters"));
  assert.deepEqual(labels(c), ["Jan – Mar", "Apr – Jun", "Jul – Sep", "Oct – Dec", "The year"]);
  assert.deepEqual(c.cols.slice(0, 4).map((x) => [x.grain, x.at, x.key, x.name]),
    [["quarter", 0, "2027-Q1", "Q1 2027"], ["quarter", 1, "2027-Q2", "Q2 2027"], ["quarter", 2, "2027-Q3", "Q3 2027"], ["quarter", 3, "2027-Q4", "Q4 2027"]]);
  assert.deepEqual(c.quarters.map((q) => q.span), [1, 1, 1, 1]);
  assert.equal(c.quarters[0].title, "Open Q1 2027 to see its months");
  assert.deepEqual(c.pressed, { months: false, quarters: true, year: false });
  assert.equal(c.minWidth, 652);
});

test("one quarter open among folded ones, and no preset is pressed", () => {
  const s = toggleQuarter(preset("quarters"), "2027-Q2");
  const c = columns(grains("2027-01", 12), s);
  assert.deepEqual(labels(c), ["Jan – Mar", "Apr", "May", "Jun", "Jul – Sep", "Oct – Dec", "The year"]);
  assert.deepEqual(c.quarters.map((q) => [q.span, q.open]), [[1, false], [3, true], [1, false], [1, false]]);
  assert.deepEqual(c.pressed, { months: false, quarters: false, year: false });
  // folding it again is the preset again
  assert.deepEqual(columns(grains("2027-01", 12), toggleQuarter(s, "2027-Q2")).pressed, { months: false, quarters: true, year: false });
  // and one folded from months
  const one = columns(grains("2027-01", 12), toggleQuarter(START, "2027-Q4"));
  assert.deepEqual(labels(one).slice(-3), ["Sep", "Oct – Dec", "The year"]);
  assert.deepEqual(one.pressed, { months: false, quarters: false, year: false });
});

test("a preset forgets the quarters folded by hand", () => {
  const s = toggleQuarter(START, "2027-Q1");
  assert.deepEqual(s, { mode: "months", closed: { "2027-Q1": true } });
  assert.deepEqual(preset("months"), START);
  assert.equal(START.closed["2027-Q1"], undefined);
});

test("the Year preset is each calendar year and then the total, and a quarter pressed from it goes back to months", () => {
  const c = columns(grains("2027-01", 12), preset("year"));
  assert.deepEqual(labels(c), ["2027", "The year"]);
  assert.deepEqual([c.cols[0].grain, c.cols[0].at, c.cols[0].months], ["year", 0, 12]);
  assert.deepEqual(c.quarters, []);
  assert.equal(c.yearOnly, true);
  assert.deepEqual(c.pressed, { months: false, quarters: false, year: true });
  assert.deepEqual(toggleQuarter(preset("year"), "2027-Q1"), { mode: "months", closed: { "2027-Q1": true } });
});

test("a period across two years says which year a quarter is in, and ends in Total", () => {
  const g = grains("2026-11", 18);                       // Nov 2026 to Apr 2028
  const c = columns(g, START);
  assert.equal(c.cols.length, 19);
  assert.equal(c.cols.at(-1).label, "Total");
  assert.equal(c.cols.at(-1).name, "the whole plan");
  assert.deepEqual(c.quarters.map((q) => [q.label, q.span]),
    [["Q4 ’26", 2], ["Q1 ’27", 3], ["Q2 ’27", 3], ["Q3 ’27", 3], ["Q4 ’27", 3], ["Q1 ’28", 3], ["Q2 ’28", 1]]);
  const q = columns(g, preset("quarters"));
  assert.deepEqual(labels(q), ["Nov – Dec", "Jan – Mar", "Apr – Jun", "Jul – Sep", "Oct – Dec", "Jan – Mar", "Apr", "Total"]);
  assert.deepEqual(q.cols.slice(0, 7).map((x) => x.at), [0, 1, 2, 3, 4, 5, 6]);
  const y = columns(g, preset("year"));
  assert.deepEqual(labels(y), ["2026", "2027", "2028", "Total"]);
  assert.deepEqual(y.cols.slice(0, 3).map((x) => [x.grain, x.at]), [["year", 0], ["year", 1], ["year", 2]]);
});

test("twelve months that cross a year end in Total, not The year", () => {
  assert.equal(columns(grains("2026-07", 12), START).cols.at(-1).label, "Total");
});

test("a one-month period", () => {
  const g = grains("2027-05", 1);
  assert.deepEqual(labels(columns(g, START)), ["May", "Total"]);
  assert.deepEqual(labels(columns(g, preset("quarters"))), ["May", "Total"]);
  assert.equal(columns(g, preset("quarters")).cols[0].kind, "quarter");
  assert.deepEqual(columns(g, START).quarters.map((q) => [q.label, q.span]), [["Q2", 1]]);
  assert.deepEqual(labels(columns(g, preset("year"))), ["2027", "Total"]);
});

test("no rows yet draws the last column and nothing else", () => {
  assert.deepEqual(labels(columns({}, START)), ["Total"]);
});
