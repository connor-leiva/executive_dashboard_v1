/* THE TRAINING LIBRARY (board Main).
 *
 * One course to resume at the top, status tabs and category chips that filter in the browser, and
 * a card per course: what it is made of, how long it takes, and how far in you are. Every number
 * is derived from the lessons and this member's ticks; none is stored.
 *
 * The resume card is today's rule: the furthest-along course that is not finished. A member with
 * nothing in progress sees the workspace's featured course there instead, if it set one. A course
 * with no image wears a generated cover, which is why an empty library no longer looks empty.
 *
 * The workspace arranges the rest from the console's Courses tab (appearance.library): the order
 * of its categories, the cover's watermark, and what each card shows. Live on save.
 */
import { useMemo, useState } from "react";
import { NavLink } from "react-router-dom";

import { cardFields, featuredCourse, navGroups, orderCategories } from "../appearance.js";
import { Icon } from "../shell/icons.jsx";
import {
  LIBRARY_TABS, courseLength, courseNumber, courseStatus, coverIndex, lessonStates, plainPreview,
  progressOf,
} from "../training.js";
import { RosterNotice, deniedBy, rosterGap } from "../ui.jsx";
import { useAppearance, useIntro, useLabel } from "../useAppearance.js";
import { Bar, Cover } from "./parts.jsx";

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

/* The card at the top: the course somebody is working through, or, for a member with nothing in
   progress, the course the workspace features. */
function ResumeCard({ item, featured = false }) {
  const { course, p, cover } = item;
  const { next } = lessonStates(course, item.done);
  const where = whereIs(course, next);
  return (
    <section className="ut-lib-resume">
      <Cover n={cover} mark={course.title} number={item.number} imageUrl={course.cover_url}
             className="ut-lib-resume-cover">
        {course.category ? <span className="ut-cover-chip">{course.category}</span> : null}
      </Cover>
      <div className="ut-lib-resume-body">
        <span className="ut-eb">{featured ? "Start here" : "Pick up where you left off"}</span>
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
            {featured && !p.started ? "Start course" : "Resume lesson"} <Icon name="arrow" size={16} stroke={2} />
          </NavLink>
          <NavLink className="ut-button light" to={`/training/${course.id}`}>View course</NavLink>
        </div>
      </div>
    </section>
  );
}

function CourseCard({ item, loaded, fields }) {
  const { course, p, status, cover } = item;
  const summary = fields.summary ? summaryOf(course) : "";
  const length = courseLength(course);
  const lead = fields.led_by ? course.led_by?.name : "";
  return (
    <NavLink className="ut-lib-card" to={`/training/${course.id}`}>
      <Cover n={cover} mark={course.title} number={item.number} imageUrl={course.cover_url} compact
             className="ut-lib-card-cover">
        <span className="ut-cover-chips">
          <span className="ut-cover-chip">{course.media || "Course"}</span>
          {fields.required && course.required_for_onboarding
            ? <span className="ut-cover-chip dark">Required</span> : null}
        </span>
      </Cover>
      <span className="ut-lib-card-body">
        {course.category ? <span className="ut-eb">{course.category}</span> : null}
        <strong className="ut-lib-card-title">{course.title}</strong>
        {summary ? <span className="ut-lib-card-summary">{summary}</span> : null}
        {lead ? <span className="ut-lib-card-lead">Led by {lead}</span> : null}
        {fields.meta ? (
          <span className="ut-lib-card-meta">
            {[`${p.total} ${p.total === 1 ? "lesson" : "lessons"}`, length].filter(Boolean).join(" · ")}
          </span>
        ) : null}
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
  const appearance = useAppearance();
  const title = useLabel("training");
  const intro = useIntro("intro.training");
  // The heading of whichever menu group holds the library, so a renamed group is renamed here too.
  const group = navGroups(appearance).find((g) => g.items.some((i) => i.id === "training"))?.label;
  const fields = cardFields(appearance);
  const courses = (config?.content?.courses) || [];
  const done = state.done || {};
  const [tab, setTab] = useState("all");
  const [category, setCategory] = useState("All");

  // In the workspace's category order (the console's Courses tab), then the order the courses
  // first name them; only categories that have a course.
  const categories = useMemo(() => {
    const seen = [];
    courses.forEach((c) => {
      const name = (c.category || "").trim();
      if (name && !seen.includes(name)) seen.push(name);
    });
    return orderCategories(seen, appearance);
  }, [courses, appearance]);

  // The cards follow the same category order; within a category, the courses' own order.
  const items = useMemo(() => {
    const rank = (c) => {
      const at = categories.indexOf((c.category || "").trim());
      return at === -1 ? categories.length : at;
    };
    return courses
      .map((course, i) => ({ course, i }))
      .sort((a, b) => rank(a.course) - rank(b.course) || a.i - b.i)
      .map(({ course }) => {
        const p = progressOf(course, done);
        return { course, p, done, status: courseStatus(p, loaded), cover: coverIndex(courses, course.id),
                 number: courseNumber(courses, course.id) };
      });
  }, [courses, categories, done, loaded]);

  // Furthest in without being finished: the one somebody was actually working through.
  const resume = useMemo(() => {
    if (!loaded) return null;
    const started = items.filter((x) => x.p.started && !x.p.finished);
    started.sort((a, b) => b.p.complete - a.p.complete);
    return started[0] || null;
  }, [items, loaded]);

  // Nothing in progress: the workspace's featured course, while there is something left in it.
  const featured = useMemo(() => {
    if (!loaded || resume) return null;
    const course = featuredCourse(appearance, courses);
    const item = course && items.find((x) => x.course.id === course.id);
    return item && !item.p.finished ? item : null;
  }, [appearance, courses, items, loaded, resume]);

  const inCategory = items.filter((x) => category === "All" || (x.course.category || "").trim() === category);
  const shown = inCategory.filter((x) => tab === "all" || x.status.tab === tab);

  return (
    <div className="ut-train">
      <header className="ut-train-head">
        {group ? <span className="ut-eb">{group}</span> : null}
        <h1>{title}</h1>
        {intro ? <p>{intro}</p> : null}
      </header>

      {!courses.length ? <EmptyLibrary config={config} canConfigure={canConfigure} /> : (
        <>
          {resume ? <ResumeCard item={resume} /> : null}
          {featured ? <ResumeCard item={featured} featured /> : null}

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
                {shown.map((item) => (
                  <CourseCard key={item.course.id} item={item} loaded={loaded} fields={fields} />
                ))}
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
