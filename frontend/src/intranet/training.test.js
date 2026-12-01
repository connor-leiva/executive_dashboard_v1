import assert from "node:assert/strict";
import test from "node:test";

import { search } from "./search.js";
import {
  attachmentDownloadName, categoriesUniform, courseDayLabel, courseLength, courseShape,
  courseStatus, coverIndex, kindCounts, kindOf, lessonPlaceLabel, lessonPreview, lessonStates,
  markVerbs, orderNote, progressOf, requirementMixed, restoreRoleView, runtime, sectionPill,
  TASK_FALLBACK, externalCard, noMediaNote, taskButtonLabel, taskCard,
} from "./training.js";

test("a course is found even when its lessons would fill the cap", () => {
  const lessons = Array.from({ length: 8 }, (_, i) => ({
    id: `l${i}`,
    title: `Sisu note ${i}`,
    description: "sisu workflow",
  }));
  const content = {
    courses: [{
      id: "sisu",
      title: "Sisu",
      category: "Training",
      description: "The CRM",
      lessons,
    }],
  };
  const groups = search(content, "sisu");
  const courses = groups.find((group) => group.type === "Courses");
  const foundLessons = groups.find((group) => group.type === "Lessons");
  assert.equal(courses.items[0].title, "Sisu");
  assert.equal(courses.items[0].to, "/training/sisu");
  assert.equal(foundLessons.items.length, 5);
  assert.equal(foundLessons.total, 8);
  const all = search(content, "sisu", { limit: 0 });
  assert.equal(all.find((group) => group.type === "Lessons").items.length, 8);
});

test("empty video lessons are left out of progress", () => {
  const course = {
    lessons: [
      { id: "a", counts_progress: true },
      { id: "b", counts_progress: false },
      { id: "c", counts_progress: true },
    ],
  };
  const progress = progressOf(course, { a: true, b: true });
  assert.equal(progress.total, 2);
  assert.equal(progress.complete, 1);
  assert.equal(progress.pct, 50);
  assert.equal(progress.next.id, "c");
});

test("day labels are only for day courses and never pass the last day", () => {
  assert.equal(courseDayLabel({
    grouping_scheme: "day",
    day_number: 82,
    sections: [{}, {}, {}, {}, {}],
  }), "Day 5 of 5");
  // Past the last day the server sends no day at all, and the label goes with it.
  assert.equal(courseDayLabel({
    grouping_scheme: "day",
    day_number: null,
    sections: [{}, {}, {}, {}, {}],
  }), "");
  assert.equal(courseDayLabel({
    grouping_scheme: "day",
    day_number: 3,
    sections: [{}, {}, {}, {}, {}],
  }), "Day 3 of 5");
  assert.equal(courseDayLabel({
    grouping_scheme: "none",
    day_number: 1,
    sections: [{}, {}],
  }), "");
  assert.equal(lessonPlaceLabel({
    grouping_scheme: "none",
    lessons: [{ id: "a", counts_progress: true }, { id: "b", counts_progress: true }],
  }, {}), "Lesson 1 of 2");
});

test("lesson previews drop markdown and image urls", () => {
  const text = lessonPreview({
    description: "**Hello** ![](https://cdn.example.com/very-long.png) > quoted",
  });
  assert.equal(text.includes("**"), false);
  assert.equal(text.includes("http"), false);
  assert.equal(text.includes("Hello"), true);
});

test("a course's cover is one of four grounds, by its place in the library", () => {
  const courses = [{ id: "a" }, { id: "b" }, { id: "c" }, { id: "d" }, { id: "e" }];
  assert.deepEqual(courses.map((c) => coverIndex(courses, c.id)), [1, 2, 3, 4, 1]);
});

