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

// ── Constants ─────────────────────────────────────────────────────────────────

const IG = "linear-gradient(45deg, #f09433 0%, #e6683c 25%, #dc2743 50%, #cc2366 75%, #bc1888 100%)";
const IG_STOPS = ["#f09433", "#e6683c", "#dc2743", "#cc2366", "#bc1888"];

const METHOD_LABELS: Record<string, string> = {
  binomial_discrimination: "Binomial",
  dprime_thurstonian: "d′",
  descriptive_stats: "Descriptive",
  anova_oneway: "ANOVA",
  anova_mixed: "Mixed ANOVA",
  cata_cochran: "CATA",
  correspondence_analysis: "CA",
  jar_penalty: "JAR",
  spider_plot: "Spider",
  pca: "PCA",
  tds_dominance_curves: "TDS",
  tcata_curves: "TCATA",
  ti_parameters: "TI",
  dfc: "DFC",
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

  const initials = user?.email?.charAt(0).toUpperCase() ?? "U";

  return (
    <div style={s.page}>

      {/* ── Top Nav ── */}
      <header style={s.nav}>
        <div style={s.navLeft}>
          <span style={s.logoText}>SensoryLab</span>
        </div>

        <nav style={s.navCenter}>
          <span style={s.navActive}>{bi("nav_dashboard")}</span>
          <Link to="/studies" style={s.navLink}>{bi("nav_studies")}</Link>
          <Link to="/panelists" style={s.navLink}>{bi("nav_panelists")}</Link>
          <Link to="/report-templates" style={s.navLink}>{bi("nav_templates")}</Link>
        </nav>

        <div style={s.navRight}>
          {lastUpdated && (
            <span style={s.liveChip}>
              <span style={s.liveDot} />
              {lastUpdated}
            </span>
          )}
          <div style={s.avatarRing}>
            <div style={s.avatar}>{initials}</div>
          </div>
          <button onClick={logout} style={s.btnGhost}>{bi("sign_out")}</button>
        </div>
      </header>

      <main style={s.main}>

        {/* ── Story KPIs ── */}
        <section style={s.storiesSection}>
          <p style={s.sectionEyebrow}>戰情室 · Command Center</p>
          {isLoading && <p style={s.muted}>{bi("loading")}</p>}
          {data && (
            <div style={s.storiesRow}>
              <StoryRing
                value={data.stats.total_studies}
                label={bi("studies")}
                idx={0}
              />
              <StoryRing
                value={data.stats.active_deployments}
                label={bi("active_deployments")}
                idx={1}
              />
              <StoryRing
                value={data.stats.total_panelists}
                label={bi("panelists")}
                idx={2}
              />
              <StoryRing
                value={data.stats.total_analyses}
                label={bi("analyses_run")}
                idx={3}
              />
            </div>
          )}
        </section>

        {isError && <p style={s.error}>{bi("failed_load")}.</p>}

        {data && (
          <div style={s.grid}>

            {/* ── Left: Active Deployments ── */}
            <section style={s.card}>
              <div style={s.cardHeader}>
                <h2 style={s.cardTitle}>{bi("active_deployments")}</h2>
                <span style={s.pillGreen}>{data.active_deployments.length} live</span>
              </div>
              {data.active_deployments.length === 0 ? (
                <p style={s.muted}>{bi("no_deployments_open")}.</p>
              ) : (
                <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
                  {data.active_deployments.map((dep) => (
                    <DeploymentCard key={dep.id} dep={dep} />
                  ))}
                </div>
              )}
            </section>

            {/* ── Right column ── */}
            <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>

              {/* Recent Studies */}
              <section style={s.card}>
                <div style={s.cardHeader}>
                  <h2 style={s.cardTitle}>{bi("recent_studies")}</h2>
                  <Link to="/studies" style={s.linkIG}>{bi("view_all")} →</Link>
                </div>
                {data.recent_studies.length === 0 ? (
                  <p style={s.muted}>{bi("no_studies_yet")}.</p>
                ) : data.recent_studies.map((study, i) => (
                  <Link
                    key={study.id}
                    to="/studies/$studyId"
                    params={{ studyId: study.id }}
                    style={s.studyRow}
                  >
                    <div style={{ display: "flex", alignItems: "center", gap: 10, minWidth: 0 }}>
                      <span style={{ ...s.colorDot, background: IG_STOPS[i % IG_STOPS.length] }} />
                      <div style={{ minWidth: 0 }}>
                        <div style={s.studyTitle}>{study.title}</div>
                        <div style={s.studyMeta}>{study.code} · {study.method}</div>
                      </div>
                    </div>
                    <div style={{ display: "flex", gap: 5, flexShrink: 0, alignItems: "center" }}>
                      {study.has_active_deployment && (
                        <span style={{ ...s.pillGreen, fontSize: "0.62rem" }}>live</span>
                      )}
                      <span style={{
                        ...s.pillNeutral,
                        background: study.version_status === "locked" ? "#eff6ff" : "#f5f5f5",
                        color:      study.version_status === "locked" ? "#2563eb" : "#9ca3af",
                        fontSize: "0.62rem",
                      }}>
                        {study.version_status ?? "—"}
                      </span>
                    </div>
                  </Link>
                ))}
              </section>

              {/* Recent Analyses — feed style */}
              {data.recent_analyses.length > 0 && (
                <section style={s.card}>
                  <div style={s.cardHeader}>
                    <h2 style={s.cardTitle}>{bi("recent_analyses")}</h2>
                  </div>
                  {data.recent_analyses.map((a, i) => (
                    <div key={a.id} style={s.feedRow}>
                      <div style={{ ...s.feedDot, background: IG_STOPS[i % IG_STOPS.length] }} />
                      <div style={{ flex: 1, minWidth: 0 }}>
                        <Link
                          to="/studies/$studyId"
                          params={{ studyId: a.study_id }}
                          style={s.feedTitle}
                        >
                          {a.study_title}
                        </Link>
                        <span style={s.methodTag}>
                          {METHOD_LABELS[a.method] ?? a.method}
                        </span>
                      </div>
                      <span style={s.feedTime}>
                        {new Date(a.created_at).toLocaleString(undefined, {
                          month: "short", day: "numeric",
                          hour: "2-digit", minute: "2-digit",
                        })}
                      </span>
                    </div>
                  ))}
                </section>
              )}
            </div>
          </div>
        )}
      </main>
    </div>
  );
}

