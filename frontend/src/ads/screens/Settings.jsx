import { useState } from "react";

import { API_BASE, patchJSON, postJSON } from "../../api";
import GhlPickers, { STAGE_STEPS } from "../GhlPickers.jsx";
import GroupingRules from "../GroupingRules.jsx";
import { Banner, Btn, Card, MoneyInput, PageTitle } from "../ui.jsx";

// The Forum's own defaults (The Forum Dallas, Feb 2027). The API sends the same list as
// forum_funnel.defaults; this copy is only for the offline preview.
const DEFAULT_FUNNEL = {
  pipelines: ["01.1 - Forum Main Sales Funnel"],
  seat_request_stages: ["Dallas VIP: Opt-In (cart open)"],
  seat_request_paths: ["/invitation", "/vip", "/guest-application"],
  booked_stages: ["Dallas VIP: Call Booked"],
  booking_calendars: ["Matt Griner"],
  paid_stages: [],
  paid_tags: ["forum dallas feb 2027 guest paid"],
  paid_amount: 997,
  booking_calendar_ids: [],
  booking_user_ids: [],
  seat_request_stage_ids: [],
  booked_stage_ids: [],
  paid_stage_ids: [],
  exclude_tags: [],
  exclude_email_contains: [],
  labels: {},
  learning_ends_on: null,
  verdict: {},
  weekly_readout: {},
};
const LIST_KEYS = ["pipelines", "seat_request_stages", "seat_request_paths", "booked_stages",
  "booking_calendars", "paid_stages", "paid_tags", "exclude_tags", "exclude_email_contains"];
// The step names on screen. Blank keeps the built-in name.
const LABEL_FIELDS = [
  ["requests", "Seat request"], ["booked", "Booked call"], ["paid", "Paid seat"], ["seats", "VIP guest seat"],
];
// The Working / Not working / Too early chip. Blank keeps the built-in default.
// The placeholder is the default the API reports (forum_funnel.verdict_defaults).
const VERDICT_FIELDS = [
  ["min_spend", "Minimum spend before judging ($)"],
  ["min_impressions", "Minimum impressions before judging"],
  ["min_leads", "Meta leads before cost per lead counts"],
  ["min_requests", "Seat requests before their cost counts"],
  ["min_paid", "Paid seats before their cost counts"],
  ["target_cost_per_request", "Target cost per seat request ($)"],
  ["target_cost_per_paid", "Target cost per paid seat ($)"],
];

// Meta action types compared with each step ("Meta saw N / GoHighLevel has M").
const META_STEPS = [["requests", "Seat requests"], ["booked", "Booked calls"], ["paid", "Paid seats"]];
const META_DEFAULTS = { requests: ["lead"], booked: ["schedule"], paid: ["purchase"] };

// The Monday weekly read-out. Off, and to nobody, until switched on here. The API sends the
// same defaults as forum_funnel.readout_defaults; this copy is only for the offline preview.
const READOUT_DEFAULTS = {
  enabled: false, recipients: [], learning_min_events: 50, frequency_refresh_at: 4,
  optimization_actions: [], form_open_actions: [], audience_contains: [], member_direct_text: "",
};
const READOUT_LISTS = [
  ["optimization_actions", "Optimization event (Meta action types)",
    "Counted per ad set to tell whether Meta is still learning. Blank uses the seat request step's types above."],
  ["form_open_actions", "Seat form opened (Meta action types)",
    "Once the pixel reports form opens, the read-out suggests a retargeting audience of people who opened it and did not submit. Blank leaves that line out."],
  ["audience_contains", "List audiences (ad set names containing)",
    "Ad sets whose names contain one of these are compared when suggesting where budget goes. Blank compares every ad set."],
];

function readoutFrom(cfg) {
  const ro = { ...READOUT_DEFAULTS, ...(cfg?.weekly_readout || {}) };
  return {
    enabled: ro.enabled === true,
    recipients: linesToText(ro.recipients),
    learning_min_events: ro.learning_min_events ?? "",
    frequency_refresh_at: ro.frequency_refresh_at ?? "",
    optimization_actions: linesToText(ro.optimization_actions),
    form_open_actions: linesToText(ro.form_open_actions),
    audience_contains: linesToText(ro.audience_contains),
    member_direct_text: ro.member_direct_text || "",
  };
}

