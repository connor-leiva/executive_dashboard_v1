/* TOOL LAUNCHPAD (board Tool Launchpad), and the mark every tool wears, which Home's Quick Launch
 * shares.
 *
 * Both render the WORKSPACE'S tiles: the console's Tool Launchpad screen writes them, grouped and
 * ordered, and nothing here knows any workspace's tool stack.
 *
 * A TOOL'S MARK IS ITS VENDOR'S OWN LOGO when we hold one (vendor-logos.js), shown whole on a white
 * tile: never cropped, never bordered. A tool we hold no logo for wears a line icon on the soft
 * fill. There are no initials and no empty boxes.
 */
import { NavLink } from "react-router-dom";

import { assistantName } from "./appearance.js";
import { PageHead, RosterNotice, rosterGap } from "./ui.jsx";
import { useGroupLabel, useLabel } from "./useAppearance.js";
import { logoInfo, toolIcon } from "./vendor-logos.js";

export function ToolMark({ name, size = 48, square = false, className = "" }) {
  const logo = logoInfo(name);
  // A wordmark in a small square is a smudge. Where the slot is square, it wears its icon.
  if (logo && !(logo.wide && square)) {
    return (
      <span className={`ut-lp-mark logo${logo.wide ? " wide" : ""}${size <= 32 ? " sm" : ""} ${className}`} style={{ "--lp": `${size}px` }} aria-hidden="true">
        <img src={logo.src} alt="" loading="lazy" />
      </span>
    );
  }
  const glyph = Math.round(size / 2);
  return (
    <span className={`ut-lp-mark icon${size <= 32 ? " sm" : ""} ${className}`} style={{ "--lp": `${size}px` }} aria-hidden="true">
      <svg width={glyph} height={glyph} viewBox="0 0 24 24" fill="none" stroke="currentColor"
           strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round">
        <path d={toolIcon(name)} />
      </svg>
    </span>
  );
}

/* A tile that points back into this portal opens in the same tab, through the router, so it does
   not reload the app; anything else is somebody else's site and opens in a new one. */
export function portalPath(url) {
  const match = /^(?:https?:\/\/[^/]+)?\/intranet(\/[^?#]*)?(?:[?#].*)?$/.exec(String(url || ""));
  if (!match) return null;
  if (/^https?:/.test(url) && typeof window !== "undefined" && !url.startsWith(window.location.origin)) return null;
  return match[1] || "/";
}

/* The tag says how you sign in. A tool with its own login is the quiet outline; one the portal
   signs you into, or that lives in the portal, is the soft fill. */
function tagTone(tool, inPortal) {
  if (inPortal) return "soft";
  return tool.auth_type === "SSO" || tool.auth_type === "Deeplink" ? "soft" : "plain";
}

function ToolCard({ tool }) {
  const inner = portalPath(tool.url);
  const tag = inner && !tool.sign_in_tag ? "In portal" : tool.sign_in_tag;
  const body = (
    <>
      <span className="ut-lp-top">
        <ToolMark name={tool.name} />
        {/* A phone's row has a square slot: a wordmark gives way to its icon there (refine.css). */}
        {logoInfo(tool.name)?.wide ? <ToolMark name={tool.name} square className="alt" /> : null}
        {tag ? <span className={`ut-lp-tag ${tagTone(tool, Boolean(inner))}`}>{tag}</span> : null}
      </span>
      <span className="ut-lp-text">
        <strong>{tool.name}</strong>
        {tool.description ? <span>{tool.description}</span> : null}
      </span>
      <span className="ut-lp-open">
        {tool.url ? <>Open<span className="ut-go" aria-hidden="true">→</span></> : "No Destination Set"}
      </span>
      <svg className="ut-lp-chev" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor"
           strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M9 6l6 6-6 6" /></svg>
    </>
  );
  if (!tool.url) return <div className="ut-lp-card muted">{body}</div>;
  return inner
    ? <NavLink className="ut-lp-card ut-cd" to={inner}>{body}</NavLink>
    : <a className="ut-lp-card ut-cd" href={tool.url} target="_blank" rel="noreferrer noopener">{body}</a>;
}

const groupId = (group) => `g-${String(group.id || group.label).toLowerCase().replace(/[^a-z0-9]+/g, "-")}`;

export default function Tools({ config, canConfigure }) {
  const groups = config?.content?.tool_groups || [];
  const gap = rosterGap(config);
  const eyebrow = useGroupLabel("tools");
  const title = useLabel("tools");
  const ask = assistantName(config?.workspace?.appearance || {}, config?.workspace?.name);
  return (
    <div className="ut-rf ut-lp">
      <PageHead eyebrow={eyebrow} title={title}
                sub="Every tool the team works in. The tag on each card tells you how you sign in.">
        {groups.length > 1 ? (
          <nav className="ut-rf-jump" aria-label="Jump to a group">
            {groups.map((group) => (
              <a key={group.id} className="ut-rf-pill" href={`#${groupId(group)}`}
                 onClick={(event) => {
                   event.preventDefault();
                   document.getElementById(groupId(group))?.scrollIntoView({ behavior: "smooth", block: "start" });
                 }}>
                {group.label}<span>{group.tools.length}</span>
              </a>
            ))}
          </nav>
        ) : null}
      </PageHead>

      {groups.length === 0 ? (
        <>
          <RosterNotice config={config} canConfigure={canConfigure} />
          <section className="ut-rf-empty">
            <h2>{gap ? "No Tools You Can Open" : "No Tools Configured"}</h2>
            <p>
              {gap
                ? "A tile limited to a role is hidden until you have one, so this workspace may have tools you cannot see yet."
                : "An admin can add tools in the console under Tool Launchpad. They appear here once published."}
            </p>
          </section>
        </>
      ) : groups.map((group) => (
        <section key={group.id} id={groupId(group)} className="ut-lp-group" aria-label={group.label}>
          <div className="ut-lp-group-head">
            <h2>{group.label}</h2>
            <span className="ut-eb">{group.tools.length === 1 ? "1 tool" : `${group.tools.length} tools`}</span>
          </div>
          <div className="ut-lp-grid">
            {group.tools.map((tool) => <ToolCard key={tool.key} tool={tool} />)}
          </div>
        </section>
      ))}

      {groups.length ? (
        <p className="ut-rf-foot">Missing a tool? <NavLink className="ut-lk" to="/ask">{ask} →</NavLink></p>
      ) : null}
    </div>
  );
}
