/* ONE LESSON (boards Lesson, LessonReading, StateNoMedia, StateLockedLesson).
 *
 * The title appears once, as the page's only H1. No player frame unless there is something to
 * play: the server sends `player: null` for a reading lesson and `mode: none` for an empty slot.
 * The verb on the button follows the kind (complete, read, attended, done), and Mark complete is
 * the filled button; Next is the outlined one beside it, offered only when the lesson after this
 * one opens. Moving on IS finishing this one, so Next also marks it done. The course outline stays
 * pinned beside a long lesson.
 */
import { useEffect, useRef, useState } from "react";
import { NavLink, useParams } from "react-router-dom";

import { initials } from "../people.js";
import { Icon } from "../shell/icons.jsx";
import {
  hasBody, hasVideo, kindOf, lessonLength, lessonStates, markVerbs, plainPreview, progressOf,
  externalCard, noMediaNote, readingLabel, taskCard,
} from "../training.js";
import { HostedVideo, LessonArticle, LessonAttachment, VideoPoster } from "./media.jsx";
import { useLabel } from "../useAppearance.js";
import { Bar, Crumbs, KindChip, StatusDot } from "./parts.jsx";

/* A LIVE SESSION (board LessonLive): when and where, who hosts it, and where to join. */
function LiveCard({ lesson, player }) {
  const url = player?.mode === "link" ? player.url : null;
  return (
    <section className="ut-les-live">
      <div className="ut-les-live-facts">
        <div>
          <span className="ut-eb">When</span>
          <strong>{lesson.meets || "Time to be announced"}</strong>
          {lesson.duration?.long ? <span>{lesson.duration.long}</span> : null}
        </div>
        <div>
          <span className="ut-eb">Where</span>
          <strong>{url ? "Online" : "In person"}</strong>
          {url ? <span>Opens in a new tab</span> : null}
        </div>
        {lesson.taught_by ? (
          <div>
            <span className="ut-eb">Host</span>
            <strong>{lesson.taught_by}</strong>
          </div>
        ) : null}
      </div>
      <div className="ut-les-live-join">
        {url ? (
          <a className="ut-button primary" href={url} target="_blank" rel="noopener noreferrer">
            Join The Session ↗
          </a>
        ) : null}
        <span>Mark it attended once you have been.</span>
      </div>
    </section>
  );
}

/* A TASK (board LessonTask): the thing to do, and where to do it if it lives somewhere else.
   The title is the page's H1 already, so the card leads with what the author wrote about it: the
   description's first line in bold, its second as a grey note, and the lesson's link as an
   outlined button that opens in a new tab (training.js, taskCard). The body follows the card. */
function TaskCard({ lesson, player }) {
  const { headline, note, button } = taskCard(lesson, player);
  return (
    <section className="ut-les-task">
      <div>
        <span className="ut-eb">Your task</span>
        <strong>{headline}</strong>
        {note ? <span className="ut-les-task-note">{note}</span> : null}
      </div>
      {button ? (
        <a className="ut-button secondary" href={button.url} target="_blank" rel="noopener noreferrer">
          {button.label} ↗
        </a>
      ) : null}
    </section>
  );
}

/* A LESSON THAT LIVES SOMEWHERE ELSE (board StateExternal): Skool, PLACE or eXp, which need their
   own sign-in and refuse to be framed. A card and a button to open it in a new tab, not a frame. */
function ExternalCard({ card }) {
  return (
    <section className="ut-les-external">
      <div>
        <strong>{card.title}</strong>
        <span>{card.text}</span>
      </div>
      <a className="ut-button primary" href={card.url} target="_blank" rel="noopener noreferrer">
        {card.button} ↗
      </a>
    </section>
  );
}

/* The outline: the lesson's own group open, every other group a single line with its count. */
function outlineGroups(course, lessons, sections) {
  const groups = [];
  const loose = lessons.filter((l) => !l.section_id);
  if (loose.length) groups.push({ id: "loose", title: sections.length ? "Before You Start" : "", lessons: loose });
  sections.forEach((s) => groups.push({
    id: s.id,
    title: [s.label, s.name].filter(Boolean).join(" · "),
    lessons: lessons.filter((l) => l.section_id === s.id),
  }));
  return groups;
}

