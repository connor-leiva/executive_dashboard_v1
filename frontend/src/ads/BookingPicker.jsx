/* Pick the GoHighLevel calendars and team members whose appointments count as a booked call.
   Picked by id, so a calendar named "The Forum: Discovery Call with ..." is still found when the
   name box would miss it. The lists come from a read-only route (GET against GoHighLevel); the
   picks are saved with the rest of the Forum funnel. Nothing in GoHighLevel changes. */
import { useState } from "react";

import { API_BASE, getJSON } from "../api";
import { sampleBookingOptions } from "./sampleAds.js";
import { Btn } from "./ui.jsx";

export default function BookingPicker({ accountId, calendarIds, userIds, onChange, sync }) {
  const [opts, setOpts] = useState(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState(null);

  async function load() {
    setBusy(true);
    setErr(null);
    try {
      if (!API_BASE) {
        setOpts(sampleBookingOptions);
        return;
      }
      setOpts(await getJSON(`/ads/booking-options?account=${encodeURIComponent(accountId || "")}`));
    } catch (e) {
      setErr(e.message || "Could not load the calendars.");
    } finally {
      setBusy(false);
    }
  }

  function toggle(kind, id) {
    const list = kind === "calendar" ? calendarIds : userIds;
    const next = list.includes(id) ? list.filter((x) => x !== id) : [...list, id];
    onChange(kind === "calendar" ? { calendarIds: next, userIds } : { calendarIds, userIds: next });
  }

  const picked = calendarIds.length + userIds.length;
  return (
    <div className="ax-stack" style={{ gap: 6 }}>
      <span className="ax-label">Booking calendars and team members</span>
      <span className="ax-meta">
        Appointments on a picked calendar, or assigned to a picked team member, count as a booked
        call. Picked by id, so a calendar whose name does not contain the person&apos;s name is still
        found. The names box below still works as a fallback.
      </span>
      {sync?.summary && <span className="ax-meta" role="status">{sync.summary}</span>}
      <div>
        <Btn disabled={busy} onClick={load}>{opts ? "Reload the lists" : "Load calendars and team members"}</Btn>
        {!opts && (
          <span className="ax-meta" style={{ marginLeft: 8 }}>
            {picked ? `${calendarIds.length} calendar${calendarIds.length === 1 ? "" : "s"} and ${userIds.length} team member${userIds.length === 1 ? "" : "s"} picked.` : "Nothing picked yet."}
          </span>
        )}
      </div>
      {err && <span className="ax-meta" role="alert">{err}</span>}
      {(opts?.warnings || []).map((w) => <span key={w} className="ax-meta" role="status">{w}</span>)}
      {opts && (
        <>
          <PickList title="Calendars" kind="calendar" items={opts.calendars || []} picked={calendarIds} toggle={toggle} />
          <PickList title="Team members" kind="user" items={opts.users || []} picked={userIds} toggle={toggle} />
        </>
      )}
    </div>
  );
}

function PickList({ title, kind, items, picked, toggle }) {
  // A saved id GoHighLevel no longer lists still shows, ticked, so it can be removed.
  const known = new Set(items.map((x) => x.id));
  const rows = [...items, ...picked.filter((id) => !known.has(id)).map((id) => ({ id, name: null }))];
  return (
    <fieldset className="ax-stack" style={{ gap: 4, border: 0, padding: 0, margin: 0 }}>
      <legend className="ax-label" style={{ marginBottom: 4 }}>{title}</legend>
      {!rows.length && <span className="ax-meta">None listed.</span>}
      {rows.map((x) => (
        <label key={x.id} className="ax-text" style={{ display: "flex", alignItems: "center", gap: 8, cursor: "pointer" }}>
          <input type="checkbox" checked={picked.includes(x.id)} onChange={() => toggle(kind, x.id)} />
          <span>{x.name || `${x.id} (saved, not in GoHighLevel's list)`}</span>
        </label>
      ))}
    </fieldset>
  );
}