function readoutBody(ro) {
  const n = (v) => (String(v).trim() === "" ? null : Number(v));
  return {
    enabled: !!ro.enabled,
    recipients: textToLines(ro.recipients),
    learning_min_events: n(ro.learning_min_events),
    frequency_refresh_at: n(ro.frequency_refresh_at),
    optimization_actions: textToLines(ro.optimization_actions),
    form_open_actions: textToLines(ro.form_open_actions),
    audience_contains: textToLines(ro.audience_contains),
    member_direct_text: ro.member_direct_text,
  };
}

function stagesFrom(cfg) {
  const out = {};
  LIST_KEYS.forEach((k) => { out[k] = linesToText(cfg?.[k]); });
  out.paid_amount = cfg?.paid_amount ?? 997;
  out.booking_calendar_ids = [...(cfg?.booking_calendar_ids || [])];
  out.booking_user_ids = [...(cfg?.booking_user_ids || [])];
  STAGE_STEPS.forEach(([, key]) => { out[key] = [...(cfg?.[key] || [])]; });
  out.labels = Object.fromEntries(LABEL_FIELDS.map(([k]) => [k, cfg?.labels?.[k] || ""]));
  out.learning_ends_on = cfg?.learning_ends_on || "";
  out.verdict = Object.fromEntries(VERDICT_FIELDS.map(([k]) => [k, cfg?.verdict?.[k] ?? ""]));
  out.meta_actions = Object.fromEntries(META_STEPS.map(([k]) => [
    k, linesToText(cfg?.meta_actions?.[k] ?? META_DEFAULTS[k])]));
  out.weekly_readout = readoutFrom(cfg);
  return out;
}

function linesToText(list) {
  return (list || []).join("\n");
}

function textToLines(text) {
  return String(text || "").split("\n").map((s) => s.trim()).filter(Boolean);
}

