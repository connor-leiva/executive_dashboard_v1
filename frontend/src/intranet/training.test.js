import assert from "node:assert/strict";
import test from "node:test";

import { search } from "./search.js";
import {
  attachmentDownloadName,
  categoriesUniform,
  courseDayLabel,
  coverFor,
  lessonPlaceLabel,
  lessonPreview,
  progressOf,
  restoreRoleView,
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
