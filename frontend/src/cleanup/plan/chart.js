/* Books Cleanup · Plan -- the chart's geometry and a milestone dot's limits (build guide §6.3). Pure. Nothing here
   works out a figure: it places the server's figures on a scale, and keeps a dragged dot where a milestone may be. */
import { addMonths } from "./months.js";

export const PLOT_H = 240;

const MEMBER_STEPS = [5, 10, 20, 25, 50, 100, 200, 250, 500, 1000, 2000, 5000];
const MONEY_STEPS = [1e3, 2500, 5e3, 1e4, 25e3, 5e4, 1e5, 2e5, 25e4, 5e5, 1e6, 2e6, 25e5, 5e6, 1e7, 2e7, 5e7];

/* The y scale: from zero (or below, when a plan loses money), at most five steps. The members scale keeps half a step
   of headroom so a dot can be dragged up; the share scale always holds the target. */
export function scale(values, { share = false, target = 0 } = {}) {
  let lo = 0, hi = share ? Math.max(0, Number(target) || 0) : 1;
  values.forEach((v) => { if (v < lo) lo = v; if (v > hi) hi = v; });
  const grid = share ? MONEY_STEPS : MEMBER_STEPS;
  const step = grid.find((g) => (hi - lo) / g <= 5) || grid[grid.length - 1];
  let top = Math.ceil((share ? hi : hi + step * 0.5) / step) * step;
  const bot = Math.floor(lo / step) * step;
  if (top === bot) top = bot + step;
  const ticks = [];
  for (let v = bot; v <= top + 1e-6; v += step) ticks.push(v);
  return { top, bot, step, ticks };
}

/* Where month i of n sits across the plot (percent), and where a value sits down it (px). */
export const xOf = (i, n) => (n <= 1 ? 50 : (i / (n - 1)) * 100);
export const yOf = (v, s) => ((s.top - v) / (s.top - s.bot)) * PLOT_H;

/* End labels, top to bottom, pushed apart so two plans that end together can both be read. */
export function spread(ends, gap = 18) {
  const out = [...ends].sort((a, b) => a.y - b.y);
  out.forEach((e, i) => { e.ly = i ? Math.max(e.y, out[i - 1].ly + gap) : e.y; });
  return out;
}

/* The months milestone j may sit on: inside the period, after today's month, and strictly between its neighbours,
   because the server merges two milestones on one month. `null` when there is nowhere to go. */
export function limits(list, j, period, today) {
  let lo = period.start, hi = period.end;
  const after = addMonths(String(today).slice(0, 7), 1);
  if (after > lo) lo = after;
  if (j > 0) { const k = addMonths(list[j - 1].key, 1); if (k > lo) lo = k; }
  if (j < list.length - 1) { const k = addMonths(list[j + 1].key, -1); if (k < hi) hi = k; }
  return lo <= hi ? { lo, hi } : null;
}

/* A dot asked to sit at `want`: whole members, never below zero, its month kept inside its limits. */
export function place(list, j, want, period, today) {
  const cur = list[j];
  const lim = limits(list, j, period, today);
  let key = want.key;
  if (!lim) key = cur.key;
  else if (key > lim.hi) key = lim.hi;
  else if (key < lim.lo) key = lim.lo;
  return { key, members: Math.max(0, Math.round(Number(want.members) || 0)) };
}

/* The pointer as a milestone: fx and fy are how far across and down the plot it is (0 to 1), on the scale frozen at
   the press. */
export function fromPointer(fx, fy, s, months) {
  const cx = Math.min(1, Math.max(0, fx)), cy = Math.min(1, Math.max(0, fy));
  const n = months.length;
  return { key: months[n <= 1 ? 0 : Math.round(cx * (n - 1))], members: Math.round(s.top - cy * (s.top - s.bot)) };
}

/* An arrow key: up and down one member, left and right one month. A month it may not move to leaves it where it is. */
const ARROWS = { ArrowUp: [0, 1], ArrowDown: [0, -1], ArrowLeft: [-1, 0], ArrowRight: [1, 0] };
export function nudge(list, j, cur, arrow, period, today) {
  const d = ARROWS[arrow];
  if (!d) return cur;
  const lim = limits(list, j, period, today);
  let key = cur.key;
  if (d[0] && lim) { const k = addMonths(cur.key, d[0]); if (k >= lim.lo && k <= lim.hi) key = k; }
  return { key, members: Math.max(0, cur.members + d[1]) };
}

export const sameDot = (a, b) => !!a && !!b && a.key === b.key && a.members === b.members;

/* The dashed preview while a dot is held: from its neighbour on the left (the milestone before it, else where the
   saved line starts), through the dot, to its neighbour on the right (the milestone after it, else level to the end,
   because the last count holds). Points are [month index, members]. */
export function preview(list, j, dot, months, firstSaved) {
  const n = months.length, i = months.indexOf(dot.key);
  if (i < 0) return [];
  const at = (m) => (m ? months.indexOf(m.key) : -1);
  const pts = [];
  const li = j > 0 ? at(list[j - 1]) : -1;
  if (li >= 0) pts.push([li, list[j - 1].members]);
  else if (i > 0) pts.push([0, firstSaved]);
  pts.push([i, dot.members]);
  const ri = j < list.length - 1 ? at(list[j + 1]) : -1;
  if (ri >= 0) pts.push([ri, list[j + 1].members]);
  else if (j === list.length - 1 && i < n - 1) pts.push([n - 1, dot.members]);
  return pts;
}

/* A figure against Floor's, under it in Side by side: a comparison of two server figures shown together. */
export function vsFloor(v, floor, isFloor, f, money) {
  if (isFloor) return { text: "the baseline", quiet: true };
  // people are shown whole, so their difference is the difference of what is shown (80 and 48 read +32)
  const d = money ? v - floor : Math.round(v) - Math.round(floor);
  if (Math.abs(d) < 0.5) return { text: "same as Floor", quiet: true };
  const amount = money ? f.money(Math.abs(d)) : f.num(Math.abs(d));
  return { text: `${d > 0 ? "+" : "−"}${amount} vs Floor`, quiet: false };
}