function Outline({ course, lesson, lessons, sections, states, progress, open, hereRef }) {
  const groups = outlineGroups(course, lessons, sections);
  const counted = (list) => list.filter((l) => l.counts_progress !== false);
  return (
    <aside className={`ut-les-outline${open ? " open" : ""}`} aria-label="Course outline">
      <div className="ut-les-ohead">
        <NavLink className="ut-les-otitle" to={`/training/${course.id}`}>{course.title}</NavLink>
        <div className="ut-les-oprog">
          <Bar pct={progress.pct} />
          <span>{progress.complete} of {progress.total}</span>
        </div>
      </div>
      {groups.map((group) => {
        const mine = group.lessons.some((l) => l.id === lesson.id);
        const total = counted(group.lessons).length;
        const doneHere = counted(group.lessons).filter((l) => states.get(l.id)?.done).length;
        if (!mine) {
          return (
            <NavLink key={group.id} className="ut-les-ogroup collapsed" to={`/training/${course.id}`}>
              <span className="ut-eb">{group.title || "Lessons"}</span>
              <span>{doneHere} of {total}</span>
            </NavLink>
          );
        }
        return (
          <div key={group.id} className="ut-les-ogroup">
            {group.title ? (
              <div className="ut-les-osec">
                <span className="ut-eb">{group.title}</span>
                <span>{doneHere} of {total}</span>
              </div>
            ) : null}
            <div className="ut-les-orows">
              {group.lessons.map((l) => {
                const st = states.get(l.id) || {};
                const here = l.id === lesson.id;
                const kind = kindOf(l);
                const inner = (
                  <>
                    <StatusDot state={st.done ? "done" : st.locked ? "locked" : "open"} size={20} />
                    <span className="ut-les-orow-title">{l.title}</span>
                    {kind ? <Icon name={kind} size={14} stroke={1.8} className="ut-les-orow-kind" /> : null}
                  </>
                );
                if (st.locked && !here) {
                  return <div key={l.id} className="ut-les-orow locked" aria-disabled="true">{inner}</div>;
                }
                return (
                  <NavLink key={l.id} ref={here ? hereRef : undefined}
                           className={`ut-les-orow${here ? " here" : ""}`}
                           aria-current={here ? "page" : undefined}
                           to={`/training/${course.id}/${l.id}`}>
                    {inner}
                  </NavLink>
                );
              })}
            </div>
          </div>
        );
      })}
    </aside>
  );
}

