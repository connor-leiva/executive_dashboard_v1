/* Books Cleanup · Plan -- what the rail and the step strip both show: the six steps with a line that reads the plan
   back, which step is current, the plan picked with its server figures, and the save state. One hook feeds both
   drawings (Rail.jsx, StepStrip.jsx), so they cannot disagree (build guide §5.2). Nothing here computes a figure. */
import { useEffect, useRef, useState } from "react";
import { money } from "../kit.jsx";
import { jumpTo } from "./controls.jsx";
import { listOf, num } from "./format.js";

export const STEP_NAMES = ["Where we sit today", "What it has to make", "Three plans", "Line by line",
                           "What the plan assumes", "Lock it as the budget"];

/* How many settings sit away from where they start: every setting, line and plan that is set, and one each for a
   list of costs that is not empty. A count of flags the server sent, not a figure. */
export const changedCount = (p) =>
  Object.values(p.settings).filter((x) => x && x.set).length + p.lines.filter((l) => l.set).length
  + p.plans.filter((x) => x.set).length + (p.steps.length ? 1 : 0) + (p.once.length ? 1 : 0);

export function useRail({ p, pick, setPick, save }) {
  const [current, setCurrent] = useState(1);
  // A step somebody jumped to stays the current one until they scroll on their own: the last step is short, and can
  // never reach the band the scroll is read from.
  const held = useRef(false);
  useEffect(() => {
    const free = () => { held.current = false; };
    const opts = { passive: true };
    ["wheel", "touchmove", "keydown"].forEach((t) => window.addEventListener(t, free, opts));
    return () => ["wheel", "touchmove", "keydown"].forEach((t) => window.removeEventListener(t, free, opts));
  }, []);
  // The current step follows the scroll: whichever section crosses a band near the top of the window.
  useEffect(() => {
    if (typeof IntersectionObserver === "undefined") return undefined;
    const seen = new Map();
    const io = new IntersectionObserver((entries) => {
      entries.forEach((e) => seen.set(e.target.id, e.isIntersecting));
      const first = [1, 2, 3, 4, 5, 6].find((n) => seen.get(`s${n}`));
      if (first && !held.current) setCurrent(first);
    }, { rootMargin: "-15% 0px -70% 0px" });
    [1, 2, 3, 4, 5, 6].forEach((n) => { const el = document.getElementById(`s${n}`); if (el) io.observe(el); });
    return () => io.disconnect();
  }, [p.company]);
  const x = p.plans.find((y) => y.key === pick) || p.plans[0];
  const n = changedCount(p);
  const sums = [
    `${num(p.today_view.members)} members today`,
    `${money(p.settings.target.value)} a year for ${p.owner}`,
    `${listOf(p.plans.map((y) => num(y.end_members)))} members`,
    `${x.label} plan, month by month`,
    n ? `${n} changed from the start` : "All at the starting numbers",
    p.locked ? `Locked: ${p.locked.label}` : "Not locked yet",
  ];
  const steps = STEP_NAMES.map((name, i) => ({
    n: i + 1, name, sum: sums[i], href: `#s${i + 1}`, current: current === i + 1,
    go: () => { held.current = true; setCurrent(i + 1); jumpTo(`s${i + 1}`); },
  }));
  // the save state, in the page's words
  const busy = !!save?.busy, error = save?.error || null;
  const said = busy ? "Saving..." : error ? error : save?.saved ? "Saved just now" : "All changes saved";
  const word = busy ? "Saving..." : error ? "Not saved" : "Saved";
  return { steps, current, pick: x.key, setPick, plan: x, owner: p.owner,
           save: { busy, error, said, word, moved: save?.moved || null, canUndo: !!save?.canUndo, undo: save?.undo,
                   quiet: !busy && !error && !save?.saved && !save?.moved } };
}
