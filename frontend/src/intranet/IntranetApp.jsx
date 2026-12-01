import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Navigate, NavLink, Route, Routes, useLocation, useNavigate, useParams, useSearchParams } from "react-router-dom";

import { API_BASE, endViewAs, fileUrl, getBlob, getJSON, hasToken, logout, patchJSON, postJSON, putJSON, uploadFile, wasViewingAs } from "../api.js";
import { applyAppearance, assistantName, homeSections, landingRoute, navLabel } from "./appearance.js";
import { applyPortalPalette } from "./palette.js";
import { search as search_ } from "./search.js";
import Shell from "./shell/Shell.jsx";
import Course from "./training/Course.jsx";
import Lesson from "./training/Lesson.jsx";
import Library from "./training/Library.jsx";
import { displayName, initials } from "./people.js";
import { Meter, Page, Panel, RosterNotice, deniedBy, localDateLine, rosterGap, useLocalNow } from "./ui.jsx";
import { AppearanceContext, useAppearance, useIntro } from "./useAppearance.js";
import { logoFor } from "./vendor-logos.js";
import sunburstLogo from "./assets/sunburst-ondark.png";
import {
  FOLLOW_UP_KINDS,
  NAV_GROUPS,
  SUNBURST_PROMPTS,
  onboardingItems,
} from "./constants.js";
import WinTheDay, { EMPTY_DAY } from "./WinTheDay.jsx";
import WhosWho, { Profile as WhosWhoProfile } from "./WhosWho.jsx";
import Sops, { Procedure } from "./Sops.jsx";
import MySettings from "./MySettings.jsx";

const DEFAULT_CONFIG = {
  calendar: { google_calendar_url: "" },
  marketing_requests: { url: "", label: "Marketing requests" },
  // Mirrors what the API sends. Not available and delivery pending is the honest default for a
  // workspace nobody has configured, and it is what the offline fallback should show too.
  marketing: { available: false, required_fields: [], assigned_role: null, delivery_pending: true },
  links: { tools: {}, fub_lists: {} },
  // The mark only. Type is the workspace's own choice now: `workspace.appearance.type`.
  brand: {
    mark_url: "",
  },
  // The shape the API sends (services/member_numbers, then `_config_out`). NO ZEROES LIVE HERE.
  // This was eleven of them, most under names the server never sends, and every production card
  // read those names -- so every agent saw noughts whatever Sisu held. `own` and `team` stay null
  // until the server supplies them, and a null renders as a reason rather than as somebody's year.
  numbers: {
    connected: false,
    synced_at: null,
    on_roster: false,
    matched: false,
    annual_unit_goal: 0,
    pace_percent: null,
    own: null,
    team: null,
  },
};

// The day, as Win the Day keeps it: blocks done, lists worked, minutes, tallies (WinTheDay.jsx).
const DEFAULT_WTD = EMPTY_DAY;
const DEFAULT_PROGRESS = { done: {} };
// Reads of a member's saved state, before giving up for this page load. Nothing is saved meanwhile.
const STATE_READ_RETRIES = 3;