export default function SettingsScreen({ data, account, onSaved }) {
  const writes = data.writes || {};
  const counting = data.lead_counting || {};
  const funnel = data.forum_funnel || {};
  const funnelDefaults = funnel.defaults || DEFAULT_FUNNEL;
  const funnelConfig = funnel.config || funnelDefaults;
  const [autopilot, setAutopilot] = useState(writes.autopilot || {});
  const [killed, setKilled] = useState(!!writes.killed);
  const [leadText, setLeadText] = useState(linesToText(counting.actions || counting.default || ["lead"]));
  const [leadCustom, setLeadCustom] = useState(!!counting.custom);
  const [stages, setStages] = useState(() => stagesFrom(funnelConfig));
  const setReadout = (k, v) => setStages((s) => ({ ...s, weekly_readout: { ...s.weekly_readout, [k]: v } }));
  const [funnelCustom, setFunnelCustom] = useState(!!funnel.custom);
  const [msg, setMsg] = useState(null);
  const [notice, setNotice] = useState(null);
  const [busy, setBusy] = useState(false);

  async function checkAccess() {
    setBusy(true);
    setMsg(null);
    try {
      if (!API_BASE) {
        setMsg("This preview has no Meta token to check.");
        return;
      }
      const out = await postJSON("/ads/writes/scope", { account: data.account?.id });
      setMsg(out.can_write ? "Meta accepted the check. Changes can be applied." : (out.detail || out.reconnect));
      onSaved?.();
    } catch (e) {
      setMsg(e.message || "Meta did not accept the access check.");
    } finally {
      setBusy(false);
    }
  }

  async function save() {
    setBusy(true);
    setMsg(null);
    try {
      if (!API_BASE) {
        setMsg("This preview has no API, so the guardrails are not saved.");
        return;
      }
      await patchJSON(`/ads/accounts/${data.account.id}`, { autopilot, writes_killed: killed });
      setMsg("Saved.");
      onSaved?.();
    } catch (e) {
      setMsg(e.message || "Could not save.");
    } finally {
      setBusy(false);
    }
  }

  async function saveLeads(actions) {
    setBusy(true);
    setNotice(null);
    try {
      if (!API_BASE) {
        setNotice({ scope: "leads", text: "This preview has no API, so the lead list is not saved." });
        return;
      }
      await patchJSON(`/ads/accounts/${data.account.id}`, { lead_actions: actions });
      setLeadCustom(actions != null);
      if (actions == null) setLeadText(linesToText(counting.default || ["lead"]));
      setNotice({
        scope: "leads",
        text: actions == null ? "Meta leads are back to the default." : "Lead counting saved.",
      });
      onSaved?.();
    } catch (e) {
      setNotice({ scope: "leads", text: e.message || "Could not save lead counting." });
    } finally {
      setBusy(false);
    }
  }

  function funnelBody() {
    const body = {};
    LIST_KEYS.forEach((k) => { body[k] = textToLines(stages[k]); });
    body.paid_amount = stages.paid_amount === "" ? null : Number(stages.paid_amount);
    body.booking_calendar_ids = stages.booking_calendar_ids;
    body.booking_user_ids = stages.booking_user_ids;
    STAGE_STEPS.forEach(([, key]) => { body[key] = stages[key]; });
    body.labels = Object.fromEntries(Object.entries(stages.labels).filter(([, v]) => String(v).trim()));
    body.learning_ends_on = stages.learning_ends_on || null;
    body.verdict = Object.fromEntries(Object.entries(stages.verdict)
      .filter(([, v]) => String(v).trim() !== "").map(([k, v]) => [k, Number(v)]));
    body.meta_actions = Object.fromEntries(META_STEPS.map(([k]) => [k, textToLines(stages.meta_actions[k])]));
    body.weekly_readout = readoutBody(stages.weekly_readout);
    return body;
  }

  async function saveFunnel(block) {
    setBusy(true);
    setNotice(null);
    try {
      if (!API_BASE) {
        setNotice({ scope: "funnel", text: "This preview has no API, so the funnel settings are not saved." });
        return;
      }
      await patchJSON(`/ads/accounts/${data.account.id}`, { funnel_override: { forum: block } });
      setFunnelCustom(block != null);
      if (block == null) {
        setStages(stagesFrom(funnelDefaults));
      }
      setNotice({
        scope: "funnel",
        text: block == null ? "Forum funnel is back to the defaults." : "Forum funnel saved.",
      });
      onSaved?.();
    } catch (e) {
      setNotice({ scope: "funnel", text: e.message || "Could not save the Forum funnel." });
    } finally {
      setBusy(false);
    }
  }

  async function fixTags() {
    setBusy(true);
    setMsg(null);
    try {
      if (!API_BASE) {
        setMsg("Fix tagging would write utm_content={{ad.id}}. This preview does not send it.");
        return;
      }
      const out = await postJSON("/ads/writes/apply", {
        account: data.account?.id, action: "fix_tagging", dry_run: !writes.can_write, reason: "Fix tagging",
      });
      setMsg(out.message || `${(out.results || []).length} ads checked.`);
      onSaved?.();
    } catch (e) {
      setMsg(e.message || "Fix tagging failed.");
    } finally {
      setBusy(false);
    }
  }

  const brands = (data.groups || []).map((g) => g.name).filter((n) => n !== "Other");
  const other = (data.groups || []).find((g) => g.name === "Other");
  const otherCount = other?.campaigns?.length || data.unmatched_count || 0;

  const synced = data.freshness?.last_synced_at ? new Date(data.freshness.last_synced_at) : null;
  const syncedText = synced && !Number.isNaN(synced.getTime())
    ? synced.toLocaleString(undefined, { month: "short", day: "numeric", year: "numeric", hour: "numeric", minute: "2-digit" })
    : data.freshness?.last_synced_at;

  return (
    <div className="ax-stack">
      <PageTitle title="Settings" />

      <Card title="Connections"
            foot={<>
              <Btn disabled={busy} onClick={checkAccess}>Check access</Btn>
              <Btn disabled={busy} onClick={fixTags}>Fix tagging</Btn>
              <Btn disabled={busy} onClick={async () => {
                if (!API_BASE) { setMsg("Rebuild attribution needs the API."); return; }
                setBusy(true);
                try {
                  const out = await postJSON("/ads/recompute", {});
                  setMsg(typeof out?.conversions?.written === "number" ? `Rebuilt ${out.conversions.written} stage rows.` : "Rebuilt.");
                  onSaved?.();
                } catch (e) { setMsg(e.message || "Rebuild failed."); }
                finally { setBusy(false); }
              }}>Rebuild attribution</Btn>
            </>}>
        <div className="ax-list">
          <Connection name="Meta" detail={[
            data.account?.name || "Ad account",
            data.account?.external_id,
            writes.scope ? `Token scope ${writes.scope}` : "Token scope not checked",
          ]} />
          <Connection name="GoHighLevel" detail="Supplies Spring's leads." />
          <Connection name="Zoom" detail="Attendance is on Session Attendance." />
        </div>
        {!writes.can_write && (
          <div style={{ marginTop: 16 }}>
            {/* This screen is itself called Settings, so "in Settings" sent people round in a
                circle. The token goes in the workspace's Integrations page, under Meta Ads. */}
            <Banner title="Reconnect Meta to enable changes">
              Paste a System User token with ads_read and ads_management under Meta Ads
              in <a href="/settings/integrations" className="ax-link">Integrations</a>, then
              come back and press Check access.
            </Banner>
          </div>
        )}
      </Card>
      {msg && <p className="ax-text" role="status">{msg}</p>}

      <Card title="Guardrails"
            foot={<>
              <button type="button" role="switch" aria-checked={killed} className="ax-switch"
                      onClick={() => setKilled((v) => !v)}>
                <span className="ax-switch__track" aria-hidden="true" />
                Stop all ad changes
              </button>
              <Btn primary disabled={busy} onClick={save}>Save guardrails</Btn>
            </>}>
        <div className="ax-scroll">
          <table className="ax-table ax-table--plain ax-table--narrow">
            <thead>
              <tr>
                {["Brand", "Autopilot", "Pause only", "Max daily spend"].map((h) => <th key={h} scope="col">{h}</th>)}
              </tr>
            </thead>
            <tbody>
              {brands.map((name) => {
                const cfg = autopilot[name] || {};
                return (
                  <tr key={name}>
                    <td className="ax-strong ax-cell-title" style={{ verticalAlign: "middle" }}>{name}</td>
                    <td data-label="Autopilot" style={{ verticalAlign: "middle" }}><label className="ax-check"><input type="checkbox" aria-label={`Autopilot for ${name}`} checked={!!cfg.on} onChange={(e) => setAutopilot((a) => ({ ...a, [name]: { ...cfg, on: e.target.checked } }))} /></label></td>
                    <td data-label="Pause only" style={{ verticalAlign: "middle" }}><label className="ax-check"><input type="checkbox" aria-label={`Pause only for ${name}`} checked={!!cfg.pause_only} onChange={(e) => setAutopilot((a) => ({ ...a, [name]: { ...cfg, pause_only: e.target.checked } }))} /></label></td>
                    <td data-label="Max daily spend" style={{ verticalAlign: "middle" }}>
                      <MoneyInput label={`Max daily spend for ${name}`} value={cfg.max_daily_spend ?? ""}
                                  onChange={(e) => setAutopilot((a) => ({ ...a, [name]: { ...cfg, max_daily_spend: e.target.value } }))} />
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
        <p className="ax-meta" style={{ marginTop: 16, maxWidth: "72ch" }}>
          Autopilot is off until you turn it on. It will not raise a budget more than 20% at a time or past the weekly plan, and it waits for $25 and 1,000 impressions. Max daily spend is the most it may spend on that brand in a day.
        </p>
      </Card>

      {otherCount > 0 && (
        <Banner title={`${otherCount} campaign${otherCount === 1 ? "" : "s"} in Other`}>
          These names did not match a brand rule.{" "}
          <button type="button" className="ax-link"
                  onClick={() => document.getElementById("ads-grouping")?.scrollIntoView({ behavior: "smooth" })}>
            Edit grouping rules
          </button>
        </Banner>
      )}

      <Card title="How Meta leads are counted"
            meta={leadCustom ? "Custom list" : "Default"}
            foot={<>
              <Btn disabled={busy} onClick={() => saveLeads(null)}>Use the default</Btn>
              <Btn primary disabled={busy} onClick={() => saveLeads(textToLines(leadText))}>Save lead counting</Btn>
            </>}>
        <p className="ax-text">
          Ads Manager&apos;s Results number for a lead campaign is the single <code>lead</code> action.
          Website leads and instant-form leads are that same conversion reported again, so they are
          not added on top. A list already saved on this account is left as it is.
        </p>
        <label className="ax-label" htmlFor="lead-actions">Action types, one per line</label>
        <textarea id="lead-actions" className="ax-input" value={leadText}
                  onChange={(e) => setLeadText(e.target.value)} />
        {notice?.scope === "leads" && <p className="ax-text" role="status">{notice.text}</p>}
      </Card>

      <Card title="Forum funnel"
            meta={funnelCustom ? "Custom" : "Defaults"}
            foot={<>
              <Btn disabled={busy} onClick={() => saveFunnel(null)}>Use the defaults</Btn>
              <Btn primary disabled={busy} onClick={() => saveFunnel(funnelBody())}>Save funnel</Btn>
            </>}>
        <div className="ax-stack">
          <p className="ax-text">
            Stages, calendars and team members are picked from GoHighLevel by id. Boxes take one
            entry per line. Each person is counted once per step, on the day the step happened.
            Saving re-counts every window; nothing in GoHighLevel changes. Which event&apos;s people
            count is set on the event (Event settings, Ads).
          </p>
          <GhlPickers accountId={data.account?.id} picks={stages} sync={data.booking_sync}
                      stageCheck={data.stage_check}
                      labels={Object.fromEntries(LABEL_FIELDS.map(([k]) => [k, stages.labels[k]]))}
                      onChange={(patch) => setStages((s) => ({ ...s, ...patch }))} />
          <Field label="Pages that count as a seat request" id="seat-paths" value={stages.seat_request_paths}
                 onChange={(v) => setStages((s) => ({ ...s, seat_request_paths: v }))} />
          <details>
            <summary className="ax-label" style={{ cursor: "pointer" }}>Older name settings (fallback)</summary>
            <div className="ax-stack" style={{ marginTop: 10 }}>
              <p className="ax-meta">
                Used for rows synced before stage ids were stored, and for any step with no stage
                picked above. Names match wherever they appear in GoHighLevel, ignoring capitals.
                A name GoHighLevel no longer has is flagged above.
              </p>
              <Field label="Pipeline" id="pipelines" value={stages.pipelines}
                     hint="Stage names count only inside this pipeline. Picked stages need no pipeline."
                     onChange={(v) => setStages((s) => ({ ...s, pipelines: v }))} />
              <Field label="Seat request stage names" id="seat-stages" value={stages.seat_request_stages}
                     onChange={(v) => setStages((s) => ({ ...s, seat_request_stages: v }))} />
              <Field label="Booked call stage names" id="booked-stages" value={stages.booked_stages}
                     onChange={(v) => setStages((s) => ({ ...s, booked_stages: v }))} />
              <Field label="Booking calendars or team members, by name" id="booking-calendars" value={stages.booking_calendars}
                     hint="Matches the calendar or team member name, ignoring capitals and punctuation. With nothing picked and no names, every Forum appointment counts."
                     onChange={(v) => setStages((s) => ({ ...s, booking_calendars: v }))} />
              <Field label="Paid seat stage names" id="paid-stages" value={stages.paid_stages}
                     onChange={(v) => setStages((s) => ({ ...s, paid_stages: v }))} />
            </div>
          </details>
          <Field label="Paid seat tags" id="paid-tags" value={stages.paid_tags}
                 hint="A contact with one of these tags is a paid seat, even before the payment syncs."
                 onChange={(v) => setStages((s) => ({ ...s, paid_tags: v }))} />
          <label className="ax-label" htmlFor="paid-amount">Paid seat amount (a one-off payment of this amount is a paid seat)</label>
          <input id="paid-amount" className="ax-input" inputMode="decimal" style={{ maxWidth: 160 }}
                 value={stages.paid_amount}
                 onChange={(e) => setStages((s) => ({ ...s, paid_amount: e.target.value }))} />
          <Field label="Test contact tags" id="exclude-tags" value={stages.exclude_tags}
                 hint="A contact with one of these tags is left out of every step and counted as a hidden test contact."
                 onChange={(v) => setStages((s) => ({ ...s, exclude_tags: v }))} />
          <Field label="Test contact emails containing" id="exclude-emails" value={stages.exclude_email_contains}
                 hint="For example +test or a test domain. At least two characters each."
                 onChange={(v) => setStages((s) => ({ ...s, exclude_email_contains: v }))} />
          <fieldset className="ax-stack" style={{ gap: 6, border: 0, padding: 0, margin: 0 }}>
            <legend className="ax-label">What the steps are called</legend>
            {LABEL_FIELDS.map(([k, fallback]) => (
              <label key={k} className="ax-stack" style={{ gap: 4 }} htmlFor={`label-${k}`}>
                <span className="ax-meta">{fallback}</span>
                <input id={`label-${k}`} className="ax-input" style={{ maxWidth: 280 }} placeholder={fallback}
                       value={stages.labels[k]}
                       onChange={(e) => setStages((s) => ({ ...s, labels: { ...s.labels, [k]: e.target.value } }))} />
              </label>
            ))}
          </fieldset>
          <label className="ax-stack" style={{ gap: 6 }} htmlFor="learning-ends">
            <span className="ax-label">Meta learning phase ends on</span>
            <input id="learning-ends" type="date" className="ax-input" style={{ maxWidth: 200 }}
                   value={stages.learning_ends_on}
                   onChange={(e) => setStages((s) => ({ ...s, learning_ends_on: e.target.value }))} />
            <span className="ax-meta">Until this day every ad set and ad reads Too early: hold until learning ends.</span>
          </label>
          <fieldset className="ax-stack" style={{ gap: 6, border: 0, padding: 0, margin: 0 }}>
            <legend className="ax-label">Working / Not working / Too early</legend>
            <span className="ax-meta">A read of each ad set and ad, never a change. Blank keeps the default shown.</span>
            {VERDICT_FIELDS.map(([k, label]) => (
              <label key={k} className="ax-stack" style={{ gap: 4 }} htmlFor={`verdict-${k}`}>
                <span className="ax-meta">{label}</span>
                <input id={`verdict-${k}`} className="ax-input" inputMode="decimal" style={{ maxWidth: 160 }}
                       placeholder={funnel.verdict_defaults?.[k] == null ? "none" : String(funnel.verdict_defaults[k])}
                       value={stages.verdict[k]}
                       onChange={(e) => setStages((s) => ({ ...s, verdict: { ...s.verdict, [k]: e.target.value } }))} />
              </label>
            ))}
          </fieldset>
          <fieldset className="ax-stack" style={{ gap: 6, border: 0, padding: 0, margin: 0 }}>
            <legend className="ax-label">Meta action types compared with each step</legend>
            <span className="ax-meta">
              One per line. The funnel table shows &quot;Meta saw N / GoHighLevel has M&quot; for each
              step that has a type. Empty stops comparing that step. Custom pixel events arrive
              together as offsite_conversion.fb_pixel_custom; the types Meta actually returned are
              listed under the funnel table.
            </span>
            {META_STEPS.map(([k, label]) => (
              <Field key={k} label={label} id={`meta-${k}`} value={stages.meta_actions[k]}
                     onChange={(v) => setStages((s) => ({ ...s, meta_actions: { ...s.meta_actions, [k]: v } }))} />
            ))}
          </fieldset>
          <fieldset className="ax-stack" style={{ gap: 6, border: 0, padding: 0, margin: 0 }}>
            <legend className="ax-label">Weekly read-out</legend>
            <span className="ax-meta">
              Last week and everything since the ads started, by ad set and ad, emailed on Monday
              mornings. Off until switched on, and sent only to the addresses below: nobody else,
              not owners or admins. The recommendations are sentences to weigh; nothing changes in
              Meta. Preview any week under Performance.
            </span>
            <label className="ax-text" style={{ display: "flex", gap: 8, alignItems: "center" }}>
              <input type="checkbox" checked={stages.weekly_readout.enabled}
                     onChange={(e) => setReadout("enabled", e.target.checked)} />
              Email the weekly read-out on Monday mornings
            </label>
            <Field label="Recipients" id="readout-recipients" value={stages.weekly_readout.recipients}
                   hint="One email address per line. Empty sends nothing, even when switched on."
                   onChange={(v) => setReadout("recipients", v)} />
            {[["learning_min_events", "Optimization events an ad set needs in 7 days to leave learning"],
              ["frequency_refresh_at", "Suggest a creative refresh above this many views a day per person"]].map(([k, label]) => (
              <label key={k} className="ax-stack" style={{ gap: 4 }} htmlFor={`readout-${k}`}>
                <span className="ax-meta">{label}</span>
                <input id={`readout-${k}`} className="ax-input" inputMode="decimal" style={{ maxWidth: 160 }}
                       placeholder={String(funnel.readout_defaults?.[k] ?? READOUT_DEFAULTS[k])}
                       value={stages.weekly_readout[k]}
                       onChange={(e) => setReadout(k, e.target.value)} />
              </label>
            ))}
            {READOUT_LISTS.map(([k, label, hint]) => (
              <Field key={k} label={label} id={`readout-${k}`} value={stages.weekly_readout[k]} hint={hint}
                     onChange={(v) => setReadout(k, v)} />
            ))}
            <Field label="Member-direct path" id="readout-member-direct" value={stages.weekly_readout.member_direct_text}
                   hint="A note shown as written under the recommendations, e.g. how members buy a guest seat without an ad."
                   onChange={(v) => setReadout("member_direct_text", v)} />
          </fieldset>
          {notice?.scope === "funnel" && <p className="ax-text" role="status">{notice.text}</p>}
        </div>
      </Card>

      <Card title="About the numbers">
        <p className="ax-text">
          Meta cost per lead uses the lead list above, which matches Ads Manager Results unless this account has its own list. Seat requests are Forum opt-ins from GoHighLevel, including the invitation page. Booked calls and paid seats sit under that, one row per person. A person is tied to an ad by the ad name on their link (utm_term), else the ad set (utm_content) and campaign; anyone who cannot be tied is listed with the reason.
          {syncedText ? ` Last synced ${syncedText}.` : " Not synced yet."}
        </p>
      </Card>

      <Card id="ads-grouping" title="Grouping and UTM">
        <GroupingRules account={account} onSaved={onSaved} />
      </Card>
    </div>
  );
}

function Field({ label, id, value, onChange, hint }) {
  return (
    <label className="ax-stack" style={{ gap: 6 }} htmlFor={id}>
      <span className="ax-label">{label}</span>
      <textarea id={id} className="ax-input" value={value} onChange={(e) => onChange(e.target.value)} />
      {hint && <span className="ax-meta">{hint}</span>}
    </label>
  );
}

/* A connection and its facts, one fact to a line. */
function Connection({ name, detail }) {
  const parts = (Array.isArray(detail) ? detail : [detail]).filter(Boolean);
  return (
    <div className="ax-kv">
      <span className="ax-kv__name">{name}</span>
      <span className="ax-kv__value">
        {parts.map((p) => <span key={p} className="ax-kv__part">{p}</span>)}
      </span>
    </div>
  );
}
