/* HOME (board Home).
 *
 * A greeting, then the workspace's sections in the workspace's order (appearance.home, set from the
 * console's Layout tab): Continue learning, Your first 30 days, My numbers, Sunburst, Needs you
 * today, Win the Day, Quick launch, From Leadership and This Week. A section that is switched off,
 * or that has nothing real to show, is not rendered, so it makes
 * no request. Sunburst's band is opt-in and keeps its own look (spec 5.2): the board shows its
 * place and copy, not its styling.
 *
 * Every figure is the workspace's own: progress from the member's ticks, numbers from Sisu,
 * follow-ups from Follow Up Boss, tools from the launchpad. An empty source says why it is empty.
 */
import { useState } from "react";
import { NavLink } from "react-router-dom";

import { homeSections, navLabel } from "../appearance.js";
import { onboardingItems } from "../constants.js";
import { formatMoney, formatNumber } from "../format.js";
import {
  KindChip, PersonIcon, SyncWarning, TeamGlance, agoLabel, followUpDetail, followUpReason, followUpWhen,
  useFollowUps,
} from "../followups.jsx";
import { ToolMark, portalPath } from "../Launchpad.jsx";
import DealsDrawer from "../numbers-drawer.jsx";
import { numbersGap } from "../numbers-gap.js";
import { Icon } from "../shell/icons.jsx";
import { SunburstBanner } from "../sunburst.jsx";
import { courseNumber, coverIndex } from "../training.js";
import { Bar, Cover } from "../training/parts.jsx";
import { RosterNotice, useLocalNow } from "../ui.jsx";
import SkillNotice from "./SkillNotice.jsx";
import { useAppearance, useIntro } from "../useAppearance.js";
import {
  continueCourse, experiencedCourse, firstName, greeting, homeRows, homeSectionVisible,
  leadershipPosts, onboardingSummary, postDate, quickTools, thisWeek, wtdBlocks, wtdToday,
} from "./home.js";
import "./home.css";

const LEAD_ROWS = 5;

/* A bar in steps: one segment per step or block, filled when it is done. */
function Segments({ done, label }) {
  return (
    <span className="ut-hm-segs" role="img" aria-label={label}
          style={{ gridTemplateColumns: `repeat(${Math.max(done.length, 1)}, minmax(0, 1fr))` }}>
      {done.map((on, i) => <span key={i} className={on ? "on" : ""} />)}
    </span>
  );
}

function ContinueCard({ config, training, loaded, label }) {
  const appearance = useAppearance();
  const courses = config?.content?.courses || [];
  const pick = loaded ? continueCourse(courses, training.done || {}, appearance) : null;
  if (!pick) {
    return (
      <section className="ut-hm-card ut-hm-continue empty" aria-busy={loaded ? undefined : "true"}>
        <div className="ut-hm-body">
          <span className="ut-eb">Continue Learning</span>
          <h2>{!loaded ? "Loading Your Progress…" : courses.length ? "Every Course Is Finished" : "Nothing To Continue Yet"}</h2>
          {loaded ? (
            <NavLink className="ut-hm-link" to="/training">Open The {label} →</NavLink>
          ) : null}
        </div>
      </section>
    );
  }
  const { course, p, next, mode } = pick;
  const to = next ? `/training/${course.id}/${next.id}` : `/training/${course.id}`;
  return (
    <section className="ut-hm-card ut-hm-continue">
      <Cover n={coverIndex(courses, course.id)} mark={course.title} number={courseNumber(courses, course.id)}
             imageUrl={course.cover_url} className="ut-hm-cover" />
      <div className="ut-hm-body">
        <span className="ut-eb">{mode === "resume" ? "Continue Learning" : "Start learning"}</span>
        <h2>{course.title}</h2>
        {next ? <span className="ut-hm-mute">Up next · {next.title}</span> : null}
        <div className="ut-hm-progress">
          <Bar pct={p.pct} />
          <span>{p.complete} of {p.total}</span>
        </div>
        <NavLink className="ut-button primary ut-hm-cta" to={to}>
          {mode === "resume" ? "Resume Lesson" : "Start Course"} <span className="ut-go" aria-hidden="true">→</span>
        </NavLink>
      </div>
    </section>
  );
}

