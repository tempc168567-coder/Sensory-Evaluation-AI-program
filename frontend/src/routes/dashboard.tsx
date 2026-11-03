import { createRoute, Link } from "@tanstack/react-router";
import { useQuery } from "@tanstack/react-query";
import { authenticatedRoute } from "./_authenticated";
import { dashboardApi, type DashboardData, type ActiveDeploymentSummary } from "../api/editor";
import { bi } from "../lib/i18n";
import { AppShell } from "../components/AppShell";
import { mac } from "../styles/macos";

export const dashboardRoute = createRoute({
  getParentRoute: () => authenticatedRoute,
  path: "/dashboard",
  component: DashboardPage,
});

// ── Constants ─────────────────────────────────────────────────────────────────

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
  const { data, isLoading, isError } = useQuery<DashboardData>({
    queryKey: ["dashboard"],
    queryFn: dashboardApi.get,
    refetchInterval: 30_000,
  });

  return (
    <AppShell active="dashboard" title={bi("nav_dashboard")}>
      <p style={s.eyebrow}>{bi("dashboard_eyebrow")}</p>

      {isLoading && <p style={s.muted}>{bi("loading")}</p>}
      {isError && <p style={s.error}>{bi("failed_load")}.</p>}

      {data && (
        <>
          <div style={s.statRow}>
            <StatTile value={data.stats.total_studies} label={bi("studies")} color={mac.color.accent} bg={mac.color.accentSoft} />
            <StatTile value={data.stats.active_deployments} label={bi("active_deployments")} color={mac.color.green} bg={mac.color.greenSoft} />
            <StatTile value={data.stats.total_panelists} label={bi("panelists")} color={mac.color.purple} bg={mac.color.purpleSoft} />
            <StatTile value={data.stats.total_analyses} label={bi("analyses_run")} color={mac.color.orange} bg={mac.color.orangeSoft} />
          </div>

          <div style={s.grid}>
            {/* Left: Active deployments */}
            <section style={s.card}>
              <div style={s.cardHeader}>
                <h2 style={s.cardTitle}>{bi("active_deployments")}</h2>
                <span style={s.badgeGreen}>{data.active_deployments.length} live</span>
              </div>
              {data.active_deployments.length === 0 ? (
                <p style={s.muted}>{bi("no_deployments_open")}.</p>
              ) : (
                <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
                  {data.active_deployments.map((dep) => (
                    <DeploymentCard key={dep.id} dep={dep} />
                  ))}
                </div>
              )}
            </section>

            {/* Right column */}
            <div style={{ display: "flex", flexDirection: "column", gap: 20 }}>
              <section style={s.card}>
                <div style={s.cardHeader}>
                  <h2 style={s.cardTitle}>{bi("recent_studies")}</h2>
                  <Link to="/studies" style={s.link}>{bi("view_all")} ›</Link>
                </div>
                {data.recent_studies.length === 0 ? (
                  <p style={s.muted}>{bi("no_studies_yet")}.</p>
                ) : (
                  <div style={s.list}>
                    {data.recent_studies.map((study) => (
                      <Link
                        key={study.id}
                        to="/studies/$studyId"
                        params={{ studyId: study.id }}
                        style={s.listRow}
                      >
                        <div style={{ minWidth: 0 }}>
                          <div style={s.rowTitle}>{study.title}</div>
                          <div style={s.rowMeta}>{study.code} · {study.method}</div>
                        </div>
                        <div style={{ display: "flex", gap: 5, flexShrink: 0, alignItems: "center" }}>
                          {study.has_active_deployment && <span style={s.badgeGreenSm}>live</span>}
                          <span style={{
                            ...s.badgeNeutral,
                            background: study.version_status === "locked" ? mac.color.accentSoft : mac.color.controlFill,
                            color: study.version_status === "locked" ? mac.color.accent : mac.color.tertiaryLabel,
                          }}>
                            {study.version_status ?? "—"}
                          </span>
                        </div>
                      </Link>
                    ))}
                  </div>
                )}
              </section>

              {data.recent_analyses.length > 0 && (
                <section style={s.card}>
                  <div style={s.cardHeader}>
                    <h2 style={s.cardTitle}>{bi("recent_analyses")}</h2>
                  </div>
                  <div style={s.list}>
                    {data.recent_analyses.map((a) => (
                      <div key={a.id} style={s.listRow}>
                        <div style={{ flex: 1, minWidth: 0 }}>
                          <Link to="/studies/$studyId" params={{ studyId: a.study_id }} style={s.rowTitleLink}>
                            {a.study_title}
                          </Link>
                          <span style={s.methodTag}>{METHOD_LABELS[a.method] ?? a.method}</span>
                        </div>
                        <span style={s.rowMeta}>
                          {new Date(a.created_at).toLocaleString(undefined, {
                            month: "short", day: "numeric", hour: "2-digit", minute: "2-digit",
                          })}
                        </span>
                      </div>
                    ))}
                  </div>
                </section>
              )}
            </div>
          </div>
        </>
      )}
    </AppShell>
  );
}

