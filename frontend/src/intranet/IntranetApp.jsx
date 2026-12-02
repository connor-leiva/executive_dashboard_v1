import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Navigate, NavLink, Route, Routes, useLocation, useNavigate, useParams, useSearchParams } from "react-router-dom";

import { API_BASE, endViewAs, getJSON, hasToken, logout, patchJSON, postJSON, putJSON, uploadFile, wasViewingAs } from "../api.js";
import { applyAppearance, assistantName, landingRoute } from "./appearance.js";
import { applyPortalPalette } from "./palette.js";
import { search as search_ } from "./search.js";
import { formatMoney, formatNumber } from "./format.js";
import {
  FollowUpChips, FollowUpRow, SyncWarning, clockLabel, followUpReason, useFollowUps,
} from "./followups.jsx";
import First30 from "./home/First30.jsx";
import Home from "./home/Home.jsx";
import { numbersGap } from "./numbers-gap.js";
import Shell from "./shell/Shell.jsx";
import { useSunburst } from "./sunburst.jsx";
import Course from "./training/Course.jsx";
import Lesson from "./training/Lesson.jsx";
import Library from "./training/Library.jsx";
import { initials } from "./people.js";
import { Page, Panel, RosterNotice, rosterGap } from "./ui.jsx";
import { AppearanceContext, useAppearance } from "./useAppearance.js";
import { logoFor } from "./vendor-logos.js";
import sunburstLogo from "./assets/sunburst-ondark.png";
import {
  FOLLOW_UP_KINDS,
  NAV_GROUPS,
  SUNBURST_GROUPS,
} from "./constants.js";
import DealsDrawer from "./numbers-drawer.jsx";
import WinTheDay, { EMPTY_DAY } from "./WinTheDay.jsx";
import WhosWho, { Profile as WhosWhoProfile } from "./WhosWho.jsx";
import Sops, { Procedure } from "./Sops.jsx";
import MySettings from "./MySettings.jsx";
import AIStudio from "./AIStudio.jsx";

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

  /* THE PAYLOAD AGAIN, WITHOUT THE LOADING SCREEN. Opening a course is starting it, and the start
     dates the course's day-released sections: until the payload is read again they would show the
     unenrolled state, in which every day is open. Read quietly, so nothing on screen blanks. */
  const reload = useCallback(async () => {
    if (!API_BASE) return;
    try {
      const intranet = await getJSON("/intranet/config");
      setConfig(mergeDeep(DEFAULT_CONFIG, intranet.config || {}));
    } catch { /* the next full load has it */ }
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
    reload,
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
  const [saveError, setSaveError] = useState("");
  const [reads, setReads] = useState(0);
  const saving = useRef(false);
  // A click before the read returns used to be thrown away: the response replaced the state,
  // then the save wrote the empty server copy back. `edit` is how many local changes exist.
  // A read merges under a change that happened while it was in flight.
  const edit = useRef(0);
  const saved = useRef(0);

  const update = useCallback((next) => {
    edit.current += 1;
    setSaveError("");
    setValue(next);
  }, []);

  useEffect(() => {
    if (!ready) return undefined;
    let alive = true;
    let retry;
    setLoaded(false);
    if (!API_BASE) {
      try {
        const raw = window.localStorage.getItem(`intranet:${scope}:${stateKey}`);
        const server = raw ? mergeDeep(initial, JSON.parse(raw)) : initial;
        const at = edit.current;
        setValue((current) => (edit.current === at ? server : mergeDeep(server, current)));
      } catch {
        setValue(initial);
      }
      setLoaded(true);
      setSeen(true);
      return undefined;
    }
    const attempt = (n) => {
      const at = edit.current;
      getJSON(`/intranet/state/${scope}?state_key=${encodeURIComponent(stateKey)}`)
        .then((res) => {
          if (!alive) return;
          const server = mergeDeep(initial, res.value || {});
          setValue((current) => (edit.current === at ? server : mergeDeep(server, current)));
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
    if (!ready || !loaded || edit.current === saved.current) return undefined;
    const generation = edit.current;
    saving.current = true;
    const t = window.setTimeout(() => {
      const finish = (ok) => {
        saving.current = false;
        if (!ok) {
          setSaveError("Could not save just now. It is still on this page.");
          return;
        }
        if (edit.current === generation) {
          saved.current = generation;
          setSaveError("");
        }
      };
      if (!API_BASE) {
        try { window.localStorage.setItem(`intranet:${scope}:${stateKey}`, JSON.stringify(value)); } catch { /* storage optional */ }
        finish(true);
        return;
      }
      putJSON(`/intranet/state/${scope}`, { state_key: stateKey, timezone: timezone(), value })
        .then(() => finish(true))
        .catch(() => finish(false));
    }, 350);
    return () => {
      window.clearTimeout(t);
      saving.current = false;
    };
  }, [scope, stateKey, value, ready, loaded]);

  return [value, update, seen, saveError];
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

function StatCard({ label, value, sub, note, source = "SISU", onOpen }) {
  const Tag = onOpen ? "button" : "article";
  return (
    <Tag className="ut-stat-card" type={onOpen ? "button" : undefined} onClick={onOpen}>
      <div className="ut-stat-top">
        <span>{label}</span>
        <SourcePill>{source}</SourcePill>
      </div>
      <strong>{value}</strong>
      {sub && <p>{sub}</p>}
      <div className="ut-stat-line" />
      <small>{note}</small>
    </Tag>
  );
}


/* One set of figures as four cards, a member's or the team's. The same card reads the same field
   either way, which is why `own` and `team` carry the same names. */
function FigureCards({ figures, numbers, team = null, onOpen }) {
  const open = (key) => onOpen ? () => onOpen(key) : undefined;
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
        onOpen={open("closed_units")}
      />
      <StatCard
        label={`${scope}Pending`}
        value={formatNumber(figures.pending_units)}
        sub={`${formatMoney(figures.pending_volume)} in volume`}
        note={`Contracts from the last ${numbers.pending_window_days} days`}
        onOpen={open("pending")}
      />
      <StatCard
        label={`${scope}Appointments Held`}
        value={formatNumber(figures.appointments_held_mtd)}
        sub="Month to date"
        note={`${formatNumber(figures.appointments_held)} in the last ${numbers.window_days} days`}
        onOpen={open("week")}
      />
      <StatCard
        label={`${scope}GCI YTD`}
        value={formatMoney(figures.gci_ytd)}
        sub="Gross commission income"
        note="Closed sales, before splits"
        onOpen={open("gci")}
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
            <div className="ut-goal-meter" role="img"
                 aria-label={`Goal progress: ${formatNumber(closed)} closed and ${formatNumber(pending)} pending of ${formatNumber(goal)}`}>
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
      <div className="ut-tool-top">
        <span className="ut-tool-mark">
          {tool.name.slice(0, 2)}
          {logo ? <span style={{ backgroundImage: `url(${logo})` }} /> : null}
        </span>
        {tool.sign_in_tag ? <span className="ut-tool-tag">{tool.sign_in_tag}</span> : null}
      </div>
      <strong>{tool.name}</strong>
      {tool.description ? <p>{tool.description}</p> : null}
      <span className="ut-tool-open">{tool.url ? "Open" : "No destination set"}</span>
    </>
  );
  return tool.url
    ? <a className="ut-tool-card" href={tool.url} target="_blank" rel="noreferrer">{body}</a>
    : <div className="ut-tool-card muted">{body}</div>;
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
  const [open, setOpen] = useState(null);
  return (
    <Page navId="numbers" title="My numbers" subtitle={numbersSubtitle(numbers)}>
      {numbers.own ? (
        <>
          <FigureCards figures={numbers.own} numbers={numbers} onOpen={(key) => setOpen({ figure: key, scope: "own" })} />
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
      {team ? (
        <TeamProduction team={team} numbers={numbers}
                        onOpen={(key) => setOpen({ figure: key, scope: "team" })}
                        onAgent={(key, id) => setOpen({ figure: key, scope: "team", agent: id })} />
      ) : null}
      <DealsDrawer figure={open?.figure || null} scope={open?.scope || "own"} agent={open?.agent || null}
                   onClose={() => setOpen(null)} />
    </Page>
  );
}

/* Everyone else's numbers: the team's totals, then who they came from. */
function TeamProduction({ team, numbers, onOpen, onAgent }) {
  return (
    <>
      <FigureCards figures={team} numbers={numbers} team={team} onOpen={onOpen} />
      <Panel title="By agent" kicker={`${formatNumber(team.by_agent.length)} with activity`}>
        {/* The table scrolls sideways on a phone, so its box takes keyboard focus too. */}
        {team.by_agent.length ? (
          <div className="ut-numbers-scroll" tabIndex={0} role="region" aria-label="Production by agent">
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
                    <td><button type="button" className="ut-cell-button" onClick={() => onAgent?.("closed_units", producer.id)}>{formatNumber(producer.closed_units_ytd)}</button></td>
                    <td><button type="button" className="ut-cell-button" onClick={() => onAgent?.("closed_volume", producer.id)}>{formatMoney(producer.closed_volume_ytd)}</button></td>
                    <td><button type="button" className="ut-cell-button" onClick={() => onAgent?.("gci", producer.id)}>{formatMoney(producer.gci_ytd)}</button></td>
                    <td><button type="button" className="ut-cell-button" onClick={() => onAgent?.("pending", producer.id)}>{formatNumber(producer.pending_units)}</button></td>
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

function BrandKit({ config, aiStudio }) {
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
      {aiStudio ? (
        <Panel title="Flyers and posts">
          <p>Posts, fliers and postcards are made in AI Studio, with the agent brand skill.</p>
          <NavLink className="ut-button primary" to="/ai-studio">Open AI Studio</NavLink>
        </Panel>
      ) : null}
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

        {SUNBURST_GROUPS.map((group) => (
          <div className="ut-sb-group" key={group.key}>
            <h3>{group.label}</h3>
            <div className="ut-sb-cards">
              {group.prompts.map((p) => (
                <button type="button" className="ut-sb-card" key={p.title}
                        onClick={() => open(p.prompt)}>
                  <span className="ut-kicker">{group.label}</span>
                  <strong>{p.title}</strong>
                  <em>{p.note}</em>
                  <span className="ut-sb-open">
                    {copied === p.prompt ? "Copied — paste it in ↗" : "Open in Sunburst →"}
                  </span>
                </button>
              ))}
            </div>
          </div>
        ))}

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
  const [wtd, setWtd, , wtdSaveError] = useScopedState("wtd", day, DEFAULT_WTD, ready);
  const [training, setTraining, trainingLoaded] = useScopedState("training", "global", DEFAULT_PROGRESS, ready);
  const [onboarding, setOnboarding, onboardingLoaded] = useScopedState("onboarding", "global", DEFAULT_PROGRESS, ready);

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
        <Route path="/" element={<Home config={boot.config} wtd={wtd} training={training} trainingLoaded={trainingLoaded} onboarding={onboarding} onboardingLoaded={onboardingLoaded} me={boot.me} canConfigure={boot.canConfigure} />} />
        <Route path="/tools" element={<Tools config={boot.config} canConfigure={boot.canConfigure} />} />
        <Route path="/wtd" element={<WinTheDay state={wtd} setState={setWtd} saveError={wtdSaveError} config={boot.config} canConfigure={boot.canConfigure} />} />
        <Route path="/wtd/:tab" element={<WinTheDay state={wtd} setState={setWtd} saveError={wtdSaveError} config={boot.config} canConfigure={boot.canConfigure} />} />
        <Route path="/follow-ups" element={<FollowUpsPage me={boot.me} canConfigure={boot.canConfigure} />} />
        <Route path="/training" element={<Library state={training} loaded={trainingLoaded} config={boot.config} canConfigure={boot.canConfigure} />} />
        <Route path="/training/:courseId" element={<Course state={training} loaded={trainingLoaded} config={boot.config} onStarted={boot.reload} />} />
        <Route path="/training/:courseId/:lessonId" element={<Lesson state={training} setState={setTraining} config={boot.config} canConfigure={boot.canConfigure} />} />
        <Route path="/p/:pageKey" element={<AuthoredPage config={boot.config} />} />
        <Route path="/onboarding" element={<First30 state={onboarding} setState={setOnboarding} loaded={onboardingLoaded} training={training} trainingLoaded={trainingLoaded} config={boot.config} me={boot.me} />} />
        <Route path="/search" element={<SearchResults config={boot.config} />} />
        <Route path="/sops" element={<Sops config={boot.config} canConfigure={boot.canConfigure} />} />
        <Route path="/sops/:id" element={<Procedure config={boot.config} />} />
        <Route path="/numbers" element={<Numbers config={boot.config} me={boot.me} canConfigure={boot.canConfigure} />} />
        <Route path="/calendar" element={<Calendar config={boot.config} canConfigure={boot.canConfigure} saveConfig={boot.saveConfig} />} />
        <Route path="/marketing" element={<Marketing config={boot.config} canConfigure={boot.canConfigure} />} />
        <Route path="/directory" element={<WhosWho config={boot.config} canConfigure={boot.canConfigure} />} />
        <Route path="/directory/:id" element={<WhosWhoProfile config={boot.config} />} />
        <Route path="/settings" element={<MySettings />} />
        <Route path="/brand" element={<BrandKit config={boot.config} aiStudio={boot.me?.tenant === "utah-life"} />} />
        <Route path="/ai-studio" element={<AIStudio />} />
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
