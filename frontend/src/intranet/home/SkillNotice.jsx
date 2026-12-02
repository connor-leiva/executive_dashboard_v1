/* Home notice for a skill file this person has not downloaded yet. It goes away when
   they download that file. Other workspaces have no such file. */
import { useEffect, useState } from "react";
import { NavLink } from "react-router-dom";

import { getJSON } from "../../api.js";
import "../ai-studio.css";

export default function SkillNotice({ tenant }) {
  const [notice, setNotice] = useState(null);
  useEffect(() => {
    if (tenant !== "utah-life") return undefined;
    let live = true;
    getJSON("/intranet/ai-studio")
      .then((data) => { if (live) setNotice(data); })
      .catch(() => { if (live) setNotice(null); });
    return () => { live = false; };
  }, [tenant]);

  if (tenant !== "utah-life" || !notice?.notice || !notice.current) return null;
  const label = notice.current.version_label;
  const previous = notice.downloaded_version_label;
  const line = previous
    ? `${label} is newer than ${previous}, the version you last downloaded.`
    : `${label} is ready to download.`;
  return (
    <section className="ut-skill-notice">
      <div>
        <h2>New AI skill version</h2>
        <p>{line}{notice.current.changelog ? ` ${notice.current.changelog}` : ""}</p>
      </div>
      <NavLink className="ut-button primary" to="/ai-studio">Open AI Studio</NavLink>
    </section>
  );
}
