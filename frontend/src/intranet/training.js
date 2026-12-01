/* Pure helpers for the member training library. The server decides which lessons
   count and what day a drip course is on; this only shapes those facts for the cards. */

export function countsTowardProgress(lesson) {
  return !lesson || lesson.counts_progress !== false;
}

export function countableLessons(course) {
  return (course?.lessons || []).filter((lesson) => lesson.counts_progress !== false);
}

/* Where somebody stands in one course. Empty video slots are not in the total. */
export function progressOf(course, done) {
  const lessons = countableLessons(course);
  const complete = lessons.filter((lesson) => done?.[lesson.id]).length;
  const total = lessons.length;
  const pct = total ? Math.round((complete / total) * 100) : 0;
  return {
    complete,
    total,
    pct,
    started: complete > 0,
    finished: total > 0 && complete === total,
    next: lessons.find((lesson) => !done?.[lesson.id]) || null,
  };
}

/* What a library card says about one member's progress, and which status tab it sits under.
   Nothing at all until their progress has loaded: "Not started" is a claim about them, and saying
   it before their ticks arrive was how every card could read "Not started" beside a course page
   reading "23/53". */
export function courseStatus(progress, loaded) {
  if (!loaded) return { tab: null, label: "", cta: "Open" };
  if (progress?.finished) return { tab: "done", label: "Completed", cta: "Review" };
  if (progress?.started) return { tab: "prog", label: `${progress.pct}% complete`, cta: "Resume" };
  return { tab: "new", label: "Not started", cta: "Start" };
}

/* The library's status tabs (board Main), in order. */
export const LIBRARY_TABS = [
  ["all", "All courses"],
  ["prog", "In progress"],
  ["new", "Not started"],
  ["done", "Completed"],
];

/* ── lesson kinds ─────────────────────────────────────────────────────────────────────────
   A lesson's kind is what is actually in it, not the dropdown: an imported "video" with no file
   and a written body is reading, and one with neither is nothing yet. `live` and `task` are
   authored kinds (migration 0111); they are taken as written. */
export const KINDS = {
  video: { label: "Video", plural: "Videos", verbs: ["Mark complete", "Completed"] },
  reading: { label: "Reading", plural: "Readings and documents", verbs: ["Mark as read", "Marked as read"] },
  document: { label: "Document", plural: "Readings and documents", verbs: ["Mark as read", "Marked as read"] },
  live: { label: "Live session", plural: "Live sessions", verbs: ["Mark attended", "Attended"] },
  task: { label: "Task", plural: "Tasks", verbs: ["Mark done", "Done"] },
};

export function hasVideo(lesson) {
  return Boolean(lesson?.player && lesson.player.mode && lesson.player.mode !== "none");
}

export function hasBody(lesson) {
  const html = String(lesson?.body_html || "");
  if (/<img\b/i.test(html)) return true;
  return Boolean(html.replace(/<[^>]+>/g, " ").replace(/&nbsp;/g, " ").trim());
}

export function kindOf(lesson) {
  const kind = (lesson?.kind || "").toLowerCase();
  if (kind === "live" || kind === "task" || kind === "document") return kind;
  if (hasVideo(lesson) && kind !== "reading") return "video";
  if (hasBody(lesson) || kind === "reading") return "reading";
  return "";
}

/* The button's two words. The verb follows the kind: complete, read, attended, done. */
export function markVerbs(lesson) {
  return (KINDS[kindOf(lesson)] || KINDS.video).verbs;
}

/* "In this course": how many of each kind, derived from the lessons, never stored. */
export function kindCounts(course) {
  const order = ["video", "reading", "live", "task"];
  const counts = { video: 0, reading: 0, live: 0, task: 0 };
  (course?.lessons || []).forEach((lesson) => {
    const kind = kindOf(lesson);
    if (!kind) return;
    counts[kind === "document" ? "reading" : kind] += 1;
  });
  return order.filter((kind) => counts[kind]).map((kind) => ({
    kind, label: KINDS[kind].plural, n: counts[kind],
  }));
}

/* "2h 40m", "55m". Never "0m": an unknown length is omitted, not reported as an instant one. */
export function runtime(minutes) {
  const total = Number(minutes) || 0;
  if (!total) return null;
  const hours = Math.floor(total / 60);
  const mins = total % 60;
  return hours ? `${hours}h ${String(mins).padStart(2, "0")}m` : `${mins}m`;
}