function First30Card({ config, onboarding, loaded, label }) {
  const items = onboardingItems(config);
  const s = onboardingSummary(items, onboarding.done, loaded);
  return (
    <section className="ut-hm-flat ut-hm-first30" aria-busy={loaded ? undefined : "true"}>
      <span className="ut-eb">{label}</span>
      <div className="ut-hm-count">
        <strong>{loaded ? `${s.count} of ${s.total}` : "–"}</strong>
        <span>steps done</span>
      </div>
      <Segments done={loaded ? s.segments : s.segments.map(() => false)} label={`${s.count} of ${s.total} steps done`} />
      {loaded ? (
        <span className="ut-hm-next">
          {s.next ? <>Next: <strong>{s.next.title}</strong></> : "Every step is done."}
        </span>
      ) : null}
      <NavLink className="ut-hm-link" to="/onboarding">Open The Checklist →</NavLink>
    </section>
  );
}

/* MY NUMBERS: the member's own year, or the team's for somebody who may see it and does not sell,
   or one card saying why there are none -- never four cards of zeroes that read as somebody's
   year. The same card reads the same field either way, so `own` and `team` share names. */
function ExperiencedLearn({ config, training, loaded, wtd }) {
  const courses = config?.content?.courses || [];
  const pick = loaded ? experiencedCourse(courses, training.done || {}) : null;
  if (!pick) {
    const { next, done, total } = wtdToday(config, wtd);
    return (
      <section className="ut-hm-card ut-hm-continue empty">
        <div className="ut-hm-body">
          <span className="ut-eb">This week</span>
          <h2>{next ? next.title : total ? "Today Is Won" : "Nothing In Progress"}</h2>
          <span className="ut-hm-mute">
            {next
              ? `${done} of ${total} blocks done today${next.text ? `. ${next.text}` : ""}`
              : loaded ? "No course is in progress, and nothing new is waiting in the library." : "Loading your progress…"}
          </span>
          <NavLink className="ut-button primary ut-hm-cta" to="/wtd">
            Open Today&apos;s Plan <span className="ut-go" aria-hidden="true">→</span>
          </NavLink>
        </div>
      </section>
    );
  }
  const { course, p, next, mode } = pick;
  const to = next ? `/training/${course.id}/${next.id}` : `/training/${course.id}`;
  return (
    <section className="ut-hm-card ut-hm-continue">
      <Cover n={coverIndex(courses, course.id)} mark={course.title} number={courseNumber(courses, course.id)}
             imageUrl={course.cover_url} className="ut-hm-cover" />
      <div className="ut-hm-body">
        <span className="ut-eb">{mode === "resume" ? "Continue Learning" : "New in training"}</span>
        <h2>{course.title}</h2>
        {next ? <span className="ut-hm-mute">{mode === "resume" ? "Up next" : "Start with"} · {next.title}</span> : null}
        <div className="ut-hm-progress">
          <Bar pct={p.pct} />
          <span>{p.complete} of {p.total}</span>
        </div>
        <NavLink className="ut-button primary ut-hm-cta" to={to}>
          {mode === "resume" ? "Resume Lesson" : "Open Course"} <span className="ut-go" aria-hidden="true">→</span>
        </NavLink>
      </div>
    </section>
  );
}

function TodayCard({ config, wtd }) {
  const { done, total, next } = wtdToday(config, wtd);
  return (
    <section className="ut-hm-flat ut-hm-first30">
      <span className="ut-eb">Today</span>
      {next ? (
        <>
          <h2 className="ut-hm-focus">{next.title}</h2>
          {next.text ? <span className="ut-hm-mute">{next.text}</span> : null}
          <span className="ut-hm-next">{done} of {total} blocks done{next.minutes ? ` · ${next.minutes} min` : ""}</span>
        </>
      ) : (
        <span className="ut-hm-next">{total ? "Today is won. Every block is checked." : "Today's plan has no blocks yet."}</span>
      )}
      <NavLink className="ut-hm-link" to="/wtd">Open Today&apos;s Plan →</NavLink>
    </section>
  );
}