test("a saved role survives reload only when toggling is allowed", () => {
  const roles = ["Owner", "Member"];
  assert.equal(restoreRoleView("Member", roles, "Owner", true), "Member");
  assert.equal(restoreRoleView("Member", roles, "Owner", false), "Owner");
  assert.equal(restoreRoleView("Guest", roles, "Member", true), "Member");
  assert.equal(restoreRoleView(null, roles, null, true), "Owner");
});

test("a handout saves under its title with one extension", () => {
  assert.equal(attachmentDownloadName({
    title: "Utah Life Brand Guide 2.0.pdf",
    filename: "guide.pdf",
    content_type: "application/pdf",
  }), "Utah Life Brand Guide 2.0.pdf");
  assert.equal(attachmentDownloadName({
    title: "Utah Life Brand Guide 2.0",
    filename: "guide.pdf",
  }), "Utah Life Brand Guide 2.0.pdf");
  assert.equal(attachmentDownloadName({
    title: "Notes",
    content_type: "application/pdf",
  }), "Notes.pdf");
  assert.equal(attachmentDownloadName({
    title: "Q1 – Plan: draft",
    filename: "plan.pdf",
  }), "Q1 – Plan draft.pdf");
});

test("a shared category is uniform", () => {
  assert.equal(categoriesUniform([{ category: "Training" }, { category: "Training" }]), true);
  assert.equal(categoriesUniform([{ category: "Training" }, { category: "Hello Week" }]), false);
});

test("a section with nothing done reads Not started, not In progress", () => {
  assert.equal(sectionPill({ state: "current", done_count: 0, lesson_count: 9 }).label, "Not started");
  assert.equal(sectionPill({ state: "current", done_count: 2, lesson_count: 9 }).label, "In progress");
  assert.equal(sectionPill({ state: "locked", done_count: 0, lesson_count: 9 }).label, "Locked");
  assert.equal(sectionPill({ state: "complete", done_count: 9, lesson_count: 9 }).label, "Complete");
});

test("optional is marked only where a course mixes required and optional lessons", () => {
  assert.equal(requirementMixed({ lessons: [{ required: true }, { required: true }] }), false);
  assert.equal(requirementMixed({ lessons: [{ required: false }, { required: false }] }), false);
  assert.equal(requirementMixed({ lessons: [{ required: true }, { required: false }] }), true);
  assert.equal(requirementMixed({ lessons: [] }), false);
});

test("a rule never reaches a lesson-row preview", () => {
  const text = lessonPreview({ excerpt: "Required.\n---\nOn time.\n- Ready\n----" });
  assert.equal(text, "Required. On time. Ready");
  assert.equal(lessonPreview({ description: "<p>A<br>---<br>B</p>" }), "A B");
});

test("a library card says nothing about progress until the member's progress has loaded", () => {
  const course = { lessons: [{ id: "a" }, { id: "b" }, { id: "c" }, { id: "d" }] };
  assert.deepEqual(courseStatus(progressOf(course, {}), false), { tab: null, label: "", cta: "Open" });
  // The same course, once the ticks arrive, agrees with the course page.
  assert.deepEqual(courseStatus(progressOf(course, { a: true }), true),
    { tab: "prog", label: "25% complete", cta: "Resume" });
  assert.deepEqual(courseStatus(progressOf(course, {}), true),
    { tab: "new", label: "Not started", cta: "Start" });
  assert.deepEqual(courseStatus(progressOf(course, { a: 1, b: 1, c: 1, d: 1 }), true),
    { tab: "done", label: "Completed", cta: "Review" });
});

const video = (id, extra = {}) => ({ id, kind: "video", player: { mode: "iframe" }, ...extra });
const reading = (id, extra = {}) => ({ id, kind: "reading", body_html: "<p>Words.</p>", ...extra });
const empty = (id, extra = {}) => ({ id, kind: "video", player: { mode: "none" }, counts_progress: false, ...extra });

