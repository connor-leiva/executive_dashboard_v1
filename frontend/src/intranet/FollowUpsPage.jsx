/* FOLLOW-UPS, the full page (board Follow-Ups).
 *
 * Status tabs with counts, a search, an order, the list, and a drawer for one person. Everything
 * on it is what Follow Up Boss already told this app (GET /intranet/follow-ups): the name, the
 * stage, where the lead came from, the task and when it is due, and the last activity. The server
 * applies the rules and the permissions; this screen only filters and orders what it was given.
 *
 * NO CALL, TEXT OR EMAIL BUTTONS, on purpose. This app holds no phone number for a lead (see the
 * Lead model), and a call made from here would go around the CRM, where it is logged and where
 * "contacted" flips. The drawer's one action opens the person in Follow Up Boss.
 *
 * Mine and Team are still here: somebody whose role includes the team's follow-ups switches
 * between their own queue and the table of who has what, and opens any agent's queue from it.
 */
import { useEffect, useMemo, useState } from "react";
import { NavLink, useLocation, useNavigate } from "react-router-dom";

import { FOLLOW_UP_KINDS, FOLLOW_UP_SORTS } from "./constants.js";
import {
  ALSO_PHRASE, KIND_BY_KEY, KindChip, PersonIcon, SyncWarning, agoLabel, clockLabel, dueLabel,
  followUpDetail, followUpReason, followUpWhen, useFollowUps,
} from "./followups.jsx";
import { PageHead } from "./ui.jsx";
import { useLabel } from "./useAppearance.js";

const EXTERNAL = "M8 16 18 6M10 6h8v8";

function External() {
  return (
    <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9"
         strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={EXTERNAL} /></svg>
  );
}

const itemKey = (item) => `${item.kind}:${item.person?.id}`;
const nameOf = (item) => item.person?.name || "Unnamed Person";

/** Follow Up Boss itself, from the address of any person in the queue. */
function crmHome(queue) {
  const url = (queue?.items || []).find((item) => item.url)?.url;
  if (!url) return "";
  try { return new URL(url).origin; } catch { return ""; }
}

function sourceLine(conn) {
  if (conn?.sync_failed) return "From Follow Up Boss · the last sync failed";
  return `From Follow Up Boss${conn?.synced_at ? ` · updated ${agoLabel(conn.synced_at)}` : ""}`;
}

/* What the person needs, as one line: the task, or why they are on the list. */
function needOf(item) {
  const task = item.task;
  if (task) return task.name || task.type || "Task";
  if (item.kind === "new_lead") return "First contact";
  if (item.kind === "going_cold") return "A check-in";
  return "Follow up";
}

function whenLong(item) {
  if (item.kind === "new_lead") return item.at ? `Came in ${agoLabel(item.at)}, no first contact yet` : "No first contact yet";
  if (item.kind === "going_cold") return item.at ? `Last activity ${agoLabel(item.at)}` : "";
  const due = dueLabel(item.task);
  if (!due) return "";
  return due === "Today" ? "Due today" : due.startsWith("Due ") ? due : `Due today at ${due}`;
}

function dayLabel(iso) {
  if (!iso) return "";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "";
  return date.toLocaleDateString(undefined, { month: "short", day: "numeric", year: "numeric" });
}

function factsOf(item, owner) {
  const person = item.person || {};
  const also = (item.also || []).map((k) => ALSO_PHRASE[k] || k);
  return [
    ["Source", person.origin],
    ["Stage", person.stage],
    ["Task", item.task ? [item.task.type, item.task.name].filter(Boolean).filter((v, i, all) => all.indexOf(v) === i).join(": ") : ""],
    ["Due", item.task ? dueLabel(item.task).replace(/^Due /, "") : ""],
    ["Last Activity", dayLabel(person.last_activity_at)],
    ["Also", also.length ? also.join(", ") : ""],
    ["Assigned To", owner],
  ].filter(([, value]) => value);
}