function YearSoFar({ numbers, label, onOpen }) {
  const figures = numbers.own || numbers.team;
  return (
    <section className="ut-hm-flat ut-hm-first30">
      <span className="ut-eb">Year to date</span>
      <div className="ut-hm-count">
        <strong>{figures ? formatNumber(figures.closed_units_ytd) : "–"}</strong>
        <span>closed</span>
      </div>
      <span className="ut-hm-next">{figures ? `${formatMoney(figures.gci_ytd)} GCI` : label}</span>
      {figures
        ? <button type="button" className="ut-hm-link" onClick={onOpen}>See The Closed Deals →</button>
        : <NavLink className="ut-hm-link" to="/numbers">Open {label} →</NavLink>}
    </section>
  );
}

function NumbersSection({ numbers, me, canConfigure, label }) {
  const [figure, setFigure] = useState(null);
  const figures = numbers.own || numbers.team;
  const team = !numbers.own && numbers.team ? numbers.team : null;
  if (!figures) {
    const gap = numbersGap(numbers, me, canConfigure);
    return (
      <section className="ut-hm-numbers">
        <div className="ut-hm-head"><h2>{label}</h2></div>
        <div className="ut-hm-gap">
          <strong>{gap.title}</strong>
          <p>{gap.body}</p>
        </div>
      </section>
    );
  }
  const goal = Number(numbers.annual_unit_goal || 0);
  const pace = numbers.pace_percent;
  const closedSub = team
    ? `${formatNumber(team.producing_agents)} ${team.producing_agents === 1 ? "agent" : "agents"} producing`
    : !goal ? "No annual goal set"
      : pace === null || pace === undefined ? `${formatNumber(goal)} for the year`
        : `${pace}% of pace to ${formatNumber(goal)} for the year`;
  const synced = numbers.synced_at ? ` · synced from Sisu ${agoLabel(numbers.synced_at)}` : "";
  return (
    <section className="ut-hm-numbers">
      <div className="ut-hm-head">
        <h2>{team ? "The Team\u2019s Numbers" : label}</h2>
        <span>{team ? "The team, year to date" : "Year to date"}{synced}</span>
      </div>
      <div className="ut-hm-stats">
        <Stat label="Closed units" value={formatNumber(figures.closed_units_ytd)} sub={closedSub}
              onOpen={() => setFigure("closed_units")} />
        <Stat label="Closed volume" value={formatMoney(figures.closed_volume_ytd)} sub="Year to date"
              onOpen={() => setFigure("closed_volume")} />
        <Stat label="GCI" value={formatMoney(figures.gci_ytd)} sub="Closed sales, before splits"
              onOpen={() => setFigure("gci")} />
        <Stat label="Under contract" value={formatNumber(figures.pending_units)}
              sub={`${formatMoney(figures.pending_volume)} pending right now`}
              onOpen={() => setFigure("pending")} />
      </div>
      <DealsDrawer figure={figure} scope={team ? "team" : "own"} onClose={() => setFigure(null)} />
    </section>
  );
}

/* A figure in the strip: no card, a hairline between figures, tabular numerals. Still a button,
   because each one opens the deals behind it. */
function Stat({ label, value, sub, onOpen }) {
  return (
    <button type="button" className="ut-hm-stat" onClick={onOpen}>
      <span>{label}</span>
      <strong>{value}</strong>
      <span>{sub}</span>
    </button>
  );
}

