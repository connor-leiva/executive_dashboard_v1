/* Books Cleanup · Plan -- what a change moved, in words (build guide §5.3). Pure: two sets of the server's totals go in,
   one sentence comes out. The only sum is a comparison of two server figures shown together ("+$54,000"), which
   principle 1 leaves to the browser. `f` carries the formatters ({ money, num }). */

/* What the saver keeps of each plan before a change, and reads again after it. */
export const snap = (p) => Object.fromEntries((p?.plans || []).map((x) => [x.key, {
  label: x.label, take: x.totals.take, new: x.totals.new, target: x.totals.target, meets: x.meets, short_by: x.short_by }]));

const signed = (d, f) => (d > 0 ? "+" : "−") + f.money(Math.abs(d));

/* `before` and `after` are snap()s; `key` is the plan the sentence is about. A `note` given with the change is the
   sentence (the fixed notes of §5.3). */
export function moved(before, after, key, owner, f, note) {
  if (note) return note;
  const a = before?.[key], b = after?.[key];
  if (!a || !b) return "";
  const out = [];
  const d = b.take - a.take;
  if (Math.abs(d) >= 0.5) out.push(`${owner}’s share on the ${b.label} plan: ${signed(d, f)}.`);
  if (Math.round(b.new) !== Math.round(a.new)) out.push(`New members to sign: ${f.num(a.new)} → ${f.num(b.new)}.`);
  if (!out.length && Math.abs(b.target - a.target) < 0.5) return `Nothing in the ${b.label} plan moved.`;
  const it = out.length ? "It" : `The ${b.label} plan`;
  out.push(b.meets ? `${it} ${a.meets ? "still" : "now"} gets there.`
    : `${it} is ${a.meets ? "now " : ""}short ${f.money(b.short_by)}.`);
  return out.join(" ");
}