function Drawer({ item, owner, onClose }) {
  const person = item.person || {};
  const under = [person.stage, person.origin].filter(Boolean).join(" · ");
  return (
    <aside className="ut-fx-drawer ut-dr" aria-label="Lead details">
      <div className="ut-fx-drawer-bar">
        <KindChip kind={item.kind} fixed={false} />
        <button type="button" className="ut-fx-close" onClick={onClose}>
          <span className="ut-fx-close-desk">Close</span>
          <span className="ut-fx-close-mob">All Follow-Ups</span>
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9"
               strokeLinecap="round" aria-hidden="true"><path d="M6 6l12 12M18 6 6 18" /></svg>
        </button>
      </div>
      <div className="ut-fx-drawer-top">
        <div className="ut-fx-who">
          <span className="ut-fx-avatar lg" aria-hidden="true"><PersonIcon size={24} /></span>
          <div>
            <h2>{nameOf(item)}</h2>
            {under ? <span>{under}</span> : null}
          </div>
        </div>
        <div className="ut-fx-need">
          <span className="ut-eb">What is needed</span>
          <strong>{needOf(item)}</strong>
          {whenLong(item) ? <span>{whenLong(item)}</span> : null}
        </div>
        {item.url ? (
          <a className="ut-button primary rf" href={item.url} target="_blank" rel="noreferrer noopener">
            Open In Follow Up Boss <External />
          </a>
        ) : null}
        <p className="ut-fx-hint">Call, text and email from Follow Up Boss, so the contact is logged there.</p>
      </div>
      <dl className="ut-fx-facts">
        {factsOf(item, owner).map(([key, value]) => (
          <div key={key}><dt>{key}</dt><dd>{value}</dd></div>
        ))}
      </dl>
    </aside>
  );
}

