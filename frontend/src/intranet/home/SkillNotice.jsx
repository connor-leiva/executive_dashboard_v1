/* Home notice for a skill file this person has not downloaded yet. It goes away when they
   download that file, and can be put away for the rest of the visit. Other workspaces have no
   such file. */
import { useEffect, useState } from "react";
import { NavLink } from "react-router-dom";

import { getJSON } from "../../api.js";
import "../ai-studio.css";

const KEY = "intranet:skill-notice-dismissed";

function dismissedFor() {
  try { return window.sessionStorage.getItem(KEY) || ""; } catch { return ""; }
}

export default function SkillNotice({ tenant }) {
  const [notice, setNotice] = useState(null);
  const [dismissed, setDismissed] = useState(dismissedFor);
  useEffect(() => {
    if (tenant !== "utah-life") return undefined;
    let live = true;
    getJSON("/intranet/ai-studio")
      .then((data) => { if (live) setNotice(data); })
      .catch(() => { if (live) setNotice(null); });
    return () => { live = false; };
  }, [tenant]);

  if (tenant !== "utah-life" || !notice?.notice || !notice.current) return null;
  // Put away for THIS version only: the next upload is news again.
  if (dismissed === notice.current.id) return null;
  const label = notice.current.version_label;
  const previous = notice.downloaded_version_label;
  const line = previous
    ? `The AI Studio skill is now ${label}. You have ${previous}.`
    : `The AI Studio skill ${label} is ready to download.`;
  const dismiss = () => {
    try { window.sessionStorage.setItem(KEY, notice.current.id); } catch { /* shown again next load */ }
    setDismissed(notice.current.id);
  };
  return (
    <section className="ut-skill-notice ut-in2" aria-label="New skill version">
      <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6"
           strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        <path d="M12 3l1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8zM19 16l.8 2.2L22 19l-2.2.8L19 22l-.8-2.2L16 19l2.2-.8z" />
      </svg>
      <div>
        <strong>New Skill Version</strong>
        <span>{line}</span>
      </div>
      <NavLink className="ut-button primary rf tight" to="/ai-studio">
        {previous ? "Get The Update" : "Open AI Studio"}<span className="ut-go" aria-hidden="true">→</span>
      </NavLink>
      <button type="button" className="ut-skill-dismiss" onClick={dismiss} aria-label="Dismiss this notice">
        <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8"
             strokeLinecap="round" aria-hidden="true"><path d="M6 6l12 12M18 6 6 18" /></svg>
      </button>
    </section>
  );
}
