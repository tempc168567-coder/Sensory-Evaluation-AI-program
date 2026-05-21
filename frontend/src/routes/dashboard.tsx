import { createRoute, Link } from "@tanstack/react-router";
import { useQuery } from "@tanstack/react-query";
import { authenticatedRoute } from "./_authenticated";
import { dashboardApi, type DashboardData, type ActiveDeploymentSummary } from "../api/editor";
import { useAuth } from "../auth/context";
import { bi } from "../lib/i18n";

export const dashboardRoute = createRoute({
  getParentRoute: () => authenticatedRoute,
  path: "/dashboard",
  component: DashboardPage,
});

// ── Method label map ──────────────────────────────────────────────────────────

const METHOD_LABELS: Record<string, string> = {
  binomial_discrimination: "Binomial",
  dprime_thurstonian: "d′ Thurstonian",
  descriptive_stats: "Descriptive",
  anova_oneway: "ANOVA",
  cata_cochran: "CATA",
  correspondence_analysis: "CA Biplot",
  jar_penalty: "JAR Penalty",
};

// ── Page ──────────────────────────────────────────────────────────────────────

function DashboardPage() {
  const { user, logout } = useAuth();

  const { data, isLoading, isError, dataUpdatedAt } = useQuery<DashboardData>({
    queryKey: ["dashboard"],
    queryFn: dashboardApi.get,
    refetchInterval: 30_000,
  });

  const lastUpdated = dataUpdatedAt
    ? new Date(dataUpdatedAt).toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit" })
    : null;

  return (
    <div style={s.page}>
      {/* ── Nav ── */}
      <header style={s.nav}>
        <div style={s.navBrand}>{bi("app_name")}</div>
        <nav style={s.navLinks}>
          <span style={s.navActive}>{bi("nav_dashboard")}</span>
          <Link to="/studies" style={s.navLink}>{bi("nav_studies")}</Link>
          <Link to="/panelists" style={s.navLink}>{bi("nav_panelists")}</Link>
          <Link to="/report-templates" style={s.navLink}>{bi("nav_templates")}</Link>
        </nav>
        <div style={s.navRight}>
          {lastUpdated && <span style={s.lastUpdated}>Updated {lastUpdated}</span>}
          <span style={s.userEmail}>{user?.email}</span>
          <button onClick={logout} style={s.btnGhost}>{bi("sign_out")}</button>
        </div>
      </header>

      <main style={s.main}>
        <div style={s.pageHeader}>
          <h1 style={s.h1}>{bi("dashboard")}</h1>
        </div>

        {isLoading && <p style={s.muted}>{bi("loading")}</p>}
        {isError && <p style={s.error}>{bi("failed_load")}.</p>}

        {data && (
          <>
            {/* ── Stat cards ── */}
            <div style={s.statsRow}>
              <StatCard label={bi("studies")} value={data.stats.total_studies} color="#2563eb" />
              <StatCard label={bi("active_deployments")} value={data.stats.active_deployments} color="#16a34a" />
              <StatCard label={bi("panelists")} value={data.stats.total_panelists} color="#7c3aed" />
              <StatCard label={bi("analyses_run")} value={data.stats.total_analyses} color="#ea580c" />
            </div>

            {/* ── Two-column layout ── */}
            <div style={s.twoCol}>
              {/* Active Deployments */}
              <section style={s.card}>
                <div style={s.cardHeader}>
                  <h2 style={s.cardTitle}>{bi("active_deployments")}</h2>
                  <span style={{ ...s.badge, background: "#dcfce7", color: "#15803d" }}>
                    {data.active_deployments.length} open
                  </span>
                </div>

                {data.active_deployments.length === 0 ? (
                  <p style={s.muted}>{bi("no_deployments_open")}.</p>
                ) : (
                  data.active_deployments.map((dep) => (
                    <DeploymentCard key={dep.id} dep={dep} />
                  ))
                )}
              </section>

              {/* Recent Studies */}
              <section style={s.card}>
                <div style={s.cardHeader}>
                  <h2 style={s.cardTitle}>{bi("recent_studies")}</h2>
                  <Link to="/studies" style={s.linkSm}>{bi("view_all")} →</Link>
                </div>

                {data.recent_studies.length === 0 ? (
                  <p style={s.muted}>{bi("no_studies_yet")}.</p>
                ) : (
                  <div>
                    {data.recent_studies.map((study) => (
                      <Link
                        key={study.id}
                        to="/studies/$studyId"
                        params={{ studyId: study.id }}
                        style={s.studyRow}
                      >
                        <div style={{ display: "flex", alignItems: "center", gap: 8, minWidth: 0 }}>
                          <code style={s.studyCode}>{study.code}</code>
                          <span style={s.studyTitle}>{study.title}</span>
                        </div>
                        <div style={{ display: "flex", gap: 6, flexShrink: 0, alignItems: "center" }}>
                          {study.has_active_deployment && (
                            <span style={{ ...s.badge, background: "#dcfce7", color: "#15803d", fontSize: "0.68rem" }}>
                              live
                            </span>
                          )}
                          <span style={{
                            ...s.badge,
                            background: study.version_status === "locked" ? "#eff6ff" : "#fafafa",
                            color: study.version_status === "locked" ? "#2563eb" : "#9ca3af",
                            fontSize: "0.68rem",
                          }}>
                            {study.version_status ?? "—"}
                          </span>
                          <span style={s.methodBadge}>{study.method}</span>
                        </div>
                      </Link>
                    ))}
                  </div>
                )}
              </section>
            </div>

            {/* ── Recent Analyses ── */}
            {data.recent_analyses.length > 0 && (
              <section style={{ ...s.card, marginTop: 20 }}>
                <div style={s.cardHeader}>
                  <h2 style={s.cardTitle}>{bi("recent_analyses")}</h2>
                </div>
                <table style={s.table}>
                  <thead>
                    <tr>
                      {[bi("studies"), bi("method"), bi("completed")].map((h) => (
                        <th key={h} style={s.th}>{h}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {data.recent_analyses.map((a) => (
                      <tr key={a.id}>
                        <td style={s.td}>
                          <Link
                            to="/studies/$studyId"
                            params={{ studyId: a.study_id }}
                            style={{ color: "#2563eb", textDecoration: "none", fontSize: "0.875rem" }}
                          >
                            <code style={{ marginRight: 6, fontSize: "0.8rem", color: "#6b7280" }}>{a.study_code}</code>
                            {a.study_title}
                          </Link>
                        </td>
                        <td style={s.td}>
                          <span style={s.methodBadge}>
                            {METHOD_LABELS[a.method] ?? a.method}
                          </span>
                        </td>
                        <td style={{ ...s.td, color: "#6b7280", fontSize: "0.8rem" }}>
                          {new Date(a.created_at).toLocaleString(undefined, {
                            month: "short", day: "numeric",
                            hour: "2-digit", minute: "2-digit",
                          })}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </section>
            )}
          </>
        )}
      </main>
    </div>
  );
}

// ── Sub-components ────────────────────────────────────────────────────────────

function StatCard({ label, value, color }: { label: string; value: number; color: string }) {
  return (
    <div style={{ ...s.statCard, borderTop: `3px solid ${color}` }}>
      <div style={{ fontSize: "2rem", fontWeight: 700, color, lineHeight: 1.1 }}>{value}</div>
      <div style={{ fontSize: "0.8rem", color: "#6b7280", marginTop: 4 }}>{label}</div>
    </div>
  );
}

function DeploymentCard({ dep }: { dep: ActiveDeploymentSummary }) {
  const pct = dep.target_n ? Math.min(100, Math.round((dep.session_count / dep.target_n) * 100)) : null;
  const closeDate = new Date(dep.closes_at);
  const hoursLeft = Math.round((closeDate.getTime() - Date.now()) / 3_600_000);

  return (
    <Link
      to="/studies/$studyId"
      params={{ studyId: dep.study_id }}
      style={s.depCard}
    >
      <div style={{ display: "flex", alignItems: "flex-start", justifyContent: "space-between", gap: 8 }}>
        <div style={{ minWidth: 0 }}>
          <div style={{ fontSize: "0.875rem", fontWeight: 600, marginBottom: 2 }}>{dep.name}</div>
          <div style={{ fontSize: "0.75rem", color: "#6b7280" }}>
            <code style={{ marginRight: 4 }}>{dep.study_code}</code>{dep.study_title}
          </div>
        </div>
        <span style={{ ...s.badge, background: "#dbeafe", color: "#1e40af", flexShrink: 0 }}>
          {dep.mode.replace("_", " ")}
        </span>
      </div>

      <div style={{ marginTop: 10 }}>
        <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 4, fontSize: "0.75rem", color: "#6b7280" }}>
          <span>{dep.session_count} sessions{dep.target_n ? ` / ${dep.target_n}` : ""}</span>
          {pct !== null && <span>{pct}%</span>}
        </div>
        {pct !== null && (
          <div style={{ height: 6, background: "#e5e7eb", borderRadius: 3, overflow: "hidden" }}>
            <div style={{
              width: `${pct}%`, height: "100%", borderRadius: 3,
              background: pct >= 100 ? "#16a34a" : pct >= 70 ? "#ca8a04" : "#2563eb",
              transition: "width 0.3s",
            }} />
          </div>
        )}
      </div>

      {hoursLeft > 0 && hoursLeft < 72 && (
        <div style={{ marginTop: 8, fontSize: "0.72rem", color: hoursLeft < 24 ? "#dc2626" : "#ca8a04" }}>
          Closes in {hoursLeft < 24 ? `${hoursLeft}h` : `${Math.round(hoursLeft / 24)}d`}
        </div>
      )}
    </Link>
  );
}

// ── Styles ────────────────────────────────────────────────────────────────────

const s = {
  page: { minHeight: "100vh", background: "#f8fafc", fontFamily: "-apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif" },

  nav: {
    display: "flex", alignItems: "center", gap: 24,
    padding: "0 1.5rem", height: 52,
    background: "white", borderBottom: "1px solid #e5e7eb",
    position: "sticky" as const, top: 0, zIndex: 10,
  },
  navBrand: { fontWeight: 700, fontSize: "0.925rem", color: "#1e40af", flexShrink: 0 },
  navLinks: { display: "flex", gap: 4, flex: 1 },
  navActive: { padding: "0.25rem 0.75rem", borderRadius: 6, fontSize: "0.875rem", fontWeight: 600, color: "#2563eb", background: "#eff6ff" },
  navLink: { padding: "0.25rem 0.75rem", borderRadius: 6, fontSize: "0.875rem", color: "#374151", textDecoration: "none" },
  navRight: { display: "flex", alignItems: "center", gap: 12, flexShrink: 0 },
  lastUpdated: { fontSize: "0.72rem", color: "#9ca3af" },
  userEmail: { fontSize: "0.8rem", color: "#6b7280" },
  btnGhost: { padding: "0.3rem 0.7rem", background: "transparent", color: "#374151", border: "1px solid #d1d5db", borderRadius: 6, fontSize: "0.8rem", cursor: "pointer" },

  main: { maxWidth: 1100, margin: "0 auto", padding: "1.75rem 1.5rem 3rem" },
  pageHeader: { marginBottom: "1.25rem" },
  h1: { margin: 0, fontSize: "1.4rem", fontWeight: 700, color: "#111" },

  statsRow: { display: "grid", gridTemplateColumns: "repeat(4, 1fr)", gap: 16, marginBottom: 20 },
  statCard: { background: "white", borderRadius: 10, padding: "1.1rem 1.25rem", boxShadow: "0 1px 3px rgba(0,0,0,0.06)" },

  twoCol: { display: "grid", gridTemplateColumns: "1fr 1fr", gap: 20 },
  card: { background: "white", borderRadius: 10, padding: "1.25rem", boxShadow: "0 1px 3px rgba(0,0,0,0.06)" },
  cardHeader: { display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: "0.875rem" },
  cardTitle: { margin: 0, fontSize: "0.95rem", fontWeight: 700, color: "#111" },

  studyRow: {
    display: "flex", alignItems: "center", justifyContent: "space-between", gap: 8,
    padding: "0.55rem 0", borderBottom: "1px solid #f3f4f6",
    textDecoration: "none", color: "inherit",
  } as React.CSSProperties,
  studyCode: { fontSize: "0.75rem", fontFamily: "monospace", color: "#6b7280", flexShrink: 0 },
  studyTitle: { fontSize: "0.875rem", color: "#111", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" as const },

  depCard: {
    display: "block", padding: "0.875rem", marginBottom: 10,
    border: "1px solid #e5e7eb", borderRadius: 8,
    textDecoration: "none", color: "inherit",
    transition: "border-color 0.15s",
  } as React.CSSProperties,

  badge: { padding: "0.15rem 0.5rem", borderRadius: 4, fontSize: "0.72rem", fontWeight: 600 },
  methodBadge: { background: "#eff6ff", color: "#2563eb", padding: "0.15rem 0.5rem", borderRadius: 4, fontSize: "0.72rem", fontWeight: 600 },
  linkSm: { fontSize: "0.8rem", color: "#2563eb", textDecoration: "none" },

  table: { width: "100%", borderCollapse: "collapse" as const },
  th: { textAlign: "left" as const, padding: "0.4rem 0.75rem", fontSize: "0.72rem", fontWeight: 700, color: "#6b7280", borderBottom: "1px solid #e5e7eb", textTransform: "uppercase" as const, letterSpacing: "0.04em" },
  td: { padding: "0.6rem 0.75rem", borderBottom: "1px solid #f3f4f6" },

  muted: { color: "#9ca3af", fontSize: "0.875rem" },
  error: { color: "#dc2626", fontSize: "0.875rem" },
} as const;
