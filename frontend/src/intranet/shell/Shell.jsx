/* THE PORTAL SHELL: the rail down the left and the bar across the top (boards Rail, TopBar).
 *
 * Every name, logo and colour on it comes from the workspace's own configuration. Nothing here
 * names a tenant. Both stay pinned while the page scrolls, and the rail scrolls inside itself
 * when it is taller than the window.
 *
 * The rail collapses to icons, per person: the choice is saved in their own portal state (scope
 * `shell`), so it follows them between devices. Collapsed, every item is still a link, named for
 * screen readers and shown in a tooltip on hover or keyboard focus.
 *
 * "Ask" is a top-bar button only, and Ctrl K (or Cmd K) opens it from anywhere. "My settings" is in
 * the account menu. "Viewing as" is one control. */
import { useEffect, useMemo, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { NavLink, useLocation, useNavigate } from "react-router-dom";

import { API_BASE, endViewAs, fileUrl, getJSON, logout, putJSON, viewingAs } from "../../api.js";
import { assistantName, railStartsCollapsed } from "../appearance.js";
import { displayName, initials } from "../people.js";
import { search as search_ } from "../search.js";
import { restoreRoleView, roleViewStorageKey } from "../training.js";
import { useAppearance } from "../useAppearance.js";
import { Icon } from "./icons.jsx";
import { VENDOR_READY, activeIdForPath, buildNav, routeFor } from "./nav.js";

/* WHOSE PORTAL THIS IS, when it is not the reader's own: an Axcion support view, opened from the
   operator console inside a support session. Always on screen, and read-only. */
function ViewAsBanner({ me }) {
  const view = me?.view_as;
  if (!view) return null;
  const ends = view.expires_at
    ? new Date(view.expires_at).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" })
    : "";
  return (
    <div className="ut-viewas" role="status">
      <span>
        <strong>{`Viewing ${view.name}'s portal`}</strong>
        {` · read-only support view by ${view.by}${ends ? ` · ends ${ends}` : ""}. They are not told, and nothing here is saved.`}
      </span>
      <button type="button" onClick={leaveView}>End view</button>
    </div>
  );
}

function leaveView() {
  endViewAs();
  // Opened by the operator console, so the tab it came from can close it. If it cannot, the
  // portal reloads as whoever is signed in on this machine.
  window.close();
  window.location.replace("/intranet/");
}

/* The rail's collapsed state, for this person. Until they choose, the workspace's default from the
   console's Layout tab (`defaults.rail`, spec 5.1); once they do, their own choice. */
function useRailState(startsCollapsed) {
  const [collapsed, setCollapsed] = useState(startsCollapsed);
  useEffect(() => {
    let alive = true;
    const own = (rail) => (rail === "collapsed" || rail === "expanded" ? rail === "collapsed" : startsCollapsed);
    if (!API_BASE) {
      try { setCollapsed(own(window.localStorage.getItem("intranet:shell:rail"))); } catch { /* optional */ }
      return undefined;
    }
    getJSON("/intranet/state/shell?state_key=global")
      .then((res) => { if (alive) setCollapsed(own(res?.value?.rail)); })
      .catch(() => {});
    return () => { alive = false; };
  }, [startsCollapsed]);
  const toggle = () => {
    setCollapsed((was) => {
      const next = !was;
      const rail = next ? "collapsed" : "expanded";
      if (!API_BASE) {
        try { window.localStorage.setItem("intranet:shell:rail", rail); } catch { /* optional */ }
      } else if (!viewingAs()) {
        putJSON("/intranet/state/shell", { state_key: "global", value: { rail } }).catch(() => {});
      }
      return next;
    });
  };
  return [collapsed, toggle];
}

function Rail({ config, workspaceName, askLabel, open, onClose, collapsed, onToggle }) {
  const ws = config?.workspace || {};
  const appearance = useAppearance();
  // The rail is dark, so the LIGHT logo belongs on it; collapsed, the square mark.
  const logoUrl = fileUrl(ws.logo_light_url || ws.logo_mark_url || "") || "";
  const markUrl = fileUrl(ws.logo_mark_url || "") || "";
  const levels = config?.content?.capabilities || {};
  const visible = (item) =>
    (!VENDOR_READY[item.id] || VENDOR_READY[item.id](config))
    && (!item.capability || levels[item.capability] !== "None");
  const authored = config?.content?.pages || [];
  const groups = useMemo(() => buildNav(authored, visible, appearance), [authored, levels, config, appearance]);
  const location = useLocation();
  const active = activeIdForPath(location.pathname);
  // A collapsed rail's tooltip, drawn outside the rail so the rail's own scroll cannot clip it.
  const [tip, setTip] = useState(null);
  const showTip = (label) => (event) => {
    if (!collapsed) return;
    const box = event.currentTarget.getBoundingClientRect();
    setTip({ label, top: box.top + box.height / 2, left: box.right + 10 });
  };
  const hideTip = () => setTip(null);
  const toggleLabel = collapsed ? "Expand menu" : "Collapse menu";
  // A logo that fails to load gives way to the workspace's name, never to an empty corner.
  const [broken, setBroken] = useState({});
  const failed = (url) => () => setBroken((was) => ({ ...was, [url]: true }));

  return (
    <aside className={`ut-rail${open ? " open" : ""}${collapsed ? " collapsed" : ""}`}
           aria-label={`${workspaceName} navigation`}>
      <div className="ut-rail-head">
        <NavLink to="/" className="ut-rail-logo" aria-label={`${workspaceName}, home`} onClick={onClose}>
          {collapsed
            ? (markUrl && !broken[markUrl]
              ? <img src={markUrl} alt="" onError={failed(markUrl)} />
              : <span className="ut-rail-monogram">{initials(workspaceName)}</span>)
            : (logoUrl && !broken[logoUrl]
              ? <img src={logoUrl} alt="" onError={failed(logoUrl)} />
              : <span className="ut-logo-text">{workspaceName}</span>)}
        </NavLink>
        <button type="button" className="ut-rail-toggle" onClick={() => { hideTip(); onToggle(); }}
                aria-label={toggleLabel} title={toggleLabel} aria-expanded={!collapsed}>
          <Icon name={collapsed ? "expand" : "collapse"} size={16} stroke={1.8} />
        </button>
      </div>
      <nav className="ut-nav">
        {groups.map((group) => (
          <div className="ut-nav-group" key={group.label || "top"}>
            {group.label ? <div className="ut-nav-label">{group.label}</div> : null}
            {group.items.map((item) => (
              <NavLink
                key={item.id}
                to={routeFor(item.id)}
                end={item.id === "home"}
                onClick={onClose}
                aria-label={collapsed ? item.label : undefined}
                onMouseEnter={showTip(item.label)} onMouseLeave={hideTip}
                onFocus={showTip(item.label)} onBlur={hideTip}
                className={({ isActive }) => `ut-nav-item${isActive || active === item.id ? " active" : ""}`}
              >
                <Icon name={item.icon} className="ut-nav-icon" />
                <span className="ut-nav-text">{item.label}</span>
              </NavLink>
            ))}
          </div>
        ))}
      </nav>
      <div className="ut-rail-footer">
        <strong>Need a hand?</strong>
        <p>Ask a question and get an answer from your team&apos;s own training and SOPs.</p>
        <NavLink to="/ask" onClick={onClose}>{askLabel} →</NavLink>
      </div>
      {/* Portalled to the body: the sticky rail is its own stacking context, and a tooltip
          inside it is painted under the page beside it. */}
      {collapsed && tip && typeof document !== "undefined" ? createPortal(
        <span className="ut-rail-tip" role="tooltip" style={{ top: tip.top, left: tip.left }}>
          {tip.label}
        </span>,
        document.body,
      ) : null}
    </aside>
  );
}

function AccountMenu({ name, role }) {
  const [open, setOpen] = useState(false);
  const box = useRef(null);
  useEffect(() => {
    if (!open) return undefined;
    const away = (event) => { if (box.current && !box.current.contains(event.target)) setOpen(false); };
    const escape = (event) => { if (event.key === "Escape") setOpen(false); };
    document.addEventListener("mousedown", away);
    document.addEventListener("keydown", escape);
    return () => {
      document.removeEventListener("mousedown", away);
      document.removeEventListener("keydown", escape);
    };
  }, [open]);
  const signOut = () => {
    if (viewingAs()) {
      leaveView();
      return;
    }
    logout();
    window.location.href = "/";
  };
  return (
    <div className="ut-account" ref={box}>
      <button className="ut-profile" type="button" aria-haspopup="menu" aria-expanded={open}
              aria-label={`Account menu for ${name || "you"}`} onClick={() => setOpen((v) => !v)}>
        <span className="ut-profile-avatar" aria-hidden="true">{initials(name)}</span>
        <span className="ut-profile-text">
          <strong>{name}</strong>
          <em>{role}</em>
        </span>
      </button>
      {open ? (
        <div className="ut-account-menu" role="menu">
          <NavLink role="menuitem" to="/settings" onClick={() => setOpen(false)}>My settings</NavLink>
          <button role="menuitem" type="button" onClick={signOut}>
            {viewingAs() ? "End view" : "Sign out"}
          </button>
        </div>
      ) : null}
    </div>
  );
}

function SearchBox({ config }) {
  // Empty, not a sample query: the mockup's text belongs in the placeholder.
  const [search, setSearch] = useState("");
  // Searched in the browser, over the payload the server already filtered (see search.js).
  const results = useMemo(() => search_(config?.content, search), [config, search]);
  const searching = search.trim().length >= 2;
  return (
    <label className="ut-search">
      <Icon name="search" size={17} stroke={1.8} />
      <input type="search" value={search} onChange={(e) => setSearch(e.target.value)}
             onKeyDown={(e) => { if (e.key === "Escape") setSearch(""); }}
             placeholder="Search training, SOPs, people, tools…" aria-label="Search the portal" />
      {results.length ? (
        <div className="ut-search-results" role="listbox">
          {results.map((group) => (
            <div className="ut-search-group" key={group.type}>
              <p>{group.type}</p>
              {group.items.map((item) => (
                <NavLink key={`${item.type}:${item.title}:${item.to}`} to={item.to}
                         onClick={() => setSearch("")}>
                  <strong>{item.title}</strong>
                  {item.detail ? <em>{item.detail}</em> : null}
                </NavLink>
              ))}
              {group.total > group.items.length ? (
                <NavLink className="ut-search-more"
                         to={`/search?q=${encodeURIComponent(search.trim())}`}
                         onClick={() => setSearch("")}>
                  See all {group.total}
                </NavLink>
              ) : null}
            </div>
          ))}
        </div>
      ) : searching ? (
        <div className="ut-search-results">
          <p className="ut-search-none">Nothing matches “{search.trim()}”.</p>
        </div>
      ) : null}
    </label>
  );
}

/* The workspace's own roles, one control. A saved preview survives a reload only for somebody
   allowed to switch; a support view never stores one. */
function useRoleView(config) {
  const roleOptions = (config?.content?.roles || []).map((r) => r.name);
  const myRoleName = (config?.content?.roles || [])
    .find((r) => r.key === config?.content?.my_role)?.name || null;
  const canToggleRoles = roleOptions.length > 1 && !viewingAs();
  const roleKey = roleViewStorageKey(typeof window !== "undefined" ? window.location.host : "");
  const [roleView, setRoleView] = useState(null);
  useEffect(() => {
    let saved = null;
    if (canToggleRoles) {
      try { saved = window.localStorage.getItem(roleKey); } catch { saved = null; }
    }
    setRoleView((prev) => (
      prev && roleOptions.includes(prev)
        ? prev
        : restoreRoleView(saved, roleOptions, myRoleName, canToggleRoles)
    ));
  }, [roleOptions.join("|"), myRoleName, canToggleRoles, roleKey]);
  const chooseRole = (role) => {
    setRoleView(role);
    if (!canToggleRoles) return;
    try { window.localStorage.setItem(roleKey, role); } catch { /* private mode */ }
  };
  return { roleOptions, myRoleName, roleView, chooseRole };
}

export default function Shell({ me, config, children }) {
  // The workspace's own name, from its console configuration. Never a constant.
  const workspaceName = config?.workspace?.name || me?.tenant_name || "Intranet";
  const appearance = useAppearance();
  // The workspace's own name for its assistant (the console's Wording tab), else "Ask <name>".
  const askLabel = assistantName(appearance, workspaceName);
  const [navOpen, setNavOpen] = useState(false);
  const [searchOpen, setSearchOpen] = useState(false);
  const [topLogoBroken, setTopLogoBroken] = useState(false);
  const topLogo = fileUrl(config?.workspace?.logo_dark_url || "") || "";
  const [collapsed, toggleRail] = useRailState(railStartsCollapsed(appearance));
  const { roleOptions, myRoleName, roleView, chooseRole } = useRoleView(config);
  const navigate = useNavigate();
  const location = useLocation();
  const name = displayName(me);

  // CTRL K OPENS ASK, from any page, as the button says. Cmd K too, for a Mac.
  useEffect(() => {
    const onKey = (event) => {
      if ((event.ctrlKey || event.metaKey) && !event.altKey && String(event.key).toLowerCase() === "k") {
        event.preventDefault();
        navigate("/ask");
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [navigate]);

  // The lesson outline sticks below the real header, which wraps on narrow windows.
  useEffect(() => {
    const bar = document.querySelector(".ut-topbar");
    if (!bar || typeof ResizeObserver === "undefined") return undefined;
    const apply = () => {
      const height = Math.ceil(bar.getBoundingClientRect().height);
      document.documentElement.style.setProperty("--ut-topbar-h", `${height}px`);
    };
    apply();
    const observer = new ResizeObserver(apply);
    observer.observe(bar);
    return () => observer.disconnect();
  }, []);

  return (
    <div className={`ut-shell${collapsed ? " rail-collapsed" : ""}`}>
      {/* The first stop for a keyboard, ahead of the rail: straight to the page itself. */}
      <a className="ut-skip" href="#ut-content"
         onClick={(event) => { event.preventDefault(); document.getElementById("ut-content")?.focus(); }}>
        Skip to content
      </a>
      {navOpen && <button className="ut-scrim" aria-label="Close navigation" onClick={() => setNavOpen(false)} />}
      <Rail config={config} workspaceName={workspaceName} askLabel={askLabel}
            open={navOpen} onClose={() => setNavOpen(false)}
            collapsed={collapsed} onToggle={toggleRail} />
      <main className="ut-main">
        <ViewAsBanner me={me} />
        <header className={`ut-topbar${searchOpen ? " search-open" : ""}`}>
          <button className="ut-menu" type="button" onClick={() => setNavOpen(true)} aria-label="Open navigation">
            <span /><span /><span />
          </button>
          {/* On a phone the rail is a drawer, so the workspace's mark sits in the bar (board
              MobileLibrary): the dark logo, which is the one drawn for a light surface. */}
          <NavLink to="/" className="ut-topbar-brand" aria-label={`${workspaceName}, home`}>
            {topLogo && !topLogoBroken
              ? <img src={topLogo} alt="" onError={() => setTopLogoBroken(true)} />
              : <span>{workspaceName}</span>}
          </NavLink>
          <button type="button" className="ut-search-toggle" aria-label={searchOpen ? "Close search" : "Search"}
                  aria-expanded={searchOpen} onClick={() => setSearchOpen((v) => !v)}>
            <Icon name={searchOpen ? "close" : "search"} size={20} stroke={1.8} />
          </button>
          <SearchBox config={config} />
          <NavLink className="ut-ask-top" to="/ask" title={`${askLabel} (Ctrl K)`} aria-keyshortcuts="Control+K">
            <Icon name="ask" size={16} stroke={1.8} />
            <b>{askLabel}</b>
            <kbd>Ctrl K</kbd>
          </NavLink>
          <span className="ut-topbar-gap" aria-hidden="true" />
          {roleOptions.length > 1 ? (
            <label className="ut-viewing">
              <span>Viewing as</span>
              <select value={roleView || ""} onChange={(e) => chooseRole(e.target.value)}>
                {roleOptions.map((role) => <option key={role} value={role}>{role}</option>)}
              </select>
              <Icon name="chevron" size={14} stroke={2} />
            </label>
          ) : null}
          <AccountMenu name={name} role={myRoleName || roleView || ""} />
        </header>
        <div className="ut-page-frame" id="ut-content" tabIndex={-1} data-page={activeIdForPath(location.pathname)}>
          {children}
        </div>
      </main>
    </div>
  );
}