/* One person waiting, opened in Follow Up Boss, where the call is made and logged. */
function Lead({ item }) {
  const name = item.person?.name || "Unnamed Person";
  const what = [followUpDetail(item), followUpWhen(item)].filter(Boolean).join(" · ");
  const body = (
    <>
      <span className="ut-hm-avatar" aria-hidden="true"><PersonIcon size={17} /></span>
      <span className="ut-hm-who"><strong>{name}</strong>{what ? <span>{what}</span> : null}</span>
      <KindChip kind={item.kind} />
    </>
  );
  return item.url
    ? <a className="ut-hm-lead" href={item.url} target="_blank" rel="noreferrer noopener" title="Open in Follow Up Boss">{body}</a>
    : <div className="ut-hm-lead">{body}</div>;
}

function followUpFooter(fu) {
  const conn = fu.data?.connection;
  if (!fu.data) return fu.status === "error" ? "Could not reach Follow Up Boss" : "Checking Follow Up Boss";
  if (conn?.state === "not_connected") return "Follow Up Boss is not connected";
  if (conn?.state === "not_synced") return "Waiting for the first sync";
  if (conn?.sync_failed) return "From Follow Up Boss · the last sync failed";
  return `From Follow Up Boss${conn?.synced_at ? ` · updated ${agoLabel(conn.synced_at)}` : ""}`;
}

function NeedsYouCard({ me, canConfigure, label }) {
  const fu = useFollowUps(null);
  const data = fu.data;
  const conn = data?.connection;
  const queue = data?.own;
  const ready = conn?.state === "ready";
  let body;
  if (!data) {
    body = fu.status === "error"
      ? <p className="ut-hm-empty">Follow-ups could not be loaded. <button type="button" className="ut-link-button" onClick={fu.reload}>Try Again</button></p>
      : <p className="ut-hm-empty">Loading your follow-ups…</p>;
  } else if (ready && queue) {
    body = (
      <>
        <SyncWarning conn={conn} />
        {queue.counts.total ? (
          <div className="ut-hm-leads">
            {queue.items.slice(0, LEAD_ROWS).map((item) => <Lead key={`${item.kind}:${item.person?.id}`} item={item} />)}
          </div>
        ) : <p className="ut-hm-empty">You are caught up: nothing new, overdue or due today in Follow Up Boss.</p>}
      </>
    );
  } else if (ready && data.team) {
    body = (
      <div className="ut-hm-pad-x">
        <SyncWarning conn={conn} />
        <TeamGlance crew={data.team} />
        {data.own_reason ? <p className="ut-fu-note">{`Showing the team. ${followUpReason(data, me, canConfigure)}`}</p> : null}
      </div>
    );
  } else {
    body = <p className="ut-hm-empty">{followUpReason(data, me, canConfigure)}</p>;
  }
  return (
    <section className="ut-hm-card ut-hm-needs">
      <div className="ut-hm-head ut-hm-pad-x">
        <h2>Needs You Today</h2>
        {ready && (queue || data?.team) ? (
          <NavLink className="ut-hm-link" to="/follow-ups">All {label} →</NavLink>
        ) : null}
      </div>
      {body}
      <div className="ut-hm-foot">{followUpFooter(fu)}</div>
    </section>
  );
}

/* WIN THE DAY, TODAY: the member's own blocks, kept apart from the team's week. No card: a rule
   above, the count, a segment per block, then the blocks themselves with what is done ticked. */
function WtdCard({ config, wtd, label }) {
  const { done, total } = wtdToday(config, wtd);
  const { blocks, planned } = wtdBlocks(config, wtd);
  return (
    <section className="ut-hm-flat ut-hm-wtd">
      <div className="ut-hm-head">
        <span className="ut-eb">{label} · Today</span>
        {planned ? <span>{planned} min planned</span> : null}
      </div>
      {total ? (
        <>
          <span className="ut-hm-line"><strong>{done} of {total}</strong> blocks done today</span>
          <Segments done={blocks.map((block) => block.done)} label={`${done} of ${total} blocks done today`} />
          <ul className="ut-hm-blocks">
            {blocks.map((block) => (
              <li key={block.key} className={block.done ? "done" : ""}>
                <span className="ut-hm-tick" aria-hidden="true"><Icon name="check" size={10} stroke={3.4} /></span>
                <span>{block.title}</span>
                {block.minutes ? <span>{block.minutes} min</span> : null}
              </li>
            ))}
          </ul>
        </>
      ) : <span className="ut-hm-mute">Today&apos;s plan has no blocks yet.</span>}
      <NavLink className="ut-hm-link" to="/wtd">Open Today&apos;s Plan →</NavLink>
    </section>
  );
}

