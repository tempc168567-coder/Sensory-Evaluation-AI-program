/**
 * App shell styled after a macOS window: a floating rounded "window" on a
 * desktop-gray backdrop, a traffic-light title bar, and a frosted sidebar
 * for primary navigation. Pages opted into the new look render their
 * content as `children`; everything else (nav, chrome) lives here so it
 * stays consistent as more pages adopt it.
 */
import { useEffect, useState, type ReactNode } from "react";
import { Link } from "@tanstack/react-router";
import { useAuth } from "../auth/context";
import { bi } from "../lib/i18n";
import { mac } from "../styles/macos";
import { IconHome, IconFolder, IconUsers, IconBook, IconDoc, IconGear } from "./icons";

export type NavKey = "dashboard" | "studies" | "panelists" | "lexicons" | "templates" | "admin";

const NAV_ITEMS: { key: NavKey; to: string; labelKey: Parameters<typeof bi>[0]; icon: typeof IconHome }[] = [
  { key: "dashboard", to: "/dashboard", labelKey: "nav_dashboard", icon: IconHome },
  { key: "studies", to: "/studies", labelKey: "nav_studies", icon: IconFolder },
  { key: "panelists", to: "/panelists", labelKey: "nav_panelists", icon: IconUsers },
  { key: "lexicons", to: "/lexicons", labelKey: "nav_lexicons", icon: IconBook },
  { key: "templates", to: "/report-templates", labelKey: "nav_templates", icon: IconDoc },
];

// Below this viewport width the sidebar collapses to icons-only; the
// hamburger button in the title bar temporarily expands it as an overlay.
const COMPACT_BREAKPOINT = 1024;

function useIsCompact() {
  const [isCompact, setIsCompact] = useState(
    () => typeof window !== "undefined" && window.innerWidth <= COMPACT_BREAKPOINT,
  );
  useEffect(() => {
    function onResize() {
      setIsCompact(window.innerWidth <= COMPACT_BREAKPOINT);
    }
    window.addEventListener("resize", onResize);
    return () => window.removeEventListener("resize", onResize);
  }, []);
  return isCompact;
}

export function AppShell({
  active,
  title,
  children,
}: {
  active: NavKey;
  title: string;
  children: ReactNode;
}) {
  const { user, logout } = useAuth();
  const isCompact = useIsCompact();
  const [expanded, setExpanded] = useState(false);
  useEffect(() => {
    if (!isCompact) setExpanded(false);
  }, [isCompact]);

  const sidebarWide = !isCompact || expanded;
  const initials = user?.email?.charAt(0).toUpperCase() ?? "U";
  const items = user?.role === "admin"
    ? [...NAV_ITEMS, { key: "admin" as const, to: "/admin", labelKey: "nav_admin" as const, icon: IconGear }]
    : NAV_ITEMS;

  return (
    <div style={shellStyle.desk}>
      <div style={shellStyle.window}>
        {/* Title bar */}
        <div style={shellStyle.titleBar}>
          <div style={shellStyle.traffic}>
            <span style={{ ...shellStyle.dot, background: mac.color.trafficRed }} />
            <span style={{ ...shellStyle.dot, background: mac.color.trafficYellow }} />
            <span style={{ ...shellStyle.dot, background: mac.color.trafficGreen }} />
          </div>
          <span style={shellStyle.titleText}>{title}</span>
          {isCompact ? (
            <button
              onClick={() => setExpanded((x) => !x)}
              aria-label={expanded ? "Collapse sidebar" : "Expand sidebar"}
              style={shellStyle.menuBtn}
            >
              ☰
            </button>
          ) : (
            <div style={{ width: 54 }} />
          )}
        </div>

        <div style={shellStyle.body}>
          {/* Backdrop behind the overlaid sidebar, dismisses it on click */}
          {isCompact && expanded && (
            <div style={shellStyle.backdrop} onClick={() => setExpanded(false)} />
          )}

          {/* Sidebar */}
          <aside
            style={{
              ...shellStyle.sidebar,
              width: sidebarWide ? 220 : 60,
              ...(isCompact && expanded ? shellStyle.sidebarOverlay : null),
            }}
          >
            <div style={shellStyle.appName}>{sidebarWide ? "SensoryLab" : "SL"}</div>
            <nav style={shellStyle.navList}>
              {items.map((item) => {
                const isActive = item.key === active;
                const Icon = item.icon;
                return (
                  <Link
                    key={item.key}
                    to={item.to}
                    onClick={() => setExpanded(false)}
                    title={!sidebarWide ? bi(item.labelKey) : undefined}
                    style={{
                      ...shellStyle.navItem,
                      ...(sidebarWide ? null : shellStyle.navItemCompact),
                      ...(isActive ? shellStyle.navItemActive : null),
                    }}
                  >
                    <Icon size={16} style={{ flexShrink: 0, color: isActive ? mac.color.accent : mac.color.secondaryLabel }} />
                    {sidebarWide && <span>{bi(item.labelKey)}</span>}
                  </Link>
                );
              })}
            </nav>

            <div style={shellStyle.sidebarFooter}>
              <div
                style={{ ...shellStyle.accountRow, ...(sidebarWide ? null : shellStyle.accountRowCompact) }}
                onClick={isCompact && !expanded ? () => setExpanded(true) : undefined}
              >
                <div style={shellStyle.avatar}>{initials}</div>
                {sidebarWide && <span style={shellStyle.accountEmail}>{user?.email ?? ""}</span>}
              </div>
              {sidebarWide && (
                <button onClick={logout} style={shellStyle.signOutBtn}>
                  {bi("sign_out")}
                </button>
              )}
            </div>
          </aside>

          {/* Content */}
          <main id="main-content" style={{ ...shellStyle.content, ...(isCompact ? shellStyle.contentCompact : null) }}>
            {children}
          </main>
        </div>
      </div>
    </div>
  );
}