// ── Stat tile ─────────────────────────────────────────────────────────────────

function StatTile({ value, label, color, bg }: { value: number; label: string; color: string; bg: string }) {
  return (
    <div style={s.statTile}>
      <div style={{ ...s.statDot, background: bg }}>
        <span style={{ ...s.statDotInner, background: color }} />
      </div>
      <div>
        <div style={s.statValue}>{value}</div>
        <div style={s.statLabel}>{label}</div>
      </div>
    </div>
  );
}

// ── Deployment card ───────────────────────────────────────────────────────────

function DeploymentCard({ dep }: { dep: ActiveDeploymentSummary }) {
  const pct = dep.target_n
    ? Math.min(100, Math.round((dep.session_count / dep.target_n) * 100))
    : null;
  const hoursLeft = Math.round((new Date(dep.closes_at).getTime() - Date.now()) / 3_600_000);
  const barColor = pct != null && pct >= 100 ? mac.color.green : mac.color.accent;

  return (
    <Link to="/studies/$studyId" params={{ studyId: dep.study_id }} style={s.depCard}>
      <div style={{ display: "flex", alignItems: "flex-start", justifyContent: "space-between", gap: 8 }}>
        <div style={{ minWidth: 0 }}>
          <div style={s.rowTitle}>{dep.name}</div>
          <div style={s.rowMeta}>
            <code style={{ fontFamily: mac.font.mono, fontSize: "0.68rem" }}>{dep.study_code}</code> · {dep.study_title}
          </div>
        </div>
        <span style={s.badgeMode}>{dep.mode.replace("_", " ")}</span>
      </div>

      {pct !== null && (
        <div style={{ marginTop: 10 }}>
          <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 5 }}>
            <span style={s.rowMeta}>
              {dep.session_count}{dep.target_n ? ` / ${dep.target_n} sessions` : " sessions"}
            </span>
            <span style={{ fontSize: "0.72rem", fontWeight: 700, color: barColor }}>{pct}%</span>
          </div>
          <div style={{ height: 5, background: mac.color.controlFill, borderRadius: 3, overflow: "hidden" }}>
            <div style={{ width: `${pct}%`, height: "100%", borderRadius: 3, background: barColor, transition: "width 0.4s ease" }} />
          </div>
        </div>
      )}

      {hoursLeft > 0 && hoursLeft < 72 && (
        <div style={{ marginTop: 8, fontSize: "0.72rem", fontWeight: 600, color: hoursLeft < 24 ? mac.color.red : mac.color.orange }}>
          ⏱ Closes in {hoursLeft < 24 ? `${hoursLeft}h` : `${Math.round(hoursLeft / 24)}d`}
        </div>
      )}
    </Link>
  );
}

// ── Styles ────────────────────────────────────────────────────────────────────

