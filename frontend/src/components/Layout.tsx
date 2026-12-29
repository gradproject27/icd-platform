import { useContext, useEffect, useRef, useState, type ReactNode } from "react";
import { Link, NavLink, Outlet } from "react-router";
import { logout } from "../api/session";
import type { Permission } from "../auth/roles";
import { can, SessionContext, useCurrentUser, type CurrentRole } from "../auth/useCurrentUser";
import { PAGE_LABELS, ROLE_LABELS, SIMULATED_BANNER_TEXT } from "../labels";
import { Breadcrumbs } from "../shell/Breadcrumbs";
import { QuickJump } from "../shell/QuickJump";
import { useSidebarCollapsed } from "../shell/useSidebarCollapsed";
import { HealthIndicator } from "./HealthIndicator";
import {
  IconAi,
  IconAlerts,
  IconAssets,
  IconCases,
  IconRules,
  IconAudit,
  IconCollapse,
  IconConfiguration,
  IconEntities,
  IconIncidents,
  IconClose,
  IconMenu,
  IconOverview,
  IconReview,
  IconSimulated,
  IconUpload,
  IconUser,
} from "./icons";
import { NotificationCenter } from "./NotificationCenter";
import { ThemeToggle } from "./ThemeToggle";

type NavItem = { to: string; label: string; icon: ReactNode; needs: Permission };
type NavGroup = { title: string; items: NavItem[] };

// Sidebar groups (design spec section 3). Link names are the accessible names the tests use.
const NAV_GROUPS: NavGroup[] = [
  {
    title: "Monitor",
    items: [
      { to: "/overview", label: PAGE_LABELS.overview, icon: <IconOverview />, needs: "incidents.read" },
      { to: "/alerts", label: PAGE_LABELS.alerts, icon: <IconAlerts />, needs: "incidents.read" },
      { to: "/incidents", label: PAGE_LABELS.incidents, icon: <IconIncidents />, needs: "incidents.read" },
      { to: "/cases", label: PAGE_LABELS.cases, icon: <IconCases />, needs: "incidents.read" },
    ],
  },
  {
    title: "Investigate",
    items: [
      { to: "/ai-analysis", label: PAGE_LABELS.aiAnalysis, icon: <IconAi />, needs: "incidents.read" },
      { to: "/entities", label: PAGE_LABELS.entities, icon: <IconEntities />, needs: "incidents.read" },
      { to: "/assets", label: PAGE_LABELS.assets, icon: <IconAssets />, needs: "assets.read" },
    ],
  },
  {
    title: "Respond",
    items: [
      { to: "/review", label: PAGE_LABELS.review, icon: <IconReview />, needs: "incidents.read" },
      { to: "/responses", label: PAGE_LABELS.responses, icon: <IconSimulated />, needs: "incidents.read" },
    ],
  },
  {
    title: "Administration",
    items: [
      { to: "/upload", label: PAGE_LABELS.upload, icon: <IconUpload />, needs: "uploads.create" },
      { to: "/rules", label: PAGE_LABELS.rules, icon: <IconRules />, needs: "incidents.read" },
      { to: "/audit-log", label: PAGE_LABELS.auditLog, icon: <IconAudit />, needs: "audit.read" },
      { to: "/configuration", label: PAGE_LABELS.configuration, icon: <IconConfiguration />, needs: "configuration.read" },
      { to: "/users", label: PAGE_LABELS.users, icon: <IconUser />, needs: "users.manage" },
    ],
  },
];

function roleText(current: CurrentRole) {
  if (current.kind === "loading") return "Checking role…";
  if (current.kind === "unknown") return "Role unknown";
  return ROLE_LABELS[current.role];
}

/**
 * The signed-in frame: SIMULATED strip, top bar, sidebar (a drawer below 768 px) and content.
 * /login renders outside it, so that page has no navigation at all.
 */
