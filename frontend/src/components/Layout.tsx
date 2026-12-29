import { useContext, useEffect, useRef, useState } from "react";
import { Link, NavLink, Outlet, useLocation, useNavigate } from "react-router";
import { logout } from "../api/session";
import { can, SessionContext, useCurrentUser } from "../auth/useCurrentUser";
import { useTheme } from "../hooks/useTheme";
import { PAGE_LABELS, SIMULATED_BANNER_TEXT } from "../labels";
import { Breadcrumbs } from "../shell/Breadcrumbs";
import { Clock } from "../shell/Clock";
import { CommandPalette, type PaletteAction } from "../shell/CommandPalette";
import { NAV_GROUPS, pageOf } from "../shell/navigation";
import { ShortcutHelp } from "../shell/ShortcutHelp";
import { TimeWindowSelect } from "../shell/TimeWindowSelect";
import { TimeWindowContext, useTimeWindowState } from "../shell/timeWindow";
import { useShortcuts } from "../shell/useShortcuts";
import { useSidebarCollapsed } from "../shell/useSidebarCollapsed";
import { UserMenu } from "../shell/UserMenu";
import { HealthIndicator } from "./HealthIndicator";
import { IconChat, IconClose, IconCollapse, IconMenu, IconSearch, IconShield, IconSimulated } from "./icons";
import { NotificationCenter } from "./NotificationCenter";
import { ThemeToggle } from "./ThemeToggle";

/**
 * The signed-in frame: sidebar (a drawer below 768 px), top bar, SIMULATED strip and content.
 * /login renders outside it, so that page has no navigation at all.
 */
export function Layout() {
  const current = useCurrentUser();
  const session = useContext(SessionContext);
  const navigate = useNavigate();
  const { pathname } = useLocation();
  const page = pageOf(pathname);
  const timeWindow = useTimeWindowState();
  const { toggle: toggleTheme } = useTheme();
  const groups = NAV_GROUPS.map((group) => ({
    ...group,
    items: group.items.filter((item) => can(current, item.needs)),
  })).filter((group) => group.items.length > 0);
  const shortcutItems = groups.flatMap((group) => group.items).filter((item) => item.key);
  const { collapsed, toggle: toggleCollapsed } = useSidebarCollapsed();
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [overlay, setOverlay] = useState<"palette" | "help" | null>(null);
  const menuButton = useRef<HTMLButtonElement>(null);
  const sidebar = useRef<HTMLElement>(null);
  const readsIncidents = can(current, "incidents.read");

  useEffect(() => {
    document.title = page ? `${page.label} · ICD` : "ICD";
  }, [page]);

  // The drawer takes focus when it opens; Escape closes it and gives focus back to Menu.
  useEffect(() => {
    if (!drawerOpen) return;
    sidebar.current?.querySelector<HTMLElement>("button, nav a")?.focus();
    const onKey = (event: KeyboardEvent) => {
      if (event.key !== "Escape") return;
      setDrawerOpen(false);
      menuButton.current?.focus();
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [drawerOpen]);

  const closeDrawer = () => setDrawerOpen(false);
  const signOut =
    session && current.kind === "known"
      ? () => {
          // The server ends the session; the page forgets it even when that call fails,
          // and then reads who is signed in again instead of guessing.
          logout().then(() => session.setUser(null), session.refresh);
        }
      : null;
  const actions: PaletteAction[] = [
    { label: "Switch theme", detail: "Dark or light", run: toggleTheme },
    { label: "Show keyboard shortcuts", detail: "Every key of the console", run: () => setOverlay("help") },
    ...(signOut ? [{ label: "Sign out", detail: "End this session", run: signOut }] : []),
  ];
  useShortcuts({
    palette: () => setOverlay((value) => (value === "palette" ? null : "palette")),
    copilot: () => readsIncidents && navigate("/copilot"),
    help: () => setOverlay("help"),
    go: (key) => {
      const item = shortcutItems.find((candidate) => candidate.key === key);
      if (item) navigate(item.to);
    },
  });

  const shellClass = ["shell", collapsed && "shell--collapsed", drawerOpen && "shell--drawer-open"]
    .filter(Boolean)
    .join(" ");

  return (
    <TimeWindowContext value={timeWindow}>
      <div className={shellClass}>
        <a className="skip-link" href="#main-content">
          Skip to content
        </a>

        <aside id="sidebar" ref={sidebar} className="sidebar">
          <div className="sidebar__brand" title="Intelligent Cyber Defense">
            <span className="sidebar__mark" aria-hidden="true">
              <IconShield />
            </span>
            <span className="sidebar__label">
              <strong>ICD</strong>
              <small>Intelligent Cyber Defense</small>
            </span>
          </div>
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
              <div key={group.title ?? "top"} className="sidebar__group">
                {group.title && (
                  <p className="sidebar__group-title" aria-hidden="true">
                    {group.title}
                  </p>
                )}
                <ul>
                  {group.items.map((item) => (
                    <li key={item.to}>
                      <NavLink to={item.to} className="sidebar__link" title={collapsed ? item.label : undefined} onClick={closeDrawer}>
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

        <div className="shell__column">
          <div className="shell__top">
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
                <span className="sr-only">Menu</span>
              </button>
              <p className="topbar__title">
                <strong>{page?.label ?? PAGE_LABELS.notFound}</strong>
                <span>{page?.hint ?? "This address leads nowhere"}</span>
              </p>
              <button type="button" className="topbar__search" aria-keyshortcuts="Control+K" onClick={() => setOverlay("palette")}>
                <IconSearch />
                <span>Search or run a command…</span>
                <kbd aria-hidden="true">Ctrl K</kbd>
              </button>
              <div className="topbar__tools">
                <TimeWindowSelect />
                <HealthIndicator />
                <Clock />
                <ThemeToggle />
                {readsIncidents && <NotificationCenter current={current} />}
                <UserMenu current={current} onSignOut={signOut} />
              </div>
            </header>
            <div className="sim-banner">
              <IconSimulated />
              <span>{SIMULATED_BANNER_TEXT}</span>
            </div>
          </div>

          <main id="main-content" className="app-main" tabIndex={-1} inert={drawerOpen}>
            <Breadcrumbs />
            <Outlet />
          </main>
        </div>

        {readsIncidents && pathname !== "/copilot" && (
          <Link to="/copilot" className="ask-copilot" aria-keyshortcuts="Control+J">
            <IconChat />
            <span>Ask Copilot</span>
            <kbd aria-hidden="true">Ctrl J</kbd>
          </Link>
        )}
        {overlay === "palette" && <CommandPalette current={current} actions={actions} onClose={() => setOverlay(null)} />}
        {overlay === "help" && <ShortcutHelp items={shortcutItems} onClose={() => setOverlay(null)} />}
      </div>
    </TimeWindowContext>
  );
}