test("a lesson's kind is what is in it, and the verb follows the kind", () => {
  assert.equal(kindOf(video("a")), "video");
  assert.equal(kindOf(reading("b")), "reading");
  assert.equal(kindOf({ kind: "video", body_html: "<p>Imported text, no file.</p>" }), "reading");
  assert.equal(kindOf(empty("c")), "");
  assert.equal(kindOf({ kind: "live" }), "live");
  assert.equal(kindOf({ kind: "task" }), "task");
  assert.deepEqual(markVerbs(video("a")), ["Mark complete", "Completed"]);
  assert.deepEqual(markVerbs(reading("b")), ["Mark as read", "Marked as read"]);
  assert.deepEqual(markVerbs({ kind: "live" }), ["Mark attended", "Attended"]);
  assert.deepEqual(markVerbs({ kind: "task" }), ["Mark done", "Done"]);
});

test("In this course counts each kind from the lessons, and skips kinds with none", () => {
  const course = { lessons: [video("a"), video("b"), reading("c"), { id: "d", kind: "document" }, empty("e")] };
  assert.deepEqual(kindCounts(course).map((m) => [m.label, m.n]),
    [["Videos", 2], ["Readings and documents", 2]]);
});

test("up next is highlighted once: the first open lesson that counts and is not done", () => {
  const course = {
    sequential: true,
    sections: [{ id: "s1", released: true }, { id: "s2", released: false, note: "Opens Wed" }],
    lessons: [
      video("a", { section_id: "s1" }), empty("x", { section_id: "s1" }), reading("b", { section_id: "s1" }),
      video("c", { section_id: "s1" }), video("d", { section_id: "s2" }),
    ],
  };
  const { states, next } = lessonStates(course, { a: true });
  assert.equal(next.id, "b");
  assert.equal([...states.values()].filter((s) => s.next).length, 1);
  // Sequential within a section: c waits for b. A released-later section is locked with its note.
  assert.equal(states.get("c").locked, true);
  assert.equal(states.get("c").reason, "Finish the lesson before this one first");
  assert.equal(states.get("d").reason, "Opens Wed");
  // The empty slot never locks the lesson after it.
  assert.equal(states.get("b").locked, false);
});

test("unknown lengths are omitted, never 0m", () => {
  assert.equal(runtime(0), null);
  assert.equal(runtime(161), "2h 41m");
  assert.equal(courseLength({ has_video: true, video_minutes: null, total_duration_minutes: 30 }), null);
  assert.equal(courseLength({ has_video: false, total_duration_minutes: 12 }), "12m");
});

test("a course's shape and how it opens come from its own rules", () => {
  assert.equal(courseShape({ grouping_scheme: "day", sections: [{}, {}, {}, {}, {}] }), "5 days");
  assert.equal(courseShape({ grouping_scheme: "module", sections: [{}] }), "1 module");
  assert.equal(courseShape({ grouping_scheme: "none", sections: [] }), "");
  assert.equal(orderNote({ grouping_scheme: "day", sections: [{ release_rule: "day_n" }] }),
    "A new day opens each day from the day you start");
  assert.equal(orderNote({ sequential: true, sections: [] }), "Work through the lessons in order");
});

/* ─── the task card (board LessonTask), from existing lesson fields ─────────────────────── */

test("a task's card leads with its description, and a second line is the grey note", () => {
  const card = taskCard({
    description: "Add 25 people from your sphere to Follow Up Boss\nCounts toward the Hello Week standard of 100 SOI added.",
  }, null);
  assert.equal(card.headline, "Add 25 people from your sphere to Follow Up Boss");
  assert.equal(card.note, "Counts toward the Hello Week standard of 100 SOI added.");
  assert.equal(card.button, null);
});

test("a task with no description keeps the plain instruction, and no note", () => {
  assert.deepEqual(taskCard({ description: "" }, null), { headline: TASK_FALLBACK, note: "", button: null });
  assert.deepEqual(taskCard({ description: "\n\n" }, null).headline, TASK_FALLBACK);
  assert.equal(TASK_FALLBACK, "Do this, then mark it done.");
});

