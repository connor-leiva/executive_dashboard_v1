/* The Forum — Event section (FORUM-EVENT-SPEC.md Phase 5).

   The Forum runs four in-person events a year and they are its sales funnel: guests register as
   $2,500 VIP attendees, experience the room, and are upsold into a yearly membership. This tab
   answers the two questions that follow — are we filling the room, and are the guests
   converting.

   Everything is server-computed (compute_event); nothing is derived here. Colours come from
   theme.js tokens only. The hero number deliberately disagrees with the funnel row beneath it:
   guests are counted from the RSVP TAG and the funnel counts opportunity STAGES, and the gap is
   people with no sale open — which is the point, so it is labelled rather than reconciled away. */
import { createContext, useContext, useEffect, useRef, useState } from "react";
import { T, alpha, usd } from "./theme.js";
import { getJSON, postJSON, putJSON } from "./api.js";

/* Every number is a drill target. The context carries the opener so a nested figure can trigger
   it without prop-threading. */
const DrillCtx = createContext(null);
function Num({ metric, children, title }) {
  const open = useContext(DrillCtx);
  if (!open || !metric) return <>{children}</>;
  return (
    <span className="num" role="button" tabIndex={0} title={title || "Drill in"}
      onClick={(e) => { e.stopPropagation(); open(metric); }}
      onKeyDown={(e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); open(metric); } }}>
      {children}
    </span>
  );
}

/* A money figure with no price configured is an EM DASH, never $0. Zero reads as a result
   ("we booked nothing"); a dash reads as an absence ("nobody has priced this"). */
const money = (v) => (v == null ? "—" : usd(v));
const pct = (v) => (v == null ? "—" : `${Math.round(v * 100)}%`);

const STATE_TONE = {
  behind: { bg: T.poppy, fg: T.white, label: "Behind pace" },
  onpace: { bg: T.meadowBg, fg: T.meadowInk, label: "On pace" },
  ahead: { bg: T.meadowBg, fg: T.meadowInk, label: "Ahead of pace" },
  done: { bg: T.page, fg: T.tertiary, label: "Event has passed" },
  pending: { bg: T.page, fg: T.tertiary, label: "No pace curve set" },
};

function Stat({ label, value, sub, metric }) {
  return (
    <div className="ev-stat">
      <div className="ev-stat-l">{label}</div>
      <div className="ev-stat-v"><Num metric={metric}>{value}</Num></div>
      {sub && <div className="ev-stat-s">{sub}</div>}
    </div>
  );
}