/* A course's length: stored video minutes when it has video, its reading total otherwise. */
export function courseLength(course) {
  return course?.has_video ? runtime(course.video_minutes) : runtime(course?.total_duration_minutes);
}

export function lessonLength(lesson, long) {
  if (!lesson?.duration) return "";
  return long ? lesson.duration.long : lesson.duration.short;
}

/* A word count without a time reads as unfinished. At least one minute when there are words. */
export function readingLabel(lesson) {
  const words = Number(lesson?.word_count) || 0;
  if (!words || !hasBody(lesson)) return "";
  const minutes = Math.max(1, Number(lesson.read_minutes) || Math.round(words / 220) || 1);
  return `${minutes} min read · ${words.toLocaleString()} words`;
}

export function sectionMinutes(lessons) {
  return (lessons || []).reduce((total, l) => total + (l.duration?.value && l.kind !== "document"
    ? l.duration.value : 0), 0);
}

const SCHEME_PLURAL = { day: "days", module: "modules", week: "weeks", phase: "phases", part: "parts" };

/* "5 days", "4 modules": the course's shape, from its grouping. */
export function courseShape(course) {
  const n = (course?.sections || []).length;
  if (!n) return "";
  const word = SCHEME_PLURAL[(course.grouping_scheme || "").toLowerCase()];
  if (word) return `${n} ${n === 1 ? word.replace(/s$/, "") : word}`;
  return `${n} ${n === 1 ? "section" : "sections"}`;
}

/* The line beside "Course content": how this course opens up, from its own rules. */
export function orderNote(course) {
  const sections = course?.sections || [];
  if (sections.some((s) => s.release_rule === "day_n")) {
    const word = (course.grouping_scheme || "") === "day" ? "day" : "section";
    return `A new ${word} opens each day from the day you start`;
  }
  if (course?.lock_sections) return "Each section opens when the one before it is done";
  if (course?.sequential) return "Work through the lessons in order";
  return "";
}

/* WHAT EACH LESSON IS FOR THIS MEMBER: done, locked (and why), and the one lesson that is up next.

   SECTIONS GATE FIRST, LESSONS SECOND, and `sequential` does not reach across a section
   boundary: Day 2's first lesson opens the moment Day 2 does, whatever is left in Day 1. An empty
   video slot is not unfinished work, so it never locks the lesson after it. "Up next" is the
   first lesson, in course order, that counts, is not done, and is open. Highlighted once. */
export function lessonStates(course, done) {
  const lessons = course?.lessons || [];
  const sections = course?.sections || [];
  const byId = new Map(sections.map((s) => [s.id, s]));
  const out = new Map();
  const scopes = new Map();
  lessons.forEach((lesson) => {
    const key = lesson.section_id || "";
    if (!scopes.has(key)) scopes.set(key, []);
    scopes.get(key).push(lesson);
  });
  let next = null;
  lessons.forEach((lesson) => {
    const section = lesson.section_id ? byId.get(lesson.section_id) : null;
    const counts = lesson.counts_progress !== false;
    const isDone = counts && Boolean(done?.[lesson.id]);
    const scope = scopes.get(lesson.section_id || "");
    const firstUndone = scope.findIndex((l) => l.counts_progress !== false && !done?.[l.id]);
    let reason = "";
    if (section && !section.released) {
      reason = section.note || "This section has not opened yet";
    } else if (course?.sequential && counts && firstUndone !== -1 && scope.indexOf(lesson) > firstUndone) {
      reason = "Finish the lesson before this one first";
    }
    const state = { done: isDone, locked: Boolean(reason), reason, counts, next: false };
    if (!next && counts && !isDone && !reason) {
      state.next = true;
      next = lesson;
    }
    out.set(lesson.id, state);
  });
  return { states: out, next };
}

/* The generated cover a course wears when it has no image (spec 4.3): one of four brand grounds,
   by its place in the library, so neighbouring cards differ and a course keeps its colour. */
/* A LESSON THAT LIVES SOMEWHERE ELSE (board StateExternal). The server sends a walled source --
   Skool, PLACE, eXp, which need their own sign-in and refuse to be framed -- as a link with a reason
   saying so, and any other unplayable source as a plain link. Either way the page offers a card and
   a button that opens it in a new tab, never an embedded frame the source would refuse. */
