import assert from "node:assert/strict";
import test from "node:test";

import { search } from "./search.js";
import {
  attachmentDownloadName,
  categoriesUniform,
  courseDayLabel,
  courseStatus,
  coverFor,
  lessonPlaceLabel,
  lessonPreview,
  progressOf,
  requirementMixed,
  restoreRoleView,
  sectionPill,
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

test("covers differ by title", () => {
  const a = coverFor("Sisu");
  const b = coverFor("Base Camp");
  assert.notEqual(a.background, b.background);
  assert.equal(a.initials, "S");
  assert.equal(b.initials, "BC");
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
  const before = courseStatus(progressOf(course, {}), false);
  assert.deepEqual(before, { tag: "", foot: "" });
  // The same course, once the ticks arrive, agrees with the course page.
  const after = courseStatus(progressOf(course, { a: true }), true);
  assert.deepEqual(after, { tag: "1 of 4", foot: "25% complete" });
  assert.equal(courseStatus(progressOf(course, {}), true).tag, "Not started");
  assert.equal(courseStatus(progressOf(course, { a: 1, b: 1, c: 1, d: 1 }), true).tag, "Complete");
});
