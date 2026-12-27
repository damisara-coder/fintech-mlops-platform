import { NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { Activity, BarChart3, Bell, ChevronDown, CreditCard, LayoutDashboard, LogOut, ShieldCheck } from "lucide-react";
import { useAuth } from "../auth/useAuth";
import { fetchReviewQueue } from "../api/review";
import { canAccess } from "../auth/roles";
import { useSystemHealth } from "../hooks/useSystemHealth";
import DegradedBanner from "./DegradedBanner";
import ErrorBoundary from "./ErrorBoundary";
import "../health.css";

const links = [
  { to: "/dashboard", label: "Dashboard", icon: LayoutDashboard },
  { to: "/review", label: "Human Review", icon: ShieldCheck },
  { to: "/simulator", label: "Payment Simulator", icon: CreditCard },
  { to: "/analytics", label: "ML Analytics", icon: BarChart3 },
  { to: "/health", label: "System Health", icon: Activity },
];

export default function Layout() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const role = user?.role;
  const visibleLinks = links.filter((l) => !role || canAccess(role, l.to));
  const canSeeHealth = !!role && canAccess(role, "/health");
  const canSeeReview = !!role && canAccess(role, "/review");
  const health = useSystemHealth(canSeeHealth);
  // Le badge de Human Review vient de la vraie file (même requête que l'écran Review).
  const queue = useQuery({ queryKey: ["review-queue"], queryFn: fetchReviewQueue, enabled: canSeeReview, refetchInterval: 15000 });

  const current = links.find((l) => location.pathname.startsWith(l.to))?.label ?? "Workspace";

  let statusClass = "idle";
  let statusText = "Checking…";
  if (health.isError) { statusClass = "bad"; statusText = "Backend unreachable"; }
  else if (health.data?.status === "UP") { statusClass = ""; statusText = "All systems operational"; }
  else if (health.data) { statusClass = health.data.status === "DOWN" ? "bad" : "warn"; statusText = health.data.status === "DOWN" ? "Service down" : "Degraded service"; }

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-mark"><ShieldCheck size={21} /></div>
          <div><b>SentinelRisk</b><small>RISK INTELLIGENCE</small></div>
        </div>
        <div className="workspace-label">WORKSPACE</div>
        <nav>
          {visibleLinks.map(({ to, label, icon: Icon }) => (
            <NavLink key={to} to={to} className={({ isActive }) => `nav-link ${isActive ? "active" : ""}`}>
              <Icon size={18} />
              <span>{label}</span>
              {label === "Human Review" && queue.data ? <em>{queue.data.length}</em> : null}
            </NavLink>
          ))}
        </nav>
        <div className="sidebar-bottom">
          <div className="workspace-label">SYSTEM</div>
          {canSeeHealth && <div className="system-status"><span className={`pulse-dot ${statusClass}`} /> {statusText}</div>}
          <button className="nav-link logout" onClick={() => { logout(); navigate("/login"); }}>
            <LogOut size={17} /> Sign out
          </button>
        </div>
      </aside>
      <main className="main-area">
        <header className="topbar">
          <div className="breadcrumb">Workspace <span>/</span> <b>{current}</b></div>
          <div className="top-actions">
            <span className="env-pill"><i /> DEMO ENVIRONMENT</span>
            <button className="icon-button" aria-label="Notifications"><Bell size={18} /><i /></button>
            <div className="user-menu">
              <div className="avatar">{user?.name?.slice(0, 1).toUpperCase() || "H"}</div>
              <div><b>{user?.name || "Analyst"}</b><small>{user?.role || "RISK_OPS"}</small></div>
              <ChevronDown size={14} />
            </div>
          </div>
        </header>
        <div className="page-content">
          <DegradedBanner />
          <ErrorBoundary resetKey={location.pathname}>
            <Outlet />
          </ErrorBoundary>
        </div>
        <footer>
          SentinelRisk <span>•</span> Risk intelligence platform
          <span className="footer-right">{health.data?.model_version ? <>Model <b>{health.data.model_version}</b> · </> : null}v1.0.0</span>
        </footer>
      </main>
    </div>
  );
}
