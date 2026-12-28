import WorkplaceNotificationBell from "./WorkplaceNotificationBell";
import { displayStudentTitle, isDemoAccount } from "../lib/demoPresentation";
import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { useAuth } from "../context/AuthContext";
import { workspaceUrl } from "../lib/internshipWorkspaceRoutes";
import "./internship-workspace-shell.css";

const groups = [
  ["Workspace", [
    ["overview", "Overview", "M3 3h7v9H3zM14 3h7v5h-7zM14 12h7v9h-7zM3 16h7v5H3z"],
    ["tasks", "Tasks", "M9 6h11M9 12h11M9 18h11M3 6h1M3 12h1M3 18h1"],
    ["workplace", "Virtual workplace", "M21 11.5a8.4 8.4 0 0 1-1 4 8.5 8.5 0 0 1-7.5 4.5 8.4 8.4 0 0 1-4-1L3 21l2-5.5a8.4 8.4 0 0 1-1-4 8.5 8.5 0 0 1 4.5-7.5 8.4 8.4 0 0 1 4-1h.5a8.5 8.5 0 0 1 8 8z"],
    ["reviews", "Sprint reviews", "M9 5H6a2 2 0 0 0-2 2v13a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7a2 2 0 0 0-2-2h-3M9 3h6v4H9zM9 14l2 2 4-4"],
    ["performance", "Performance", "M3 3v18h18M8 16v-3m5 3V8m5 8v-5"],
    ["brief", "Project brief", "M6 3h8l4 4v14H6zM14 3v5h4M9 12h6m-6 4h6"],
    ["baseline", "View Baseline Results", "M5 3h14v18H5zM8 8h8M8 12h8M8 16h5"],
  ]],
  ["Account", [
    ["history", "My Internships", "M3 7h18v14H3zM8 7V3h8v4M3 13h18"],
    ["profile", "Profile", "M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2M16 7a4 4 0 1 1-8 0 4 4 0 0 1 8 0z"],
  ]],
];
const sections = new Map(groups.flatMap(([, entries]) => entries.map(([id, label]) => [id, label])));

function Icon({ path }) {
  return <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor"
    strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={path} /></svg>;
}

export default function InternshipWorkspaceShell({ workspace, role, section, notifications, children }) {
  const { auth, logout } = useAuth();
  const [collapsed, setCollapsed] = useState(false);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [mobileLayout, setMobileLayout] = useState(() => window.matchMedia("(max-width: 900px)").matches);
  const drawer = useRef(null);
  const toggle = useRef(null);
  const heading = useRef(null);
  const oldSection = useRef(section);
  const lifecycle = workspace.status.replaceAll("_", " ");

  useEffect(() => {
    const mobile = window.matchMedia("(max-width: 900px)");
    function resize() {
      setMobileLayout(mobile.matches);
      if (!mobile.matches) drawer.current?.close();
    }
    mobile.addEventListener("change", resize);
    return () => mobile.removeEventListener("change", resize);
  }, []);

  useEffect(() => {
    if (oldSection.current === section) return;
    oldSection.current = section;
    if (!drawerOpen && document.activeElement?.closest(".iw-content")) heading.current?.focus();
  }, [section, drawerOpen]);

  function toggleNavigation() {
    if (window.matchMedia("(max-width: 900px)").matches) {
      drawer.current.showModal();
      setDrawerOpen(true);
    } else setCollapsed(value => !value);
  }

  function navigation(mobile = false) {
    return <nav aria-label={mobile ? "Mobile internship navigation" : "Internship navigation"}>
      <div className="iw-summary">
        <strong title={role}>{role || displayStudentTitle(workspace.title)}</strong>
        <span>{lifecycle}</span>
      </div>
      {groups.map(([group, items]) => <div className="iw-group" key={group}>
        <h2>{group}</h2>
        {items.filter(([id]) => id !== "baseline" || workspace.baseline_attempt_id).map(([id, label, icon]) => <Link key={id} to={workspaceUrl(workspace.id, id)} aria-current={section === id ? "page" : undefined}
          aria-label={label} title={label} onClick={mobile ? () => drawer.current.close() : undefined}>
          <Icon path={icon} /><span>{label}</span>
          {id === "workplace" && notifications.items.length > 0 && <span className="iw-nav-notification-count" aria-label={`${notifications.items.length} pending workplace actions`}>{notifications.items.length}</span>}
        </Link>)}
        {group === "Account" && <button type="button" onClick={logout} aria-label="Sign out" title="Sign out">
          <Icon path="M10 17l5-5-5-5m5 5H3m10-9h6a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2h-6" /><span>Sign out</span>
        </button>}
      </div>)}
    </nav>;
  }

  return <div className="iw-shell" data-collapsed={collapsed}>
    <header className="iw-header">
      <button ref={toggle} type="button" className="iw-toggle" aria-label="Toggle workspace navigation"
        aria-controls={mobileLayout ? "iw-mobile-nav" : "iw-desktop-nav"} aria-expanded={mobileLayout ? drawerOpen : !collapsed}
        onClick={toggleNavigation}><Icon path="M4 6h16M4 12h16M4 18h16" /></button>
      <strong>AI Internship Simulation</strong>
      {isDemoAccount(auth, workspace.title) && <span className="student-demo-badge">Demo Account</span>}
      <WorkplaceNotificationBell workspaceId={workspace.id} notifications={notifications.items}
        unavailable={notifications.unavailable} refresh={notifications.refresh} />
      <Link className="iw-account" to={workspaceUrl(workspace.id, "profile")} aria-label="Student account">
        <Icon path={groups[1][1][1][2]} /><span>{displayStudentTitle(auth.fullName) || "Student account"}</span>
      </Link>
    </header>
    <aside className="iw-sidebar" id="iw-desktop-nav">{navigation()}</aside>
    <dialog className="iw-drawer" id="iw-mobile-nav" ref={drawer} aria-label="Workspace navigation"
      onClose={() => { setDrawerOpen(false); toggle.current?.focus(); }}
      onClick={event => { if (event.target === event.currentTarget) drawer.current.close(); }}>
      <div className="iw-drawer-inner">
        <button type="button" className="iw-drawer-close" onClick={() => drawer.current.close()}>Close navigation</button>
        {navigation(true)}
      </div>
    </dialog>
    <main className="iw-main" id="workspace-main">
      <div className="iw-content">
        <h1 ref={heading} tabIndex={-1}>{sections.get(section)}</h1>
        <div aria-live="polite">
          {workspace.status === "paused" && <p className="iw-state">Internship paused. <Link to={workspaceUrl(workspace.id, "overview")}>View timing and resume controls</Link></p>}
          {["completed", "discontinued"].includes(workspace.status) && <p className="iw-state">Internship {workspace.status}</p>}
        </div>
        {children}
      </div>
    </main>
  </div>;
}
