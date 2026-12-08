/* Books Cleanup · Plan -- What if (build guide §6.3): what the three sliders start from, how far they run, and which
   settings a trial changes. Pure. No figure is worked out here: the server previews the changes and the page prints
   what it sends back. */

export const planOf = (p, key) => p.plans.find((x) => x.key === key) || p.plans[0];

/* "Members by the end" is the plan's last milestone, or the count it ends on when it has none. */
export const lastMembers = (x) => (x.milestones.length ? x.milestones[x.milestones.length - 1].members : x.end_members);

/* The sliders as saved: nothing differs yet. */
export const fresh = (p, pick) => ({ price: p.settings.price.value, renew: p.settings.renew_pct.value,
                                     end: lastMembers(planOf(p, pick)) });

/* How far each slider runs. The price: half to one and three quarter times the saved price, in steps that suit its
   size. Renewals: 40 to 100, or lower when the saved rate already is. Members: zero to the larger of 200 and twice the
   plan's last milestone. */
export function ranges(p, pick) {
  const price = Number(p.settings.price.value) || 0, renew = Number(p.settings.renew_pct.value) || 0;
  const step = price >= 10000 ? 250 : price >= 2000 ? 100 : 25;
  const last = lastMembers(planOf(p, pick));
  return {
    price: { min: Math.floor((price * 0.5) / step) * step, max: Math.max(step, Math.ceil((price * 1.75) / step) * step), step },
    renew: { min: Math.min(40, Math.floor(renew)), max: 100, step: 1 },
    end: { min: 0, max: Math.max(200, Math.ceil((last * 2) / 10) * 10), step: 1 },
  };
}

/* The settings a trial changes, as the changes a save (or a preview) takes: only the paths that differ. "Members by
   the end" moves the picked plan's last milestone, or adds one on the period's last month. */
export function changes(p, pick, wi) {
  if (!wi) return [];
  const at = (...rest) => ["plan", p.company, ...rest];
  const was = fresh(p, pick), out = [];
  if (wi.price !== was.price) out.push({ path: at("price"), value: wi.price });
  if (wi.renew !== was.renew) out.push({ path: at("renew_pct"), value: wi.renew });
  if (wi.end !== was.end) {
    const list = planOf(p, pick).milestones;
    const milestones = list.length
      ? list.map((m, i) => (i === list.length - 1 ? { key: m.key, members: wi.end } : { key: m.key, members: m.members }))
      : [{ key: p.period.end, members: wi.end }];
    out.push({ path: at("plans", pick), value: { milestones } });
  }
  return out;
}

/* One result: the previewed figure, and under it how far it is from the saved one ("+$54,000, from $763,200") or
   "no change". People are whole (D9), so their difference is the difference of the numbers shown. `was` and `now`
   are server figures; `null` is a floor nothing reaches. */
export function result(was, now, f, kind) {
  const say = (v) => (v === null || v === undefined ? "Out of reach"
    : kind === "money" ? f.money(v) : kind === "about" ? `about ${f.num(v)}` : f.num(v));
  const none = (v) => v === null || v === undefined;
  if (none(was) || none(now)) {
    return { now: say(now), sub: none(was) && none(now) ? "no change" : `from ${say(was).toLowerCase()}`, same: none(was) && none(now) };
  }
  const d = kind === "money" ? now - was : Math.round(now) - Math.round(was);
  if (Math.abs(d) < 0.5) return { now: say(now), sub: "no change", same: true };
  const amount = kind === "money" ? f.money(Math.abs(d)) : f.num(Math.abs(d));
  return { now: say(now), sub: `${d > 0 ? "+" : "−"}${amount}, from ${say(was)}`, same: false };
}
