/* THE TRAINING LIBRARY (board Main).
 *
 * One course to resume at the top, status tabs and category chips that filter in the browser, and
 * a card per course: what it is made of, how long it takes, and how far in you are. Every number
 * is derived from the lessons and this member's ticks; none is stored.
 *
 * The resume card is today's rule: the furthest-along course that is not finished. A course with
 * no image wears a generated cover, which is why an empty library no longer looks empty.
 */
import { useMemo, useState } from "react";
import { NavLink } from "react-router-dom";

import { Icon } from "../shell/icons.jsx";
import {
  LIBRARY_TABS, courseLength, courseStatus, coverIndex, lessonStates, plainPreview, progressOf,
} from "../training.js";
import { RosterNotice, deniedBy, rosterGap } from "../ui.jsx";
import { Bar, Cover } from "./parts.jsx";

/* The library's own sentence. Generic on purpose: it ships to every workspace. */
export const TRAINING_BLURB =
  "Everything we teach, in the order we teach it. Start where you are, not where you think you should be.";

/* Where a lesson sits, for "Up next · Day 1 · Start Here". */
export function whereIs(course, lesson) {
  const section = (course?.sections || []).find((s) => s.id === lesson?.section_id);
  if (!section) return "";
  return [section.label, section.name].filter(Boolean).join(" · ");
}

/* A card's one line. The course's own summary once courses carry one; its description until then. */
function summaryOf(course) {
  const text = plainPreview(course?.summary || course?.description || "");
  return text.length > 140 ? `${text.slice(0, 140).replace(/\s+\S*$/, "")}…` : text;
}

function EmptyLibrary({ config, canConfigure }) {
  const denied = deniedBy(config, "training_library");
  const gap = rosterGap(config);
  const title = denied ? "Not available to your role"
    : gap ? "Nothing you can see yet" : "Nothing published yet";
  const copy = denied
    ? "Your role does not have access to the training library. Ask an admin if that looks wrong."
    : gap
      ? "This workspace may well have published courses; the ones limited to a role are hidden until you have one."
      : "Courses appear here once an admin publishes them in the console.";
  return (
    <>
      {gap ? <RosterNotice config={config} canConfigure={canConfigure} /> : null}
      <section className="ut-lib-empty">
        <Icon name="training" size={44} stroke={1.3} />
        <h2>{title}</h2>
        <p>
          {copy}
          {!denied && !gap && canConfigure ? " You are an admin, so you can add the first one now." : ""}
        </p>
        {!denied && !gap && canConfigure
          ? <a className="ut-button primary" href="/console/training">Open the console</a>
          : null}
      </section>
    </>
  );
}

function ResumeCard({ item }) {
  const { course, p, cover } = item;
  const { next } = lessonStates(course, item.done);
  const where = whereIs(course, next);
  return (
    <section className="ut-lib-resume">
      <Cover n={cover} mark={course.title} imageUrl={course.cover_url} className="ut-lib-resume-cover">
        {course.category ? <span className="ut-cover-chip">{course.category}</span> : null}
      </Cover>
      <div className="ut-lib-resume-body">
        <span className="ut-eb">Pick up where you left off</span>
        <h2>{course.title}</h2>
        {next ? (
          <div className="ut-lib-upnext">
            <span className="ut-lib-upnext-icon"><Icon name="task" size={18} stroke={1.7} /></span>
            <span>
              <em>Up next{where ? ` · ${where}` : ""}</em>
              <strong>{next.title}</strong>
            </span>
          </div>
        ) : null}
        <div className="ut-lib-progress">
          <Bar pct={p.pct} />
          <span>{p.complete} of {p.total} lessons</span>
        </div>
        <div className="ut-lib-actions">
          <NavLink className="ut-button primary"
                   to={next ? `/training/${course.id}/${next.id}` : `/training/${course.id}`}>
            Resume lesson <Icon name="arrow" size={16} stroke={2} />
          </NavLink>
          <NavLink className="ut-button light" to={`/training/${course.id}`}>View course</NavLink>
        </div>
      </div>
    </section>
  );
}

