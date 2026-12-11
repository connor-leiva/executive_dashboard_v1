/* Pick, by GoHighLevel id, the stages each Forum step counts and the calendars and team members
   whose appointments are booked calls. An id survives a rename (an event-prefixed "City VIP: Call
   Booked" becoming "VIP: Call Booked"), where a typed name stops matching. The lists come from a
   read-only route (GET against GoHighLevel), which also checks the SAVED settings against them;
   the picks are saved with the rest of the Forum funnel. Nothing in GoHighLevel changes. */
import { useState } from "react";

import { API_BASE, getJSON } from "../api";
import { C } from "./adsTokens.js";
import { sampleBookingOptions } from "./sampleAds.js";
import { Btn } from "./ui.jsx";

// Each step's picked-id setting, in the order they happen.
export const STAGE_STEPS = [
  ["requests", "seat_request_stage_ids", "Seat request"],
  ["booked", "booked_stage_ids", "Booked call"],
  ["paid", "paid_stage_ids", "Paid seat"],
];

export default function GhlPickers({ accountId, picks, labels, onChange, sync, stageCheck }) {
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
      setErr(e.message || "Could not load the GoHighLevel lists.");
    } finally {
      setBusy(false);
    }
  }

  function toggle(key, id) {
    const list = picks[key] || [];
    onChange({ [key]: list.includes(id) ? list.filter((x) => x !== id) : [...list, id] });
  }

  const nStages = STAGE_STEPS.reduce((n, [, key]) => n + (picks[key] || []).length, 0);
  const nCal = (picks.booking_calendar_ids || []).length;
  const nUser = (picks.booking_user_ids || []).length;
  // Before the lists are loaded, the last sync's check; once loaded, a fresh check of the saved settings.
  const check = opts?.checks || stageCheck;
  return (
    <div className="ax-stack" style={{ gap: 10 }}>
      <span className="ax-label">GoHighLevel stages, calendars and team members</span>
      <span className="ax-meta">
        Picked by id, so a stage or calendar renamed in GoHighLevel keeps counting. A row synced
        before stage ids were stored still counts by the older names further down.
      </span>
      {sync?.summary && <span className="ax-meta" role="status">{sync.summary}</span>}
      <CheckNotes check={check} fromSync={!opts?.checks && !!stageCheck} />
      <div>
        <Btn disabled={busy} onClick={load}>{opts ? "Reload the lists" : "Load stages and calendars"}</Btn>
        {!opts && (
          <span className="ax-meta" style={{ marginLeft: 8 }}>
            {nStages + nCal + nUser
              ? `${nStages} stage${nStages === 1 ? "" : "s"}, ${nCal} calendar${nCal === 1 ? "" : "s"} and ${nUser} team member${nUser === 1 ? "" : "s"} picked.`
              : "Nothing picked yet."}
          </span>
        )}
      </div>
      {err && <span className="ax-meta" role="alert">{err}</span>}
      {(opts?.warnings || []).map((w) => <span key={w} className="ax-meta" role="status">{w}</span>)}
      {opts && STAGE_STEPS.map(([step, key, fallback]) => (
        <StagePickList key={key} title={`${labels?.[step] || fallback} stages`} pipelines={opts.pipelines || []}
                       picked={picks[key] || []} toggle={(id) => toggle(key, id)} />
      ))}
      {opts && (
        <>
          <PickList title="Booking calendars" items={opts.calendars || []} picked={picks.booking_calendar_ids || []}
                    toggle={(id) => toggle("booking_calendar_ids", id)} />
          <PickList title="Booking team members" items={opts.users || []} picked={picks.booking_user_ids || []}
                    toggle={(id) => toggle("booking_user_ids", id)} />
        </>
      )}
    </div>
  );
}

function CheckNotes({ check, fromSync }) {
  const warnings = check?.warnings || [];
  const notes = check?.notes || [];
  if (!warnings.length && !notes.length) return null;
  return (
    <div className="ax-stack" role="alert"
         style={{ gap: 4, padding: "8px 10px", background: warnings.length ? C.warnBg : "transparent",
                  borderLeft: `3px solid ${warnings.length ? C.warnBar : C.line}`, borderRadius: 4 }}>
      <span className="ax-label">{fromSync ? "At the last GoHighLevel sync" : "Checked against GoHighLevel"}</span>
      {warnings.map((w) => <span key={w} className="ax-text" style={{ color: C.warnInk }}>{w}</span>)}
      {notes.map((n) => <span key={n} className="ax-meta">{n}</span>)}
    </div>
  );
}

function StagePickList({ title, pipelines, picked, toggle }) {
  // A saved id GoHighLevel no longer lists still shows, ticked, so it can be removed.
  const known = new Set(pipelines.flatMap((p) => (p.stages || []).map((st) => st.id)));
  const stale = picked.filter((id) => !known.has(id));
  return (
    <fieldset className="ax-stack" style={{ gap: 4, border: 0, padding: 0, margin: 0 }}>
      <legend className="ax-label" style={{ marginBottom: 4 }}>{title}</legend>
      {!pipelines.length && !stale.length && <span className="ax-meta">No pipelines listed.</span>}
      {pipelines.map((p) => (
        <div key={p.id} className="ax-stack" style={{ gap: 2 }}>
          <span className="ax-meta">{p.name}</span>
          {(p.stages || []).map((st) => (
            <Check key={st.id} checked={picked.includes(st.id)} onChange={() => toggle(st.id)} label={st.name} />
          ))}
        </div>
      ))}
      {stale.map((id) => (
        <Check key={id} checked onChange={() => toggle(id)} label={`${id} (saved, not in GoHighLevel any more)`} />
      ))}
    </fieldset>
  );
}

function PickList({ title, items, picked, toggle }) {
  const known = new Set(items.map((x) => x.id));
  const rows = [...items, ...picked.filter((id) => !known.has(id)).map((id) => ({ id, name: null }))];
  return (
    <fieldset className="ax-stack" style={{ gap: 4, border: 0, padding: 0, margin: 0 }}>
      <legend className="ax-label" style={{ marginBottom: 4 }}>{title}</legend>
      {!rows.length && <span className="ax-meta">None listed.</span>}
      {rows.map((x) => (
        <Check key={x.id} checked={picked.includes(x.id)} onChange={() => toggle(x.id)}
               label={x.name || `${x.id} (saved, not in GoHighLevel's list)`} />
      ))}
    </fieldset>
  );
}

function Check({ checked, onChange, label }) {
  return (
    <label className="ax-text" style={{ display: "flex", alignItems: "center", gap: 8, cursor: "pointer" }}>
      <input type="checkbox" checked={checked} onChange={onChange} />
      <span>{label}</span>
    </label>
  );
}