export default function Lesson({ state, setState, config, canConfigure }) {
  const { courseId, lessonId } = useParams();
  const library = useLabel("training");
  const hereRef = useRef(null);
  const [outlineOpen, setOutlineOpen] = useState(false);
  const [fileReady, setFileReady] = useState(false);
  const courses = (config?.content?.courses) || [];
  const course = courses.find((c) => c.id === courseId);
  const lessons = course?.lessons || [];
  const index = lessons.findIndex((l) => l.id === lessonId);
  const lesson = index >= 0 ? lessons[index] : null;

  useEffect(() => {
    setFileReady(false);
    setOutlineOpen(false);
  }, [lessonId]);

  useEffect(() => {
    hereRef.current?.scrollIntoView({ block: "nearest" });
  }, [lessonId, outlineOpen]);

  if (!course || !lesson) {
    return (
      <div className="ut-train">
        <Crumbs items={[{ to: "/training", label: library }, { label: "Not Found" }]} />
        <section className="ut-lib-empty">
          <h1>Lesson Not Found</h1>
          <p>That lesson is not in your library. It may have been unpublished, or it may not be
            available to your role.</p>
          <NavLink className="ut-button primary" to="/training">Back To The Library</NavLink>
        </section>
      </div>
    );
  }

  const doneMap = state.done || {};
  const progress = progressOf(course, doneMap);
  const sections = course.sections || [];
  const section = sections.find((x) => x.id === lesson.section_id) || null;
  const { states } = lessonStates(course, doneMap);
  const st = states.get(lesson.id) || {};
  const counts = lesson.counts_progress !== false;
  const isDone = Boolean(st.done);
  const kind = kindOf(lesson);
  const [markLabel, markedLabel] = markVerbs(lesson);
  const next = lessons[index + 1] || null;
  const prev = index > 0 ? lessons[index - 1] : null;
  // Offered only if it opens: a lesson in a section not yet released leads to "Not Yet".
  const opens = (item) => {
    if (!item) return false;
    const gate = item.section_id ? sections.find((x) => x.id === item.section_id) : null;
    return !gate || gate.released;
  };
  const mark = (value) => setState((s) => ({ ...s, done: { ...(s.done || {}), [lesson.id]: value } }));
  const player = lesson.player || { mode: "none" };
  const source = hasVideo(lesson);
  const body = hasBody(lesson);
  // A written lesson is not an empty player, whatever its kind says, and a live session or a task
  // is never a player at all: the server sends it as a link, shown on its own card.
  const showPlayer = source && lesson.kind !== "reading" && !["live", "task"].includes(lesson.kind)
    && player.mode !== "link";
  // A link that is not a live session or a task: a source that must be opened where it lives.
  const external = !["live", "task"].includes(lesson.kind) ? externalCard(player) : null;
  const missing = noMediaNote(lesson, body);
  const eyebrow = [section?.label, `Lesson ${index + 1} of ${lessons.length}`].filter(Boolean).join(" · ");
  const live = kind === "live";
  const task = kind === "task";
  const length = live ? lessonLength(lesson, true)
    : task ? "" : (source || kind === "document") ? lessonLength(lesson, true) : readingLabel(lesson);
  const crumbs = [
    { to: "/training", label: library },
    { to: `/training/${course.id}`, label: course.title },
    ...(section ? [{ label: [section.label, section.name].filter(Boolean).join(" · ") }] : []),
  ];
  const firstOpen = lessons.find((l) => {
    const s = states.get(l.id);
    return s && s.counts && !s.done && !s.locked && l.section_id === lesson.section_id;
  });

  return (
    <div className="ut-train ut-les">
      <Crumbs items={crumbs} />
      <button type="button" className="ut-les-outline-toggle" aria-expanded={outlineOpen}
              onClick={() => setOutlineOpen((v) => !v)}>
        Course outline
      </button>

      <div className="ut-les-grid">
        <div className="ut-les-main">
          {st.locked ? (
            <section className="ut-les-locked">
              <span className="ut-les-locked-icon"><Icon name="lock" size={22} stroke={1.8} /></span>
              <h2>Not Yet</h2>
              <p>
                {section && !section.released
                  ? (section.note ? `${section.note}.` : `${section.label || "This section"} has not opened yet.`)
                  : <>This course runs in order. Finish{" "}
                    <strong>{firstOpen?.title || "the lesson before this one"}</strong> and this lesson opens.</>}
              </p>
              {firstOpen && !(section && !section.released)
                ? <NavLink className="ut-button primary" to={`/training/${course.id}/${firstOpen.id}`}>Go To That Lesson</NavLink>
                : <NavLink className="ut-button primary" to={`/training/${course.id}`}>Back To The Course</NavLink>}
            </section>
          ) : showPlayer ? (
            <div className="ut-player">
              {player.mode === "video" && player.stream ? (
                <HostedVideo stream={player.stream} title={lesson.title} />
              ) : player.mode === "video" ? (
                <>
                  {!fileReady ? <VideoPoster title={lesson.title} /> : null}
                  <video controls playsInline preload="metadata" src={player.url}
                         referrerPolicy="no-referrer" onLoadedMetadata={() => setFileReady(true)} />
                </>
              ) : (
                <iframe title={lesson.title} src={player.url} allowFullScreen
                        allow="accelerometer; autoplay; clipboard-write; encrypted-media; picture-in-picture" />
              )}
            </div>
          ) : null}

          <header className="ut-les-head">
            <div className="ut-les-kicker">
              {kind ? <KindChip kind={kind} tone="soft" /> : null}
              <span className="ut-eb">{eyebrow}</span>
            </div>
            <h1>{lesson.title}</h1>
            <div className="ut-les-byline">
              {lesson.taught_by ? (
                <span className="ut-les-by">
                  <span className="ut-les-avatar" aria-hidden="true">{initials(lesson.taught_by)}</span>
                  <strong>{lesson.taught_by}</strong>
                </span>
              ) : null}
              {length ? <span>{length}</span> : null}
              {section?.note && !st.locked ? <span className={`ut-les-due ${section.state}`}>{section.note}</span> : null}
              <NavLink className="ut-les-ask"
                       to={`/ask?q=${encodeURIComponent(`About the lesson "${lesson.title}" in ${course.title}: `)}`}>
                <Icon name="ask" size={14} stroke={1.9} />Ask About This Lesson
              </NavLink>
            </div>
          </header>

          {!st.locked ? (
            <>
              {live ? <LiveCard lesson={lesson} player={lesson.player} /> : null}
              {task ? <TaskCard lesson={lesson} player={lesson.player} /> : null}
              {external ? <ExternalCard card={external} /> : null}

              {/* A quiet notice, never a frame (board StateNoMedia): the video or document is not
                  attached yet, so the written version below is the one to read, or there is
                  nothing at all. The way to fix it is shown only to somebody who can. A live
                  session or a task needs no source, so it never gets one. */}
              {missing || (lesson.kind === "reading" && !body) ? (
                <p className="ut-note ut-note-empty">
                  <span>{lesson.kind === "reading" ? "This lesson has not been written yet." : missing}</span>
                  {canConfigure ? (
                    <a href="/console/training">
                      {lesson.kind === "reading" ? "Write It In The Console →" : "Attach It In The Console →"}
                    </a>
                  ) : null}
                </p>
              ) : null}

              {lesson.description && !task ? <p className="ut-les-lead">{plainPreview(lesson.description)}</p> : null}
              {lesson.body_html ? <LessonArticle html={lesson.body_html} /> : null}

              {lesson.attachments?.length > 0 ? (
                <section className="ut-les-attachments">
                  <h2>Attachments</h2>
                  <div className="ut-attach-list">
                    {lesson.attachments.map((a) => <LessonAttachment key={a.id} attachment={a} />)}
                  </div>
                </section>
              ) : null}

              {/* On a phone this bar stays at the bottom of the screen, with the next lesson named
                  above the buttons (board MobileLesson). */}
              <div className="ut-les-actions">
                {opens(next) ? <span className="ut-les-nextline">Next · {next.title}</span> : null}
                {counts ? (
                  <button type="button" aria-pressed={isDone}
                          className={`ut-button ${isDone ? "marked" : "primary"}`}
                          onClick={() => mark(!isDone)}>
                    <Icon name="check" size={16} stroke={2.4} />
                    {isDone ? markedLabel : markLabel}
                  </button>
                ) : null}
                {opens(next) ? (
                  <NavLink className="ut-button secondary" to={`/training/${course.id}/${next.id}`}
                           onClick={() => { if (counts) mark(true); }}>
                    <span className="ut-les-next-long">Next: {next.title}</span>
                    <span className="ut-les-next-short">Next Lesson</span> →
                  </NavLink>
                ) : (
                  <NavLink className="ut-button secondary" to={`/training/${course.id}`}>Back To The Course</NavLink>
                )}
                <span className="ut-les-gap" />
                {opens(prev) ? (
                  <NavLink className="ut-les-prev" to={`/training/${course.id}/${prev.id}`}>← {prev.title}</NavLink>
                ) : null}
              </div>
            </>
          ) : null}
        </div>

        <Outline course={course} lesson={lesson} lessons={lessons} sections={sections}
                 states={states} progress={progress} open={outlineOpen} hereRef={hereRef} />
      </div>
    </div>
  );
}