// ── Story Ring ────────────────────────────────────────────────────────────────

function StoryRing({ value, label, idx }: { value: number; label: string; idx: number }) {
  const from = IG_STOPS[idx % IG_STOPS.length];
  const to   = IG_STOPS[(idx + 2) % IG_STOPS.length];

  return (
    <div style={s.storyItem}>
      {/* Gradient border ring — outer div is gradient, inner white circle is the "hole" */}
      <div style={{
        width: 84, height: 84, borderRadius: "50%",
        background: `linear-gradient(135deg, ${from}, ${to})`,
        padding: 3,
        boxShadow: `0 4px 14px ${from}55`,
      }}>
        <div style={{
          width: "100%", height: "100%", borderRadius: "50%",
          background: "#fff",
          display: "flex", flexDirection: "column",
          alignItems: "center", justifyContent: "center",
        }}>
          <span style={{ fontSize: "1.35rem", fontWeight: 800, color: "#262626", lineHeight: 1 }}>
            {value}
          </span>
        </div>
      </div>
      <span style={s.storyLabel}>{label}</span>
    </div>
  );
}

// ── Deployment Card ───────────────────────────────────────────────────────────

function DeploymentCard({ dep }: { dep: ActiveDeploymentSummary }) {
  const pct = dep.target_n
    ? Math.min(100, Math.round((dep.session_count / dep.target_n) * 100))
    : null;
  const hoursLeft = Math.round((new Date(dep.closes_at).getTime() - Date.now()) / 3_600_000);

  const barFrom = pct != null && pct >= 100 ? "#10b981" : "#f09433";
  const barTo   = pct != null && pct >= 100 ? "#059669" : (pct != null && pct >= 70 ? "#e6683c" : "#bc1888");

  return (
    <Link to="/studies/$studyId" params={{ studyId: dep.study_id }} style={s.depCard}>
      <div style={{ display: "flex", alignItems: "flex-start", justifyContent: "space-between", gap: 8 }}>
        <div style={{ minWidth: 0 }}>
          <div style={{ fontSize: "0.9rem", fontWeight: 700, color: "#262626", marginBottom: 2 }}>
            {dep.name}
          </div>
          <div style={{ fontSize: "0.73rem", color: "#8e8e8e" }}>
            <code style={{ fontSize: "0.68rem" }}>{dep.study_code}</code> · {dep.study_title}
          </div>
        </div>
        <span style={s.pillMode}>{dep.mode.replace("_", " ")}</span>
      </div>

      {pct !== null && (
        <div style={{ marginTop: 12 }}>
          <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 5 }}>
            <span style={{ fontSize: "0.7rem", color: "#8e8e8e" }}>
              {dep.session_count}{dep.target_n ? ` / ${dep.target_n} sessions` : " sessions"}
            </span>
            <span style={{ fontSize: "0.72rem", fontWeight: 700, color: barTo }}>{pct}%</span>
          </div>
          <div style={{ height: 4, background: "#efefef", borderRadius: 2, overflow: "hidden" }}>
            <div style={{
              width: `${pct}%`, height: "100%", borderRadius: 2,
              background: `linear-gradient(90deg, ${barFrom}, ${barTo})`,
              transition: "width 0.5s ease",
            }} />
          </div>
        </div>
      )}

      {hoursLeft > 0 && hoursLeft < 72 && (
        <div style={{
          marginTop: 8, fontSize: "0.68rem", fontWeight: 600,
          color: hoursLeft < 24 ? "#dc2626" : "#f59e0b",
        }}>
          ⏱ Closes in {hoursLeft < 24 ? `${hoursLeft}h` : `${Math.round(hoursLeft / 24)}d`}
        </div>
      )}
    </Link>
  );
}