function CourseCard({ item, loaded }) {
  const { course, p, status, cover } = item;
  const summary = summaryOf(course);
  const length = courseLength(course);
  return (
    <NavLink className="ut-lib-card" to={`/training/${course.id}`}>
      <Cover n={cover} mark={course.title} imageUrl={course.cover_url} className="ut-lib-card-cover">
        <span className="ut-cover-chips">
          <span className="ut-cover-chip">{course.media || "Course"}</span>
          {course.required_for_onboarding ? <span className="ut-cover-chip dark">Required</span> : null}
        </span>
      </Cover>
      <span className="ut-lib-card-body">
        {course.category ? <span className="ut-eb">{course.category}</span> : null}
        <strong className="ut-lib-card-title">{course.title}</strong>
        {summary ? <span className="ut-lib-card-summary">{summary}</span> : null}
        <span className="ut-lib-card-meta">
          {[`${p.total} ${p.total === 1 ? "lesson" : "lessons"}`, length].filter(Boolean).join(" · ")}
        </span>
      </span>
      <span className="ut-lib-card-foot">
        <Bar pct={loaded ? p.pct : 0} />
        <span className="ut-lib-card-state" aria-busy={loaded ? undefined : "true"}>{status.label}</span>
        <span className="ut-lib-card-cta">{status.cta} →</span>
      </span>
    </NavLink>
  );
}

export default function Library({ state, loaded = true, config, canConfigure }) {
  const courses = (config?.content?.courses) || [];
  const done = state.done || {};
  const [tab, setTab] = useState("all");
  const [category, setCategory] = useState("All");

  const items = useMemo(() => courses.map((course) => {
    const p = progressOf(course, done);
    return { course, p, done, status: courseStatus(p, loaded), cover: coverIndex(courses, course.id) };
  }), [courses, done, loaded]);

  // Furthest in without being finished: the one somebody was actually working through.
  const resume = useMemo(() => {
    if (!loaded) return null;
    const started = items.filter((x) => x.p.started && !x.p.finished);
    started.sort((a, b) => b.p.complete - a.p.complete);
    return started[0] || null;
  }, [items, loaded]);

  // In the order the courses first name them; only categories that have a course.
  const categories = useMemo(() => {
    const seen = [];
    courses.forEach((c) => {
      const name = (c.category || "").trim();
      if (name && !seen.includes(name)) seen.push(name);
    });
    return seen;
  }, [courses]);

  const inCategory = items.filter((x) => category === "All" || (x.course.category || "").trim() === category);
  const shown = inCategory.filter((x) => tab === "all" || x.status.tab === tab);

  return (
    <div className="ut-train">
      <header className="ut-train-head">
        <span className="ut-eb">Learn</span>
        <h1>Training library</h1>
        <p>{TRAINING_BLURB}</p>
      </header>

      {!courses.length ? <EmptyLibrary config={config} canConfigure={canConfigure} /> : (
        <>
          {resume ? <ResumeCard item={resume} /> : null}

          <section className="ut-lib-shelf">
            <div className="ut-lib-filters">
              <div className="ut-lib-tabs" role="tablist" aria-label="Filter by progress">
                {LIBRARY_TABS.map(([key, label]) => (
                  <button key={key} type="button" role="tab" aria-selected={tab === key}
                          className={tab === key ? "on" : ""} onClick={() => setTab(key)}>
                    {label}
                    <span>{loaded || key === "all"
                      ? inCategory.filter((x) => key === "all" || x.status.tab === key).length
                      : ""}</span>
                  </button>
                ))}
              </div>
              {categories.length > 1 ? (
                <div className="ut-lib-chips" aria-label="Filter by category">
                  {["All", ...categories].map((name) => (
                    <button key={name} type="button" aria-pressed={category === name}
                            className={category === name ? "on" : ""} onClick={() => setCategory(name)}>
                      {name}
                    </button>
                  ))}
                </div>
              ) : null}
            </div>

            {shown.length ? (
              <div className="ut-lib-grid">
                {shown.map((item) => <CourseCard key={item.course.id} item={item} loaded={loaded} />)}
              </div>
            ) : (
              <p className="ut-lib-none">
                {tab === "done"
                  ? "Nothing here yet. Finish a course and it lands here."
                  : "Nothing in this view yet."}
              </p>
            )}
          </section>
        </>
      )}
    </div>
  );
}
