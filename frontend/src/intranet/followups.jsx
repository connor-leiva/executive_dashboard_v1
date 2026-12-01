/* FOLLOW-UPS FROM FOLLOW UP BOSS, shared by Home's "Needs you today" and the Follow-ups page:
   the one request (GET /intranet/follow-ups), its re-read, and the words for each row and empty. */
import { useEffect, useState } from "react";
import { NavLink } from "react-router-dom";

import { API_BASE, getJSON } from "../api.js";
import { FOLLOW_UP_KINDS } from "./constants.js";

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
export const KIND_BY_KEY = Object.fromEntries(FOLLOW_UP_KINDS.map((k) => [k.key, k]));
export const HOME_ROWS = 6;
// Re-read while the page is open. The server refreshes from FUB every few minutes, so asking
// more often than that would only re-read the same rows.
export const FOLLOW_UP_POLL_MS = 5 * 60 * 1000;

// The offline preview has no server to ask. It shows the not-connected state, never invented
// leads -- check-no-mock-data.sh holds the portal to that.
export const OFFLINE_FOLLOW_UPS = {
  connection: { state: "not_connected", synced_at: null, sync_failed: false, error: null },
  rules: null, own: null, own_reason: null, team: null, viewing: null,
};

export function useFollowUps(agent) {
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

export function clockLabel(iso) {
  if (!iso) return "";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "";
  const today = new Date();
  const time = d.toLocaleTimeString(undefined, { hour: "numeric", minute: "2-digit" });
  if (d.toDateString() === today.toDateString()) return time;
  return `${d.toLocaleDateString(undefined, { month: "short", day: "numeric" })}, ${time}`;
}

export function agoLabel(iso) {
  if (!iso) return "";
  const minutes = Math.max(0, Math.round((Date.now() - new Date(iso).getTime()) / 60000));
  if (minutes < 60) return `${Math.max(minutes, 1)}m ago`;
  const hours = Math.round(minutes / 60);
  if (hours < 24) return `${hours}h ago`;
  return `${Math.round(hours / 24)}d ago`;
}

/* The task's day against the VIEWER's calendar, as every date in this portal is. */
export function dueLabel(task) {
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

export function quietLabel(iso) {
  if (!iso) return "";
  const days = Math.round((Date.now() - new Date(iso).getTime()) / 86400000);
  return `${days} days quiet`;
}

export function followUpWhen(item) {
  if (item.kind === "new_lead") return agoLabel(item.at);
  if (item.kind === "going_cold") return quietLabel(item.at);
  return dueLabel(item.task);
}

/* When a task is due, as the end of "Call due ...": "today", "at 2:00 PM", "yesterday". */
export function duePhrase(task) {
  const label = dueLabel(task);
  if (label.startsWith("Due ")) return label.slice(4);
  if (label === "Today") return "today";
  return label ? `at ${label}` : "";
}

export function followUpDetail(item) {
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
export const ALSO_PHRASE = { new_lead: "a new lead", overdue: "an overdue task",
                      due_today: "a task due today", going_cold: "going cold" };

export function FollowUpRow({ item }) {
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

export function FollowUpChips({ counts, rules }) {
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
export function followUpReason(data, me, canConfigure) {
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

export function SyncWarning({ conn }) {
  if (!conn?.sync_failed) return null;
  return (
    <p className="ut-fu-warning">
      {`The last Follow Up Boss sync failed${conn.error ? `: ${conn.error}` : ""}. `}
      {conn.synced_at ? `Showing what it had at ${clockLabel(conn.synced_at)}.` : ""}
    </p>
  );
}

export function followUpKicker(fu) {
  const conn = fu.data?.connection;
  if (!fu.data) return fu.status === "error" ? "Could not load" : "Checking Follow Up Boss";
  if (conn?.state === "not_connected") return "No CRM connected";
  if (conn?.state === "not_synced") return "Waiting for the first sync";
  if (conn?.sync_failed) return "Follow Up Boss · last sync failed";
  return `From Follow Up Boss · ${clockLabel(conn?.synced_at)}`;
}

export function TeamGlance({ crew, limit = 4 }) {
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

export function teamLine(r) {
  return [r.new_lead ? `${r.new_lead} new` : "", r.overdue ? `${r.overdue} overdue` : "",
          r.due_today ? `${r.due_today} today` : "", r.going_cold ? `${r.going_cold} cold` : ""]
    .filter(Boolean).join(" · ");
}
