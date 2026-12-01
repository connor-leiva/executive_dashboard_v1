/* ONE COURSE (board Course): the thing you work through.
 *
 * Sections arrive resolved for THIS member (open, locked, complete), because "Day 3" is counted
 * from the day each of them started. A locked section still expands: somebody needs to see what is
 * coming, and what a lock does is stop the lessons opening, not hide that they exist.
 *
 * "Up next" is one lesson, highlighted once, the first that counts, is not done and is open.
 * "In this course" is counted from the lessons' kinds, never stored. Opening a course is starting
 * it: `POST /intranet/courses/{id}/start` is idempotent, and `release_rule = day_n` counts from it.
 */
import { useEffect, useMemo, useState } from "react";
import { NavLink, useParams } from "react-router-dom";

import { postJSON } from "../../api.js";
import { Icon } from "../shell/icons.jsx";
import {
  KINDS, courseDayLabel, courseLength, courseNumber, courseShape, coverIndex, hasVideo, kindCounts, kindOf, lessonLength,
  lessonStates, orderNote, progressOf, requirementMixed, sectionMinutes, sectionPill,
} from "../training.js";
import { useLabel } from "../useAppearance.js";
import { Bar, Cover, Crumbs, KindChip, StatusDot } from "./parts.jsx";
import { whereIs } from "./Library.jsx";

function rowLength(lesson) {
  const kind = kindOf(lesson);
  if (hasVideo(lesson) || kind === "reading" || kind === "document") return lessonLength(lesson, true);
  return "";
}

function LessonRow({ course, lesson, st }) {
  const kind = kindOf(lesson);
  // Spec 8 fix 7: mark the exception, not the rule. Only a course mixing both names its optional ones.
  const optional = requirementMixed(course) && !lesson.required;
  const sub = st.locked ? st.reason
    : st.next ? ["Up next", lesson.taught_by ? `with ${lesson.taught_by}` : ""].filter(Boolean).join(" · ")
      : lesson.taught_by ? `With ${lesson.taught_by}` : "";
  const dot = st.done ? "done" : st.locked ? "locked" : st.next ? "next" : "open";
  const inner = (
    <>
      <StatusDot state={dot} />
      <span className="ut-crs-ltext">
        <strong>{lesson.title}</strong>
        {sub ? <span>{sub}</span> : null}
        {/* On a phone the chips give way to one line: "Document · 2 pages · Up next". */}
        <span className="ut-crs-lmeta">
          {[optional ? "Optional" : "", KINDS[kind]?.label, rowLength(lesson), sub].filter(Boolean).join(" · ")}
        </span>
      </span>
      {optional ? <span className="ut-crs-optional">Optional</span> : null}
      {kind ? <KindChip kind={kind} /> : null}
      <span className="ut-crs-dur">{rowLength(lesson)}</span>
    </>
  );
  if (st.locked) {
    return <div className="ut-crs-lesson locked" aria-disabled="true">{inner}</div>;
  }
  return (
    <NavLink className={`ut-crs-lesson${st.next ? " next" : ""}`} to={`/training/${course.id}/${lesson.id}`}>
      {inner}
    </NavLink>
  );
}

function SectionCard({ course, section, lessons, states, expanded, onToggle }) {
  const pill = sectionPill(section);
  const minutes = sectionMinutes(lessons);
  const meta = [
    `${section.done_count} of ${section.lesson_count} done`,
    minutes ? `${minutes}m` : "",
    section.note || "",
  ].filter(Boolean).join(" · ");
  return (
    <div className={`ut-crs-section ${section.state}`}>
      <button type="button" className="ut-crs-shead" aria-expanded={expanded} onClick={onToggle}>
        {section.label ? <span className="ut-crs-label ut-eb">{section.label}</span> : null}
        <span className="ut-crs-sname">
          <strong>{section.name || section.label || "Section"}</strong>
          <span>{meta}</span>
        </span>
        <span className={`ut-crs-pill ${pill.tone}`}>{pill.label}</span>
        <Icon name={expanded ? "chevron-up" : "chevron"} size={18} stroke={1.8} />
      </button>
      {expanded ? (
        <div className="ut-crs-lessons">
          {lessons.length
            ? lessons.map((l) => <LessonRow key={l.id} course={course} lesson={l} st={states.get(l.id)} />)
            : <p className="ut-crs-emptysection">No lessons in this section yet.</p>}
        </div>
      ) : null}
    </div>
  );
}