// ── Styles ────────────────────────────────────────────────────────────────────

const s = {
  page: {
    minHeight: "100vh",
    background: "#fafafa",
    fontFamily: "-apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif",
    color: "#262626",
  },

  /* Nav */
  nav: {
    display: "flex", alignItems: "center", justifyContent: "space-between",
    padding: "0 1.75rem", height: 56,
    background: "#ffffff", borderBottom: "1px solid #dbdbdb",
    position: "sticky" as const, top: 0, zIndex: 100,
  },
  navLeft:  { display: "flex", alignItems: "center" },
  navCenter: { display: "flex", gap: 2 },
  navRight: { display: "flex", alignItems: "center", gap: 12 },

  logoText: {
    fontSize: "1.15rem", fontWeight: 800, letterSpacing: "-0.5px",
    background: IG, WebkitBackgroundClip: "text", WebkitTextFillColor: "transparent",
  },

  navActive: {
    padding: "0.28rem 0.85rem", borderRadius: 8,
    fontSize: "0.875rem", fontWeight: 700,
    color: "#bc1888", background: "#fdf2f8",
  },
  navLink: {
    padding: "0.28rem 0.85rem", borderRadius: 8,
    fontSize: "0.875rem", fontWeight: 500,
    color: "#262626", textDecoration: "none",
  },

  liveChip: {
    display: "flex", alignItems: "center", gap: 6,
    fontSize: "0.72rem", color: "#8e8e8e",
    background: "#f0fdf4", border: "1px solid #bbf7d0",
    padding: "0.2rem 0.6rem", borderRadius: 20,
  },
  liveDot: {
    width: 7, height: 7, borderRadius: "50%", background: "#10b981",
    boxShadow: "0 0 0 2px #d1fae5",
  },

  avatarRing: {
    padding: 2, borderRadius: "50%",
    background: IG,
  },
  avatar: {
    width: 30, height: 30, borderRadius: "50%",
    background: "#fff",
    display: "flex", alignItems: "center", justifyContent: "center",
    fontSize: "0.85rem", fontWeight: 800, color: "#bc1888",
  },
  btnGhost: {
    padding: "0.3rem 0.75rem",
    background: "transparent", color: "#262626",
    border: "1px solid #dbdbdb", borderRadius: 8,
    fontSize: "0.8rem", cursor: "pointer", fontWeight: 500,
  },

  /* Main */
  main: { maxWidth: 1080, margin: "0 auto", padding: "1.75rem 1.25rem 4rem" },

  /* Stories */
  storiesSection: { marginBottom: "1.75rem" },
  sectionEyebrow: {
    margin: "0 0 0.9rem", fontSize: "0.7rem", fontWeight: 700,
    color: "#8e8e8e", textTransform: "uppercase" as const, letterSpacing: "0.08em",
  },
  storiesRow: { display: "flex", gap: 28, overflowX: "auto" as const, paddingBottom: 4 },
  storyItem: { display: "flex", flexDirection: "column" as const, alignItems: "center", gap: 7, flexShrink: 0 },
  storyLabel: { fontSize: "0.68rem", color: "#8e8e8e", maxWidth: 90, textAlign: "center" as const, lineHeight: 1.35 },

  /* Grid */
  grid: { display: "grid", gridTemplateColumns: "1fr 1fr", gap: 16 },

  /* Card */
  card: {
    background: "#ffffff",
    borderRadius: 12,
    border: "1px solid #dbdbdb",
    padding: "1.25rem 1.25rem 1rem",
    boxShadow: "0 1px 3px rgba(0,0,0,.04)",
  },
  cardHeader: {
    display: "flex", alignItems: "center", justifyContent: "space-between",
    marginBottom: "1rem",
  },
  cardTitle: { margin: 0, fontSize: "0.95rem", fontWeight: 700, color: "#262626" },

  /* Deployment card */
  depCard: {
    display: "block", padding: "0.9rem 1rem",
    border: "1px solid #dbdbdb", borderRadius: 10,
    textDecoration: "none", color: "inherit",
    transition: "border-color 0.15s, box-shadow 0.15s",
    background: "#fff",
  } as React.CSSProperties,

  /* Study list */
  studyRow: {
    display: "flex", alignItems: "center", justifyContent: "space-between", gap: 8,
    padding: "0.6rem 0", borderBottom: "1px solid #f0f0f0",
    textDecoration: "none", color: "inherit",
  } as React.CSSProperties,
  colorDot: { width: 9, height: 9, borderRadius: "50%", flexShrink: 0 },
  studyTitle: { fontSize: "0.875rem", fontWeight: 600, color: "#262626", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" as const },
  studyMeta: { fontSize: "0.7rem", color: "#8e8e8e", marginTop: 1 },

  /* Analysis feed */
  feedRow: {
    display: "flex", alignItems: "center", gap: 10,
    padding: "0.6rem 0", borderBottom: "1px solid #f5f5f5",
  },
  feedDot: { width: 8, height: 8, borderRadius: "50%", flexShrink: 0 },
  feedTitle: { display: "block", fontSize: "0.82rem", fontWeight: 600, color: "#262626", textDecoration: "none", marginBottom: 3 },
  feedTime: { fontSize: "0.68rem", color: "#8e8e8e", flexShrink: 0 },
  methodTag: {
    background: "#fdf2f8", color: "#9d174d",
    padding: "0.1rem 0.45rem", borderRadius: 4,
    fontSize: "0.65rem", fontWeight: 700,
  },

  /* Pills */
  pillGreen: { padding: "0.15rem 0.55rem", borderRadius: 12, fontSize: "0.7rem", fontWeight: 700, background: "#d1fae5", color: "#065f46" },
  pillNeutral: { padding: "0.15rem 0.55rem", borderRadius: 12, fontSize: "0.7rem", fontWeight: 600, background: "#f5f5f5", color: "#9ca3af" },
  pillMode: { padding: "0.15rem 0.55rem", borderRadius: 12, fontSize: "0.68rem", fontWeight: 700, background: "#fdf2f8", color: "#9d174d", flexShrink: 0 },

  linkIG: { fontSize: "0.82rem", color: "#bc1888", textDecoration: "none", fontWeight: 700 },

  muted: { color: "#8e8e8e", fontSize: "0.875rem", margin: 0 },
  error: { color: "#dc2626", fontSize: "0.875rem" },
} as const;