function QuickLaunchCard({ config }) {
  const tools = quickTools(config);
  return (
    <section className="ut-hm-flat ut-hm-quick">
      <div className="ut-hm-head">
        <span className="ut-eb">Quick Launch</span>
        <NavLink className="ut-hm-link" to="/tools">All Tools →</NavLink>
      </div>
      {tools.length ? (
        <div className="ut-hm-tools">
          {tools.map((tool) => {
            const inner = (
              <>
                <ToolMark name={tool.name} size={28} square />
                <span className="ut-hm-tool-name">{tool.name}</span>
              </>
            );
            const to = portalPath(tool.url);
            if (!tool.url) return <span key={tool.key} className="ut-hm-tool muted" title="No destination set">{inner}</span>;
            return to
              ? <NavLink key={tool.key} className="ut-hm-tool" to={to}>{inner}</NavLink>
              : <a key={tool.key} className="ut-hm-tool" href={tool.url} target="_blank" rel="noreferrer noopener">{inner}</a>;
          })}
        </div>
      ) : <span className="ut-hm-mute">Tools added in the console under Tool Launchpad appear here.</span>}
    </section>
  );
}

function LeadershipCard({ config }) {
  const posts = leadershipPosts(config);
  if (!posts.length) return null;
  const now = new Date();
  return (
    <section className="ut-hm-card ut-hm-pad ut-hm-posts">
      <h2>From Leadership</h2>
      {posts.map((post) => (
        <article key={post.id} className="ut-hm-post">
          {post.url
            ? <a href={post.url} target="_blank" rel="noreferrer noopener">{post.title}</a>
            : <strong>{post.title}</strong>}
          <p>{post.body}</p>
          <span className="ut-hm-byline">
            <span className="ut-eb">{post.author}</span>
            {postDate(post.posted_on, now) ? <span>{postDate(post.posted_on, now)}</span> : null}
          </span>
        </article>
      ))}
    </section>
  );
}

/* THIS WEEK: the team's events, a column per day. Each recurring event appears once (home.js
   dedupes the copies a session has in more than one course), a day shows three and counts the
   rest, and the calendar has everything. Today's own blocks are in the Win the Day section. */
function ThisWeekCard({ config, calendar }) {
  const week = thisWeek(config, new Date());
  if (!week.total) return null;
  return (
    <section className="ut-hm-card ut-hm-week" aria-labelledby="ut-hm-week-h">
      <div className="ut-hm-head ut-hm-week-head">
        <div>
          <h2 id="ut-hm-week-h">This Week</h2>
          <span>{week.range} · {week.total} team {week.total === 1 ? "event" : "events"}</span>
        </div>
        {calendar ? <NavLink className="ut-hm-link" to="/calendar">See Full Calendar →</NavLink> : null}
      </div>
      <div className="ut-hm-days">
        {week.days.map((day) => (
          <div key={day.key} className={`ut-hm-day${day.today ? " today" : ""}${day.past ? " past" : ""}${day.mobile ? " m" : ""}`}>
            <div className="ut-hm-day-head">
              <span className="ut-eb">{day.label}</span>
              {day.today ? <span className="ut-hm-today">Today</span> : null}
            </div>
            {day.events.map((event) => {
              const inner = (
                <>
                  <span>{event.title}</span>
                  {event.time ? <span>{event.time}</span> : null}
                </>
              );
              return event.href
                ? <NavLink key={event.key} to={event.href} className="ut-hm-event">{inner}</NavLink>
                : <div key={event.key} className="ut-hm-event">{inner}</div>;
            })}
            {!day.count ? <span className="ut-hm-none">No team events</span> : null}
            {day.more ? (
              calendar
                ? <NavLink className="ut-hm-more" to="/calendar">+{day.more} more</NavLink>
                : <span className="ut-hm-more">+{day.more} more</span>
            ) : null}
          </div>
        ))}
      </div>
      <div className="ut-hm-foot ut-hm-week-foot">Showing today and what is next. Earlier days are on the calendar.</div>
    </section>
  );
}