/* One queue: the tabs, the tools, the list and the drawer. `owner` names whose queue it is. */
function Queue({ queue, rules, conn, owner }) {
  const [filter, setFilter] = useState("all");
  const [query, setQuery] = useState("");
  const [sort, setSort] = useState("urgent");
  const [open, setOpen] = useState(null);

  const kinds = FOLLOW_UP_KINDS.filter((k) => k.key !== "going_cold"
    || rules?.cold_enabled || queue.counts?.going_cold);
  const tabs = [{ key: "all", label: "All Follow-Ups", count: queue.counts?.total || 0 },
    ...kinds.map((k) => ({ key: k.key, label: k.label, count: queue.counts?.[k.key] || 0 }))];

  const rows = useMemo(() => {
    const needle = query.trim().toLowerCase();
    const shown = queue.items.filter((item) => {
      if (filter !== "all" && item.kind !== filter && !(item.also || []).includes(filter)) return false;
      if (!needle) return true;
      return `${nameOf(item)} ${followUpDetail(item)} ${needOf(item)}`.toLowerCase().includes(needle);
    });
    if (sort === "urgent") return shown;
    const stamp = (item) => (item.at ? new Date(item.at).getTime() : 0);
    return [...shown].sort((a, b) => (sort === "newest" ? stamp(b) - stamp(a) : stamp(a) - stamp(b)));
  }, [queue.items, filter, query, sort]);

  const current = open ? queue.items.find((item) => itemKey(item) === open) : null;
  useEffect(() => { if (open && !current) setOpen(null); }, [open, current]);

  if (!queue.counts?.total) {
    return (
      <section className="ut-rf-empty">
        <svg width="36" height="36" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.3"
             strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" style={{ color: "var(--bar)" }}>
          <path d="M9 12l2 2 4-4m6 2a9 9 0 1 1-18 0 9 9 0 0 1 18 0z" />
        </svg>
        <h2>Caught Up</h2>
        <p>Nothing new, overdue or due today in Follow Up Boss.</p>
      </section>
    );
  }

  return (
    <div className={`ut-fx${current ? " open" : ""}`}>
      <div className="ut-fx-listside">
        <div className="ut-fx-tabs" role="tablist" aria-label="Filter by status">
          {tabs.map((tab) => (
            <button key={tab.key} type="button" role="tab" aria-selected={filter === tab.key}
                    className={filter === tab.key ? "on" : ""} onClick={() => setFilter(tab.key)}>
              <strong>{tab.count}{tab.key === "all" && queue.truncated ? "+" : ""}</strong>
              <span>{tab.label}</span>
              <i className="ut-grow" aria-hidden="true" />
            </button>
          ))}
        </div>

        <div className="ut-fx-tools">
          <label className="ut-fx-search">
            <svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8"
                 strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M11 18a7 7 0 1 0 0-14 7 7 0 0 0 0 14zm9 2-4-4" /></svg>
            <input type="search" aria-label="Search follow-ups" placeholder="Search by lead or task…"
                   value={query} onChange={(event) => setQuery(event.target.value)} />
          </label>
          <label className="ut-fx-sort">Sort
            <select aria-label="Sort follow-ups" value={sort} onChange={(event) => setSort(event.target.value)}>
              {FOLLOW_UP_SORTS.map((option) => <option key={option.key} value={option.key}>{option.label}</option>)}
            </select>
          </label>
          <span className="ut-fx-showing">Showing {rows.length} of {queue.items.length}</span>
        </div>
      </div>

      <div className="ut-fx-body">
        <section className="ut-rf-card ut-fx-list" aria-label="Follow-Ups">
          {rows.map((item) => {
            const key = itemKey(item);
            const what = followUpDetail(item) || needOf(item);
            return (
              <button key={key} type="button" className={`ut-fx-row${open === key ? " on" : ""}`}
                      aria-pressed={open === key} onClick={() => setOpen(key)}>
                <span className="ut-fx-avatar" aria-hidden="true"><PersonIcon /></span>
                <span className="ut-fx-main"><strong>{nameOf(item)}</strong><span>{what}</span></span>
                <span className="ut-fx-when">{followUpWhen(item)}</span>
                <KindChip kind={item.kind} />
                <svg className="ut-fx-chev" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor"
                     strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M9 6l6 6-6 6" /></svg>
              </button>
            );
          })}
          {!rows.length ? (
            <div className="ut-fx-none">
              <svg width="36" height="36" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.3"
                   strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                <path d="M9 12l2 2 4-4m6 2a9 9 0 1 1-18 0 9 9 0 0 1 18 0z" />
              </svg>
              <h2>Nothing Waiting Here</h2>
              <p>No follow-ups match this filter.</p>
              <button type="button" className="ut-button secondary rf"
                      onClick={() => { setFilter("all"); setQuery(""); }}>Show All Follow-Ups</button>
            </div>
          ) : null}
          <div className="ut-rf-wash-foot">
            {sourceLine(conn)}
            {queue.truncated ? ` · showing the first ${queue.items.length}, Follow Up Boss has the rest` : ""}
          </div>
        </section>
        {current ? <Drawer item={current} owner={owner} onClose={() => setOpen(null)} /> : null}
      </div>
    </div>
  );
}

function TeamTable({ crew, rules }) {
  const cold = rules?.cold_enabled || crew.counts.going_cold;
  const rows = crew.by_agent;
  return (
    <section className="ut-rf-card ut-fx-team">
      <div className="ut-fx-team-head">
        <h2>The Team</h2>
        <span>People waiting, per agent</span>
      </div>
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
    </section>
  );
}

function Notice({ title, children }) {
  return (
    <section className="ut-rf-empty">
      <h2>{title}</h2>
      <p>{children}</p>
    </section>
  );
}