test("the button is the lesson's link, labelled from source_label, only when there is a link", () => {
  const player = { mode: "link", url: "https://app.followupboss.com", label: "PLACE" };
  assert.deepEqual(taskCard({ source_ref: "https://app.followupboss.com", source_label: "Follow Up Boss" }, player).button,
    { url: "https://app.followupboss.com", label: "Open Follow Up Boss" });
  // An author who wrote the verb already is not given a second one, nor a second arrow.
  assert.equal(taskCard({ source_label: "Open Follow Up Boss ↗" }, player).button.label, "Open Follow Up Boss");
  // No label: a neutral one, never the source type's name.
  assert.equal(taskCard({ source_ref: "https://app.followupboss.com" }, player).button.label, "Open the link");
  assert.equal(taskCard({ source_label: "Follow Up Boss" }, null).button, null);
});

test("markdown and spacing in the description are plain text on the card", () => {
  const card = taskCard({ description: "  **Book** your   [first call](https://x.test)  \r\n- by Friday " }, null);
  assert.equal(card.headline, "Book your first call");
  assert.equal(card.note, "by Friday");
});

test("a button label that starts with a verb is used as written, without a trailing arrow", () => {
  for (const label of ["Open Follow Up Boss", "Watch the Monday replay", "Read the handbook",
    "Download the checklist", "View your pipeline", "Visit the MLS", "Join the Slack channel",
    "Sign in to Sisu", "Set up your email signature", "Register for the class", "Go to SkySlope"]) {
    assert.equal(taskButtonLabel(label), label);
    assert.equal(taskButtonLabel(`${label} ↗`), label);
    assert.equal(taskButtonLabel(`${label.toLowerCase()} →`), label.toLowerCase());
  }
  assert.equal(taskButtonLabel("Follow Up Boss ↗"), "Open Follow Up Boss");
  assert.equal(taskButtonLabel("Opendoor"), "Open Opendoor");          // a word, not the verb
  assert.equal(taskButtonLabel("  "), "Open the link");
  assert.equal(taskCard({ source_label: "Watch the replay ↗" }, { mode: "link", url: "https://x.test" }).button.label,
    "Watch the replay");
});

test("a walled source is a card that opens it in a new tab, never a frame (board StateExternal)", () => {
  const skool = externalCard({ mode: "link", url: "https://www.skool.com/x", label: "Skool",
    reason: "This lesson lives in Skool, which has to be opened there." });
  assert.equal(skool.title, "This one happens in Skool");
  assert.match(skool.text, /^Skool needs its own sign-in/);
  assert.equal(skool.button, "Open Skool");
  const plain = externalCard({ mode: "link", url: "https://example.test/v", label: "the video",
    reason: "This source opens in a new tab." });
  assert.equal(plain.title, "This lesson opens in a new tab");
  assert.equal(plain.button, "Open the lesson");
  assert.equal(externalCard({ mode: "iframe", url: "https://www.loom.com/embed/x" }), null);
  assert.equal(externalCard(null), null);
});

test("nothing attached: a quiet line that points at the written version when there is one", () => {
  const doc = { kind: "document", player: { mode: "none", reason: "This lesson has no source attached yet." } };
  assert.equal(noMediaNote(doc, true), "The document for this lesson has not been attached yet. The written version is below.");
  assert.equal(noMediaNote(doc, false), "This lesson has no source attached yet.");
  assert.match(noMediaNote({ kind: "video", player: { mode: "none" } }, true), /^The video for this lesson/);
  assert.equal(noMediaNote({ kind: "reading", player: null }, false), null);
  assert.equal(noMediaNote({ kind: "task", player: null }, false), null);
  assert.equal(noMediaNote({ kind: "video", player: { mode: "iframe", url: "x" } }, false), null);
});
