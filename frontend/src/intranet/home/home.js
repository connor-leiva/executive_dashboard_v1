/* HOME AND FIRST 30 DAYS, the rules (boards Home and First30). Pure, so they are tested under node
 * (home.test.js). The screens are Home.jsx and First30.jsx; this decides what they show.
 */
import { featuredCourse } from "../appearance.js";
import { displayName } from "../people.js";
import { lessonStates, progressOf } from "../training.js";

/* ─── the greeting ────────────────────────────────────────────────────────────────────────── */

/** "Good morning" to "Good evening", from the VIEWER's clock: it is their morning. */
export function greeting(date) {
  const hour = date.getHours();
  if (hour < 12) return "Good morning";
  if (hour < 17) return "Good afternoon";
  return "Good evening";
}

/** The first word of somebody's name, for "Good afternoon, Connor"; "" when there is none. */
export function firstName(me) {
  const name = displayName(me);
  if (!name || name.includes("@")) return "";
  return name.split(/\s+/)[0];
}

/* ─── the layout ──────────────────────────────────────────────────────────────────────────── */

/* HOME'S SECTIONS COME IN THE WORKSPACE'S ORDER (appearance.home), so the layout is worked out
   from whatever order it chose rather than drawn once. Wide sections take a row each. Between them,
   a main section (Continue learning, Needs you today) is a wide column, and the small ones beside
   it stack in a narrow column, which is the board's arrangement for the default order. Small
   sections with no main one beside them sit side by side. */
export const WIDE = new Set(["numbers", "sunburst"]);
export const MAIN = new Set(["continue", "needs_you"]);

export function homeRows(keys) {
  const rows = [];
  let group = [];
  const flush = () => {
    if (!group.length) return;
    const columns = [];
    group.forEach((key) => {
      const kind = MAIN.has(key) ? "main" : "side";
      const last = columns[columns.length - 1];
      if (kind === "side" && last && last.kind === "side") last.keys.push(key);
      else columns.push({ kind, keys: [key] });
    });
    const flat = !columns.some((c) => c.kind === "main");
    rows.push({ type: "group", flat, columns: flat ? group.map((key) => ({ kind: "side", keys: [key] })) : columns });
    group = [];
  };
  keys.forEach((key) => {
    if (WIDE.has(key)) {
      flush();
      rows.push({ type: "wide", key });
    } else {
      group.push(key);
    }
  });
  flush();
  return rows;
}

/* ─── continue learning ───────────────────────────────────────────────────────────────────── */

/* WHICH COURSE HOME OFFERS. The library's own rule first: the furthest-along course that is not
   finished. With nothing in progress, the workspace's featured course, then the first course marked
   required for onboarding, then the first course with anything left in it. Nothing at all when
   every course is finished or there are none. */
export function continueCourse(courses, done, appearance) {
  const list = (courses || []).map((course) => ({ course, p: progressOf(course, done) }))
    .filter((x) => x.p.total > 0);
  const open = list.filter((x) => !x.p.finished);
  const started = open.filter((x) => x.p.started).sort((a, b) => b.p.complete - a.p.complete)[0];
  const featured = featuredCourse(appearance, courses);
  const pick = started
    || open.find((x) => featured && x.course.id === featured.id)
    || open.find((x) => x.course.required_for_onboarding)
    || open[0];
  if (!pick) return null;
  const { next } = lessonStates(pick.course, done);
  return { course: pick.course, p: pick.p, next, mode: pick.p.started ? "resume" : "start" };
}

/* ─── first 30 days ───────────────────────────────────────────────────────────────────────── */

/** The checklist as the page draws it: each step done or not, and the first one left singled out. */
export function onboardingSteps(items, done, loaded = true) {
  const list = items || [];
  const current = loaded ? list.findIndex((item) => !done?.[item.key]) : -1;
  return list.map((item, i) => {
    const isDone = Boolean(done?.[item.key]);
    return {
      item,
      n: i + 1,
      done: isDone,
      current: i === current,
      note: isDone ? "Done" : i === current ? "Up next" : `Step ${i + 1} of ${list.length}`,
    };
  });
}

/** "3 of 8", the next step and the bar's segments, for Home's card and the page's header. */
export function onboardingSummary(items, done, loaded = true) {
  const steps = onboardingSteps(items, done, loaded);
  const count = steps.filter((s) => s.done).length;
  return {
    total: steps.length,
    count,
    left: steps.length - count,
    next: steps.find((s) => s.current)?.item || null,
    segments: steps.map((s) => s.done),
  };
}

/** The courses a new member must take, each with their progress, for the page's aside. */
export function requiredTraining(courses, done) {
  return (courses || [])
    .filter((course) => course.required_for_onboarding)
    .map((course) => ({ course, p: progressOf(course, done) }));
}

/* ─── win the day, quick launch ───────────────────────────────────────────────────────────── */

/** Today's blocks from the workspace's own playbook, and how many are done. */
export function wtdToday(config, wtd) {
  const blocks = config?.content?.wtd?.run?.blocks || [];
  const done = blocks.filter((b) => wtd?.blocks?.[b.key]).length;
  return { total: blocks.length, done, next: blocks.find((b) => !wtd?.blocks?.[b.key]) || null };
}

/* AN EXPERIENCED AGENT does not get "Start Base Camp". If they are mid-course, that course.
   Otherwise the newest course that is not the onboarding course and still has lessons left.
   Nothing when the library has no such course -- Home then leads with today's plan. */
export function experiencedCourse(courses, done) {
  const open = (courses || [])
    .map((course) => ({ course, p: progressOf(course, done) }))
    .filter((x) => x.p.total > 0 && !x.p.finished && !x.course.required_for_onboarding);
  const started = open.filter((x) => x.p.started).sort((a, b) => b.p.complete - a.p.complete)[0];
  if (started) {
    const { next } = lessonStates(started.course, done);
    return { ...started, next, mode: "resume" };
  }
  const recent = open.slice().sort((a, b) =>
    String(b.course.published_at || "").localeCompare(String(a.course.published_at || "")))[0];
  if (!recent) return null;
  const { next } = lessonStates(recent.course, done);
  return { ...recent, next, mode: "new" };
}

/** The first tools the workspace configured, in its own order: Quick launch has no list of its own. */
export function quickTools(config, limit = 6) {
  return (config?.content?.tool_groups || []).flatMap((g) => g.tools || []).slice(0, limit);
}