/* ── the drill drawer ───────────────────────────────────────────────────────────────────── */
function Drawer({ businessKey, eventId, metric, onClose, usingSample }) {
  const [d, setD] = useState(null);
  const [err, setErr] = useState(null);

  useEffect(() => {
    if (!metric) return;
    if (usingSample) { setErr("sample"); return; }
    setD(null); setErr(null);
    getJSON(`/businesses/${businessKey}/events/${eventId}/drill/${encodeURIComponent(metric)}`)
      .then(setD)
      .catch((e) => setErr(e?.detail || e?.message || "Could not open this one."));
  }, [metric, businessKey, eventId, usingSample]);

  if (!metric) return null;
  return (
    <div className="drx-scrim" onClick={onClose}>
      <div className="drx" onClick={(e) => e.stopPropagation()} role="dialog" aria-modal="true">
        <div className="drx-head">
          <span className="drx-title">{d?.title || "Loading…"}</span>
          <button className="drx-x" onClick={onClose} aria-label="Close">✕</button>
        </div>
        <div className="drx-body">
          {err === "sample" && <div className="drx-note">Sample data — connect the API to drill in.</div>}
          {err && err !== "sample" && <div className="drx-note">{err}</div>}
          {d && (
            <>
              <div className="drx-sub">{d.subtitle}</div>
              {d.rows?.length === 0 && <div className="drx-empty">Nobody here yet.</div>}
              {d.rows?.length > 0 && (
                <div className="drx-tblwrap">
                  <table className="drx-tbl">
                    <thead><tr>{["Name", "Stage", "Paid", "Rep", "Invited by"].map((c) => <th key={c}>{c}</th>)}</tr></thead>
                    <tbody>
                      {d.rows.map((r, i) => (
                        <tr key={i}>
                          <td>{r.name}{r.comped ? " · comped" : ""}</td>
                          <td>{r.stage}</td>
                          <td>{r.paid || "—"}</td>
                          <td>{r.rep}</td>
                          <td>{r.invited_by}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </>
          )}
        </div>
      </div>
    </div>
  );
}

/* ── settings ───────────────────────────────────────────────────────────────────────────── */
const TAG_HELP = "One per line. Guest tags match as substrings, so “…guest rsvp” also catches " +
                 "“…guest rsvp paid”. Member tags match exactly.";

/* The sale rows, in the order the tab shows them, plus the stages that sit beside the sale.
   Keys match the server. Call booked ships with the line "call booked", which nothing in the
   older funnel contains; a blank box matches nothing. */
const STAGE_ROWS = [
  ["optin", "Opt-in"],
  ["booked", "Call booked"],
  ["registered", "VIP guests"],
  ["attending", "Attending"],
  ["deciding", "Contract sent"],
  ["committed", "Payment received"],
  ["converted", "Members"],
  ["leads", "Leads"],
  ["nurture", "Nurture"],
  ["lost", "Lost"],
];

function stageText(map) {
  const out = {};
  for (const [key] of STAGE_ROWS) out[key] = ((map || {})[key] || []).join("\n");
  return out;
}

const ADS_DEFAULTS = { ads_brand_group: "", ads_start_on: "", member_conversion_rate: "",
  member_annual_value: "", seat_margin_pct: 100, min_paid_seats_for_trend: 5,
  scope_to_event: false, opportunity_sources: "" };
const numOrNull = (v) => (v === "" || v == null ? null : Number(v));

function SettingsDrawer({ businessKey, cfg, onSaved, onClose, canPersist, adsGroups, adsSources }) {
  const [f, setF] = useState(() => ({ ...cfg }));
  const [ads, setAds] = useState(() => {
    const saved = cfg.ads_settings || {};
    return { ...ADS_DEFAULTS, ...Object.fromEntries(Object.entries(saved).map(([k, v]) => [k, v ?? ""])),
             scope_to_event: saved.scope_to_event === true,
             opportunity_sources: (saved.opportunity_sources || []).join("\n") };
  });
  const sourceLines = String(ads.opportunity_sources || "").split("\n").map((x) => x.trim()).filter(Boolean);
  const addSource = (src) => setAds((p) => ({ ...p, opportunity_sources: [...sourceLines, src].join("\n") }));
  const setAd = (k) => (e) => setAds((p) => ({ ...p, [k]: e.target.value }));
  const [stages, setStages] = useState(() => stageText(cfg.stage_map));
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState(null);
  const set = (k) => (e) => setF((p) => ({ ...p, [k]: e.target.value }));
  const lines = (v) => (Array.isArray(v) ? v.join("\n") : "");
  const toLines = (k) => (e) =>
    setF((p) => ({ ...p, [k]: e.target.value.split("\n").map((x) => x.trim()).filter(Boolean) }));

  const save = async () => {
    setBusy(true); setErr(null);
    try {
      await putJSON(`/businesses/${businessKey}/events/${cfg.id}`, {
        name: f.name, slug: f.slug, status: f.status,
        starts_on: f.starts_on || null, ends_on: f.ends_on || null,
        window_start: f.window_start || null, window_end: f.window_end || null,
        venue: f.venue || null,
        guest_goal: f.guest_goal === "" || f.guest_goal == null ? null : Number(f.guest_goal),
        member_goal: f.member_goal === "" || f.member_goal == null ? null : Number(f.member_goal),
        vip_price: f.vip_price === "" || f.vip_price == null ? null : Number(f.vip_price),
        guest_tags: f.guest_tags, member_tags: f.member_tags, declined_tags: f.declined_tags,
        pipeline_match: f.pipeline_match, comp_tag_match: f.comp_tag_match,
        paid_tags: f.paid_tags || [], goal_basis: f.goal_basis || "paid",
        ads_settings: {
          ads_brand_group: ads.ads_brand_group || null,
          ads_start_on: ads.ads_start_on || null,
          member_conversion_rate: numOrNull(ads.member_conversion_rate),
          member_annual_value: numOrNull(ads.member_annual_value),
          seat_margin_pct: numOrNull(ads.seat_margin_pct) ?? 100,
          min_paid_seats_for_trend: numOrNull(ads.min_paid_seats_for_trend) ?? 5,
          scope_to_event: !!ads.scope_to_event,
          opportunity_sources: sourceLines,
        },
        stage_map: {
          ...(f.stage_map || {}),
          ...Object.fromEntries(STAGE_ROWS.map(([key]) => [
            key, stages[key].split("\n").map((x) => x.trim()).filter(Boolean),
          ])),
        },
      });
      onSaved?.(); onClose();
    } catch (e) {
      setErr(e?.detail || e?.message || "Could not save.");
    } finally { setBusy(false); }
  };

  const Field = ({ label, help, children }) => (
    <label className="ev-field">
      <span className="ev-field-l">{label}</span>
      {children}
      {help && <span className="ev-field-h">{help}</span>}
    </label>
  );

  return (
    <div className="drx-scrim" onClick={onClose}>
      <div className="drx" onClick={(e) => e.stopPropagation()} role="dialog" aria-modal="true">
        <div className="drx-head">
          <span className="drx-title">Event settings</span>
          <button className="drx-x" onClick={onClose} aria-label="Close">✕</button>
        </div>
        <div className="drx-body">
          <Field label="Name"><input value={f.name || ""} onChange={set("name")} /></Field>
          <Field label="Key" help="Short identifier, e.g. q4-2026.">
            <input value={f.slug || ""} onChange={set("slug")} />
          </Field>
          <Field label="Venue"><input value={f.venue || ""} onChange={set("venue")} /></Field>
          <div className="ev-row2">
            <Field label="Starts"><input type="date" value={f.starts_on || ""} onChange={set("starts_on")} /></Field>
            <Field label="Ends"><input type="date" value={f.ends_on || ""} onChange={set("ends_on")} /></Field>
          </div>
          <div className="ev-row2">
            <Field label="Selling from"><input type="date" value={f.window_start || ""} onChange={set("window_start")} /></Field>
            <Field label="Selling until"><input type="date" value={f.window_end || ""} onChange={set("window_end")} /></Field>
          </div>
          <Field label="Seat goal" help="How many seats you are aiming for, e.g. 50.">
            <input type="number" value={f.guest_goal ?? ""} onChange={set("guest_goal")} />
          </Field>
          <Field label="The goal counts" help="Paid seats: a paid tag or a ticket-price payment. All guests: every tagged guest, paid or not.">
            <select value={f.goal_basis || "paid"} onChange={set("goal_basis")}>
              <option value="paid">Paid seats</option>
              <option value="guests">All guests</option>
            </select>
          </Field>
          <Field label="VIP guest tags" help={TAG_HELP}>
            <textarea rows={2} value={lines(f.guest_tags)} onChange={toLines("guest_tags")} />
          </Field>
          <Field label="Paid seat tags"
                 help={`A guest with one of these tags is a paid seat. Empty means each guest tag + “ paid”${
                   (f.guest_tags || []).length ? `, e.g. “${String(f.guest_tags[0]).toLowerCase()} paid”` : ""}. A ticket-price payment counts too.`}>
            <textarea rows={2} value={lines(f.paid_tags)} onChange={toLines("paid_tags")} />
          </Field>
          <Field label="Member registration tags" help="Members attending. Never derived by subtracting guests.">
            <textarea rows={2} value={lines(f.member_tags)} onChange={toLines("member_tags")} />
          </Field>
          <Field label="Not-attending tags" help="Optional. Drives the “declined” figure only.">
            <textarea rows={2} value={lines(f.declined_tags)} onChange={toLines("declined_tags")} />
          </Field>
          <Field label="Pipelines" help="Substrings of the GHL pipeline name. More than one may feed an event.">
            <textarea rows={2} value={lines(f.pipeline_match)} onChange={toLines("pipeline_match")} />
          </Field>
          <p className="ev-field-h">
            The sale rows match stage names. One name per line. A stage counts on that row when
            its name contains the line, ignoring capitals. Opt-in already matches any stage
            containing “opt-in”, including Dallas VIP: Opt-In (cart open), and Call booked
            matches any stage containing “call booked”, including Dallas VIP: Call Booked.
            Changing the tags above re-reads GoHighLevel straight away; people from the old
            tags stop counting at once and are kept, not deleted.
          </p>
          {STAGE_ROWS.map(([key, label]) => (
            <Field key={key} label={`${label} stages`}>
              <textarea rows={3} aria-label={`${label} stages`} value={stages[key] || ""}
                        onChange={(e) => setStages((p) => ({ ...p, [key]: e.target.value }))} />
            </Field>
          ))}
          <Field label="Comped tag contains" help="A tag containing this marks a guest as comped.">
            <input value={f.comp_tag_match || ""} onChange={set("comp_tag_match")} />
          </Field>
          <Field label="VIP ticket price"
                 help="Optional, e.g. 997. A one-off payment of this amount marks a guest as paid. Leave empty and every money figure shows a dash.">
            <input type="number" value={f.vip_price ?? ""} onChange={set("vip_price")} />
          </Field>
          <p className="ev-field-h" style={{ marginTop: 8 }}>
            Ads beside the seat goal. Pick the Ads brand group whose Meta spend belongs to this
            event; leave it empty to hide the ad tiles. Nothing here changes anything in Meta.
          </p>
          <Field label="Ads brand group" help="The group from Ads > Settings > Grouping, e.g. a city's Forum campaigns.">
            <select value={ads.ads_brand_group || ""} onChange={setAd("ads_brand_group")}>
              <option value="">None (hide the ad tiles)</option>
              {[...new Set([...(adsGroups || []), ads.ads_brand_group].filter(Boolean))].map((g) => (
                <option key={g} value={g}>{g}</option>
              ))}
            </select>
          </Field>
          <Field label="Ads started on" help="Spend counts from this day. Empty uses the selling window start.">
            <input type="date" value={ads.ads_start_on || ""} onChange={setAd("ads_start_on")} />
          </Field>
          <Field label="Paid seats before a cost per seat shows" help="Below this the tile says Too early. Default 5.">
            <input type="number" min="1" value={ads.min_paid_seats_for_trend ?? ""} onChange={setAd("min_paid_seats_for_trend")} />
          </Field>
          <div className="ev-row2">
            <Field label="Guests who become members" help="A share from 0 to 1, e.g. 0.2.">
              <input type="number" step="0.01" min="0" max="1" value={ads.member_conversion_rate ?? ""}
                     onChange={setAd("member_conversion_rate")} />
            </Field>
            <Field label="A member's yearly value" help="Dollars.">
              <input type="number" min="0" value={ads.member_annual_value ?? ""} onChange={setAd("member_annual_value")} />
            </Field>
          </div>
          <Field label="Margin kept (%)" help="Break-even per seat = ticket price + share who join × yearly value × margin. Shown only when all three and the ticket price are set.">
            <input type="number" min="0" max="100" value={ads.seat_margin_pct ?? ""} onChange={setAd("seat_margin_pct")} />
          </Field>
          <p className="ev-field-h" style={{ marginTop: 8 }}>
            Whose people the Ads funnel counts. GoHighLevel&apos;s stage names are shared by every
            event, so turn this on to count only this event&apos;s opportunities: those whose
            opportunity source is listed below, or contacts with this event&apos;s guest, member or
            paid tags. Off counts everyone in the picked stages, as before.
          </p>
          <label className="ev-check">
            <input type="checkbox" checked={!!ads.scope_to_event}
                   onChange={(e) => setAds((p) => ({ ...p, scope_to_event: e.target.checked }))} />
            <span className="ev-field-l">Count only this event&apos;s people in Ads</span>
          </label>
          <Field label="GoHighLevel opportunity sources"
                 help="One per line, as GoHighLevel shows the opportunity's source. Capitals and spacing are ignored.">
            <textarea rows={2} value={ads.opportunity_sources || ""} onChange={setAd("opportunity_sources")} />
          </Field>
          {(adsSources || []).some((x) => !sourceLines.some((l) => l.toLowerCase() === x.source.toLowerCase())) && (
            <div className="ev-field">
              <span className="ev-field-h">Sources on synced opportunities (click to add):</span>
              <div style={{ display: "flex", flexWrap: "wrap", gap: 6 }}>
                {(adsSources || [])
                  .filter((x) => !sourceLines.some((l) => l.toLowerCase() === x.source.toLowerCase()))
                  .slice(0, 12).map((x) => (
                    <button key={x.source} type="button" className="ev-btn" onClick={() => addSource(x.source)}>
                      {x.source} ({x.opportunities})
                    </button>
                  ))}
              </div>
            </div>
          )}
          {err && <div className="ev-err">{err}</div>}
          <div className="ev-actions">
            <button className="ev-btn" onClick={onClose}>Cancel</button>
            <button className="ev-btn ev-btn-go" onClick={save}
                    disabled={!canPersist || busy}
                    title={canPersist ? "" : "Read-only — sample data, or you do not have edit access."}>
              {busy ? "Saving…" : canPersist ? "Save" : "Read-only"}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}

/* ── the ads beside the seat goal ─────────────────────────────────────────────────────────
   Server-computed (forum_event_ads.py), shown only once the event names an Ads brand group.
   Below the event's minimum paid seats a cost per seat is noise, so it reads "Too early" and the
   raw spend and count still show. */
const perDay = (v) => (v == null ? "—" : `${v.toFixed(v < 10 ? 2 : 1)}/day`);

function AdsTiles({ a, goal }) {
  const cost = a.cost_per_paid || {};
  const paid = a.paid || {};
  const pace = a.pace || {};
  const differ = cost.tied != null && cost.all != null && cost.tied !== cost.all;
  const costSub = a.too_early ? a.too_early_note : [
    `${paid.tied ?? 0} of ${paid.all ?? 0} paid seats tied to an ad`,
    differ ? `${money(cost.all)} across all paid seats` : null,
    a.break_even != null ? `do not exceed ${money(a.break_even)}` : null,
  ].filter(Boolean).join(" · ");
  const paceValue = pace.state === "closed" ? "Sales closed"
    : pace.needed_per_day == null ? "—" : `${perDay(pace.needed_per_day)} needed`;
  const paceSub = pace.state === "closed" ? null : [
    `last 7 days: ${pace.last7 ?? 0} (${perDay(pace.last7_per_day)})`,
    pace.close_on ? `sales close ${pace.close_on}` : "no close date set",
    pace.state === "behind" ? "behind" : pace.state === "on_pace" ? "on pace" : null,
  ].filter(Boolean).join(" · ");
  return (
    <>
      <div className="ev-card-h" style={{ margin: "4px 0 8px" }}>
        Ads · {a.brand_group}{a.start_on ? ` · since ${a.start_on}` : ""}
      </div>
      <div className="ev-grid">
        <Stat label="Ad spend to date" value={usd(a.spend ?? 0)}
              sub={`${paid.all ?? 0} paid seat${paid.all === 1 ? "" : "s"} so far`} />
        <Stat label="Cost per paid seat"
              value={a.too_early ? "Too early" : cost.tied == null ? "—" : money(cost.tied)}
              sub={costSub} />
        <Stat label="Seats still needed" value={a.seats_needed ?? "—"}
              sub={goal ? `to reach ${goal}` : "no seat goal set"} />
        <Stat label="Projected spend to reach goal"
              value={a.projected_spend == null ? (a.too_early ? "Too early" : "—") : money(a.projected_spend)}
              sub={a.projected_note} />
        <Stat label="Pace" value={paceValue} sub={paceSub} />
        {a.break_even != null && (
          <Stat label="Break-even cost per seat" value={money(a.break_even)}
                sub={[a.break_even_note,
                      a.over_break_even == null ? null
                        : a.over_break_even ? "cost per tied seat is over it" : "cost per tied seat is under it",
                ].filter(Boolean).join(" ")} />
        )}
      </div>
    </>
  );
}

/* ── the section ────────────────────────────────────────────────────────────────────────── */
export default function EventSection({ data, usingSample, role, businessKey = "springb", onSaved }) {
  const [metric, setMetric] = useState(null);
  const [settings, setSettings] = useState(false);
  const isEditor = !role || role === "owner" || role === "admin";
  const canPersist = isEditor && !usingSample;

  const ev = data.event || {};
  const r = data.registration || {};
  const rev = data.revenue || {};
  const tone = STATE_TONE[r.state] || STATE_TONE.pending;
  const barPct = Math.min(100, Math.round((r.pct_to_goal || 0) * 100));
  const expectedPct = r.expected_pct == null ? null : Math.min(100, Math.round(r.expected_pct * 100));
  const sync = data.sync || {};
  const paidBasis = (r.goal_basis || "guests") === "paid";
  const tracksMembers = r.members_registered != null;
  const [refreshNote, setRefreshNote] = useState(null);
  const reloadRef = useRef(onSaved);
  reloadRef.current = onSaved;
  const polls = useRef(0);

  // After the tags change the server re-reads GoHighLevel in the background. Look again every
  // 15 seconds, at most 20 times, until the new list has landed.
  useEffect(() => {
    if (!sync.refreshing || usingSample) { polls.current = 0; return undefined; }
    if (polls.current >= 20) return undefined;
    const t = setTimeout(() => { polls.current += 1; reloadRef.current?.(); }, 15000);
    return () => clearTimeout(t);
  }, [sync.refreshing, usingSample, data]);

  async function refreshNow() {
    setRefreshNote("Re-reading GoHighLevel…");
    try {
      await postJSON(`/businesses/${businessKey}/events/${ev.id}/refresh`, {});
      setTimeout(() => { onSaved?.(); setRefreshNote(null); }, 12000);
    } catch (e) {
      setRefreshNote(e?.detail || e?.message || "Could not start a refresh.");
    }
  }

  return (
    <DrillCtx.Provider value={setMetric}>
      <div className="evt">
        <style>{`
        .evt { padding:18px 20px 28px; }
        .evt .num { cursor:pointer; border-radius:3px; box-shadow:inset 0 -1px 0 ${alpha(T.muted, 0)};
          transition:box-shadow .12s ease; }
        .evt .num:hover { box-shadow:inset 0 -1.5px 0 currentColor; }
        .evt .num:focus-visible { outline:2px solid ${T.petal}; outline-offset:2px; }

        .evt .ev-head { display:flex; align-items:flex-start; justify-content:space-between; gap:14px;
          flex-wrap:wrap; margin-bottom:14px; }
        .evt .ev-title { font-family:var(--font-display); font-size:20px; font-weight:600; color:${T.ink};
          letter-spacing:-.02em; }
        .evt .ev-when { font-size:13px; color:${T.muted}; margin-top:2px; }
        .evt .ev-gear { border:1px solid ${T.line}; background:${T.white}; border-radius:9px; height:32px;
          padding:0 12px; font-size:13px; color:${T.secondary}; cursor:pointer; }

        .evt .ev-hero { border:1px solid ${T.line}; border-radius:16px; background:${T.white};
          padding:20px 22px; margin-bottom:14px; }
        .evt .ev-big { font-family:var(--font-display); font-size:44px; font-weight:600; color:${T.ink};
          letter-spacing:-.03em; line-height:1; font-variant-numeric:tabular-nums; }
        .evt .ev-of { font-size:15px; color:${T.muted}; font-weight:500; }
        .evt .ev-pill { display:inline-block; border-radius:999px; padding:3px 10px; font-size:12px;
          font-weight:600; }
        .evt .ev-track { position:relative; height:10px; border-radius:999px; background:${T.page};
          margin:14px 0 6px; overflow:hidden; }
        .evt .ev-fill { position:absolute; inset:0 auto 0 0; border-radius:999px; background:${T.evergreen}; }
        .evt .ev-exp { position:absolute; top:-3px; bottom:-3px; width:2px; background:${T.poppy}; }
        .evt .ev-legend { display:flex; justify-content:space-between; font-size:12px; color:${T.muted}; }

        .evt .ev-grid { display:grid; grid-template-columns:repeat(auto-fit,minmax(150px,1fr)); gap:12px;
          margin-bottom:14px; }
        .evt .ev-stat { border:1px solid ${T.line}; border-radius:12px; background:${T.white};
          padding:12px 14px; min-width:0; }
        .evt .ev-stat-l { font-size:12px; font-weight:600;
          color:${T.muted}; }
        .evt .ev-stat-v { font-family:var(--font-display); font-size:22px; font-weight:600; color:${T.ink};
          letter-spacing:-.02em; margin-top:3px; font-variant-numeric:tabular-nums; }
        .evt .ev-stat-s { font-size:12px; color:${T.muted}; margin-top:2px; }

        .evt .ev-card { border:1px solid ${T.line}; border-radius:14px; background:${T.white};
          padding:16px 18px; margin-bottom:14px; }
        .evt .ev-card-h { font-size:12px; font-weight:600;
          color:${T.muted}; margin-bottom:10px; }
        .evt .ev-step { display:flex; align-items:center; gap:10px; padding:7px 0; }
        .evt .ev-step-l { flex:0 0 132px; font-size:13px; color:${T.secondary}; }
        .evt .ev-step-bar { flex:1; height:8px; border-radius:999px; background:${T.page}; overflow:hidden; min-width:0; }
        .evt .ev-step-fill { height:100%; border-radius:999px; background:${T.meadow}; }
        .evt .ev-step-n { flex:0 0 46px; text-align:right; font-family:var(--font-display); font-weight:600;
          color:${T.ink}; font-variant-numeric:tabular-nums; }
        .evt .ev-note { font-size:12px; color:${T.muted}; line-height:1.55; margin-top:8px; }
        .evt .ev-warn { border-left:3px solid ${T.daffodil}; background:${T.daffodilBg}; border-radius:8px;
          padding:9px 12px; font-size:12px; color:${T.daffodilText}; margin-bottom:8px; }

        .evt .ev-field { display:block; margin-bottom:12px; }
        .evt .ev-field-l { display:block; font-size:12px; font-weight:600;
          color:${T.muted}; margin-bottom:4px; }
        .evt .ev-field input, .evt .ev-field textarea, .evt .ev-field select { width:100%; box-sizing:border-box;
          font-family:var(--font-text); font-size:13px; padding:7px 10px; border:1px solid ${T.line};
          border-radius:8px; color:${T.ink}; background:${T.white}; }
        .evt .ev-field-h { display:block; font-size:12px; color:${T.muted}; margin-top:4px; line-height:1.45; }
        .evt .ev-check { display:flex; align-items:center; gap:8px; margin-bottom:12px; cursor:pointer; }
        .evt .ev-check input { width:auto; margin:0; }
        .evt .ev-check .ev-field-l { margin:0; }
        .evt .ev-row2 { display:grid; grid-template-columns:1fr 1fr; gap:10px; }
        .evt .ev-actions { display:flex; justify-content:flex-end; gap:8px; margin-top:14px; }
        .evt .ev-btn { border:1px solid ${T.line}; background:${T.white}; border-radius:9px; height:32px;
          padding:0 14px; font-size:13px; color:${T.secondary}; cursor:pointer; }
        .evt .ev-btn-go { background:${T.evergreen}; color:${T.onDark}; border-color:${T.evergreen}; }
        .evt .ev-btn-go:disabled { opacity:.55; cursor:not-allowed; }
        .evt .ev-err { font-size:12px; color:${T.gapText}; margin-top:8px; }

        /* drill drawer — scoped under .evt so it cannot collide with the other sections'
           copies of these class names. */
        .evt .drx-scrim { position:fixed; inset:0; background:${alpha(T.evergreen, .32)}; z-index:60;
          display:flex; justify-content:flex-end; }
        .evt .drx { width:min(460px,92vw); height:100%; background:${T.white}; display:flex;
          flex-direction:column; box-shadow:-12px 0 40px ${alpha(T.evergreen, .2)}; }
        .evt .drx-head { display:flex; justify-content:space-between; align-items:center; padding:16px 20px;
          border-bottom:1px solid ${T.line}; background:${T.parchment}; }
        .evt .drx-title { font-family:var(--font-display); font-size:14px; font-weight:600; color:${T.ink}; }
        .evt .drx-x { border:none; background:none; font-size:15px; color:${T.slate}; cursor:pointer; }
        .evt .drx-body { padding:18px 20px; overflow-y:auto; }
        .evt .drx-sub { font-size:12px; color:${T.muted}; margin-bottom:10px; }
        .evt .drx-note { font-size:12px; color:${T.muted}; line-height:1.5; }
        .evt .drx-empty { font-size:13px; color:${T.muted}; padding:12px 0; }
        .evt .drx-tblwrap { overflow-x:auto; }
        .evt .drx-tbl { width:100%; border-collapse:collapse; font-size:12px; }
        .evt .drx-tbl th { text-align:left; font-size:12px; font-weight:600;
          color:${T.muted}; padding:6px 8px; border-bottom:1px solid ${T.line}; }
        .evt .drx-tbl td { padding:7px 8px; border-bottom:1px solid ${T.parchment}; color:${T.secondary}; }
        `}</style>

        <div className="ev-head">
          <div>
            <div className="ev-title">{ev.name || "Event"}</div>
            <div className="ev-when">
              {ev.starts_on ? new Date(`${ev.starts_on}T12:00:00`).toLocaleDateString("en-US",
                { weekday: "long", month: "long", day: "numeric" }) : "No date set"}
              {ev.venue ? ` · ${ev.venue}` : ""}
              {r.days_to_event != null && r.days_to_event >= 0 ? ` · ${r.days_to_event} days out` : ""}
            </div>
          </div>
          <div style={{ display: "flex", gap: 8 }}>
            {canPersist && <button className="ev-gear" onClick={refreshNow}>Refresh from GoHighLevel</button>}
            <button className="ev-gear" onClick={() => setSettings(true)}>Settings</button>
          </div>
        </div>

        {(sync.refreshing || refreshNote || sync.error || sync.last_synced_at) && (
          <div className="ev-note" style={{ marginTop: -6, marginBottom: 12 }}>
            {sync.refreshing
              ? "The tags changed. Re-reading GoHighLevel for the new list; people from the earlier tags are no longer counted. "
              : null}
            {refreshNote ? `${refreshNote} ` : null}
            {sync.error ? `Last sync failed: ${sync.error}. ` : null}
            {sync.last_synced_at
              ? `Last read from GoHighLevel ${new Date(sync.last_synced_at).toLocaleString("en-US", { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" })}.`
              : null}
          </div>
        )}

        {/* the hero: are we filling the room */}
        <div className="ev-hero">
          <div style={{ display: "flex", alignItems: "baseline", gap: 10, flexWrap: "wrap" }}>
            <span className="ev-big">
              <Num metric={paidBasis ? "event_paid" : "event_guests"}>{paidBasis ? (r.toward_goal ?? r.paid ?? 0) : (r.guests ?? 0)}</Num>
            </span>
            <span className="ev-of">of {r.goal ?? "—"} {paidBasis ? "paid seats" : "VIP guests"}</span>
            <span className="ev-pill" style={{ background: tone.bg, color: tone.fg }}>{tone.label}</span>
          </div>
          {paidBasis && (
            <div className="ev-when" style={{ marginTop: 6 }}>
              <Num metric="event_guests">{r.guests ?? 0}</Num> guests tagged ·{" "}
              <Num metric="event_unpaid">{r.unpaid ?? 0}</Num> not paid yet ·{" "}
              <Num metric="event_comped">{r.comped ?? 0}</Num> comped
            </div>
          )}
          <div className="ev-track">
            <div className="ev-fill" style={{ width: `${barPct}%` }} />
            {expectedPct != null && <div className="ev-exp" style={{ left: `${expectedPct}%` }}
                                         title={`Expected ${r.expected} by now`} />}
          </div>
          <div className="ev-legend">
            <span>{pct(r.pct_to_goal)} of goal</span>
            <span>{r.expected != null ? `expected ${r.expected} by now` : "no pace curve set"}</span>
          </div>
        </div>

        {data.ads?.enabled && <AdsTiles a={data.ads} goal={r.goal} />}

        <div className="ev-grid">
          <Stat label="Paid seats" value={r.paid ?? 0} metric="event_paid"
                sub={r.goal ? `${pct(r.goal ? (r.paid ?? 0) / r.goal : null)} of ${r.goal}` : null} />
          <Stat label="In the room" value={r.room ?? 0} metric="event_room"
                sub={tracksMembers ? `${r.guests ?? 0} guests + ${r.members_registered ?? 0} members` : `${r.guests ?? 0} guests · no member tag set`} />
          {tracksMembers && <Stat label="Members registered" value={r.members_registered ?? 0}
                metric="event_members_registered"
                sub={[
                  // Share of the membership, not of the room - "36 of 182" is the question
                  // somebody actually asks about member turnout.
                  r.members_total ? `${pct(r.members_registered_pct)} of ${r.members_total} members` : null,
                  r.members_declined != null
                    ? `${r.members_declined} said no${r.members_declined_pct != null ? ` (${pct(r.members_declined_pct)})` : ""}`
                    : null,
                ].filter(Boolean).join(" · ")} />}
          {/* The chase list. Neither registered nor declined - people who have not been asked,
              or were asked and never answered. It was only ever visible by subtracting two
              other tiles, which is not visible at all. */}
          {r.members_unanswered != null && (
            <Stat label="No answer yet" value={r.members_unanswered} metric="event_unanswered"
                  sub={[r.members_unanswered_pct != null ? `${pct(r.members_unanswered_pct)} of members` : null,
                        "not registered, not declined"].filter(Boolean).join(" · ")} />
          )}
          <Stat label="Paid / comped" value={`${r.paid ?? 0} / ${r.comped ?? 0}`} metric="event_paid" />
          <Stat label="Ticket revenue" value={money(rev.ticket_booked)} metric="event_paid"
                sub={ev.vip_price == null ? "no price set" : [
                  `${r.paid ?? 0} × ${usd(ev.vip_price)}`,
                  rev.ticket_collected != null ? `${money(rev.ticket_collected)} collected` : null,
                  rev.seat_goal_revenue != null ? `goal ${money(rev.seat_goal_revenue)}` : null,
                ].filter(Boolean).join(" · ")} />
        </div>

        {(data.warnings || []).length > 0 && (
          <div className="ev-card">
            <div className="ev-card-h">Needs a look</div>
            {r.guests_without_opp > 0 && (
              <div className="ev-warn">
                <Num metric="event_without_opp">{r.guests_without_opp}</Num> RSVP’d with no sale
                open — nobody is working them.
              </div>
            )}
            {r.guests_stage_conflict > 0 && (
              <div className="ev-warn">
                <Num metric="event_stage_conflict">{r.guests_stage_conflict}</Num> tagged as
                RSVP’d but parked or lost in the funnel.
              </div>
            )}
          </div>
        )}

        {/* the funnel: where the sale is, which is a different question from who is coming */}
        <div className="ev-card">
          <div className="ev-card-h">The sale</div>
          {(data.funnel || []).map((f) => {
            const max = Math.max(...(data.funnel || []).map((x) => x.count), 1);
            return (
              <div className="ev-step" key={f.key}>
                <span className="ev-step-l">{f.label}</span>
                <span className="ev-step-bar">
                  <span className="ev-step-fill" style={{ width: `${(f.count / max) * 100}%` }} />
                </span>
                <span className="ev-step-n">
                  <Num metric={`event_group_${f.key}`}>{f.count}</Num>
                </span>
              </div>
            );
          })}
          <div className="ev-note">
            The hero counts RSVP <b>tags</b>; this counts opportunity <b>stages</b>. They differ by
            the {r.guests_without_opp ?? 0} with no sale open and the {r.guests_stage_conflict ?? 0}
            {" "}parked in the funnel — which is the gap worth closing, not an error.
          </div>
        </div>

        <div className="ev-grid">
          <Stat label="Became members" value={rev.members ?? 0} metric="event_converted"
                sub={rev.conversion?.rate != null ? `${pct(rev.conversion.rate)} of guests` : "—"} />
          <Stat label="Membership ARR" value={money(rev.member_arr)}
                sub={ev.price_map && Object.keys(ev.price_map).length ? null : "no pricing set"} />
          <Stat label="Guests this week" value={data.momentum?.guests?.now ?? 0}
                sub={data.momentum?.guests?.was != null ? `was ${data.momentum.guests.was}` : null} />
          {data.momentum?.paid && (
            <Stat label="Paid seats this week" value={data.momentum.paid.now ?? 0}
                  sub={data.momentum.paid.was != null ? `was ${data.momentum.paid.was}` : null} />
          )}
        </div>

        <Drawer businessKey={businessKey} eventId={ev.id} metric={metric} usingSample={usingSample}
                onClose={() => setMetric(null)} />
        {settings && (
          <SettingsDrawer businessKey={businessKey} cfg={ev} canPersist={canPersist}
                          adsGroups={data.ads?.groups} adsSources={data.ads?.sources}
                          onSaved={onSaved} onClose={() => setSettings(false)} />
        )}
      </div>
    </DrillCtx.Provider>
  );
}
