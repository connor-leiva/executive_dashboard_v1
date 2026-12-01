/* Portal appearance, Courses tab (board ConsoleCourses).
 *
 * LIBRARY settings are the workspace's appearance: live for members on Save, like everything else
 * on this screen. COURSE DETAILS are the course's own fields (summary, lead, cover). They sit on a
 * publishable course, so they go out the way the rest of a course does: an edit to a course that is
 * already published shows on members' next load, and a new course waits for Publish. A cover
 * uploads at once; a summary or a lead waits for Save. */
import { useState } from "react";
import { NavLink } from "react-router-dom";

import { cardFields, coverMark, coverStyle } from "../../../intranet/appearance.js";
import { CARD_FIELDS, COVER_STYLES } from "../../../intranet/constants.js";
import { useAuthedImage } from "../../../useAuthedImage.js";
import { getCourseCover } from "../../api.js";
import {
  categoryList, moveCategory, setCardField, setChoice, setCourseField, setSetting,
} from "../../appearanceForm.js";
import { Card, MoveButtons, Switch, previewStyle } from "./parts.jsx";

const coverBlob = (path) => getCourseCover(path.split("#")[0]);

function length(minutes) {
  const m = Math.round(Number(minutes) || 0);
  if (!m) return "";
  const h = Math.floor(m / 60);
  return h ? `${h}h ${m % 60}m` : `${m}m`;
}

function Thumb({ course, n, style, number, upload }) {
  const [error, setError] = useState("");
  const src = useAuthedImage(course.has_cover ? `${course.id}#${course.updated_at}` : null, coverBlob);
  const pick = async (file) => {
    setError("");
    try {
      await upload.mutateAsync({ courseId: course.id, file });
    } catch (err) {
      setError(err.message || "The cover did not save.");
    }
  };
  return (
    <span className="pa-thumb-cell">
      <span className={`pa-thumb c${n}`}>
        {src ? <img src={src} alt="" /> : <em className="pa-mark" data-mark={coverMark(style, course.title, number)} aria-hidden="true" />}
      </span>
      <label className="pa-link">
        {course.has_cover ? "Replace" : "Upload"}
        <input type="file" accept="image/png,image/jpeg,image/webp" hidden
               aria-label={`Cover for ${course.title}`}
               onChange={(e) => { const f = e.target.files?.[0]; e.target.value = ""; if (f) pick(f); }} />
      </label>
      {error ? <small className="pa-error" role="alert">{error}</small> : null}
    </span>
  );
}

function CardPreview({ draft, course, number, people }) {
  const a = draft.appearance;
  const fields = cardFields(a);
  const mark = coverMark(coverStyle(a), course?.title || "Course", number);
  const lead = people.find((m) => m.id === (draft.courses[course?.id]?.led_by_member_id ?? course?.led_by_member_id));
  const summary = draft.courses[course?.id]?.summary ?? course?.summary ?? "";
  const meta = [course ? `${course.lesson_count || 0} lessons` : "", length(course?.total_duration_minutes)]
    .filter(Boolean).join(" · ");
  return (
    <div className="pa-preview pa-preview-card" style={previewStyle(draft.palette, a)}>
      <div className="pa-pv-cover tall">
        {mark ? <span className="pa-mark" data-mark={mark} aria-hidden="true" /> : null}
        <span className="pa-pv-chips">
          <b>Course</b>
          {fields.required && course?.required_for_onboarding ? <b className="dark">Required</b> : null}
        </span>
      </div>
      <div className="pa-pv-body">
        {course?.category ? <span className="pa-pv-label">{course.category}</span> : null}
        <strong>{course?.title || "No courses yet"}</strong>
        {fields.summary && summary ? <span className="pa-pv-summary">{summary}</span> : null}
        {fields.led_by && lead ? <span className="pa-pv-meta">Led by {lead.full_name}</span> : null}
        {fields.meta && meta ? <span className="pa-pv-meta">{meta}</span> : null}
      </div>
    </div>
  );
}