export function Layout() {
  const current = useCurrentUser();
  const session = useContext(SessionContext);
  const groups = NAV_GROUPS.map((group) => ({
    ...group,
    items: group.items.filter((item) => can(current, item.needs)),
  })).filter((group) => group.items.length > 0);
  const { collapsed, toggle: toggleCollapsed } = useSidebarCollapsed();
  const [drawerOpen, setDrawerOpen] = useState(false);
  const menuButton = useRef<HTMLButtonElement>(null);
  const sidebar = useRef<HTMLElement>(null);

  // The drawer takes focus when it opens; Escape closes it and gives focus back to Menu.
  useEffect(() => {
    if (!drawerOpen) return;
    sidebar.current?.querySelector<HTMLElement>("a, button")?.focus();
    const onKey = (event: KeyboardEvent) => {
      if (event.key !== "Escape") return;
      setDrawerOpen(false);
      menuButton.current?.focus();
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [drawerOpen]);

  const closeDrawer = () => setDrawerOpen(false);

  const shellClass = ["shell", collapsed && "shell--collapsed", drawerOpen && "shell--drawer-open"]
    .filter(Boolean)
    .join(" ");

  return (
    <div className={shellClass}>
      <a className="skip-link" href="#main-content">
        Skip to content
      </a>

      <div className="shell__top">
        <div className="sim-banner">
          <IconSimulated />
          <span>{SIMULATED_BANNER_TEXT}</span>
        </div>

        <header className="topbar">
          <button
            ref={menuButton}
            type="button"
            className="topbar__menu"
            aria-expanded={drawerOpen}
            aria-controls="sidebar"
            onClick={() => setDrawerOpen((open) => !open)}
          >
            <IconMenu />
            <span className="topbar__menu-text">Menu</span>
          </button>
          <span className="topbar__brand" title="Intelligent Cyber Defense">
            <span className="topbar__mark" aria-hidden="true" />
            ICD
          </span>
          <Breadcrumbs />
          <div className="topbar__tools">
            {can(current, "incidents.read") && <QuickJump />}
            <ThemeToggle />
            {can(current, "incidents.read") && <NotificationCenter current={current} />}
            <HealthIndicator />
            <span className="topbar__role" title={current.kind === "known" ? `Signed in as ${current.user}` : undefined}>
              <IconUser />
              {roleText(current)}
            </span>
            {session && current.kind === "known" && (
              <>
                <Link to="/account">Password</Link>
                <button
                  type="button"
                  onClick={() => {
                    // The server ends the session; the page forgets it even when that call fails,
                    // and then reads who is signed in again instead of guessing.
                    logout().then(() => session.setUser(null), session.refresh);
                  }}
                >
                  Sign out
                </button>
              </>
            )}
          </div>
        </header>
      </div>

      <div className="shell__body">
        <aside id="sidebar" ref={sidebar} className="sidebar">
          {/* Drawer only (hidden by CSS at 768 px and wider), decision D16. */}
          <button
            type="button"
            className="sidebar__close"
            onClick={() => {
              closeDrawer();
              menuButton.current?.focus();
            }}
          >
            <IconClose />
            Close menu
          </button>
          <nav aria-label="Main">
            {groups.map((group) => (
              <div key={group.title} className="sidebar__group">
                <p className="sidebar__group-title" aria-hidden="true">
                  {group.title}
                </p>
                <ul>
                  {group.items.map((item) => (
                    <li key={item.to}>
                      <NavLink to={item.to} className="sidebar__link" title={item.label} onClick={closeDrawer}>
                        {item.icon}
                        <span className="sidebar__label">{item.label}</span>
                      </NavLink>
                    </li>
                  ))}
                </ul>
              </div>
            ))}
          </nav>
          <button
            type="button"
            className="sidebar__collapse"
            aria-pressed={collapsed}
            title={collapsed ? "Expand the sidebar" : "Collapse the sidebar to icons"}
            onClick={toggleCollapsed}
          >
            <IconCollapse />
            <span className="sidebar__label">Collapse sidebar</span>
          </button>
        </aside>

        {drawerOpen && <div className="shell__backdrop" aria-hidden="true" onClick={closeDrawer} />}

        <main id="main-content" className="app-main" tabIndex={-1} inert={drawerOpen}>
          <Outlet />
        </main>
      </div>
    </div>
  );
}