function todayKey() {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

function timezone() {
  return Intl.DateTimeFormat().resolvedOptions().timeZone || "local";
}

function isPlainObject(value) {
  return value && typeof value === "object" && !Array.isArray(value);
}

function mergeDeep(base, incoming) {
  if (!isPlainObject(base)) return incoming ?? base;
  const source = isPlainObject(incoming) ? incoming : {};
  const out = { ...base, ...source };
  for (const key of Object.keys(base)) {
    if (isPlainObject(base[key])) out[key] = mergeDeep(base[key], source[key]);
  }
  return out;
}

function formatNumber(value) {
  return Number(value || 0).toLocaleString("en-US");
}

function formatMoney(value) {
  const n = Number(value || 0);
  if (Math.abs(n) >= 1000000) return `$${(n / 1000000).toFixed(1)}M`;
  if (Math.abs(n) >= 1000) return `$${(n / 1000).toFixed(1)}k`;
  return `$${formatNumber(n)}`;
}



function useBootstrap() {
  const [status, setStatus] = useState("loading");
  const [me, setMe] = useState(null);
  const [config, setConfig] = useState(DEFAULT_CONFIG);
  const [error, setError] = useState("");

  const refresh = useCallback(async () => {
    if (!API_BASE) {
      setMe({
        // Offline preview only, and named as what it is rather than as a person.
        name: "Preview User",
        email: "",
        role: "admin",
        tenant_name: "Your workspace",
        apps: [
          { id: "dashboard", name: "Dashboard", href: "/" },
          { id: "intranet", name: "Intranet", href: "/intranet/" },
        ],
      });
      setConfig(DEFAULT_CONFIG);
      setStatus("ready");
      return;
    }
    if (!hasToken()) {
      setStatus("login");
      return;
    }
    setStatus("loading");
    setError("");
    try {
      const [user, intranet] = await Promise.all([getJSON("/me"), getJSON("/intranet/config")]);
      setMe(user);
      setConfig(mergeDeep(DEFAULT_CONFIG, intranet.config || {}));
      // Applied here rather than in a component so it happens once, at the same moment as the
      // rest of the workspace's identity. A palette that arrives later repaints the whole shell
      // in front of the reader.
      applyPortalPalette(intranet.config?.workspace?.palette);
      // Type and shape (spec 5.1), at the same moment and for the same reason.
      applyAppearance(intranet.config?.workspace?.appearance);
      // The workspace's own name, as the console's Wording tab sets it.
      document.title = intranet.config?.workspace?.name || user.tenant_name || user.tenant || "Intranet";
      setStatus("ready");
    } catch (err) {
      // A view that has ended (or was opened after its session closed) is not a sign-in problem.
      if (err.status === 401) setStatus(wasViewingAs() ? "view-ended" : "login");
      else if (err.status === 403) setStatus("disabled");
      else {
        setStatus("error");
        setError(err.detail || err.message || "Could not load intranet.");
      }
    }
  }, []);

  useEffect(() => { refresh(); }, [refresh]);

  /* AN EXPIRED SESSION ENDS THE PORTAL, NOT JUST THE REQUEST THAT NOTICED.
     The bootstrap above sends a 401 to the sign-in screen, but only on load. A tab left open past
     the 12-hour session kept rendering its first payload while every new request failed, and each
     screen explained the failure its own way -- Ask told an owner their role had no access.
     api.js announces any 401 once; this is the one place that acts on it. Both storages are
     cleared, so the next load does not pick the dead token back up. */
  useEffect(() => {
    function onExpired() {
      // A support view ends with its session. It is not this browser's own sign-in, so ending
      // it must not clear that one -- and "sign in" is not what the operator needs to hear.
      if (wasViewingAs()) {
        endViewAs();
        setStatus("view-ended");
        return;
      }
      logout();
      setStatus("login");
    }
    window.addEventListener("cc:session-expired", onExpired);
    return () => window.removeEventListener("cc:session-expired", onExpired);
  }, []);

  const saveConfig = useCallback(async (patch) => {
    if (!API_BASE) {
      setConfig((prev) => mergeDeep(prev, patch));
      return;
    }
    const next = await patchJSON("/intranet/config", patch);
    setConfig(mergeDeep(DEFAULT_CONFIG, next.config || {}));
    applyPortalPalette(next.config?.workspace?.palette);
    applyAppearance(next.config?.workspace?.appearance);
  }, []);

  return {
    status,
    me,
    config,
    error,
    canConfigure: me?.role === "owner" || me?.role === "admin",
    refresh,
    saveConfig,
  };
}

/* One per-member state blob (training ticks, onboarding, Win the Day), read once and then saved
 * on change.
 *
 * NOTHING IS SAVED UNTIL IT HAS BEEN READ. A failed read used to count as loaded: the empty
 * starting value then went straight back to the server, over the member's real progress, and
 * every course card read "Not started" from then on. A failed read now retries and saves nothing.
 *
 * A TAB THAT COMES BACK READS AGAIN. Progress made in another tab used to stay invisible in a
 * tab opened earlier, so the library could say "Not started" beside a course page reading
 * "23/53". Skipped while a save from this tab is still on its way, so it cannot undo a tick.
 *
 * The third value is whether a read has ever succeeded, so a screen can show nothing rather than
 * "Not started" while the member's progress is still on its way. */
function useScopedState(scope, stateKey, initial, ready) {
  const [value, setValue] = useState(initial);
  // `loaded` gates saving and resets on every read; `seen` is for display and stays true.
  const [loaded, setLoaded] = useState(false);
  const [seen, setSeen] = useState(false);
  const [reads, setReads] = useState(0);
  const saving = useRef(false);

  useEffect(() => {
    if (!ready) return undefined;
    let alive = true;
    let retry;
    setLoaded(false);
    if (!API_BASE) {
      try {
        const raw = window.localStorage.getItem(`intranet:${scope}:${stateKey}`);
        if (raw) setValue(mergeDeep(initial, JSON.parse(raw)));
        else setValue(initial);
      } catch {
        setValue(initial);
      }
      setLoaded(true);
      setSeen(true);
      return undefined;
    }
    const attempt = (n) => {
      getJSON(`/intranet/state/${scope}?state_key=${encodeURIComponent(stateKey)}`)
        .then((res) => {
          if (!alive) return;
          setValue(mergeDeep(initial, res.value || {}));
          setLoaded(true);
          setSeen(true);
        })
        .catch(() => {
          if (alive && n < STATE_READ_RETRIES) {
            retry = window.setTimeout(() => attempt(n + 1), 1000 * 2 ** n);
          }
        });
    };
    attempt(0);
    return () => { alive = false; window.clearTimeout(retry); };
  }, [scope, stateKey, ready, reads]);

  useEffect(() => {
    if (!ready || !API_BASE) return undefined;
    const again = () => {
      if (document.visibilityState === "visible" && !saving.current) setReads((n) => n + 1);
    };
    document.addEventListener("visibilitychange", again);
    return () => document.removeEventListener("visibilitychange", again);
  }, [ready]);

  useEffect(() => {
    if (!ready || !loaded) return undefined;
    saving.current = true;
    const t = window.setTimeout(() => {
      if (!API_BASE) {
        try { window.localStorage.setItem(`intranet:${scope}:${stateKey}`, JSON.stringify(value)); } catch { /* storage optional */ }
        saving.current = false;
        return;
      }
      putJSON(`/intranet/state/${scope}`, { state_key: stateKey, timezone: timezone(), value })
        .catch(() => {})
        .finally(() => { saving.current = false; });
    }, 350);
    return () => window.clearTimeout(t);
  }, [scope, stateKey, value, ready, loaded]);

  return [value, setValue, seen];
}

function AccessState({ title, message, action }) {
  return (
    <div className="ut-access">
      <div className="ut-access-logo">Intranet</div>
      <h1>{title}</h1>
      <p>{message}</p>
      {action}
    </div>
  );
}


function Empty({ title, children }) {
  return (
    <div className="ut-empty">
      <strong>{title}</strong>
      {children && <p>{children}</p>}
    </div>
  );
}

function SourcePill({ children = "SISU" }) {
  return <span className="ut-source-pill">{children}</span>;
}

function StatCard({ label, value, sub, note, source = "SISU" }) {
  return (
    <article className="ut-stat-card">
      <div className="ut-stat-top">
        <span>{label}</span>
        <SourcePill>{source}</SourcePill>
      </div>
      <strong>{value}</strong>
      {sub && <p>{sub}</p>}
      <div className="ut-stat-line" />
      <small>{note}</small>
    </article>
  );
}


/* HOME'S SECTIONS ARE THE WORKSPACE'S, in its order (spec 5.2 and the console's Layout tab).
   A section that is switched off is not rendered, so it makes no request: Needs you today does not
   ask Follow Up Boss for anything on a Home that hides it. Sunburst's band is opt-in, shown only on
   a Home that switched it on; nothing here names a workspace. Phase 6 redesigns these sections;
   this is their order and their switches. */
const WIDE_SECTIONS = new Set(["numbers", "sunburst"]);

function Home({ config, wtd, training, trainingLoaded, onboarding, me, canConfigure }) {
  const now = useLocalNow();
  const appearance = useAppearance();
  const intro = useIntro("intro.home");
  const numbers = config.numbers || DEFAULT_CONFIG.numbers;
  // The day's blocks from the workspace's own playbook. It counted fifteen compiled-in
  // checkboxes, so "0/15 Win the Day" read the same in every workspace whatever it ran.
  const wtdBlocks = config.content?.wtd?.run?.blocks || [];
  const totalTasks = wtdBlocks.length;
  const doneToday = wtdBlocks.filter((b) => wtd.blocks?.[b.key]).length;
  // From the workspace's published courses, not a constant, and keyed on lesson id -- the same
  // key the Training page ticks. Counting a hardcoded list meant this progress bar described one
  // customer's curriculum to every other customer.
  const lessons = ((config.content && config.content.courses) || [])
    .flatMap((c) => (c.lessons || []).filter((l) => l.counts_progress !== false));
  const lessonsDone = lessons.filter((l) => training.done?.[l.id]).length;
  const onboardList = onboardingItems(config);
  const onboardDone = onboardList.filter((item) => onboarding.done?.[item.key]).length;

  const render = {
    numbers: () => (
      <div className="ut-home-stack">
        <ProductionCards numbers={numbers} me={me} canConfigure={canConfigure} />
        <GoalSnapshot numbers={numbers} />
      </div>
    ),
    // The panel tells the truth about what it knows -- an agent we could not match to Sisu is
    // told so rather than shown zeroes.
    sunburst: () => <SunburstBanner config={config} me={me} canConfigure={canConfigure} />,
    needs_you: () => <NeedsYouToday me={me} canConfigure={canConfigure} />,
    quick_launch: () => <QuickLaunch config={config} />,
    continue: () => (
      <ProgressPanel label={navLabel(appearance, "training")} done={trainingLoaded ? lessonsDone : 0}
                     total={lessons.length} pending={!trainingLoaded} />
    ),
    first30: () => (
      <ProgressPanel label={navLabel(appearance, "onboarding")} done={onboardDone} total={onboardList.length} />
    ),
    wtd: () => (
      <ProgressPanel label={navLabel(appearance, "wtd")} done={doneToday} total={totalTasks}
                     secondary="Today's blocks" />
    ),
  };

  // Wide sections take the row; the others pair up two to a row, in order.
  const rows = [];
  let pair = [];
  homeSections(appearance).forEach((key) => {
    if (WIDE_SECTIONS.has(key)) {
      if (pair.length) rows.push(pair);
      pair = [];
      rows.push([key]);
    } else {
      pair.push(key);
      if (pair.length === 2) {
        rows.push(pair);
        pair = [];
      }
    }
  });
  if (pair.length) rows.push(pair);

  return (
    <div className="ut-home">
      <section className="ut-hero">
        <div>
          <h1>{now.date}</h1>
          {intro ? <p>{intro}</p> : null}
        </div>
        <div className="ut-hero-actions">
          <NavLink className="ut-button light" to="/tools">Open my tools</NavLink>
          <NavLink className="ut-button primary" to="/numbers">{navLabel(appearance, "numbers")}</NavLink>
        </div>
      </section>

      <RosterNotice config={config} canConfigure={canConfigure} />

      {rows.map((row) => (
        WIDE_SECTIONS.has(row[0])
          ? <div key={row[0]} className="ut-home-section" data-section={row[0]}>{render[row[0]]()}</div>
          : (
            <section key={row.join("+")} className="ut-lower-grid">
              {row.map((key) => (
                <div key={key} className="ut-home-section" data-section={key}>{render[key]()}</div>
              ))}
            </section>
          )
      ))}
    </div>
  );
}

/* WHY THERE ARE NO FIGURES OF YOUR OWN, in words somebody can act on. Four different empties, and
   only the last is about the person reading: a workspace with no Sisu connection, a connection that
   has not synced yet, an account with no roster entry, and a member who matched no agent. They were
   one sentence -- "an admin can set your Sisu address on the roster" -- which sent an owner whose
   workspace had no Sisu at all off to fix an email address. `short` finishes a sentence in the
   Sunburst band, where there is room for one. */
function numbersGap(numbers, me, canConfigure) {
  if (!numbers.connected) {
    return {
      kind: "not_connected",
      title: "Sisu is not connected",
      body: canConfigure
        ? "This workspace has no Sisu connection yet. Connect Sisu in the Axcion dashboard under Settings, Integrations, and production appears here after its first sync."
        : "This workspace has not connected Sisu yet. Your numbers appear here once an admin connects it.",
      short: "this workspace has not connected Sisu yet.",
    };
  }
  if (!numbers.synced_at) {
    return {
      kind: "not_synced",
      title: "Waiting for the first sync",
      body: "Sisu is connected, but no sync has finished yet. Production appears here after the first one does.",
      short: "Sisu's first sync has not finished yet.",
    };
  }
  if (!numbers.on_roster) {
    return {
      kind: "not_on_roster",
      title: "You are not on the roster",
      body: "Your own numbers come from the Sisu agent matched to your roster entry, and this account does not have one. Add yourself under People & roster in the console.",
      short: "this account is not on the workspace roster yet.",
    };
  }
  return {
    kind: "unmatched",
    title: "No matching Sisu agent",
    body: `We could not match ${me?.email || "your account"} to an agent in Sisu. An admin can set your Sisu address on the roster.`,
    short: "we have not matched your account to a Sisu agent yet.",
  };
}

/* The four production cards. The viewer's own figures when they have any; the team's for somebody
   who may see the team but does not sell -- an owner, usually; otherwise one panel saying why,
   rather than four cards of zeroes that read as somebody's year. */
function ProductionCards({ numbers, me, canConfigure }) {
  if (numbers.own) return <FigureCards figures={numbers.own} numbers={numbers} />;
  if (numbers.team) return <FigureCards figures={numbers.team} numbers={numbers} team={numbers.team} />;
  const gap = numbersGap(numbers, me, canConfigure);
  return (
    <Panel title={gap.title}>
      <p className="ut-note">{gap.body}</p>
    </Panel>
  );
}

/* One set of figures as four cards, a member's or the team's. The same card reads the same field
   either way, which is why `own` and `team` carry the same names. */
function FigureCards({ figures, numbers, team = null }) {
  const scope = team ? "Team " : "";
  const pace = numbers.pace_percent;
  const closedNote = team
    ? `${formatNumber(team.producing_agents)} ${team.producing_agents === 1 ? "agent" : "agents"} producing`
    : pace === null || pace === undefined
      ? "No annual goal set"
      : `${pace}% of pace to a ${formatNumber(numbers.annual_unit_goal)}-unit goal`;
  return (
    <section className="ut-stat-grid">
      <StatCard
        label={`${scope}Units Closed YTD`}
        value={formatNumber(figures.closed_units_ytd)}
        sub={`${formatMoney(figures.closed_volume_ytd)} in volume`}
        note={closedNote}
      />
      <StatCard
        label={`${scope}Pending`}
        value={formatNumber(figures.pending_units)}
        sub={`${formatMoney(figures.pending_volume)} in volume`}
        note={`Contracts from the last ${numbers.pending_window_days} days`}
      />
      <StatCard
        label={`${scope}Appointments Held`}
        value={formatNumber(figures.appointments_held_mtd)}
        sub="Month to date"
        note={`${formatNumber(figures.appointments_held)} in the last ${numbers.window_days} days`}
      />
      <StatCard
        label={`${scope}GCI YTD`}
        value={formatMoney(figures.gci_ytd)}
        sub="Gross commission income"
        note="Closed sales, before splits"
      />
    </section>
  );
}

/* The member's goal, with the team's year beside it for somebody allowed to see the team. Only for
   a member with figures of their own -- a goal meter for somebody who does not sell is a bar that
   never moves. The year is the server's `as_of`: this read "2026 goal" as a literal. */
function GoalSnapshot({ numbers }) {
  const own = numbers.own;
  if (!own) return null;
  const team = numbers.team;
  const goal = Number(numbers.annual_unit_goal || 0);
  const closed = Number(own.closed_units_ytd || 0);
  const pending = Number(own.pending_units || 0);
  const remaining = Math.max(0, goal - closed - pending);
  const year = (numbers.as_of || "").slice(0, 4);

  return (
    <section className={`ut-goal-card${team ? "" : " single"}`}>
      <div className="ut-goal-main">
        <div className="ut-goal-head">
          <strong>{goal ? `${year} goal · ${formatNumber(goal)} units` : `${year} · no unit goal set`}</strong>
          <span>
            {formatNumber(closed)} closed &middot; {formatNumber(pending)} pending
            {goal ? <> &middot; {formatNumber(remaining)} to go</> : null}
          </span>
        </div>
        {goal ? (
          <>
            <div className="ut-goal-meter" aria-label="Goal progress">
              <span className="closed" style={{ width: `${Math.min(100, (closed / goal) * 100)}%` }} />
              <span className="pending" style={{ width: `${Math.min(100, (pending / goal) * 100)}%` }} />
            </div>
            <div className="ut-goal-legend">
              <span><i className="closed" />Closed</span>
              <span><i className="pending" />Pending</span>
            </div>
          </>
        ) : null}
      </div>
      {team ? (
        <div className="ut-team-ytd">
          <span>Team, Year To Date</span>
          <div>
            <strong>{formatNumber(team.closed_units_ytd)}</strong>
            <em>units</em>
          </div>
          <div>
            <strong>{formatMoney(team.closed_volume_ytd)}</strong>
            <em>volume</em>
          </div>
          <div>
            <strong>{formatNumber(team.producing_agents)}</strong>
            <em>agents producing</em>
          </div>
        </div>
      ) : null}
    </section>
  );
}


function SunburstBanner({ config, me, canConfigure }) {
  const numbers = config?.numbers || DEFAULT_CONFIG.numbers;
  const own = numbers.own;
  const { url, copied, open } = useSunburst(config);
  // WAS "Last week: 0 appointments set, 0 held, 0 under contract" -- three literal zeroes and an
  // instruction to configure sources, shown to everybody forever. It is their actual week now,
  // and somebody with no figures is told which reason it is instead of shown a row of noughts.
  const line = own
    ? `Last week: ${own.appointments_set} appointments set, ${own.appointments_held} held, `
      + `${own.new_contracts} under contract. Sunburst walks you through what worked, what `
      + "slipped, and what this week needs to look like."
    : `Sunburst reads your Sisu activity, and ${numbersGap(numbers, me, canConfigure).short}`;
  return (
    <section className="ut-sunburst">
      <div className="ut-sunburst-copy">
        {/* Lockup and eyebrow share a row -- the eyebrow sits BESIDE the mark, not under it. */}
        <div className="ut-sunburst-lockup">
          <img className="ut-sb-logo" src={sunburstLogo} alt="Sunburst" />
          <span className="ut-sunburst-kicker">Your AI business partner, inside Sisu</span>
        </div>
        <h2>Your weekly check-in is ready</h2>
        <p>{line}</p>
        <div className="ut-sunburst-actions">
          {/* Opens the conversation, not the tab that has a button that opens it. Where there is
              no conversation -- somebody who is not on the roster -- the tab is where the reason
              is written, so it stays a link to there. */}
          {url
            ? <button type="button" className="sun-solid" onClick={() => open("")}>Start my check-in</button>
            : <NavLink className="sun-solid" to="/sunburst">Start my check-in</NavLink>}
          <NavLink className="sun-outline" to="/sunburst">All prompts</NavLink>
        </div>
      </div>
      <div className="ut-sunburst-prompts">
        {SUNBURST_PROMPTS.map((p) => (url ? (
          <button type="button" className="sun-prompt" key={p.kind} onClick={() => open(p.prompt)}>
            {p.title}
            {/* The one place the magenta appears on this band, besides a hover border. */}
            <span>{copied === p.prompt ? "Copied" : "\u2192"}</span>
          </button>
        ) : (
          <NavLink className="sun-prompt" key={p.kind} to="/sunburst">
            {p.title}
            <span>{"\u2192"}</span>
          </NavLink>
        )))}
      </div>
    </section>
  );
}

/* ── Needs You Today and the Follow-ups page ────────────────────────────────────────────────
 *
 * WAS THREE ROWS COMPILED INTO THE PORTAL -- "New lead follow-up · Follow Up Boss · Source not
 * connected" -- under a kicker that compared the payload's "Connected" to "connected" and so said
 * "No CRM connected" whatever the workspace had done. Both read GET /intranet/follow-ups now: the
 * server applies the rules (services/follow_ups) and the permissions, and says which of six empties
 * this is, so nothing here decides who may see what.
 *
 * A ROW OPENS THE PERSON IN FOLLOW UP BOSS. The call happens there, where it is logged and where
 * "contacted" flips; a tel: link from here would dial around the CRM.
 */
const KIND_BY_KEY = Object.fromEntries(FOLLOW_UP_KINDS.map((k) => [k.key, k]));
const HOME_ROWS = 6;
// Re-read while the page is open. The server refreshes from FUB every few minutes, so asking
// more often than that would only re-read the same rows.
const FOLLOW_UP_POLL_MS = 5 * 60 * 1000;

// The offline preview has no server to ask. It shows the not-connected state, never invented
// leads -- check-no-mock-data.sh holds the portal to that.
const OFFLINE_FOLLOW_UPS = {
  connection: { state: "not_connected", synced_at: null, sync_failed: false, error: null },
  rules: null, own: null, own_reason: null, team: null, viewing: null,
};

function useFollowUps(agent) {
  const [state, setState] = useState({ status: "loading", data: null, error: null });
  const [tick, setTick] = useState(0);
  useEffect(() => {
    if (!API_BASE) {
      setState({ status: "ready", data: OFFLINE_FOLLOW_UPS, error: null });
      return undefined;
    }
    let alive = true;
    setState((s) => ({ ...s, status: s.data ? "refreshing" : "loading" }));
    const query = agent ? `?agent=${encodeURIComponent(agent)}` : "";
    getJSON(`/intranet/follow-ups${query}`)
      .then((data) => { if (alive) setState({ status: "ready", data, error: null }); })
      .catch((error) => { if (alive) setState((s) => ({ status: "error", data: s.data, error })); });
    return () => { alive = false; };
  }, [agent, tick]);
  useEffect(() => {
    const id = setInterval(() => setTick((t) => t + 1), FOLLOW_UP_POLL_MS);
    return () => clearInterval(id);
  }, []);
  return { ...state, reload: () => setTick((t) => t + 1) };
}

function clockLabel(iso) {
  if (!iso) return "";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "";
  const today = new Date();
  const time = d.toLocaleTimeString(undefined, { hour: "numeric", minute: "2-digit" });
  if (d.toDateString() === today.toDateString()) return time;
  return `${d.toLocaleDateString(undefined, { month: "short", day: "numeric" })}, ${time}`;
}

function agoLabel(iso) {
  if (!iso) return "";
  const minutes = Math.max(0, Math.round((Date.now() - new Date(iso).getTime()) / 60000));
  if (minutes < 60) return `${Math.max(minutes, 1)}m ago`;
  const hours = Math.round(minutes / 60);
  if (hours < 24) return `${hours}h ago`;
  return `${Math.round(hours / 24)}d ago`;
}

/* The task's day against the VIEWER's calendar, as every date in this portal is. */
function dueLabel(task) {
  if (!task) return "";
  if (task.due_at) {
    const at = new Date(task.due_at);
    const sameDay = at.toDateString() === new Date().toDateString();
    if (sameDay) return at.toLocaleTimeString(undefined, { hour: "numeric", minute: "2-digit" });
  }
  const [y, m, d] = String(task.due_on || "").split("-").map(Number);
  if (!y) return "";
  const due = new Date(y, m - 1, d);
  const today = new Date();
  today.setHours(0, 0, 0, 0);
  const days = Math.round((today - due) / 86400000);
  if (days === 0) return "Today";
  if (days === 1) return "Due yesterday";
  if (days > 1 && days < 7) return `Due ${days} days ago`;
  return `Due ${due.toLocaleDateString(undefined, { month: "short", day: "numeric" })}`;
}

function quietLabel(iso) {
  if (!iso) return "";
  const days = Math.round((Date.now() - new Date(iso).getTime()) / 86400000);
  return `${days} days quiet`;
}

function followUpWhen(item) {
  if (item.kind === "new_lead") return agoLabel(item.at);
  if (item.kind === "going_cold") return quietLabel(item.at);
  return dueLabel(item.task);
}

/* When a task is due, as the end of "Call due ...": "today", "at 2:00 PM", "yesterday". */
function duePhrase(task) {
  const label = dueLabel(task);
  if (label.startsWith("Due ")) return label.slice(4);
  if (label === "Today") return "today";
  return label ? `at ${label}` : "";
}

function followUpDetail(item) {
  const person = item.person || {};
  const task = item.task;
  const taskText = task ? (task.name || task.type || "Task") : "";
  if (item.kind === "new_lead") {
    const bits = [person.origin, person.stage].filter(Boolean);
    if (task) bits.push(`${task.type || "Task"} due ${duePhrase(task)}`);
    return bits.join(" · ");
  }
  if (item.kind === "going_cold") return person.stage || "";
  return [task && task.type && task.name && task.type !== task.name ? `${task.type}: ${task.name}` : taskText,
          person.stage].filter(Boolean).join(" · ");
}

// The other reasons a person is on the list, as the end of "also ...". A new lead's due task is
// already in its detail line, so it is not said twice.
const ALSO_PHRASE = { new_lead: "a new lead", overdue: "an overdue task",
                      due_today: "a task due today", going_cold: "going cold" };

function FollowUpRow({ item }) {
  const kind = KIND_BY_KEY[item.kind] || { label: item.kind };
  const also = (item.also || [])
    .filter((k) => !(item.kind === "new_lead" && item.task && (k === "overdue" || k === "due_today")))
    .map((k) => ALSO_PHRASE[k] || k);
  const body = (
    <>
      <span className={`ut-fu-kind ${item.kind}`}>{kind.label}</span>
      <div className="ut-fu-main">
        <strong>{item.person?.name || "Unnamed person"}</strong>
        <span>
          {followUpDetail(item)}
          {also.length ? <em className="ut-fu-also">{` · also ${also.join(", ")}`}</em> : null}
        </span>
      </div>
      <em className="ut-fu-when">{followUpWhen(item)}</em>
    </>
  );
  return item.url ? (
    <a className="ut-fu-row" href={item.url} target="_blank" rel="noreferrer noopener"
       title="Open in Follow Up Boss">{body}</a>
  ) : (
    <div className="ut-fu-row">{body}</div>
  );
}

function FollowUpChips({ counts, rules }) {
  const kinds = FOLLOW_UP_KINDS.filter((k) => k.key !== "going_cold"
    || (rules && rules.cold_enabled) || counts?.going_cold);
  return (
    <div className="ut-fu-chips">
      {kinds.map((k) => (
        <span key={k.key} className={`ut-fu-chip ${k.key} ${counts?.[k.key] ? "" : "zero"}`}>
          <strong>{counts?.[k.key] || 0}</strong> {k.chip}
        </span>
      ))}
    </div>
  );
}

/* Six different empties, each with its own sentence -- only "caught up" is good news, and each of
   the others needs somebody different to act. */
function followUpReason(data, me, canConfigure) {
  const conn = data?.connection || {};
  if (conn.state === "not_connected") {
    return canConfigure
      ? "This workspace has not connected Follow Up Boss. Connect it in the Axcion dashboard under Settings, Integrations, and the leads waiting on your team appear here after the first sync."
      : "This workspace has not connected Follow Up Boss yet. Your follow-ups appear here once an admin connects it.";
  }
  if (conn.state === "not_synced") {
    return "Follow Up Boss is connected, and the first sync has not finished yet. Your follow-ups appear here when it does.";
  }
  if (data?.own_reason === "not_on_roster") {
    return canConfigure
      ? "Your follow-ups come from the Follow Up Boss user linked to your roster entry, and this account does not have one. Add yourself under People & roster in the console."
      : "Your follow-ups come from the Follow Up Boss user linked to your roster entry, and this account does not have one yet. An admin can add you.";
  }
  if (data?.own_reason === "unmatched") {
    return canConfigure
      ? `We could not match ${me?.email || "your account"} to a Follow Up Boss user. Link one in the console under People & roster.`
      : `We could not match ${me?.email || "your account"} to a Follow Up Boss user. An admin can link yours in the console.`;
  }
  if (data?.own_reason === "denied") {
    return "Your role does not include Win the Day, which is where follow-ups live.";
  }
  return "";
}

function SyncWarning({ conn }) {
  if (!conn?.sync_failed) return null;
  return (
    <p className="ut-fu-warning">
      {`The last Follow Up Boss sync failed${conn.error ? `: ${conn.error}` : ""}. `}
      {conn.synced_at ? `Showing what it had at ${clockLabel(conn.synced_at)}.` : ""}
    </p>
  );
}

function followUpKicker(fu) {
  const conn = fu.data?.connection;
  if (!fu.data) return fu.status === "error" ? "Could not load" : "Checking Follow Up Boss";
  if (conn?.state === "not_connected") return "No CRM connected";
  if (conn?.state === "not_synced") return "Waiting for the first sync";
  if (conn?.sync_failed) return "Follow Up Boss · last sync failed";
  return `From Follow Up Boss · ${clockLabel(conn?.synced_at)}`;
}

function TeamGlance({ crew, limit = 4 }) {
  if (!crew) return null;
  const rows = crew.by_agent.filter((r) => r.total).slice(0, limit);
  return (
    <div className="ut-fu-team">
      <FollowUpChips counts={crew.counts} />
      {crew.unassigned_new_leads ? (
        <NavLink className="ut-fu-agent unassigned" to="/follow-ups?agent=unassigned">
          <strong>Unassigned new leads</strong>
          <span>{crew.unassigned_new_leads}</span>
        </NavLink>
      ) : null}
      {rows.map((r) => (
        <NavLink className="ut-fu-agent" key={r.agent_id} to={`/follow-ups?agent=${r.agent_id}`}>
          <strong>{r.name}</strong>
          <span>{teamLine(r)}</span>
        </NavLink>
      ))}
      {!rows.length && !crew.unassigned_new_leads
        ? <p className="ut-empty">Nobody on the team has anything waiting in Follow Up Boss.</p>
        : null}
    </div>
  );
}

function teamLine(r) {
  return [r.new_lead ? `${r.new_lead} new` : "", r.overdue ? `${r.overdue} overdue` : "",
          r.due_today ? `${r.due_today} today` : "", r.going_cold ? `${r.going_cold} cold` : ""]
    .filter(Boolean).join(" · ");
}

function NeedsYouToday({ me, canConfigure }) {
  const fu = useFollowUps(null);
  const data = fu.data;
  const conn = data?.connection;
  const queue = data?.own;
  const ready = conn?.state === "ready";
  let body;
  if (!data) {
    body = fu.status === "error"
      ? (
        <p className="ut-empty">
          Follow-ups could not be loaded. <button type="button" className="ut-link-button" onClick={fu.reload}>Try again</button>
        </p>
      )
      : <p className="ut-empty">Loading your follow-ups…</p>;
  } else if (ready && queue) {
    const items = queue.items.slice(0, HOME_ROWS);
    body = (
      <>
        <SyncWarning conn={conn} />
        <FollowUpChips counts={queue.counts} rules={data.rules} />
        {queue.counts.total ? (
          <div className="ut-fu-list">
            {items.map((item) => <FollowUpRow key={`${item.kind}:${item.person?.id}`} item={item} />)}
          </div>
        ) : (
          <p className="ut-empty">You are caught up: nothing new, overdue or due today in Follow Up Boss.</p>
        )}
        {queue.counts.total > items.length ? (
          <NavLink className="ut-fu-more" to="/follow-ups">{`See all ${queue.counts.total} ->`}</NavLink>
        ) : null}
      </>
    );
  } else if (ready && data.team) {
    body = (
      <>
        <SyncWarning conn={conn} />
        <TeamGlance crew={data.team} />
        {data.own_reason ? <p className="ut-fu-note">{`Showing the team. ${followUpReason(data, me, canConfigure)}`}</p> : null}
      </>
    );
  } else {
    body = <p className="ut-empty">{followUpReason(data, me, canConfigure)}</p>;
  }
  return (
    <Panel title="Needs you today" kicker={followUpKicker(fu)}
           action={ready && (queue || data?.team) ? <NavLink to="/follow-ups">Open {"->"}</NavLink> : null}>
      {body}
    </Panel>
  );
}

function FollowUpGroups({ queue, rules }) {
  if (!queue) return null;
  if (!queue.counts.total) {
    return <p className="ut-empty">Caught up: nothing new, overdue or due today in Follow Up Boss.</p>;
  }
  return (
    <>
      {FOLLOW_UP_KINDS.map((k) => {
        const items = queue.items.filter((i) => i.kind === k.key);
        if (!items.length) return null;
        return (
          <Panel key={k.key} title={k.plural} kicker={`${items.length}${queue.truncated ? "+" : ""}`}>
            <div className="ut-fu-list">
              {items.map((item) => <FollowUpRow key={`${item.kind}:${item.person?.id}`} item={item} />)}
            </div>
          </Panel>
        );
      })}
      {queue.truncated ? <p className="ut-fu-note">Showing the first 200. Follow Up Boss has the rest.</p> : null}
    </>
  );
}

function FollowUpsPage({ me, canConfigure }) {
  const location = useLocation();
  const navigate = useNavigate();
  const params = new URLSearchParams(location.search);
  const agent = params.get("agent");
  const fu = useFollowUps(agent);
  const data = fu.data;
  const conn = data?.connection;
  const ready = conn?.state === "ready";
  const [tab, setTab] = useState(agent ? "team" : "mine");
  useEffect(() => { if (agent) setTab("team"); }, [agent]);
  const queue = data?.own;
  const crew = data?.team;
  const showTabs = ready && queue && crew;
  const view = showTabs ? tab : (queue ? "mine" : "team");
  const rules = data?.rules;
  const subtitle = ready
    ? `From Follow Up Boss, as of ${clockLabel(conn.synced_at)}. New leads from the last ${rules?.new_lead_days ?? 7} days, and tasks due today or overdue${rules?.overdue_max_days ? ` within ${rules.overdue_max_days} days` : ""}.`
    : "Leads waiting on you in Follow Up Boss.";

  let body;
  if (!data) {
    body = <Panel title="Follow-ups"><p className="ut-empty">{fu.status === "error" ? "Follow-ups could not be loaded." : "Loading…"}</p></Panel>;
  } else if (!ready || (!queue && !crew)) {
    body = <Panel title="Follow-ups"><p className="ut-empty">{followUpReason(data, me, canConfigure)}</p></Panel>;
  } else if (view === "mine") {
    body = (
      <>
        <FollowUpChips counts={queue.counts} rules={rules} />
        <FollowUpGroups queue={queue} rules={rules} />
      </>
    );
  } else if (data.viewing) {
    body = (
      <>
        <p className="ut-crumb"><button type="button" className="ut-link-button" onClick={() => navigate("/follow-ups")}>← The team</button></p>
        <Panel title={data.viewing.agent_id === "unassigned" ? "Unassigned" : data.viewing.name}
               kicker={`${data.viewing.counts.total} waiting`}>
          <FollowUpChips counts={data.viewing.counts} rules={rules} />
        </Panel>
        <FollowUpGroups queue={data.viewing} rules={rules} />
      </>
    );
  } else {
    body = (
      <Panel title="The team" kicker="People waiting, per agent">
        <TeamTable crew={crew} rules={rules} />
        {data.own_reason ? <p className="ut-fu-note">{followUpReason(data, me, canConfigure)}</p> : null}
      </Panel>
    );
  }

  return (
    <Page navId="follow-ups" title="Follow-ups" subtitle={subtitle}>
      <SyncWarning conn={conn} />
      {showTabs ? (
        <div className="ut-fu-tabs" role="tablist">
          <button type="button" role="tab" aria-selected={view === "mine"} className={view === "mine" ? "active" : ""}
                  onClick={() => { setTab("mine"); if (agent) navigate("/follow-ups"); }}>Mine</button>
          <button type="button" role="tab" aria-selected={view === "team"} className={view === "team" ? "active" : ""}
                  onClick={() => setTab("team")}>Team</button>
        </div>
      ) : null}
      {body}
    </Page>
  );
}

function TeamTable({ crew, rules }) {
  const cold = rules?.cold_enabled || crew.counts.going_cold;
  const rows = crew.by_agent;
  return (
    <div className="ut-fu-table-wrap">
      <table className="ut-fu-table">
        <thead>
          <tr>
            <th>Agent</th><th>New</th><th>Overdue</th><th>Today</th>{cold ? <th>Cold</th> : null}<th>People</th>
          </tr>
        </thead>
        <tbody>
          {crew.unassigned_total ? (
            <tr>
              <td><NavLink to="/follow-ups?agent=unassigned">Unassigned</NavLink></td>
              <td>{crew.unassigned_new_leads}</td><td>—</td><td>—</td>{cold ? <td>—</td> : null}
              <td>{crew.unassigned_total}</td>
            </tr>
          ) : null}
          {rows.map((r) => (
            <tr key={r.agent_id}>
              <td><NavLink to={`/follow-ups?agent=${r.agent_id}`}>{r.name}</NavLink></td>
              <td>{r.new_lead}</td><td>{r.overdue}</td><td>{r.due_today}</td>
              {cold ? <td>{r.going_cold}</td> : null}
              <td>{r.total}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {!rows.length && !crew.unassigned_total ? <p className="ut-empty">Nobody on the team has anything waiting.</p> : null}
    </div>
  );
}

/* Quick Launch and the Tool Launchpad both render the WORKSPACE'S tiles.
 *
 * These were a compiled-in list -- Follow Up Boss, Sisu, Slack, Sunburst, PLACE, Skool, Canva --
 * which is one customer's actual tool stack. The console has always had a Tool Launchpad screen
 * writing tiles into a tenant-scoped table; nothing read it. Every workspace on the platform
 * would have seen that customer's tools with their own URLs bolted on underneath.
 */
function tilesFrom(config) {
  return config?.content?.tool_groups || [];
}

function ToolCard({ tool }) {
  // The logo sits OVER the initials rather than replacing them, which is the reference's own
  // construction: the square is never empty while the image loads, and a vendor we have no file
  // for keeps a mark that looks deliberate instead of a gap.
  const logo = logoFor(tool.name);
  const body = (
    <>
      <span className="ut-tool-mark">
        {tool.name.slice(0, 2)}
        {logo ? <span style={{ backgroundImage: `url(${logo})` }} /> : null}
      </span>
      <div>
        <strong>{tool.name}</strong>
        <em>{tool.url ? "Open tool" : "No destination set"}</em>
      </div>
    </>
  );
  return tool.url
    ? <a className="ut-quick-card" href={tool.url} target="_blank" rel="noreferrer">{body}</a>
    : <div className="ut-quick-card muted">{body}</div>;
}

function QuickLaunch({ config }) {
  // The first few tiles the workspace configured, in their own order. No separate "quick" list:
  // a second list to curate is a second thing to forget, and the console has one ordering.
  const tools = tilesFrom(config).flatMap((g) => g.tools).slice(0, 6);
  return (
    <Panel title="Quick launch" action={<NavLink to="/tools">All tools →</NavLink>}>
      {tools.length === 0 ? (
        <Empty title="No tools yet">
          Tools added in the admin console under Tool launchpad will appear here.
        </Empty>
      ) : (
        <div className="ut-quick-grid">
          {tools.map((tool) => <ToolCard key={tool.key} tool={tool} />)}
        </div>
      )}
    </Panel>
  );
}

function ProgressPanel({ label, done, total, secondary, pending = false }) {
  return (
    <Panel title={label} kicker={secondary || "Progress"}>
      <div className="ut-progress-panel" aria-busy={pending ? "true" : undefined}>
        <div>
          <strong>{pending ? "\u2013" : `${done}/${total}`}</strong>
          <span>Complete</span>
        </div>
        <Meter value={done} total={total} />
      </div>
    </Panel>
  );
}

function Tools({ config, canConfigure }) {
  const groups = tilesFrom(config);
  const gap = rosterGap(config);
  return (
    <Page navId="tools" title="Tool launchpad" subtitle="The tools this workspace runs on">
      {groups.length === 0 ? (
        <>
          <RosterNotice config={config} canConfigure={canConfigure} />
          <Panel title="Tools">
            <Empty title={gap ? "No tools you can open" : "No tools configured"}>
              {gap
                ? "A tile limited to a role is hidden until you have one, so this workspace may have tools you cannot see yet."
                : "An admin can add tools in the console under Tool launchpad. They appear here once published."}
            </Empty>
          </Panel>
        </>
      ) : groups.map((group) => (
        <Panel key={group.id} title={group.label}>
          <div className="ut-tool-grid">
            {group.tools.map((tool) => <ToolCard key={tool.key} tool={tool} />)}
          </div>
        </Panel>
      ))}
    </Page>
  );
}

function Onboarding({ state, setState, config }) {
  const intro = useIntro("intro.onboarding");
  const items = onboardingItems(config);
  const done = items.filter((item) => state.done?.[item.key]).length;
  const toggle = (key) => setState((s) => ({ ...s, done: { ...(s.done || {}), [key]: !s.done?.[key] } }));
  return (
    <Page navId="onboarding" title="Your first 30 days" subtitle={intro}>
      <Panel title="First 30 days">
        <p className="ut-onboard-intro">
          The first month, one step at a time. Tick a step when it is done.
          A step with a page opens it.
        </p>
        <div className="ut-onboard-progress">
          <strong>{done} of {items.length}</strong>
          <Meter value={done} total={items.length} />
        </div>
        <div className="ut-steps">
          {items.map((item, idx) => (
            <div key={item.key} className={`ut-step ${state.done?.[item.key] ? "done" : ""}`}>
              <label>
                <input type="checkbox" checked={Boolean(state.done?.[item.key])} onChange={() => toggle(item.key)} />
                <span>{idx + 1}</span>
              </label>
              {item.to ? (
                <NavLink to={item.to}>{item.title}</NavLink>
              ) : (
                <strong>{item.title}</strong>
              )}
            </div>
          ))}
        </div>
      </Panel>
    </Page>
  );
}


/* A page the workspace wrote for itself.
 *
 * NAMESPACED UNDER /p/ ON PURPOSE. An authored page at a top-level path would collide the day
 * somebody adds a built-in route with the same name -- and the built-in would win, silently
 * hiding a customer's page. Adding a feature must not break a workspace's content, so authored
 * pages live in their own namespace where nothing we ship later can land on them.
 */
/* An admin adds a section and fills it in afterwards. Until they do, it has no heading, no body
   and no links -- and rendering that is an empty card on a live page, titled with the page's own
   name because the heading fallback had nothing else to use. Skipped instead. */
function hasContent(section) {
  return Boolean((section.heading || "").trim() || (section.body || "").trim()
                 || (section.links || []).length);
}

function AuthoredPage({ config }) {
  const { pageKey } = useParams();
  const page = ((config?.content?.pages) || []).find((x) => x.key === pageKey);

  if (!page) {
    return (
      <Page title="Page not found" subtitle="">
        <Panel title="Not available">
          <p className="ut-empty">
            That page is not in your workspace. It may have been unpublished, or it may not be
            available to your role. <NavLink to="/">Back to Home</NavLink>
          </p>
        </Panel>
      </Page>
    );
  }

  return (
    <Page title={page.title} subtitle={page.subtitle || ""}>
      {!page.sections.filter(hasContent).length ? (
        <Panel title="Nothing here yet">
          <p className="ut-empty">
            This page has no published sections. An admin adds them in the console.
          </p>
        </Panel>
      ) : page.sections.filter(hasContent).map((section) => (
        <Panel key={section.id} title={section.heading || page.title}>
          {section.body
            ? section.body.split(/\n{2,}/).map((para, i) => (
                <p className="ut-page-body" key={i}>{para}</p>
              ))
            : null}
          {section.links?.length ? (
            <div className="ut-page-links">
              {section.links.map((link) => (
                <a key={link.url} href={link.url} target="_blank" rel="noreferrer noopener">
                  {link.label}
                </a>
              ))}
            </div>
          ) : null}
        </Panel>
      ))}
    </Page>
  );
}

/* Where the figures come from, and how fresh they are. */
function numbersSubtitle(numbers) {
  if (!numbers.synced_at) return "Production from Sisu.";
  const at = new Date(numbers.synced_at).toLocaleString(undefined, {
    month: "short", day: "numeric", hour: "numeric", minute: "2-digit",
  });
  return `Production from Sisu, last synced ${at}.`;
}

/* MY NUMBERS, AND THE TEAM'S WHERE THE ROLE ALLOWS IT. `numbers.team` only arrives for somebody
   whose role has Team Production -- the server decides, see `_may_see_team` -- so an owner who does
   not sell gets the team rather than an empty page, and an agent gets exactly their own. */
function Numbers({ config, me, canConfigure }) {
  const numbers = config.numbers || DEFAULT_CONFIG.numbers;
  const team = numbers.team;
  const gap = numbers.own ? null : numbersGap(numbers, me, canConfigure);
  return (
    <Page navId="numbers" title="My numbers" subtitle={numbersSubtitle(numbers)}>
      {numbers.own ? (
        <>
          <FigureCards figures={numbers.own} numbers={numbers} />
          {/* The team has its own section below, so the goal card does not repeat it. */}
          <GoalSnapshot numbers={{ ...numbers, team: null }} />
        </>
      ) : team ? (
        // Sees the team, but has no agent row of their own -- the usual owner.
        <p className="ut-note">{gap.body} The team{"’"}s figures are below.</p>
      ) : (
        <Panel title={gap.title}>
          <p className="ut-note">{gap.body}</p>
        </Panel>
      )}
      {team ? <TeamProduction team={team} numbers={numbers} /> : null}
    </Page>
  );
}

/* Everyone else's numbers: the team's totals, then who they came from. */
function TeamProduction({ team, numbers }) {
  return (
    <>
      <FigureCards figures={team} numbers={numbers} team={team} />
      <Panel title="By agent" kicker={`${formatNumber(team.by_agent.length)} with activity`}>
        {team.by_agent.length ? (
          <div className="ut-numbers-scroll">
            <table className="ut-numbers-table">
              <thead>
                <tr>
                  <th scope="col">Agent</th>
                  <th scope="col">Closed YTD</th>
                  <th scope="col">Volume YTD</th>
                  <th scope="col">GCI YTD</th>
                  <th scope="col">Pending</th>
                  <th scope="col">Held, last {numbers.window_days} days</th>
                </tr>
              </thead>
              <tbody>
                {team.by_agent.map((producer) => (
                  <tr key={producer.id}>
                    <th scope="row">{producer.name}</th>
                    <td>{formatNumber(producer.closed_units_ytd)}</td>
                    <td>{formatMoney(producer.closed_volume_ytd)}</td>
                    <td>{formatMoney(producer.gci_ytd)}</td>
                    <td>{formatNumber(producer.pending_units)}</td>
                    <td>{formatNumber(producer.appointments_held)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <p className="ut-note">
            No agent has a closing, a pending contract or an appointment in these windows yet.
          </p>
        )}
      </Panel>
    </>
  );
}

function ConfigUrlForm({ canConfigure, label, value, placeholder, onSave }) {
  const [draft, setDraft] = useState(value || "");
  const [state, setState] = useState("idle");
  useEffect(() => setDraft(value || ""), [value]);
  if (!canConfigure) return null;
  const submit = async (e) => {
    e.preventDefault();
    setState("saving");
    try {
      await onSave(draft);
      setState("saved");
    } catch {
      setState("error");
    }
  };
  return (
    <form className="ut-config-form" onSubmit={submit}>
      <label>
        <span>{label}</span>
        <input value={draft} onChange={(e) => setDraft(e.target.value)} placeholder={placeholder} />
      </label>
      <button className="ut-button primary" type="submit">{state === "saving" ? "Saving" : "Save"}</button>
      {state === "saved" && <small>Saved</small>}
      {state === "error" && <small className="bad">Could not save</small>}
    </form>
  );
}

function Calendar({ config, canConfigure, saveConfig }) {
  const url = config.calendar?.google_calendar_url || "";
  return (
    <Page navId="calendar" title="Team calendar" subtitle="The team's Google Calendar, once an admin adds its address">
      <Panel title="Google Calendar">
        {url
          ? <iframe className="ut-calendar" title="Team calendar" src={url} />
          : <Empty title="Calendar not connected">Add a Google Calendar URL when the team calendar is ready.</Empty>}
      </Panel>
      <ConfigUrlForm
        canConfigure={canConfigure}
        label="Google Calendar URL"
        value={url}
        placeholder="https://calendar.google.com/calendar/..."
        onSave={(next) => saveConfig({ calendar: { google_calendar_url: next } })}
      />
    </Page>
  );
}

/* Requests.
 *
 * THE EDITOR THAT USED TO LIVE HERE IS GONE. This page carried its own "Request URL" form, so the
 * destination could be set in two places -- here and, once the console screen existed, there --
 * with nothing keeping them in step. The handoff is explicit that tenant-configurable behaviour
 * belongs in the admin console, and one setting with two editors is how they end up disagreeing.
 *
 * A workspace's existing `marketing_requests.url` still renders, so nothing anybody configured
 * has disappeared; it is just no longer edited from inside the product it configures.
 */
const REQUEST_FIELD_LABELS = {
  client: "Client",
  description: "What do you need?",
  due_date: "Needed by",
  listing: "Listing",
  priority: "Priority",
  request_type: "Type of request",
};

/* The submit form.
 *
 * It renders the workspace's REQUIRED fields as required and offers the rest as optional, from
 * the same list the server enforces -- so the form and the rule behind it cannot drift. The
 * server checks them again regardless: a required field validated only here is a suggestion. */
function RequestForm({ required, onDone }) {
  const [form, setForm] = useState({ title: "" });
  const [picked, setPicked] = useState([]);
  const [state, setState] = useState("idle");
  const [error, setError] = useState("");
  const set = (k, v) => setForm((prev) => ({ ...prev, [k]: v }));
  const optional = ["request_type", "listing", "client", "due_date", "description"]
    .filter((f) => !required.includes(f));

  async function submit(event) {
    event.preventDefault();
    setState("saving");
    setError("");
    try {
      // Multipart, because the request and its files are saved in one transaction. A
      // create-then-upload flow whose second step fails leaves a request that reads as complete
      // with the photograph it was about missing.
      const fd = new FormData();
      Object.entries(form).forEach(([k, v]) => {
        if (String(v || "").trim() !== "") fd.append(k, v);
      });
      picked.forEach((file) => fd.append("files", file));
      await uploadFile("/intranet/marketing/requests", fd);
      setForm({ title: "" });
      setPicked([]);
      setState("done");
      onDone();
    } catch (err) {
      setState("idle");
      setError(err?.detail || err?.message || "Could not submit.");
    }
  }

  const field = (key, req) => (
    <label className="ut-field" key={key}>
      <span>{REQUEST_FIELD_LABELS[key]}{req ? " *" : ""}</span>
      {key === "description"
        ? <textarea rows={3} required={req} value={form[key] || ""}
                    onChange={(e) => set(key, e.target.value)} />
        : key === "due_date"
          ? <input type="date" required={req} value={form[key] || ""}
                   onChange={(e) => set(key, e.target.value)} />
          : key === "priority"
            ? (
              <select value={form[key] || "Normal"} onChange={(e) => set(key, e.target.value)}>
                {["Low", "Normal", "High"].map((p) => <option key={p} value={p}>{p}</option>)}
              </select>
            )
            : <input required={req} value={form[key] || ""}
                     onChange={(e) => set(key, e.target.value)} />}
    </label>
  );

  return (
    <form className="ut-request-form" onSubmit={submit}>
      <label className="ut-field">
        <span>Title *</span>
        <input required value={form.title}
               onChange={(e) => set("title", e.target.value)}
               placeholder="Listing flyer for 12 Oak St" />
      </label>
      {required.filter((k) => k !== "attachments").map((k) => field(k, true))}
      {optional.map((k) => field(k, false))}
      <label className="ut-field">
        <span>Files{required.includes("attachments") ? " *" : ""}</span>
        <input
          type="file"
          multiple
          accept="image/png,image/jpeg,image/webp,application/pdf"
          onChange={(e) => setPicked([...e.target.files])}
        />
        {/* The accept attribute is a convenience for the picker, not the rule. The server sniffs
            the bytes: a file renamed to .png is still rejected, and an HTML file labelled
            image/png never becomes something the next person downloads. */}
        <em className="ut-hint">PNG, JPEG, WebP or PDF · up to 5 files, 10 MB each</em>
      </label>
      {error && <p className="ut-error">{error}</p>}
      <button className="ut-button primary" type="submit" disabled={state === "saving"}>
        {state === "saving" ? "Sending…" : "Submit request"}
      </button>
    </form>
  );
}

/* Requests.
 *
 * THE EDITOR THAT USED TO LIVE HERE IS GONE. This page carried its own "Request URL" form, so the
 * destination could be set in two places -- here and, once the console screen existed, there --
 * with nothing keeping them in step. Tenant-configurable behaviour belongs in the admin console,
 * and one setting with two editors is how they end up disagreeing.
 *
 * A workspace's existing `marketing_requests.url` still renders, so nothing anybody configured
 * has disappeared; it is just no longer edited from inside the product it configures.
 */
function Marketing({ config, canConfigure }) {
  const legacy = config.marketing_requests || {};
  const marketing = config.marketing || {};
  const [mine, setMine] = useState(null);

  const load = useCallback(() => {
    if (!API_BASE || !marketing.available) return;
    getJSON("/intranet/marketing/requests")
      .then((r) => setMine(r.items || []))
      .catch(() => setMine([]));
  }, [marketing.available]);
  useEffect(() => { load(); }, [load]);

  return (
    <Page navId="marketing" title="Requests" subtitle="Marketing requests for listings, events and collateral">
      <Panel title="Requests and Turnaround">
        {marketing.available ? (
          <>
            <p className="ut-note">
              Requests are open{marketing.assigned_role ? ` and picked up by ${marketing.assigned_role}` : ""}.
              {/* This used to warn that nothing was routed anywhere, which was true and worth
                  saying. Requests are delivered now, so it says the useful thing instead: what
                  happens next, and that they will hear back without chasing anyone. */}
              {" Your request goes straight to the team, and you will be emailed when its status changes."}
            </p>
            <RequestForm required={marketing.required_fields || []} onDone={load} />
          </>
        ) : legacy.url ? (
          <a className="ut-open-request" href={legacy.url} target="_blank" rel="noreferrer">
            {legacy.label || "Open request form"}
          </a>
        ) : (
          <Empty title="Requests are not set up">
            No destination has been configured for this workspace yet.
            {canConfigure && " Set one in the admin console under Marketing requests."}
          </Empty>
        )}
      </Panel>

      {marketing.available && (
        <Panel title="My requests">
          {mine === null ? <Empty title="Loading…">Fetching your requests.</Empty>
            : mine.length === 0
              ? <Empty title="Nothing submitted yet">Requests you file will be listed here.</Empty>
              : (
                <ul className="ut-request-list">
                  {mine.map((r) => (
                    <li key={r.id}>
                      <div>
                        <strong>{r.title}</strong>
                        {r.listing && <em>{r.listing}</em>}
                        {r.attachment_count > 0 && (
                          <em>{r.attachment_count} file{r.attachment_count === 1 ? "" : "s"}</em>
                        )}
                      </div>
                      <span className="ut-request-status">{r.status}</span>
                    </li>
                  ))}
                </ul>
              )}
        </Panel>
      )}
    </Page>
  );
}

/* The first family of a font stack variable, as the browser resolved it: the name of what this
   workspace actually loads, rather than a note about which face it stands in for. */
function familyOf(variable) {
  if (typeof window === "undefined") return "";
  const stack = getComputedStyle(document.documentElement).getPropertyValue(variable) || "";
  return stack.split(",")[0].replace(/["']/g, "").trim();
}

function BrandKit({ config }) {
  const brand = config.brand || DEFAULT_CONFIG.brand;
  const faces = [
    ["--font-display", "Headings"],
    ["--font-text", "Text"],
    ["--font-ui", "Figures and labels"],
  ];
  return (
    <Page navId="brand" title="Brand kit" subtitle="Marks, colours and type for this workspace">
      <div className="ut-two-grid">
        <Panel title="Brand mark">
          {brand.mark_url
            ? <img className="ut-brand-preview" src={brand.mark_url} alt="Brand mark" />
            : <Empty title="No mark uploaded">An admin adds the workspace mark in the console under Portal appearance</Empty>}
        </Panel>
        <Panel title="Type">
          <div className="ut-type-samples">
            {faces.map(([variable, role]) => (
              <div key={variable} style={{ fontFamily: `var(${variable})`, display: "flex", flexDirection: "column", alignItems: "flex-start", gap: 4, padding: "12px 0" }}>
                {familyOf(variable) || role}
                <small style={{ fontFamily: "var(--font-text)", fontSize: 12, color: "var(--muted)" }}>{role}</small>
              </div>
            ))}
          </div>
        </Panel>
      </div>
    </Page>
  );
}

function Ask({ config, me }) {
  // The assistant carries the workspace's name, so this needs the same source the rail uses.
  // It previously said "Ask Utah Life" from a constant; taking askLabel from an enclosing scope
  // would have been a runtime ReferenceError, which a build does not catch.
  const askLabel = assistantName(useAppearance(), config?.workspace?.name || me?.tenant_name || "");
  const [status, setStatus] = useState(null);
  // "Ask about this lesson" arrives with its question started (?q=).
  const [askParams] = useSearchParams();
  const [question, setQuestion] = useState(() => askParams.get("q") || "");
  // A transcript rather than one answer. People ask follow-ups, and replacing the previous
  // answer as they type the next question loses the thing they were reading.
  const [thread, setThread] = useState([]);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    // No API is sample mode: say there is no assistant, and nothing about anybody's role.
    if (!API_BASE) {
      setStatus({ available: false, configured: false, permitted: true, on_plan: true });
      return;
    }
    getJSON("/intranet/assistant")
      .then(setStatus)
      // A FAILED REQUEST IS NOT A DENIAL. This used to set an object with no `permitted` key, and
      // the message below read that absence as "your role does not have access" -- which is what
      // an owner with an expired session was told. A 401 now sends the whole portal to sign-in
      // (see useBootstrap); anything else is reported as the outage it is.
      .catch(() => setStatus({ available: false, failed: true }));
  }, []);

  async function submit(event) {
    event.preventDefault();
    const asked = question.trim();
    if (!asked || busy) return;
    setBusy(true);
    setQuestion("");
    setThread((prev) => [...prev, { asked, pending: true }]);
    try {
      const r = await postJSON("/intranet/ask", { question: asked });
      setThread((prev) => prev.map((t, i) => (i === prev.length - 1
        ? { asked, answer: r.answer, citations: r.citations || [], answered: r.answered }
        : t)));
    } catch (err) {
      setThread((prev) => prev.map((t, i) => (i === prev.length - 1
        ? { asked, error: err?.detail || err?.message || "Could not answer just now." }
        : t)));
    } finally {
      setBusy(false);
    }
  }

  // Three different noes, kept apart. "Not on your plan" sent to somebody whose admin has no
  // upgrade to make, or "ask your admin" when the platform key is missing, both send people to
  // waste somebody's afternoon.
  const unavailable = status && !status.available && (
    status.failed
      ? "Could not reach the assistant just now. Try again in a moment."
      : !status.permitted
        ? "Your role does not have access to the assistant."
        : !status.on_plan
          ? "The assistant is not included in this workspace's plan."
          : "The assistant is not available right now.");

  return (
    <Page title={askLabel} subtitle="Answers drawn from this workspace’s own documents">
      <Panel title={askLabel}>
        <form className="ut-ask-shell" onSubmit={submit}>
          <input
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            disabled={!status?.available || busy}
            placeholder={status?.available ? "Ask about anything" : "Assistant unavailable"}
          />
          <button type="submit" disabled={!status?.available || busy || !question.trim()}>
            {busy ? "Asking…" : "Ask"}
          </button>
        </form>

        {unavailable && <Empty title="Assistant unavailable">{unavailable}</Empty>}

        {status?.available && !thread.length && (
          <p className="ut-note">
            It reads this workspace{"\u2019"}s SOPs, training, tools, pages and people — the same
            things you can see. It has not read the inside of uploaded documents, so it will point
            you at one rather than summarise it. Your questions are recorded, so whoever runs this
            portal can see what people needed and write down what is missing.
          </p>
        )}

        {thread.map((turn, i) => (
          <div className="ut-ask-turn" key={i}>
            <p className="ut-ask-q">{turn.asked}</p>
            {turn.pending && <p className="ut-note">Looking…</p>}
            {turn.error && <p className="ut-ask-error">{turn.error}</p>}
            {turn.answer && <p className="ut-ask-a">{turn.answer}</p>}
            {turn.citations?.length > 0 && (
              <div className="ut-ask-cites">
                {turn.citations.map((c) => (
                  <NavLink className="ut-ask-cite" key={c.ref + c.title} to={c.ref}>
                    <span className="ut-ask-cite-kind">{c.kind}</span>
                    {c.title}
                  </NavLink>
                ))}
              </div>
            )}
            {turn.answer && turn.answered === false && !turn.citations?.length && (
              /* Said plainly. An answer with nothing behind it looks exactly like one with a
                 document behind it, and only one of them is safe to act on. */
              <p className="ut-note">Nothing in the portal covers this yet — it has been flagged
                for whoever maintains it.</p>
            )}
          </div>
        ))}
      </Panel>
    </Page>
  );
}


/* THEIR ACTUAL LOGO, from the design pack -- assets/logos/sunburst-ondark.png, the variant drawn
 * for a dark panel, which is the only kind of panel we put it on.
 *
 * Two earlier versions of this were wrong in the same way: a CSS-bordered circle, then a ring
 * traced with stroke-dasharray. The second was close enough to read as their mark and was not it
 * -- the gaps sat on the wrong axis and the wordmark was DM Sans where theirs is custom lettering.
 * A trademark is the one thing in a UI you never approximate, because "nearly right" ships
 * looking legitimate.
 *
 * Imported rather than referenced by path so Vite fingerprints it and it cannot 404 after a
 * deploy. Sized by HEIGHT with width auto: the file is 200x56 and hard-coding both would squash
 * it the day they publish a logo with different proportions.
 */

/* Sunburst.
 *
 * Sunburst ships with Sisu and Sisu ships with this product's customers, so it is part of the
 * platform: every workspace gets it and there is nothing to configure. The link is DERIVED per
 * member on the server (services/sunburst) and handed over ready to use -- this page never builds
 * a URL, which is why there is no template to interpolate here.
 *
 * TWO LINKS. "Open my check-in" reopens the person's own ongoing conversation. A prompt card or the
 * Ask box uses Sisu's question link where the server hands one over (`ask_url`): the question
 * travels in the link and is sent on arrival, one click. Where it does not -- the setting is off
 * until Sisu's link is live on the host -- a card copies its question to the clipboard and opens
 * the conversation for you to paste, which works everywhere.
 */
/* Opening Sunburst, for the two screens that do it: the home band and this page.
 *
 * ONE IMPLEMENTATION. The band used to be four NavLinks to /sunburst, so a prompt on the home page
 * opened the tab, where the same prompt had to be clicked again to reach Sunburst. A prompt that
 * deep-links on one screen and navigates on the other is the kind of difference nobody notices
 * until somebody asks why their check-in takes three clicks.
 */
function useSunburst(config) {
  const url = (config?.sunburst?.url || "").trim();
  const askUrl = (config?.sunburst?.ask_url || "").trim();
  const carries = Boolean(config?.sunburst?.carries_prompt);
  const [copied, setCopied] = useState("");

  function open(prompt) {
    const question = (prompt || "").trim();
    // ONE CLICK where Sisu's question link exists: a new chat, asked on arrival. The question is
    // encoded with encodeURIComponent because that is what Sisu decodes -- and the Ask box sends
    // whatever somebody typed, apostrophes, ampersands and line breaks included.
    if (question && askUrl) {
      window.open(`${askUrl}?input=${encodeURIComponent(question)}&autosend=true&view=fullscreen`,
                  "_blank", "noreferrer,noopener");
      return;
    }
    if (!url) return;
    if (!carries && prompt) {
      // Best effort: a blocked clipboard must not stop the link from opening.
      try {
        navigator.clipboard?.writeText(prompt);
        setCopied(prompt);
        setTimeout(() => setCopied(""), 4000);
      } catch { /* the window still opens */ }
    }
    window.open(url, "_blank", "noreferrer,noopener");
  }

  return { url, carries, copied, open };
}

function SunburstPage({ config, me, canConfigure }) {
  const numbers = config?.numbers || DEFAULT_CONFIG.numbers;
  const own = numbers.own;
  const { url, carries, copied, open } = useSunburst(config);
  const [typed, setTyped] = useState("");

  // Whether a figure is missing and whether it is zero are different facts. Somebody with no
  // figures gets an em dash and a line saying why; a quiet week gets a nought.
  const stat = (value) => (own && value !== null && value !== undefined ? String(value) : "—");


  // A support view of somebody's portal: their Sunburst link opens their own coaching
  // conversation inside Sisu, so the server withholds it rather than hand it to a viewer.
  if (!url && config?.sunburst?.view_as) {
    return (
      <Page navId="sunburst" title="Sunburst" subtitle="Your AI business partner, built into Sisu">
        <Panel title="Not opened from a support view">
          <p className="ut-empty">
            Sunburst opens this person{"\u2019"}s own coaching conversation inside Sisu, so only
            they can open it, from their own sign-in.
          </p>
        </Panel>
      </Page>
    );
  }

  // The only way there is no link: the viewer is not on the roster at all, so there is no member
  // to derive one for. An owner who never added themselves is the real case.
  if (!url) {
    return (
      <Page navId="sunburst" title="Sunburst" subtitle="Your AI business partner, built into Sisu">
        <RosterNotice config={config} canConfigure={canConfigure} />
        <Panel title="No conversation to open">
          <p className="ut-empty">
            Sunburst opens a conversation for a person on the roster, and this account is not one
            yet. It appears here as soon as it is.
          </p>
        </Panel>
      </Page>
    );
  }

  return (
    <Page navId="sunburst" title="Sunburst"
          subtitle={"Your AI business partner, built into Sisu. It reads your real activity, so "
                    + "every link on this page opens a conversation that already knows your week."}>
      <section className="ut-sb-hero">
        <div className="ut-sb-copy">
          <img className="ut-sb-logo" src={sunburstLogo} alt="Sunburst" />
          <span className="ut-kicker">This week{"\u2019"}s check-in</span>
          <h2>Last week, then next week.</h2>
          <p>
            One conversation, two halves. Sunburst walks your last seven days of activity, names
            where the pipeline actually leaked, then builds the coming week{"\u2019"}s plan
            against your goal.
          </p>
          <div className="ut-sb-actions">
            <button type="button" className="ut-button inverse" onClick={() => open("")}>
              Open my check-in in Sunburst
            </button>
          </div>
        </div>

        <div className="ut-sb-knows">
          <span className="ut-kicker">What it already knows</span>
          <dl>
            <div><dt>Appointments set</dt><dd>{stat(own?.appointments_set)}</dd></div>
            <div><dt>Appointments held</dt><dd>{stat(own?.appointments_held)}</dd></div>
            <div><dt>New contracts</dt><dd>{stat(own?.new_contracts)}</dd></div>
            <div><dt>Conversations logged</dt><dd>{stat(own?.conversations_logged)}</dd></div>
            <div>
              <dt>Pace to annual goal</dt>
              <dd>{numbers.pace_percent === null || numbers.pace_percent === undefined
                ? "—" : `${numbers.pace_percent}%`}</dd>
            </div>
          </dl>
          {/* Said out loud rather than shown as zeroes -- and the right reason out of four. This
              told an owner whose workspace had no Sisu connection that their address could not
              be matched. */}
          {!own ? (
            <p className="ut-sb-note">
              {numbersGap(numbers, me, canConfigure).body} Until then these are blank rather than
              zero.
            </p>
          ) : own.conversations_logged === null ? (
            <p className="ut-sb-note">
              Conversations come from your CRM{"\u2019"}s call log, which is not connected yet.
            </p>
          ) : null}
        </div>
      </section>

      <Panel title="Ask Sunburst">
        <form className="ut-sb-ask" onSubmit={(e) => { e.preventDefault(); open(typed.trim()); }}>
          <input value={typed} placeholder="What can I help you with?"
                 onChange={(e) => setTyped(e.target.value)} />
          <span className="ut-sb-opens">{carries ? "Opens in Sunburst" : "Copies, then opens"}</span>
          <button type="submit" className="ut-button primary" disabled={!typed.trim()}>Ask</button>
        </form>

        <div className="ut-sb-cards">
          {SUNBURST_PROMPTS.map((p) => (
            <button type="button" className="ut-sb-card" key={p.kind}
                    onClick={() => open(p.prompt)}>
              <span className="ut-kicker">{p.kind}</span>
              <strong>{p.title}</strong>
              <em>{p.note}</em>
              <span className="ut-sb-open">
                {copied === p.prompt ? "Copied — paste it in ↗" : "Open in Sunburst →"}
              </span>
            </button>
          ))}
        </div>

        {!carries ? (
          <p className="ut-note">
            Sunburst opens with an empty box, so we copy your question to the clipboard for you
            to paste. When Sisu offers a link that carries the question, these become one click.
          </p>
        ) : null}
      </Panel>
    </Page>
  );
}

function SearchResults({ config }) {
  const [params] = useSearchParams();
  const query = params.get("q") || "";
  const groups = useMemo(
    () => search_(config?.content, query, { limit: 0 }),
    [config, query],
  );
  return (
    <Page title="Search" subtitle={query ? `Results for “${query}”` : "Search the workspace"}>
      {!query || query.trim().length < 2 ? (
        <Panel title="Search">
          <p className="ut-empty">Type at least two characters in the search box.</p>
        </Panel>
      ) : groups.length === 0 ? (
        <Panel title="No results">
          <p className="ut-empty">Nothing matches “{query.trim()}”.</p>
        </Panel>
      ) : groups.map((group) => (
        <Panel key={group.type} title={group.type} kicker={`${group.total}`}>
          <div className="ut-search-page">
            {group.items.map((item) => (
              <NavLink key={`${item.type}:${item.to}:${item.title}`} to={item.to}>
                <strong>{item.title}</strong>
                {item.detail ? <em>{item.detail}</em> : null}
              </NavLink>
            ))}
          </div>
        </Panel>
      ))}
    </Page>
  );
}

function PlaceholderPage({ title, subtitle }) {
  return (
    <Page title={title} subtitle={subtitle}>
      <Panel title={title}>
        <Empty title="Configuration pending">This section is kept as a placeholder until tenant content is provided.</Empty>
      </Panel>
    </Page>
  );
}


/* AFTER SIGN-IN, THE WORKSPACE'S LANDING PAGE (the console's Layout tab, `defaults.landing`).
   Only on the load that opens the portal at its root: Home stays one click away in the rail. */
function useLanding(ready, appearance, levels) {
  const location = useLocation();
  const navigate = useNavigate();
  const done = useRef(false);
  useEffect(() => {
    if (!ready || done.current) return;
    done.current = true;
    const to = landingRoute(appearance);
    // A role that cannot open that page lands on Home rather than on a refusal.
    const page = NAV_GROUPS.flatMap((g) => g.items).find((item) => `/${item.id}` === to);
    if (page?.capability && levels?.[page.capability] === "None") return;
    if (location.pathname === "/" && to !== "/") navigate(to, { replace: true });
  }, [ready]);
}

export default function IntranetApp() {
  const boot = useBootstrap();
  const ready = boot.status === "ready";
  const appearance = boot.config?.workspace?.appearance || {};
  useLanding(ready, appearance, boot.config?.content?.capabilities);
  const day = useMemo(() => todayKey(), []);
  const [wtd, setWtd] = useScopedState("wtd", day, DEFAULT_WTD, ready);
  const [training, setTraining, trainingLoaded] = useScopedState("training", "global", DEFAULT_PROGRESS, ready);
  const [onboarding, setOnboarding] = useScopedState("onboarding", "global", DEFAULT_PROGRESS, ready);

  if (boot.status === "loading") {
    return <AccessState title="Loading intranet" message="Checking your workspace access." />;
  }
  if (boot.status === "login") {
    return <AccessState title="Sign in required" message="Use your workspace account to open the intranet." action={<a className="ut-button primary" href="/">Sign in</a>} />;
  }
  if (boot.status === "disabled") {
    return <AccessState title="Intranet unavailable" message="This workspace does not have the intranet module enabled." />;
  }
  if (boot.status === "view-ended") {
    return <AccessState title="This view has ended" message="A support view of somebody's portal lasts as long as the support session that opened it. Open another from the operator console if you need one." />;
  }
  if (boot.status === "error") {
    return <AccessState title="Could not load intranet" message={boot.error || "Try again shortly."} action={<button className="ut-button primary" onClick={boot.refresh}>Retry</button>} />;
  }

  return (
    <AppearanceContext.Provider value={appearance}>
    <Shell me={boot.me} config={boot.config}>
      <Routes>
        <Route path="/" element={<Home config={boot.config} wtd={wtd} training={training} trainingLoaded={trainingLoaded} onboarding={onboarding} me={boot.me} canConfigure={boot.canConfigure} />} />
        <Route path="/tools" element={<Tools config={boot.config} canConfigure={boot.canConfigure} />} />
        <Route path="/wtd" element={<WinTheDay state={wtd} setState={setWtd} config={boot.config} canConfigure={boot.canConfigure} />} />
        <Route path="/wtd/:tab" element={<WinTheDay state={wtd} setState={setWtd} config={boot.config} canConfigure={boot.canConfigure} />} />
        <Route path="/follow-ups" element={<FollowUpsPage me={boot.me} canConfigure={boot.canConfigure} />} />
        <Route path="/training" element={<Library state={training} loaded={trainingLoaded} config={boot.config} canConfigure={boot.canConfigure} />} />
        <Route path="/training/:courseId" element={<Course state={training} loaded={trainingLoaded} config={boot.config} />} />
        <Route path="/training/:courseId/:lessonId" element={<Lesson state={training} setState={setTraining} config={boot.config} canConfigure={boot.canConfigure} />} />
        <Route path="/p/:pageKey" element={<AuthoredPage config={boot.config} />} />
        <Route path="/onboarding" element={<Onboarding state={onboarding} setState={setOnboarding} config={boot.config} />} />
        <Route path="/search" element={<SearchResults config={boot.config} />} />
        <Route path="/sops" element={<Sops config={boot.config} canConfigure={boot.canConfigure} />} />
        <Route path="/sops/:id" element={<Procedure config={boot.config} />} />
        <Route path="/numbers" element={<Numbers config={boot.config} me={boot.me} canConfigure={boot.canConfigure} />} />
        <Route path="/calendar" element={<Calendar config={boot.config} canConfigure={boot.canConfigure} saveConfig={boot.saveConfig} />} />
        <Route path="/marketing" element={<Marketing config={boot.config} canConfigure={boot.canConfigure} />} />
        <Route path="/directory" element={<WhosWho config={boot.config} canConfigure={boot.canConfigure} />} />
        <Route path="/directory/:id" element={<WhosWhoProfile config={boot.config} />} />
        <Route path="/settings" element={<MySettings />} />
        <Route path="/brand" element={<BrandKit config={boot.config} />} />
        <Route path="/ask" element={<Ask config={boot.config} me={boot.me} />} />
        <Route path="/sunburst" element={<SunburstPage config={boot.config} me={boot.me} canConfigure={boot.canConfigure} />} />
        {/* On The Phone, Listing Marketing and JV Partners were empty PlaceholderPage shells --
            one customer's screen names with nothing behind them. They are what the page builder
            replaces: a workspace writes its own under /p/<key>, in whichever sidebar group it
            chooses, with content it controls. Sunburst stays because it is a real panel gated on
            the integrations map, which is a different mechanism. */}
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </Shell>
    </AppearanceContext.Provider>
  );
}