export default function CoursesTab({ draft, setDraft, courses, members, coverUpload }) {
  const a = draft.appearance;
  const library = a.library || {};
  const live = (courses || []).filter((c) => !c.archived_at);
  const people = (members || []).filter((m) => (m.status || "Active") === "Active");
  const categories = categoryList(a, live);
  const fields = cardFields(a);
  const style = coverStyle(a);
  const apply = (fn) => setDraft((d) => ({ ...d, appearance: fn(d.appearance) }));
  const setCourse = (course, field) => (e) => {
    const value = e.target.value;
    setDraft((d) => ({ ...d, courses: setCourseField(d.courses, course, field, value) }));
  };
  const featured = live.find((c) => c.id === library.featured_course_id) || live[0];
  const numberOf = (course) => (courses || []).indexOf(course) + 1;

  return (
    <div className="pa-layout">
      <div className="pa-column">
        <Card title="Library" help="How the training library is arranged for everyone.">
          <div className="pa-fields">
            <label className="pa-field">
              <span className="pa-label">Featured course</span>
              <select value={library.featured_course_id || ""}
                      onChange={(e) => apply((x) => setSetting(x, "library", "featured_course_id", e.target.value || null))}>
                <option value="">None</option>
                {live.map((c) => <option key={c.id} value={c.id}>{c.title}</option>)}
              </select>
              <small>Shown at the top for members with nothing in progress.</small>
            </label>
            <div className="pa-field">
              <span className="pa-label">Category order</span>
              {categories.length ? categories.map((name, i) => (
                <span key={name} className="pa-cat">
                  <span>{name}</span>
                  <em>{((n) => `${n} ${n === 1 ? "course" : "courses"}`)(
                    live.filter((c) => (c.category || "").trim() === name).length)}</em>
                  <MoveButtons name={name} first={i === 0} last={i === categories.length - 1}
                               onMove={(step) => apply((x) => moveCategory(x, live, name, step))} />
                </span>
              )) : <small>No categories yet. Give a course a category in the course builder.</small>}
            </div>
          </div>

          <div className="pa-field">
            <span className="pa-label">Covers for courses without an image</span>
            <div className="pa-covers" style={previewStyle(draft.palette, a)}>
              {COVER_STYLES.map((o) => (
                <button key={o.key} type="button" aria-pressed={style === o.key}
                        className={style === o.key ? "on" : ""}
                        onClick={() => apply((x) => setChoice(x, "library", "cover_style", o.key))}>
                  <span className="pa-cover-sample">
                    <em className="pa-mark" data-mark={coverMark(o.key, featured?.title || "Course", featured ? numberOf(featured) : 1)} aria-hidden="true" />
                  </span>
                  <strong>{o.label}</strong>
                </button>
              ))}
            </div>
          </div>

          <div className="pa-field">
            <span className="pa-label">Show on each course card</span>
            <div className="pa-switches">
              {CARD_FIELDS.map((f) => (
                <span key={f.key} className="pa-switch-row">
                  <span>{f.label}</span>
                  <Switch on={fields[f.key]} label={`Show ${f.label}`}
                          onChange={(on) => apply((x) => setCardField(x, f.key, on))} />
                </span>
              ))}
            </div>
          </div>
        </Card>

        <Card title="Course details"
              help="Three optional fields per course: a cover image, a one-line summary and who leads it. These publish with the course, like the rest of its content."
              action={<NavLink className="pa-link strong" to="/training">Open the course builder →</NavLink>}>
          <div className="pa-table-wrap" style={previewStyle(draft.palette, a)}>
            <div className="pa-table">
              <div className="pa-tr head"><span>Cover</span><span>Course</span><span>One-line summary</span><span>Led by</span></div>
              {live.map((course) => {
                const edit = draft.courses[course.id] || {};
                return (
                  <div key={course.id} className="pa-tr">
                    <Thumb course={course} n={((numberOf(course) - 1) % 4) + 1} style={style}
                           number={numberOf(course)} upload={coverUpload} />
                    <span className="pa-course"><strong>{course.title}</strong><em>{course.category || "No category"}</em></span>
                    <input type="text" maxLength={200} placeholder="Add a one-line summary"
                           aria-label={`Summary for ${course.title}`}
                           value={edit.summary ?? course.summary ?? ""} onChange={setCourse(course, "summary")} />
                    <select aria-label={`Led by, ${course.title}`}
                            value={edit.led_by_member_id ?? course.led_by_member_id ?? ""}
                            onChange={setCourse(course, "led_by_member_id")}>
                      <option value="">Not set</option>
                      {people.map((m) => <option key={m.id} value={m.id}>{m.full_name}</option>)}
                    </select>
                  </div>
                );
              })}
              {!live.length ? <p className="pa-note">No courses yet. Build one in the course builder.</p> : null}
            </div>
          </div>
          <p className="pa-callout">
            <strong>Two lesson types.</strong> Live session and Task sit beside Video, Reading and
            Document in the course builder&apos;s lesson type picker.
          </p>
        </Card>
      </div>

      <aside className="pa-aside">
        <span className="pa-label">Course card preview</span>
        <CardPreview draft={draft} course={featured} number={featured ? numberOf(featured) : 1} people={people} />
      </aside>
    </div>
  );
}
