/* Books Cleanup · Plan -- the sentences behind a number (build guide §6.7). Pure: a payload, a plan, a row and a column
   go in and words come out. Every figure a sentence prints is a field of the payload, formatted; nothing is worked out
   here. The formatters are passed in (`f.money`, `f.num`, `f.one`, `f.pct`) so this file needs no React and no theme. */

/* People in a sentence are whole (D9): "about 2 people", "about 1 person", "fewer than one person", "no one". */
export function about(n, f) {
  const v = Number(n) || 0;
  if (v <= 0) return "no one";
  if (v < 0.5) return "fewer than one person";
  const w = Math.round(v);
  return `about ${f.num(w)} ${w === 1 ? "person" : "people"}`;
}
const cap = (s) => s.charAt(0).toUpperCase() + s.slice(1);
const list = (a) => (a.length < 2 ? a.join("") : `${a.slice(0, -1).join(", ")} and ${a[a.length - 1]}`);

/* The costs added in step 5 that land on a line in one month: each is a payload row, so its amount can be quoted. */
export function addedFor(p, line, row) {
  const steps = (p.steps || []).filter((x) => x.on && x.line === line && row.members >= Number(x.at));
  const once = (p.once || []).filter((x) => x.on && x.line === line && x.key === row.key);
  return [...steps, ...once].filter((x) => Number(x.amount) > 0);
}

/* What a row is, from its key and the payload: "members", "new", "leaving", "dues", "line", "added", "revenue",
   "costs", "profit", "take", "target", "over_short". */
export function kindOf(p, d) {
  if (!d.line) return d.key;
  if (d.line === p.dues_line) return "dues";
  return (p.lines || []).some((l) => l.line === d.line) ? "line" : "added";
}

/* The explanation for one figure. `d` is the table's row ({ key, label, line? }), `c` a column from columns.js, `text`
   the figure as the cell prints it. Returns { title, value, body, button } where button is null or
   { text, to, flash }: `to` is the id to land on, `flash` the id to flash (or null). */