export function externalCard(player) {
  if (player?.mode !== "link" || !player.url) return null;
  const name = String(player.label || "").trim();
  const walled = /has to be opened there/i.test(player.reason || "") && name && !/^the\b/i.test(name);
  return walled
    ? { title: `This one happens in ${name}`,
        text: `${name} needs its own sign-in, so it opens in a new tab. Come back here and mark it done.`,
        button: `Open ${name}`, url: player.url }
    : { title: "This lesson opens in a new tab",
        text: "Come back here and mark it done once you have been through it.",
        button: "Open the lesson", url: player.url };
}

/* A LESSON WITH NOTHING ATTACHED YET (board StateNoMedia): a quiet line where the player would be,
   never an empty frame. With a written body it says the body is the version to read; with nothing
   at all, the server's own reason. None for a reading lesson, a live session or a task, which are
   not players, or for anything that has a source. */
export function noMediaNote(lesson, hasBodyText) {
  const kind = kindOf(lesson);
  if (kind === "reading" || kind === "live" || kind === "task" || hasVideo(lesson)) return null;
  if (hasBodyText) {
    const noun = kind === "document" ? "document" : "video";
    return `The ${noun} for this lesson has not been attached yet. The written version is below.`;
  }
  return lesson?.player?.reason || "This lesson has no source attached yet.";
}

/* A TASK LESSON'S CARD (board LessonTask), from fields a lesson already has. No column of its own:
   - the HEADLINE is the first line of the lesson's description, or a plain instruction when the
     author wrote none;
   - the NOTE, the grey line under it, is whatever the description says after its first line break;
   - the BUTTON is the lesson's link (source_ref), labelled from source_label ("Follow Up Boss"
     reads "Open Follow Up Boss"), and only when there is a link. */
export const TASK_FALLBACK = "Do this, then mark it done.";

// A label that already starts with one of these says what to do, so it is used as written.
const TASK_VERBS = /^(open|watch|read|download|view|visit|join|sign|set up|register|go to)\b/i;

/** A task's button text from its source_label: "Follow Up Boss" reads "Open Follow Up Boss"; a
    label that starts with a verb ("Watch the replay", "Sign in to Sisu") is used as written. A
    trailing arrow is dropped, because the button draws its own. Empty: "Open the link". */
export function taskButtonLabel(sourceLabel) {
  const label = String(sourceLabel || "").replace(/\s*(↗|→|➔|➚|⇗|->)\s*$/, "").trim();
  if (!label) return "Open the link";
  return TASK_VERBS.test(label) ? label : `Open ${label}`;
}

export function taskCard(lesson, player) {
  const lines = String(lesson?.description || "")
    .split(/\r?\n/)
    .map((line) => plainPreview(line))
    .filter(Boolean);
  const url = player?.mode === "link" && player.url ? player.url : (lesson?.source_ref || "").trim();
  return {
    headline: lines[0] || TASK_FALLBACK,
    note: lines.slice(1).join(" "),
    button: url ? { url, label: taskButtonLabel(lesson?.source_label) } : null,
  };
}

/* A course's number in the library, from 1, for a cover whose watermark is its number. */
export function courseNumber(courses, courseId) {
  return (courses || []).findIndex((c) => c.id === courseId) + 1;
}

export function coverIndex(courses, courseId) {
  const at = (courses || []).findIndex((c) => c.id === courseId);
  return (Math.max(0, at) % 4) + 1;
}