const shellStyle = {
  desk: {
    minHeight: "100vh",
    background: `linear-gradient(160deg, #eef0f3 0%, ${mac.color.deskBg} 100%)`,
    display: "flex",
    justifyContent: "center",
    padding: "clamp(0px, 1.5vw, 16px)",
    fontFamily: mac.font.system,
    color: mac.color.label,
  },
  window: {
    width: "100%",
    maxWidth: 1440,
    height: "clamp(480px, calc(100vh - 32px), 980px)",
    background: mac.color.windowBg,
    borderRadius: mac.radius.window,
    boxShadow: mac.shadow.window,
    overflow: "hidden",
    display: "flex",
    flexDirection: "column" as const,
  },
  titleBar: {
    height: 38,
    flexShrink: 0,
    display: "flex",
    alignItems: "center",
    justifyContent: "space-between",
    padding: "0 14px",
    background: mac.color.sidebarBg,
    ...mac.blur,
    borderBottom: `1px solid ${mac.color.hairline}`,
  },
  traffic: { display: "flex", gap: 8, width: 54 },
  dot: { width: 12, height: 12, borderRadius: "50%", display: "inline-block" },
  titleText: {
    fontSize: 13,
    fontWeight: 600,
    color: mac.color.secondaryLabel,
  },

  menuBtn: {
    background: "transparent",
    border: "none",
    cursor: "pointer",
    fontSize: 15,
    lineHeight: 1,
    color: mac.color.secondaryLabel,
    padding: "2px 6px",
    borderRadius: mac.radius.control,
    width: 54,
  },

  body: { flex: 1, display: "flex", minHeight: 0, position: "relative" as const },

  backdrop: {
    position: "absolute" as const,
    inset: 0,
    background: "rgba(0,0,0,0.25)",
    zIndex: 15,
  },

  sidebar: {
    flexShrink: 0,
    background: mac.color.sidebarBg,
    ...mac.blur,
    borderRight: `1px solid ${mac.color.hairline}`,
    display: "flex",
    flexDirection: "column" as const,
    padding: "14px 10px",
    transition: "width 0.15s ease",
    overflow: "hidden",
  },
  sidebarOverlay: {
    position: "absolute" as const,
    left: 0,
    top: 0,
    bottom: 0,
    zIndex: 20,
    boxShadow: mac.shadow.popover,
  },
  appName: {
    fontSize: 13,
    fontWeight: 700,
    color: mac.color.tertiaryLabel,
    textTransform: "uppercase" as const,
    letterSpacing: "0.04em",
    padding: "4px 10px 12px",
  },
  navList: { display: "flex", flexDirection: "column" as const, gap: 2 },
  navItem: {
    display: "flex",
    alignItems: "center",
    gap: 9,
    padding: "6px 10px",
    borderRadius: mac.radius.control,
    fontSize: 13,
    fontWeight: 500,
    color: mac.color.label,
    textDecoration: "none",
  } as React.CSSProperties,
  navItemActive: {
    background: mac.color.accentSoft,
    color: mac.color.accent,
    fontWeight: 600,
  },
  navItemCompact: { justifyContent: "center" },

  sidebarFooter: {
    marginTop: "auto",
    paddingTop: 10,
    borderTop: `1px solid ${mac.color.hairline}`,
    display: "flex",
    flexDirection: "column" as const,
    gap: 8,
  },
  accountRow: { display: "flex", alignItems: "center", gap: 8, padding: "0 10px" },
  accountRowCompact: { justifyContent: "center", padding: 0, cursor: "pointer" },
  avatar: {
    width: 26, height: 26, borderRadius: "50%",
    background: mac.color.accent, color: "#fff",
    display: "flex", alignItems: "center", justifyContent: "center",
    fontSize: 12, fontWeight: 700, flexShrink: 0,
  },
  accountEmail: {
    fontSize: 12, color: mac.color.secondaryLabel,
    overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" as const,
  },
  signOutBtn: {
    margin: "0 10px",
    padding: "5px 0",
    background: "transparent",
    border: `1px solid ${mac.color.controlBorder}`,
    borderRadius: mac.radius.control,
    fontSize: 12,
    fontWeight: 500,
    color: mac.color.label,
    cursor: "pointer",
  },

  content: {
    flex: 1,
    overflowY: "auto" as const,
    padding: "28px 36px 48px",
  },
  contentCompact: {
    padding: "18px 16px 32px",
  },
};
