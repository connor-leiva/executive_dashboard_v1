/* "Preview this week's read-out": the Forum weekly read-out exactly as the Monday email renders
 * it, for any week. A preview only: the route emails nobody and stores nothing. Whether the
 * Monday email goes out at all, and to whom, is Ads > Settings > Weekly read-out (off by
 * default). The email's HTML is shown in a sandboxed frame, so nothing in it can run. */
import { useState } from "react";

import { C } from "./adsTokens.js";
import { useAdsReadout } from "./useAds.js";
import { Btn, Card, ErrorNote } from "./ui.jsx";

function sendingNote(settings) {
  if (!settings) return null;
  if (!settings.enabled) return "The Monday email is off. Switch it on in Settings, under Weekly read-out.";
  if (!settings.recipients) return "The Monday email is on but names no recipients, so nothing is sent.";
  const n = settings.recipients;
  return `The Monday email is on and goes to ${n} recipient${n === 1 ? "" : "s"} set in Settings.`;
}

export default function ReadoutPreview({ account }) {
  const [open, setOpen] = useState(false);
  const [week, setWeek] = useState("");
  const readout = useAdsReadout({ account, week, enabled: open });
  const data = readout.data;

  if (!open) {
    return (
      <div className="ax-row" style={{ gap: 12 }}>
        <Btn onClick={() => setOpen(true)}>Preview this week's read-out</Btn>
        <span className="ax-meta">The Forum weekly read-out, as Monday's email would show it. Nothing is emailed.</span>
      </div>
    );
  }
  return (
    <Card title="Weekly read-out preview"
          meta={data ? data.subject : readout.loading ? "Loading" : null}>
      <div className="ax-row" style={{ gap: 12, alignItems: "center", flexWrap: "wrap" }}>
        <label className="ax-text" style={{ display: "flex", gap: 8, alignItems: "center", whiteSpace: "nowrap" }}>
          Week of
          <input className="ax-input" type="date" value={week} aria-label="Any day in the week to preview"
                 onChange={(e) => setWeek(e.target.value)} />
        </label>
        {week && <button type="button" className="ax-link" onClick={() => setWeek("")}>Last full week</button>}
        <Btn onClick={() => setOpen(false)}>Close preview</Btn>
      </div>
      <p className="ax-meta">
        Preview only: nothing is emailed and nothing is stored. {sendingNote(data?.body?.settings)}
        {data?.stored ? ` This week was ${data.stored.emailed ? "emailed" : "stored but not emailed"} on ${String(data.stored.created_at || "").slice(0, 10)}.` : ""}
      </p>
      {readout.error && <ErrorNote onRetry={readout.retry}>The read-out did not load.</ErrorNote>}
      {data && (
        <iframe title="Weekly read-out email" sandbox="" srcDoc={data.html}
                style={{ width: "100%", height: 900, border: `1px solid ${C.line}`,
                         borderRadius: 8, background: C.surface }} />
      )}
    </Card>
  );
}