export function why(p, x, d, c, text, f) {
  const month = c.kind === "month";
  const rows = x.grains.month.rows;
  const r = month ? rows[c.at] : null;
  const before = month ? (c.at > 0 ? rows[c.at - 1].members : x.start_members) : null;
  const n = c.kind === "total" ? x.months : c.months;
  const sum = c.kind === "quarter" ? `The ${n} ${n === 1 ? "month" : "months"} of this quarter, added up. `
    : c.kind === "year" ? `The ${n} ${n === 1 ? "month" : "months"} of ${c.name}, added up. `
    : c.kind === "total" ? "Every month of the plan, added up. " : "";
  const S = p.settings, renew = S.renew_pct.value, share = f.pct(S.owner_share.value), owner = p.owner;
  const out = { title: `${d.label}, ${c.name}`, value: text, body: "", button: null };
  const kind = kindOf(p, d);

  if (kind === "members") {
    out.body = month
      ? `The ${x.label} plan has ${f.num(r.members)} members at the end of ${c.name}. It moves in a straight line between the milestones you set, starting from ${f.num(p.today_view.members)} today.`
      : "The member count at the end of the last month shown here. Members are a count, so they are not added up.";
    out.button = { text: "Change the milestones (step 3)", to: "s3", flash: null };
  } else if (kind === "new") {
    if (!month) out.body = `${sum}Each month is the growth in members plus the ones needed to replace members who leave.`;
    else if (r.members === before) out.body = `${cap(about(r.new, f))} to sign, all to replace members who leave. The count holds at ${f.num(r.members)}.`;
    else if (r.members > before) out.body = `${cap(about(r.new, f))} to sign: enough to move the count from ${f.num(before)} to ${f.num(r.members)} and to replace ${about(r.leaving, f)} who will not renew.`;
    else out.body = `${cap(about(r.new, f))} to sign. The count comes down from ${f.num(before)} to ${f.num(r.members)}, and ${about(r.leaving, f)} will not renew.`;
    out.button = { text: "Change how many renew", to: "a-renew_pct", flash: "a-renew_pct" };
  } else if (kind === "leaving") {
    const leave = `With ${f.pct(renew)} renewing, ${f.pct(100 - renew)} of members leave over a year`;
    out.body = month ? `${leave}. Spread evenly, that is ${about(r.leaving, f)} of the ${f.num(before)} members from the month before.`
      : `${sum}${leave}, spread evenly across the months.`;
    out.button = { text: "Change how many renew", to: "a-renew_pct", flash: "a-renew_pct" };
  } else if (kind === "dues") {
    const price = f.money(S.price.value), refunds = Number(S.refunds_pct.value) > 0 ? `, less ${f.pct(S.refunds_pct.value)} refunds` : "";
    out.body = month ? `${f.num(r.members)} members × ${price} a year ÷ 12 months${refunds}.`
      : `${sum}Each month is members × ${price} a year ÷ 12${refunds}.`;
    out.button = { text: "Change what a member pays", to: "a-price", flash: "a-price" };
  } else if (kind === "line") {
    const l = p.lines.find((y) => y.line === d.line), amount = f.money(l.amount);
    const how = l.bucket === "fixed" ? `Fixed: the same ${amount} every month, whatever the member count.`
      : l.bucket === "member" ? (month ? `${amount} a member a month × ${f.num(r.members)} members.` : `${amount} a member a month, times the members in each month.`)
      : (month ? `${amount} for each new member × ${f.one(r.new)} new members.` : `${amount} for each new member, times the new members in each month.`);
    const extra = month ? addedFor(p, d.line, r) : [];
    out.body = sum + how + (extra.length ? ` Plus ${list(extra.map((e) => f.money(e.amount)))} from ${extra.length === 1 ? "a cost" : "costs"} you added for this month.` : "");
    out.button = { text: "Change this line", to: d.to, flash: d.to };
  } else if (kind === "added") {
    const extra = month ? addedFor(p, d.line, r) : [];
    out.body = !month ? `${sum}This line holds only the costs you added in step 5.`
      : extra.length ? `${cap(list(extra.map((e) => f.money(e.amount))))} from ${extra.length === 1 ? "a cost" : "costs"} you added for this month. Nothing else is on this line.`
      : "Nothing lands on this line this month. It holds only the costs you added in step 5.";
    out.button = { text: "Change the costs you added", to: d.to, flash: null };
  } else if (kind === "revenue") {
    out.body = `${sum}Everything coming in: membership dues plus any other revenue lines. Open Revenue to see each one.`;
  } else if (kind === "costs") {
    const k = x.cost_lines.length;
    out.body = `${sum}${k === 1 ? "The one cost line." : `All ${f.num(k)} cost lines added up.`} Open Costs to see each one.`;
  } else if (kind === "profit") {
    out.body = month ? `Revenue of ${f.money(r.revenue)} minus costs of ${f.money(r.costs)}.` : `${sum}Each month is revenue minus costs.`;
  } else if (kind === "take") {
    out.body = month ? `${share} of the profit: ${share} × ${f.money(r.profit)}.` : `${sum}Each month is ${share} of that month’s profit.`;
    out.button = { text: `Change ${owner}’s share (step 2)`, to: "s2", flash: "f-owner_share" };
  } else if (kind === "target") {
    const target = f.money(S.target.value);
    out.body = month ? `${target} a year ÷ 12 months.` : `${target} a year, for the ${n} ${n === 1 ? "month" : "months"} shown here.`;
    out.button = { text: "Change the target (step 2)", to: "s2", flash: "f-target" };
  } else if (kind === "over_short") {
    out.body = month ? `${owner}’s share of ${f.money(r.take)} minus the target of ${f.money(r.target)}.`
      : `${sum}Each month is ${owner}’s share minus the monthly target.`;
  }
  return out;
}

/* Step 1's six figures, one sentence each. */
export function today(p, f) {
  const t = p.today_view, k = (p.lines || []).filter((l) => l.side === "cost").length;
  return {
    members: "People on the member records who are paying and have a renewal date.",
    price: "The average of what members on record pay for a year."
      + (t.price_books != null && t.price_books < t.price ? " The books show less because some members joined partway through these months." : ""),
    in: "What the books earned in a normal month: the average of the months picked below.",
    out: `${k === 1 ? "The one cost line in a normal month." : `The ${f.num(k)} cost lines in a normal month, added up.`} The bar is on the same scale as money in.`,
    left: `Money in of ${f.money(t.revenue_month)} minus money out of ${f.money(t.costs_month)}.`,
    take: `Twelve months at ${f.money(t.profit_month)}, times the ${f.pct(p.settings.owner_share.value)} share.`,
  };
}