const s = {
  eyebrow: {
    margin: "0 0 18px", fontSize: "0.72rem", fontWeight: 700,
    color: mac.color.tertiaryLabel, textTransform: "uppercase" as const, letterSpacing: "0.08em",
  },

  statRow: { display: "flex", gap: 14, marginBottom: 22, flexWrap: "wrap" as const },
  statTile: {
    flex: "1 1 160px",
    display: "flex", alignItems: "center", gap: 12,
    background: mac.color.windowBg,
    border: `1px solid ${mac.color.hairline}`,
    borderRadius: mac.radius.card,
    padding: "14px 16px",
    boxShadow: mac.shadow.card,
  },
  statDot: {
    width: 38, height: 38, borderRadius: "50%",
    display: "flex", alignItems: "center", justifyContent: "center", flexShrink: 0,
  },
  statDotInner: { width: 14, height: 14, borderRadius: "50%" },
  statValue: { fontSize: "1.4rem", fontWeight: 700, color: mac.color.label, lineHeight: 1.1 },
  statLabel: { fontSize: "0.75rem", color: mac.color.secondaryLabel, marginTop: 1 },

  grid: { display: "grid", gridTemplateColumns: "1fr 1fr", gap: 18 },

  card: {
    background: mac.color.windowBg,
    border: `1px solid ${mac.color.hairline}`,
    borderRadius: mac.radius.card,
    padding: "16px 18px",
    boxShadow: mac.shadow.card,
  },
  cardHeader: { display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 10 },
  cardTitle: { margin: 0, fontSize: "0.92rem", fontWeight: 700, color: mac.color.label },

  list: { display: "flex", flexDirection: "column" as const },
  listRow: {
    display: "flex", alignItems: "center", justifyContent: "space-between", gap: 10,
    padding: "9px 0", borderBottom: `1px solid ${mac.color.hairline}`,
    textDecoration: "none", color: "inherit",
  } as React.CSSProperties,
  rowTitle: {
    fontSize: "0.85rem", fontWeight: 600, color: mac.color.label,
    overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" as const,
  },
  rowTitleLink: {
    fontSize: "0.85rem", fontWeight: 600, color: mac.color.label,
    textDecoration: "none", display: "block", marginBottom: 2,
  },
  rowMeta: { fontSize: "0.72rem", color: mac.color.secondaryLabel },

  depCard: {
    display: "block", padding: "12px 14px",
    border: `1px solid ${mac.color.hairline}`, borderRadius: mac.radius.control + 2,
    textDecoration: "none", color: "inherit", background: mac.color.windowBg,
  } as React.CSSProperties,

  methodTag: {
    background: mac.color.accentSoft, color: mac.color.accent,
    padding: "1px 7px", borderRadius: 4, fontSize: "0.65rem", fontWeight: 700,
  },

  badgeGreen: { padding: "2px 9px", borderRadius: mac.radius.pill, fontSize: "0.7rem", fontWeight: 700, background: mac.color.greenSoft, color: "#067a3a" },
  badgeGreenSm: { padding: "1px 7px", borderRadius: mac.radius.pill, fontSize: "0.63rem", fontWeight: 700, background: mac.color.greenSoft, color: "#067a3a" },
  badgeNeutral: { padding: "1px 7px", borderRadius: mac.radius.pill, fontSize: "0.63rem", fontWeight: 600 },
  badgeMode: { padding: "2px 9px", borderRadius: mac.radius.pill, fontSize: "0.68rem", fontWeight: 700, background: mac.color.purpleSoft, color: mac.color.purple, flexShrink: 0 },

  link: { fontSize: "0.82rem", color: mac.color.accent, textDecoration: "none", fontWeight: 600 },

  muted: { color: mac.color.secondaryLabel, fontSize: "0.875rem", margin: 0 },
  error: { color: mac.color.red, fontSize: "0.875rem" },
} as const;
