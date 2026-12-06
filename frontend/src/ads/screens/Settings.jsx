import { useState } from "react";

import { API_BASE, patchJSON, postJSON } from "../../api";
import GroupingRules from "../GroupingRules.jsx";
import { Banner, Btn, Card, MoneyInput, PageTitle } from "../ui.jsx";

const DEFAULT_FUNNEL = {
  seat_request_stages: ["Dallas VIP: Opt-In (cart open)"],
  seat_request_paths: ["/vip", "/guest-application", "/invitation"],
  booked_stages: ["call booked"],
  paid_stages: [],
  paid_amount: 997,
};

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
  const [stages, setStages] = useState({
    seat_request_stages: linesToText(funnelConfig.seat_request_stages),
    seat_request_paths: linesToText(funnelConfig.seat_request_paths),
    booked_stages: linesToText(funnelConfig.booked_stages),
    paid_stages: linesToText(funnelConfig.paid_stages),
    paid_amount: funnelConfig.paid_amount ?? 997,
  });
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
    return {
      seat_request_stages: textToLines(stages.seat_request_stages),
      seat_request_paths: textToLines(stages.seat_request_paths),
      booked_stages: textToLines(stages.booked_stages),
      paid_stages: textToLines(stages.paid_stages),
      paid_amount: stages.paid_amount === "" ? null : Number(stages.paid_amount),
    };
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
        setStages({
          seat_request_stages: linesToText(funnelDefaults.seat_request_stages),
          seat_request_paths: linesToText(funnelDefaults.seat_request_paths),
          booked_stages: linesToText(funnelDefaults.booked_stages),
          paid_stages: linesToText(funnelDefaults.paid_stages),
          paid_amount: funnelDefaults.paid_amount ?? 997,
        });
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
            Stage names are matched wherever they appear in the GoHighLevel stage, ignoring
            capitals. Calendar bookings count as a booked call even when the stage box is empty.
            A paid seat is a succeeded payment of the amount below. Name a stage as well when the purchase shows up as a stage move instead of a charge.
          </p>
          <Field label="Seat request stages" id="seat-stages" value={stages.seat_request_stages}
                 onChange={(v) => setStages((s) => ({ ...s, seat_request_stages: v }))} />
          <Field label="Pages that count as a seat request" id="seat-paths" value={stages.seat_request_paths}
                 onChange={(v) => setStages((s) => ({ ...s, seat_request_paths: v }))} />
          <Field label="Booked call stages" id="booked-stages" value={stages.booked_stages}
                 onChange={(v) => setStages((s) => ({ ...s, booked_stages: v }))} />
          <Field label="Paid seat stages" id="paid-stages" value={stages.paid_stages}
                 onChange={(v) => setStages((s) => ({ ...s, paid_stages: v }))} />
          <label className="ax-label" htmlFor="paid-amount">Paid seat amount</label>
          <input id="paid-amount" className="ax-input" inputMode="decimal" style={{ maxWidth: 160 }}
                 value={stages.paid_amount}
                 onChange={(e) => setStages((s) => ({ ...s, paid_amount: e.target.value }))} />
          {notice?.scope === "funnel" && <p className="ax-text" role="status">{notice.text}</p>}
        </div>
      </Card>

      <Card title="About the numbers">
        <p className="ax-text">
          Meta cost per lead uses the lead list above, which matches Ads Manager Results unless this account has its own list. Seat requests are Forum opt-ins from GoHighLevel, including the invitation page. Booked calls and paid seats sit under that. Confirmed guest seats can still outnumber seat requests. Revenue is booked only when a payment is matched to an ad.
          {syncedText ? ` Last synced ${syncedText}.` : " Not synced yet."}
        </p>
      </Card>

      <Card id="ads-grouping" title="Grouping and UTM">
        <GroupingRules account={account} onSaved={onSaved} />
      </Card>
    </div>
  );
}

function Field({ label, id, value, onChange }) {
  return (
    <label className="ax-stack" style={{ gap: 6 }} htmlFor={id}>
      <span className="ax-label">{label}</span>
      <textarea id={id} className="ax-input" value={value} onChange={(e) => onChange(e.target.value)} />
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