export default function Course({ state, loaded = true, config, onStarted }) {
  const { courseId } = useParams();
  const library = useLabel("training");
  const courses = (config?.content?.courses) || [];
  const course = courses.find((c) => c.id === courseId);
  const started = course?.enrolled_on;

  useEffect(() => {
    if (!courseId || !course || started) return;
    // Started, the course's day-released sections are dated from today: read the payload again so
    // tomorrow's day shows as "Opens tomorrow" on this first visit, not only on the next one.
    postJSON(`/intranet/courses/${courseId}/start`, {}).then(() => onStarted?.()).catch(() => {});
  }, [courseId, course, started]);

  const done = state.done || {};
  const lessons = course?.lessons || [];
  const sections = course?.sections || [];
  const { states, next } = useMemo(() => lessonStates(course, done), [course, done]);
  const nextSection = next?.section_id || null;
  const [open, setOpen] = useState(undefined);
  // The section holding the next lesson is open on arrival; otherwise the server's current one.
  const shown = open === undefined
    ? (nextSection || (sections.find((s) => s.is_current) || sections[0])?.id || null)
    : open;

  if (!course) {
    return (
      <div className="ut-train">
        <Crumbs items={[{ to: "/training", label: library }, { label: "Not found" }]} />
        <section className="ut-lib-empty">
          <h2>Course not found</h2>
          <p>That course is not in your library. It may have been unpublished, or it may not be
            available to your role.</p>
          <NavLink className="ut-button primary" to="/training">Back to the library</NavLink>
        </section>
      </div>
    );
  }

  const p = progressOf(course, done);
  const cover = coverIndex(courses, course.id);
  const loose = lessons.filter((l) => !l.section_id);
  const mix = kindCounts(course);
  const note = orderNote(course);
  const dayLabel = courseDayLabel(course);
  const after = courses.slice(courses.indexOf(course) + 1)
    .find((c) => !progressOf(c, done).finished);
  const resumeTo = next ? `/training/${course.id}/${next.id}`
    : lessons[0] ? `/training/${course.id}/${lessons[0].id}` : `/training/${course.id}`;

  return (
    <div className="ut-train">
      <Crumbs items={[{ to: "/training", label: library }, { label: course.title }]} />

      <Cover n={cover} mark={course.title} number={courseNumber(courses, course.id)}
             imageUrl={course.cover_url} className="ut-crs-hero">
        <div className="ut-crs-hero-chips">
          {course.category ? <span className="ut-cover-chip">{course.category}</span> : null}
          {course.required_for_onboarding
            ? <span className="ut-cover-chip outline">Required for onboarding</span> : null}
        </div>
        <h1>{course.title}</h1>
        {course.summary ? <p className="ut-crs-hero-summary">{course.summary}</p> : null}
        <div className="ut-crs-hero-meta">
          {/* The same count as the library card and the progress card: lessons that count. */}
          {[`${p.total} ${p.total === 1 ? "lesson" : "lessons"}`, courseLength(course),
            courseShape(course), dayLabel, course.led_by?.name ? `Led by ${course.led_by.name}` : ""]
            .filter(Boolean).map((text, i) => (
              <span key={text}>{i > 0 ? <span aria-hidden="true">·</span> : null}{text}</span>
            ))}
        </div>
      </Cover>

      {loaded && p.finished ? (
        <section className="ut-crs-finished">
          <span className="ut-crs-finished-icon"><Icon name="check" size={24} stroke={2.2} /></span>
          <div>
            <h2>You finished {course.title}</h2>
            <span>Every lesson is done. Come back any time; your place stays put.</span>
          </div>
          {after
            ? <NavLink className="ut-button primary" to={`/training/${after.id}`}>Next: {after.title} →</NavLink>
            : <NavLink className="ut-button primary" to="/training">Back to the library</NavLink>}
        </section>
      ) : null}

      <div className="ut-crs-grid">
        <div className="ut-crs-main">
          {course.description ? (
            <section className="ut-crs-about">
              <h2>About this course</h2>
              <p>{course.description}</p>
            </section>
          ) : null}

          <section className="ut-crs-content">
            <div className="ut-crs-content-head">
              <h2>Course content</h2>
              {note ? <span>{note}</span> : null}
            </div>
            {loose.length ? (
              <div className="ut-crs-section">
                <div className="ut-crs-shead static">
                  <span className="ut-crs-sname"><strong>{sections.length ? "Before you start" : "Lessons"}</strong></span>
                </div>
                <div className="ut-crs-lessons">
                  {loose.map((l) => <LessonRow key={l.id} course={course} lesson={l} st={states.get(l.id)} />)}
                </div>
              </div>
            ) : null}
            {sections.map((section) => (
              <SectionCard key={section.id} course={course} section={section}
                           lessons={lessons.filter((l) => l.section_id === section.id)}
                           states={states} expanded={shown === section.id}
                           onToggle={() => setOpen(shown === section.id ? null : section.id)} />
            ))}
            {!lessons.length ? <p className="ut-lib-none">This course has no lessons yet.</p> : null}
          </section>
        </div>

        <aside className="ut-crs-aside">
          <section className="ut-crs-card ut-crs-progress">
            <span className="ut-eb">Your progress</span>
            <div className="ut-crs-pct">
              <strong>{loaded ? `${p.pct}%` : "–"}</strong>
              <span>{p.complete} of {p.total} lessons</span>
            </div>
            <Bar pct={loaded ? p.pct : 0} />
            <div className="ut-crs-next">
              <span>{p.finished ? "Finished"
                : next ? `Up next${whereIs(course, next) ? ` · ${whereIs(course, next)}` : ""}` : "Nothing open yet"}</span>
              <strong>{p.finished ? "Every lesson complete" : next?.title || "The next lesson opens soon"}</strong>
            </div>
            <NavLink className="ut-button primary" to={p.finished && lessons[0] ? `/training/${course.id}/${lessons[0].id}` : resumeTo}>
              {p.finished ? "Review from the start" : p.started ? "Resume lesson" : "Start course"}
            </NavLink>
          </section>
          {mix.length ? (
            <section className="ut-crs-card ut-crs-mixcard">
              <span className="ut-eb">In this course</span>
              {mix.map((m) => (
                <div className="ut-crs-mix" key={m.kind}>
                  <span className="ut-crs-mix-icon"><Icon name={m.kind} size={15} stroke={1.8} /></span>
                  <span>{m.label}</span>
                  <strong>{m.n}</strong>
                </div>
              ))}
            </section>
          ) : null}
        </aside>
      </div>
    </div>
  );
}
