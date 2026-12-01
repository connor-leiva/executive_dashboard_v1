/* YOUR FIRST 30 DAYS (board First30).
 *
 * The workspace's onboarding steps (ONBOARDING, or its own list in the payload), each ticked off by
 * the member and saved in their own portal state. The first step left is singled out as "Up next",
 * with the filled button; nothing is singled out until the member's progress has loaded, so the
 * page never says "Up next" about a step they finished last week.
 *
 * Beside it, the courses marked required for onboarding, each linking into the library, and a way
 * to ask when a step is unclear.
 */
import { NavLink } from "react-router-dom";

import { assistantName } from "../appearance.js";
import { onboardingItems } from "../constants.js";
import { Icon } from "../shell/icons.jsx";
import { courseNumber, coverIndex } from "../training.js";
import { Bar, Cover } from "../training/parts.jsx";
import { useAppearance, useGroupLabel, useIntro, useLabel } from "../useAppearance.js";
import { onboardingSteps, onboardingSummary, requiredTraining } from "./home.js";
import "./home.css";

export default function First30({ state, setState, loaded = true, training, trainingLoaded = true, config, me }) {
  const appearance = useAppearance();
  const title = useLabel("onboarding");
  const group = useGroupLabel("onboarding");
  const intro = useIntro("intro.onboarding");
  const library = useLabel("training");
  const items = onboardingItems(config);
  const done = state?.done || {};
  const steps = onboardingSteps(items, done, loaded);
  const summary = onboardingSummary(items, done, loaded);
  const courses = config?.content?.courses || [];
  const required = requiredTraining(courses, training?.done || {});
  const ask = assistantName(appearance, config?.workspace?.name || me?.tenant_name || "");
  const toggle = (key) => setState((s) => ({ ...s, done: { ...(s?.done || {}), [key]: !s?.done?.[key] } }));
  const pct = summary.total ? Math.round((summary.count / summary.total) * 100) : 0;

  return (
    <div className="ut-f30">
      <header className="ut-f30-header">
        <div>
          {group ? <span className="ut-eb">{group}</span> : null}
          <h1>{title}</h1>
          {intro ? <p>{intro}</p> : null}
        </div>
        <div className="ut-f30-progress" aria-busy={loaded ? undefined : "true"}>
          <div>
            <strong>{loaded ? `${summary.count} of ${summary.total} steps` : "–"}</strong>
            <span>{!loaded ? "" : summary.left ? `${summary.left} to go` : "All done"}</span>
          </div>
          <Bar pct={loaded ? pct : 0} />
        </div>
      </header>

      <div className="ut-f30-grid">
        <section className="ut-hm-card ut-f30-steps" aria-label="Steps">
          {steps.map((step) => (
            <div key={step.item.key}
                 className={`ut-f30-step${step.done ? " done" : ""}${step.current ? " current" : ""}`}>
              <span className="ut-f30-dot" aria-hidden="true">
                {step.done ? <Icon name="check" size={16} stroke={3} /> : step.n}
              </span>
              <div className="ut-f30-text">
                {step.item.to
                  ? <NavLink to={step.item.to}>{step.item.title}</NavLink>
                  : <strong>{step.item.title}</strong>}
                <span>{loaded ? step.note : ""}</span>
              </div>
              <button type="button" disabled={!loaded}
                      className={`ut-button ${step.current ? "primary" : "secondary"}`}
                      aria-pressed={step.done}
                      aria-label={`${step.done ? "Undo" : "Mark done"}: ${step.item.title}`}
                      onClick={() => toggle(step.item.key)}>
                {step.done ? "Undo" : "Mark done"}
              </button>
            </div>
          ))}
        </section>

        <aside className="ut-f30-aside">
          <section className="ut-hm-card">
            <span className="ut-eb">Required training</span>
            {required.length ? required.map(({ course, p }) => (
              <NavLink key={course.id} className="ut-f30-course" to={`/training/${course.id}`}>
                <Cover n={coverIndex(courses, course.id)} mark={course.title}
                       number={courseNumber(courses, course.id)} imageUrl={course.cover_url} />
                <span>
                  <strong>{course.title}</strong>
                  <Bar pct={trainingLoaded ? p.pct : 0} />
                  <em>{trainingLoaded ? `${p.complete} of ${p.total} lessons` : `${p.total} lessons`}</em>
                </span>
              </NavLink>
            )) : (
              <span className="ut-hm-mute">
                No course is marked required for onboarding.{" "}
                <NavLink className="ut-hm-link" to="/training">Open the {library.toLowerCase()} →</NavLink>
              </span>
            )}
          </section>
          <section className="ut-hm-card ut-f30-ask">
            <strong>Stuck on a step?</strong>
            <span>Ask a question and get an answer from the team&apos;s own training and SOPs.</span>
            <NavLink className="ut-hm-link" to="/ask">{ask} →</NavLink>
          </section>
        </aside>
      </div>
    </div>
  );
}