export default function FollowUpsPage({ me, canConfigure }) {
  const location = useLocation();
  const navigate = useNavigate();
  const agent = new URLSearchParams(location.search).get("agent");
  const fu = useFollowUps(agent);
  const title = useLabel("follow-ups");
  const data = fu.data;
  const conn = data?.connection;
  const ready = conn?.state === "ready";
  const [tab, setTab] = useState(agent ? "team" : "mine");
  useEffect(() => { if (agent) setTab("team"); }, [agent]);
  const queue = data?.own;
  const crew = data?.team;
  const showTabs = Boolean(ready && queue && crew);
  const view = showTabs ? tab : (queue ? "mine" : "team");
  const rules = data?.rules;
  const home = crmHome(queue) || crmHome(data?.viewing);

  let body;
  if (!data) {
    body = fu.status === "error"
      ? (
        <section className="ut-rf-empty">
          <h2>Follow-Ups Could Not Be Loaded</h2>
          <p>Follow Up Boss did not answer. Nothing here has changed.</p>
          <button type="button" className="ut-button secondary rf" onClick={fu.reload}>Try Again</button>
        </section>
      )
      : (
        <section className="ut-rf-card ut-fx-loading" aria-busy="true" aria-label="Loading follow-ups">
          {[0, 1, 2, 3].map((i) => <span key={i} className="ut-sk" />)}
        </section>
      );
  } else if (!ready || (!queue && !crew)) {
    const state = conn?.state === "not_connected" ? "Follow Up Boss Is Not Connected"
      : conn?.state === "not_synced" ? "Waiting For The First Sync" : "No Follow-Ups To Show";
    body = <Notice title={state}>{followUpReason(data, me, canConfigure)}</Notice>;
  } else if (view === "mine") {
    body = <Queue queue={queue} rules={rules} conn={conn} owner={me?.name || ""} />;
  } else if (data.viewing) {
    const who = data.viewing.agent_id === "unassigned" ? "Unassigned" : data.viewing.name;
    body = (
      <>
        <p className="ut-fx-crumb">
          <button type="button" className="ut-link-button" onClick={() => navigate("/follow-ups")}>← The Team</button>
          <strong>{who}</strong>
          <span>{data.viewing.counts.total} waiting</span>
        </p>
        <Queue key={data.viewing.agent_id} queue={data.viewing} rules={rules} conn={conn}
               owner={data.viewing.agent_id === "unassigned" ? "" : data.viewing.name} />
      </>
    );
  } else {
    body = (
      <>
        <TeamTable crew={crew} rules={rules} />
        {data.own_reason ? <p className="ut-fu-note">{followUpReason(data, me, canConfigure)}</p> : null}
      </>
    );
  }

  const sub = ready && rules
    ? `Everyone waiting on you, most urgent first. New leads from the last ${rules.new_lead_days ?? 7} days, and tasks due today or overdue${rules.overdue_max_days ? ` within ${rules.overdue_max_days} days` : ""}.`
    : "Everyone waiting on you, most urgent first.";

  return (
    <div className="ut-rf ut-fx-page">
      <PageHead
        eyebrow={ready ? `${sourceLine(conn)}${conn?.synced_at ? ` (${clockLabel(conn.synced_at)})` : ""}` : "From Follow Up Boss"}
        title={title} sub={sub}
        actions={(
          <>
            {showTabs ? (
              <div className="ut-fx-scope" role="tablist" aria-label="Whose follow-ups">
                <button type="button" role="tab" aria-selected={view === "mine"} className={view === "mine" ? "on" : ""}
                        onClick={() => { setTab("mine"); if (agent) navigate("/follow-ups"); }}>Mine</button>
                <button type="button" role="tab" aria-selected={view === "team"} className={view === "team" ? "on" : ""}
                        onClick={() => setTab("team")}>Team</button>
              </div>
            ) : null}
            {home ? (
              <a className="ut-button secondary rf" href={home} target="_blank" rel="noreferrer noopener">
                Open Follow Up Boss <External />
              </a>
            ) : null}
          </>
        )} />
      <SyncWarning conn={conn} />
      {body}
    </div>
  );
}
