import { NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import { AnimatePresence, motion } from "framer-motion";
import { useAuth } from "../context/AuthContext";
import { useSimulation } from "../context/SimulationContext";
import { useCompany, useManager, useProject, useProjectState } from "../hooks/useApi";
import { useCompanyWebSocket } from "../hooks/useCompanyWebSocket";
import StatusStrip from "./StatusStrip";
import NotificationsBell from "./NotificationsBell";

const TABS = [
  { to: "/dashboard", label: "Overview", icon: "M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z" },
  { to: "/simulation", label: "Simulation", icon: "M3 7h18v14H3zM8 7V4h8v3M3 13h18M10 13v2h4v-2" },
  { to: "/board", label: "Tasks", icon: "M3 5l1.5 1.5L7 3M10 5h11M3 12l1.5 1.5L7 10M10 12h11M3 19l1.5 1.5L7 17M10 19h11" },
  { to: "/chat", label: "Messages", icon: "M5 4h14a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H9l-6 4V6a2 2 0 0 1 2-2ZM7 9h10M7 13h6" },
  { to: "/timeline", label: "Timeline", icon: "M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0M12 7v5l3 2" },
  { to: "/intelligence", label: "Reports & skills", icon: "M3 3v18h18M8 16v-3m5 3V6m5 10V9" },
  { to: "/admin", label: "Faculty admin", icon: "M12 3 4 6v6q0 6 8 10 8-4 8-10V6zM9 12l2 2 4-4" },
];

function NavigationIcon({ path }) {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.75"
      strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d={path} />
    </svg>
  );
}

function BrandMark() {
  return <span className="brand-mark"><NavigationIcon path="M4 21V5a2 2 0 0 1 2-2h12a2 2 0 0 1 2 2v16M2 21h20M9 21v-4h6v4M8 7h2m4 0h2M8 12h2m4 0h2" /></span>;
}

export default function Layout() {
  const { auth, logout } = useAuth();
  const { simulation, clearSimulation } = useSimulation();
  const location = useLocation();
  const navigate = useNavigate();
  useCompanyWebSocket(simulation?.companyId);

  const { data: company } = useCompany(simulation?.companyId);
  const { data: manager } = useManager(simulation?.companyId);
  const { data: project } = useProject(simulation?.projectId);
  const { data: state } = useProjectState(simulation?.projectId);

  const handleNewSimulation = () => {
    clearSimulation();
    navigate("/");
  };

  return (
    <div className="app-shell">
      <aside className="app-sidebar">
        <div className="brand-lockup"><BrandMark /><span><strong>AI Internship</strong><small>Simulation platform</small></span></div>
        <p className="sidebar-label">WORKSPACE</p>
        <nav className="sidebar-nav" aria-label="Main navigation">
          {TABS.filter((tab) => tab.to !== "/admin" || auth?.role === "admin").map((tab) => (
            <NavLink key={tab.to} to={tab.to} className={({ isActive }) => `sidebar-link ${isActive ? "sidebar-link-active" : ""}`}>
              <span className="sidebar-icon" aria-hidden="true"><NavigationIcon path={tab.icon} /></span><span>{tab.label}</span>
            </NavLink>
          ))}
        </nav>
        <div className="sidebar-bottom">
          <div className="workspace-card"><span className="workspace-dot"/><div><strong>{company?.name || "Your workspace"}</strong><small>{project?.title || "Active internship"}</small></div></div>
          <div className="profile-row"><span className="profile-avatar">{String(auth?.studentId || "U").slice(0, 1).toUpperCase()}</span><span className="profile-copy"><strong>{auth?.studentId || "Learner"}</strong><small>{auth?.role === "admin" ? "Faculty account" : "Student account"}</small></span><button className="signout-button" onClick={logout} aria-label="Sign out" title="Sign out"><NavigationIcon path="M9 4H4v16h5M10 12h11m-4-4 4 4-4 4" /></button></div>
        </div>
      </aside>
      <div className="app-main">
        <header className="app-topbar">
          <div className="mobile-brand"><BrandMark /><strong>AI Internship</strong></div>
          <div className="topbar-context"><StatusStrip company={company} project={project} sprintNumber={state?.current_sprint_number} satisfaction={state?.manager_satisfaction_category} managerName={manager?.name}/></div>
          <div className="topbar-actions"><NotificationsBell key={simulation?.companyId} companyId={simulation?.companyId}/><button onClick={handleNewSimulation} className="btn-secondary">+ New simulation</button></div>
        </header>
        <nav className="mobile-nav" aria-label="Main navigation">{TABS.filter((tab) => tab.to !== "/admin" || auth?.role === "admin").map((tab) => <NavLink key={tab.to} to={tab.to} className={({ isActive }) => `mobile-nav-link ${isActive ? "mobile-nav-active" : ""}`}>{tab.label}</NavLink>)}</nav>
        <main className="app-content">
          <AnimatePresence mode="wait"><motion.div key={location.pathname} initial={{ opacity: 0, y: 5 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }} transition={{ duration: 0.16 }} className="app-page"><Outlet/></motion.div></AnimatePresence>
        </main>
      </div>
    </div>
  );
}