/* Markdown and tags off a lesson-row preview. Images become nothing, not a URL. */
export function plainPreview(value) {
  const text = String(value || "")
    .replace(/!\[[^\]]*\]\([^)]*\)/g, " ")
    .replace(/\[([^\]]*)\]\([^)]*\)/g, "$1")
    .replace(/<br\s*\/?>|<\/(?:p|li|h2|h3|blockquote)>/gi, "\n")
    .replace(/<[^>]+>/g, " ")
    .replace(/^\s*([-*_])(?:\s*\1){2,}\s*$/gm, " ")
    .replace(/\*\*|__|`/g, "")
    .replace(/^\s*>\s?/gm, "")
    .replace(/^\s*[-*]\s+/gm, "")
    .replace(/^\s*\d+[.)]\s+/gm, "")
    .replace(/\s+/g, " ")
    .trim();
  if (text.length <= 180) return text;
  const cut = text.slice(0, 180).replace(/\s+\S*$/, "");
  return `${cut || text.slice(0, 180)}…`;
}

export function lessonPreview(lesson) {
  return plainPreview(lesson?.description) || plainPreview(lesson?.excerpt) || "";
}

/* "Day 3 of 5" only when the course is grouped by day. Otherwise nothing. */
export function courseDayLabel(course) {
  if ((course?.grouping_scheme || "none") !== "day") return "";
  const total = (course?.sections || []).length;
  const day = Number(course?.day_number);
  if (!total || !day) return "";
  return `Day ${Math.min(day, total)} of ${total}`;
}

/* The section's pill. The server's states are complete, current and locked; a current section
   with nothing done yet has not been started, and "In progress" at 0 of 9 says otherwise. */
export function sectionPill(section) {
  if (section?.state === "complete") return { label: "Complete", tone: "complete" };
  if (section?.state === "locked") return { label: "Locked", tone: "locked" };
  if (!Number(section?.done_count)) return { label: "Not started", tone: "not-started" };
  return { label: "In progress", tone: "current" };
}

/* Whether this course has both required and optional lessons. */
export function requirementMixed(course) {
  const lessons = course?.lessons || [];
  return lessons.some((l) => l.required) && lessons.some((l) => !l.required);
}

/* "Lesson 2 of 8" among lessons that count, for a course that is not day-paced. */
export function lessonPlaceLabel(course, done) {
  const progress = progressOf(course, done);
  if (!progress.total) return "";
  const at = Math.min(progress.complete + (progress.finished ? 0 : 1), progress.total);
  return `Lesson ${at} of ${progress.total}`;
}

/** localStorage key for the role preview. One choice per workspace host. */
export function roleViewStorageKey(tenantKey) {
  return `ut-role-view:${tenantKey || "workspace"}`;
}

/**
 * The role to show after a reload. A saved choice is used only when this person
 * is allowed to toggle and the saved name is still one of the workspace's roles.
 * Otherwise they see their own role.
 */
export function restoreRoleView(saved, roles, ownRole, allowed) {
  const list = roles || [];
  if (allowed && saved && list.includes(saved)) return saved;
  if (ownRole && list.includes(ownRole)) return ownRole;
  return list[0] || null;
}

const INVALID_FILENAME = /[<>:"/\\|?*\u0000-\u001f]/g;
const TYPE_EXT = {
  "application/pdf": "pdf",
  "image/jpeg": "jpg",
  "image/jpg": "jpg",
  "image/png": "png",
  "image/webp": "webp",
  "image/gif": "gif",
  "text/plain": "txt",
  "text/csv": "csv",
  "application/zip": "zip",
  "application/msword": "doc",
  "application/vnd.ms-excel": "xls",
  "application/vnd.ms-powerpoint": "ppt",
  "application/vnd.openxmlformats-officedocument.wordprocessingml.document": "docx",
  "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": "xlsx",
  "application/vnd.openxmlformats-officedocument.presentationml.presentation": "pptx",
};

function fileExtension(filename, contentType) {
  const stored = String(filename || "").split(/[/\\]/).pop();
  const fromName = stored.match(/\.([A-Za-z0-9]{1,8})$/);
  if (fromName) return fromName[1].toLowerCase();
  const kind = String(contentType || "").split(";")[0].trim().toLowerCase();
  return TYPE_EXT[kind] || "";
}

/** The name the browser saves. Title, plus the file extension when it is not already there. */
export function attachmentDownloadName(attachment) {
  const stored = String(attachment?.filename || "").split(/[/\\]/).pop();
  let base = String(attachment?.title || "").replace(INVALID_FILENAME, "").replace(/\s+/g, " ").trim();
  base = base.replace(/^[.\s]+|[.\s]+$/g, "");
  if (!base) {
    base = String(stored || "").replace(INVALID_FILENAME, "").trim() || "download";
  }
  const ext = fileExtension(attachment?.filename, attachment?.content_type);
  if (ext && !base.toLowerCase().endsWith(`.${ext}`)) base = `${base}.${ext}`;
  return base.slice(0, 200);
}

export function categoriesUniform(courses) {
  const names = (courses || []).map((course) => (course.category || "").trim());
  return names.length > 0 && names.every((name) => name === names[0]);
}
