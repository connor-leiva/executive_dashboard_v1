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
export const QUICK_LAUNCH_LIMIT = 9;

export function quickTools(config, limit = QUICK_LAUNCH_LIMIT) {
  return (config?.content?.tool_groups || []).flatMap((g) => g.tools || []).slice(0, limit);
}

/* ─── from leadership, this week ──────────────────────────────────────────────────────────── */

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

/** "Aug 20", or with the year when it is not the viewer's year. Empty when the date is missing. */
export function postDate(iso, now = new Date()) {
  const match = /^(\d{4})-(\d{2})-(\d{2})/.exec(String(iso || ""));
  if (!match) return "";
  const year = Number(match[1]);
  const month = Number(match[2]);
  const day = Number(match[3]);
  if (month < 1 || month > 12 || day < 1 || day > 31) return "";
  const label = `${MONTHS[month - 1]} ${day}`;
  return year === now.getFullYear() ? label : `${label}, ${year}`;
}

/** Published posts, already filtered by the server. A blank title or body is not a post. */
export function leadershipPosts(config) {
  return (config?.content?.leadership_posts || []).filter((post) =>
    String(post?.title || "").trim() && String(post?.body || "").trim());
}

/* Weekday names a live lesson's free-text "meets" line can name. A line with no weekday is not
   placed on a day: inventing one would put a class on the wrong morning. */
const WEEKDAYS = [
  { index: 0, label: "Sun", re: /\bsundays?\b/i },
  { index: 1, label: "Mon", re: /\bmondays?\b|\bmon\b/i },
  { index: 2, label: "Tue", re: /\btuesdays?\b|\btues\b|\btue\b/i },
  { index: 3, label: "Wed", re: /\bwednesdays?\b|\bwed\b/i },
  { index: 4, label: "Thu", re: /\bthursdays?\b|\bthurs\b|\bthu\b/i },
  { index: 5, label: "Fri", re: /\bfridays?\b|\bfri\b/i },
  { index: 6, label: "Sat", re: /\bsaturdays?\b|\bsat\b/i },
];

function clockOf(text) {
  const match = String(text || "").match(/\b(\d{1,2})(?::(\d{2}))?\s*(a\.?m\.?|p\.?m\.?)\b/i);
  if (!match) return { label: "", minutes: null };
  const hour = Number(match[1]);
  const minute = match[2] ? Number(match[2]) : 0;
  if (hour < 1 || hour > 12 || minute > 59) return { label: "", minutes: null };
  const pm = match[3].toLowerCase().startsWith("p");
  return {
    label: `${hour}:${String(minute).padStart(2, "0")}${pm ? "pm" : "am"}`,
    minutes: ((hour % 12) + (pm ? 12 : 0)) * 60 + minute,
  };
}

function weekOrder(index) {
  return (index + 6) % 7;
}

/** This week's rows: live lessons whose meets line names a weekday, and today's Win the Day
 *  blocks. The calendar embed has no event list, so it contributes nothing. Empty means hide. */
export function thisWeekItems(config, now = new Date()) {
  const items = [];
  (config?.content?.courses || []).forEach((course) => {
    (course.lessons || []).forEach((lesson) => {
      if ((lesson.kind || "") !== "live") return;
      const meets = String(lesson.meets || "");
      const days = WEEKDAYS.filter((day) => day.re.test(meets));
      if (!days.length) return;
      const clock = clockOf(meets);
      const title = String(lesson.title || "").trim();
      if (!title) return;
      days.forEach((day) => {
        items.push({
          key: `lesson:${lesson.id}:${day.label}`,
          day: day.label,
          order: weekOrder(day.index),
          minutes: clock.minutes === null ? 24 * 60 : clock.minutes,
          time: clock.label,
          title,
          href: course.id && lesson.id ? `/training/${course.id}/${lesson.id}` : "",
        });
      });
    });
  });
  const today = WEEKDAYS[now.getDay()];
  (config?.content?.wtd?.run?.blocks || []).forEach((block, i) => {
    const title = String(block?.title || "").trim();
    if (!title) return;
    const minutes = Number(block.minutes);
    items.push({
      key: `block:${block.key || i}`,
      day: today.label,
      order: weekOrder(today.index),
      minutes: 24 * 60 + (Number.isFinite(minutes) ? minutes : 0),
      time: Number.isFinite(minutes) && minutes > 0 ? `${minutes} min` : "",
      title,
      href: "/wtd",
    });
  });
  return items.sort((a, b) => a.order - b.order || a.minutes - b.minutes || a.title.localeCompare(b.title));
}

/** Leadership and This Week take no space when they have nothing real to show. */
export function homeSectionVisible(key, config, now = new Date()) {
  if (key === "leadership") return leadershipPosts(config).length > 0;
  if (key === "this_week") return thisWeekItems(config, now).length > 0;
  return true;
}
