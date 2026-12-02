/* Parts every portal screen shares: the page frame, panels, the meter, the date line, and the
   notice for somebody the roster does not know. Moved out of IntranetApp.jsx so the training
   screens (intranet/training/) can use them without importing the app. */
import { useEffect, useState } from "react";

import { useOwnLabel } from "./useAppearance.js";

/* THE DATE LINE AND THE GREETING COME FROM THE VIEWER'S CLOCK.
 *
 * Both were the mockup's frozen moment: a MOCK_DATE constant holding the mockup's own weekday
 * and date, and a hardcoded "Good Morning". A mockup is entitled to one instant. A product
 * somebody opens every morning is not, and a screen naming last August's Monday on a Thursday in
 * September is the same kind of untruth as a fake metric -- it just wears a date instead of a
 * number. check-no-mock-data.sh now fails on a frozen date literal, which is why this note
 * describes the old value rather than quoting it.
 *
 * The VIEWER's clock rather than the server's or the workspace's timezone, deliberately, and for
 * the reason Win the Day already resets on the user's local day: the person reading "Good
 * Morning" is the one whose morning it is.
 */
export function localDateLine(now) {
  // Locale-formatted so it reads correctly outside en-US.
  return now.toLocaleDateString(undefined, { weekday: "long", month: "long", day: "numeric" });
}

/* A tab left open overnight would otherwise still say Thursday at nine the next morning -- this
   product is one people leave open all day. The tick is a minute, and it only re-renders when the
   date actually changes. */
export function useLocalNow() {
  const [stamp, setStamp] = useState(() => ({ date: localDateLine(new Date()) }));
  useEffect(() => {
    const id = setInterval(() => {
      const next = { date: localDateLine(new Date()) };
      setStamp((prev) => (prev.date === next.date ? prev : next));
    }, 60000);
    return () => clearInterval(id);
  }, []);
  return stamp;
}

export function Panel({ title, kicker, action, children, className = "" }) {
  return (
    <section className={`ut-panel ${className}`}>
      <div className="ut-panel-head">
        <div>
          <h2>{title}</h2>
          {kicker && <span>{kicker}</span>}
        </div>
        {action}
      </div>
      {children}
    </section>
  );
}

/* WHY THIS PORTAL LOOKS EMPTY, when the reason is the reader rather than the workspace.
 *
 * A course or a launchpad tile with an audience is hidden from somebody with no role, and that is
 * correct -- but it is also invisible, so a person with an account and no roster entry sees a
 * published, populated portal as bare shelves and reasonably concludes the product is broken. It
 * happened the first day somebody was invited from the dashboard's Team screen rather than from
 * People & Roster: the two invites create different things, and only one of them creates the
 * roster entry the portal reads.
 *
 * Says nothing when the reader is on the roster with a role, which is almost everybody.
 */
export function rosterGap(config) {
  const content = config?.content;
  if (!content || content.on_roster === undefined) return null;      // an older payload: say nothing
  if (!content.on_roster) return "absent";
  return content.my_role ? null : "roleless";
}

export function RosterNotice({ config, canConfigure }) {
  const gap = rosterGap(config);
  if (!gap) return null;
  const hidden = "Courses and tools that are limited to a role are hidden from you, and Sunburst "
    + "has no conversation to open.";
  return (
    <Panel title={gap === "absent" ? "You Are Not On The Workspace Roster" : "You Have No Role Yet"}>
      <p className="ut-empty">
        {gap === "absent"
          ? `Your account can sign in, but it is not on the roster this portal reads. ${hidden} `
          : `You are on the roster, but no role has been set. ${hidden} `}
        {canConfigure
          ? "Fix it under People & roster in the console -- the same place an admin adds anybody else who needs the portal."
          : "Ask an admin to add you under People & roster."}
      </p>
    </Panel>
  );
}

export function Meter({ value, total, className = "" }) {
  const pct = total ? Math.max(0, Math.min(100, Math.round((Number(value || 0) / total) * 100))) : 0;
  return (
    <div className={`ut-meter ${className}`}>
      <span style={{ width: `${pct}%` }} />
    </div>
  );
}

/* "Nothing Published Yet" and "your role cannot see this" look identical from here -- both are
   an empty list -- and telling somebody their workspace has published nothing when it has
   published plenty sends them to ask an admin the wrong question. The payload reports the level,
   so the page can say which it is. Naming the restriction does reveal that content exists, which
   inside a team's own portal is not a secret worth keeping at the cost of the confusion. */
export function deniedBy(config, capability) {
  return (config?.content?.capabilities || {})[capability] === "None";
}

/* THE REFINED PAGE HEAD (boards of 2026-12-02): the menu group as an eyebrow, the title, one line
   under it, and actions on the right. `children` sit under the text, full width (a jump nav). */
export function PageHead({ eyebrow, title, sub, actions, children }) {
  return (
    <header className="ut-rf-head">
      <div className="ut-rf-head-row">
        <div className="ut-rf-head-text">
          {eyebrow ? <span className="ut-eb">{eyebrow}</span> : null}
          <h1>{title}</h1>
          {sub ? <p>{sub}</p> : null}
        </div>
        {actions ? <div className="ut-rf-head-actions">{actions}</div> : null}
      </div>
      {children}
    </header>
  );
}

/* A copy button that says so for a moment. `icon` shows the copy glyph, then a tick. */
export function CopyButton({ text, label, className = "ut-button secondary rf", icon = true, onCopied }) {
  const [copied, setCopied] = useState(false);
  useEffect(() => {
    if (!copied) return undefined;
    const id = window.setTimeout(() => setCopied(false), 1600);
    return () => window.clearTimeout(id);
  }, [copied]);
  async function copy() {
    try {
      await navigator.clipboard.writeText(text);
      setCopied(true);
      if (onCopied) onCopied();
    } catch {
      setCopied(false);
    }
  }
  return (
    <button type="button" className={className} onClick={copy}>
      {icon ? (
        <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8"
             strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
          <path d={copied ? "M5 12l5 5 9-10" : "M9 9h10v11H9zM5 15V4h10"} />
        </svg>
      ) : null}
      <span aria-live="polite">{copied ? "Copied" : label}</span>
    </button>
  );
}

/* A page's frame. `navId` is the menu page this is: a workspace that renamed it in the console's
   Wording tab sees its own name as the title too (spec 5.2). */
export function Page({ title, navId, subtitle, children }) {
  const now = useLocalNow();
  const own = useOwnLabel(navId || "");
  return (
    <div className="ut-page">
      <section className="ut-page-title">
        <div>
          <div className="ut-date">{now.date}</div>
          <h1>{(navId && own) || title}</h1>
          {subtitle && <p>{subtitle}</p>}
        </div>
      </section>
      <div className="ut-page-stack">{children}</div>
    </div>
  );
}