export default function Home({ config, wtd, training, trainingLoaded, onboarding, onboardingLoaded = true, me, canConfigure }) {
  const now = useLocalNow();
  const appearance = useAppearance();
  const intro = useIntro("intro.home");
  const numbers = config.numbers || {};
  const name = firstName(me);
  const label = (id) => navLabel(appearance, id);

  const experienced = config?.viewer?.new_agent === false;
  const learning = experienced && trainingLoaded
    ? experiencedCourse(config?.content?.courses, training.done || {}) : null;
  const [yearDeals, setYearDeals] = useState(null);

  const render = {
    continue: () => (experienced
      ? <ExperiencedLearn config={config} training={training} loaded={trainingLoaded} wtd={wtd} />
      : <ContinueCard config={config} training={training} loaded={trainingLoaded} label={label("training")} />),
    first30: () => (experienced
      ? (learning
        ? <TodayCard config={config} wtd={wtd} />
        : <YearSoFar numbers={numbers} label={label("numbers")} onOpen={() => setYearDeals("closed_units")} />)
      : <First30Card config={config} onboarding={onboarding} loaded={onboardingLoaded} label={label("onboarding")} />),
    numbers: () => <NumbersSection numbers={numbers} me={me} canConfigure={canConfigure} label={label("numbers")} />,
    sunburst: () => <SunburstBanner config={config} me={me} canConfigure={canConfigure} />,
    needs_you: () => <NeedsYouCard me={me} canConfigure={canConfigure} label={label("follow-ups")} />,
    wtd: () => <WtdCard config={config} wtd={wtd} label={label("wtd")} />,
    quick_launch: () => <QuickLaunchCard config={config} />,
    leadership: () => <LeadershipCard config={config} />,
    this_week: () => <ThisWeekCard config={config} calendar={config?.content?.capabilities?.team_calendar !== "None"} />,
  };

  return (
    <div className="ut-hm">
      <header className="ut-hm-header">
        <div>
          <span className="ut-eb">{now.date}</span>
          <h1>{name ? `${greeting(new Date())}, ${name}` : greeting(new Date())}</h1>
          {intro ? <p>{intro}</p> : null}
        </div>
        <div className="ut-hm-actions">
          <NavLink className="ut-button secondary ut-hm-outline" to="/tools">Open My Tools</NavLink>
          <NavLink className="ut-button primary" to="/numbers">{label("numbers")}</NavLink>
        </div>
      </header>

      <SkillNotice tenant={me?.tenant} />
      <RosterNotice config={config} canConfigure={canConfigure} />

      {homeRows(homeSections(appearance).filter((key) => homeSectionVisible(key, config, new Date()))).map((row) => (row.type === "wide" ? (
        <div key={row.key} className="ut-hm-section" data-section={row.key}>{render[row.key]()}</div>
      ) : (
        <div key={row.columns.map((c) => c.keys.join("+")).join("|")} className={`ut-hm-row${row.flat ? " flat" : ""}`}>
          {row.columns.map((column) => (
            <div key={column.keys.join("+")} className={`ut-hm-col ${column.kind}`}>
              {column.keys.map((key) => (
                <div key={key} className="ut-hm-section" data-section={key}>{render[key]()}</div>
              ))}
            </div>
          ))}
        </div>
      )))}
      <DealsDrawer figure={yearDeals} scope={numbers.own ? "own" : "team"} onClose={() => setYearDeals(null)} />
    </div>
  );
}
