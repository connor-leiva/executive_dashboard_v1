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

/* What a library card says about one member's progress. Nothing at all until their progress has
   loaded: "Not started" is a claim about them, and saying it before their ticks arrive was how
   every card in the library could read "Not started" beside a course page reading "23/53". */
export function courseStatus(progress, loaded) {
  if (!loaded) return { tag: "", foot: "" };
  if (progress?.finished) return { tag: "Complete", foot: "Complete" };
  if (progress?.started) {
    return { tag: `${progress.complete} of ${progress.total}`, foot: `${progress.pct}% complete` };
  }
  return { tag: "Not started", foot: "Not started" };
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

const COVER_HUES = [168, 188, 200, 24, 32, 150, 262, 348, 88, 210];

/* A stable color and initials when a course has no cover image. */
export function coverFor(title) {
  const name = String(title || "Course");
  let hash = 0;
  for (let i = 0; i < name.length; i += 1) hash = (hash * 33 + name.charCodeAt(i)) >>> 0;
  const words = name.split(/\s+/).filter((word) => /[A-Za-z0-9]/.test(word));
  const initials = (words.slice(0, 2).map((word) => word[0]).join("") || name[0] || "C").toUpperCase();
  return {
    initials,
    background: `hsl(${COVER_HUES[hash % COVER_HUES.length]} 32% 32%)`,
  };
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
