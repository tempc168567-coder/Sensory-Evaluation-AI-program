import { createRoute, Link, useNavigate } from "@tanstack/react-router";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { authenticatedRoute } from "../_authenticated";
import { studiesApi, METHODS, type Study, type StudyCreate } from "../../api/studies";
import { useAuth } from "../../auth/context";
import {
  notificationsApi, type NotificationPublic,
  comparisonApi, type CompareRequest, type CompareResult,
} from "../../api/editor";
import { bi, zh } from "../../lib/i18n";

export const studiesIndexRoute = createRoute({
  getParentRoute: () => authenticatedRoute,
  path: "/studies",
  component: StudiesPage,
});

// ── Main page ─────────────────────────────────────────────────────────────────

function StudiesPage() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const qc = useQueryClient();
  const [showCreate, setShowCreate] = useState(false);
  const [cloneSource, setCloneSource] = useState<{ id: string; code: string; title: string } | null>(null);
  const [showCompare, setShowCompare] = useState(false);
  const [search, setSearch] = useState("");

  const { data: studies = [], isLoading, isError } = useQuery({
    queryKey: ["studies"],
    queryFn: studiesApi.list,
  });

  const deleteMutation = useMutation({
    mutationFn: (studyId: string) => studiesApi.delete(studyId),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["studies"] }),
  });

  function handleStudyClick(id: string) {
    navigate({ to: "/studies/$studyId", params: { studyId: id } });
  }

  function handleDelete(e: React.MouseEvent, study: Study) {
    e.stopPropagation();
    if (!confirm(`Delete "${study.title}" (${study.code})? This cannot be undone.`)) return;
    deleteMutation.mutate(study.id);
  }

  const q = search.toLowerCase();
  const filtered = studies.filter(
    (s) => !q || s.code.toLowerCase().includes(q) || s.title.toLowerCase().includes(q),
  );

  return (
    <div style={s.page}>
      <header style={s.header}>
        <h1 style={s.h1}>{bi("studies")}</h1>
        <div style={s.headerRight}>
          <span style={s.userLabel}>{user?.email}</span>
          <Link to="/dashboard" style={s.navLink}>{bi("nav_dashboard")}</Link>
          <Link to="/panelists" style={s.navLink}>{bi("nav_panelists")}</Link>
          <Link to="/lexicons" style={s.navLink}>{bi("nav_lexicons")}</Link>
          <Link to="/report-templates" style={s.navLink}>{bi("nav_templates")}</Link>
          {user?.role === "admin" && (
            <Link to="/admin" style={s.navLink}>{bi("nav_admin")}</Link>
          )}
          <NotificationBell />
          <button onClick={logout} style={s.btnGhost}>{bi("sign_out")}</button>
          <button onClick={() => setShowCompare(true)} style={s.btnGhost}>
            {bi("compare_studies")}
          </button>
          <button onClick={() => setShowCreate(true)} style={s.btnPrimary}>
            + {bi("new_study")}
          </button>
        </div>
      </header>

      {isLoading && <p style={s.muted}>{bi("loading")}</p>}
      {isError && <p style={s.error}>{bi("failed_load")}.</p>}

      {!isLoading && !isError && (
        <>
          <div style={{ marginBottom: "0.875rem" }}>
            <input
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder={zh("search_placeholder")}
              aria-label={zh("search")}
              style={{ ...s.input, width: 280 }}
            />
            {search && (
              <span style={{ ...s.muted, marginLeft: 10, fontSize: "0.82rem" }}>
                {filtered.length} of {studies.length}
              </span>
            )}
          </div>

          <table style={s.table}>
            <thead>
              <tr>
                <th style={s.th}>{bi("code")}</th>
                <th style={s.th}>{bi("title")}</th>
                <th style={s.th}>{bi("method")}</th>
                <th style={s.th}>{bi("created")}</th>
                <th style={s.th}></th>
              </tr>
            </thead>
            <tbody>
              {filtered.length === 0 && (
                <tr>
                  <td colSpan={5} style={{ ...s.td, color: "#9ca3af", textAlign: "center" }}>
                    {studies.length === 0 ? bi("no_studies_create") : bi("no_matches")}
                  </td>
                </tr>
              )}
              {filtered.map((study) => (
                <tr
                  key={study.id}
                  onClick={() => handleStudyClick(study.id)}
                  style={s.row}
                >
                  <td style={s.tdMono}>{study.code}</td>
                  <td style={s.td}>{study.title}</td>
                  <td style={s.tdBadge}>
                    <span style={s.badge}>{study.method}</span>
                  </td>
                  <td style={s.tdMuted}>
                    {new Date(study.created_at).toLocaleDateString()}
                  </td>
                  <td style={{ ...s.td, textAlign: "right" as const }} onClick={(e) => e.stopPropagation()}>
                    <button
                      onClick={() => setCloneSource({ id: study.id, code: study.code, title: study.title })}
                      style={{ ...s.btnGhost, fontSize: "0.78rem", padding: "0.25rem 0.6rem" }}
                      title={zh("clone")}
                    >
                      {bi("clone")}
                    </button>
                    <button
                      onClick={(e) => handleDelete(e, study)}
                      disabled={deleteMutation.isPending}
                      style={{ ...s.btnDanger, fontSize: "0.78rem", padding: "0.25rem 0.6rem", marginLeft: 6 }}
                      title={zh("delete")}
                    >
                      {bi("delete")}
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </>
      )}

      {showCreate && <CreateStudyModal onClose={() => setShowCreate(false)} />}
      {cloneSource && (
        <CloneStudyModal
          source={cloneSource}
          onClose={() => setCloneSource(null)}
        />
      )}
      {showCompare && (
        <CompareStudiesModal studies={studies} onClose={() => setShowCompare(false)} />
      )}
    </div>
  );
}

// ── Notification bell ─────────────────────────────────────────────────────────

function NotificationBell() {
  const qc = useQueryClient();
  const [open, setOpen] = useState(false);
  const panelRef = useRef<HTMLDivElement>(null);

  const { data: notifications = [] } = useQuery<NotificationPublic[]>({
    queryKey: ["notifications"],
    queryFn: () => notificationsApi.list(false, 30),
    refetchInterval: 30_000,
  });

  const unreadCount = notifications.filter((n) => !n.read_at).length;

  // Close when clicking outside
  useEffect(() => {
    if (!open) return;
    function onClick(e: MouseEvent) {
      if (panelRef.current && !panelRef.current.contains(e.target as Node)) {
        setOpen(false);
      }
    }
    document.addEventListener("mousedown", onClick);
    return () => document.removeEventListener("mousedown", onClick);
  }, [open]);

  async function handleMarkRead(id: string) {
    await notificationsApi.markRead(id);
    qc.invalidateQueries({ queryKey: ["notifications"] });
  }

  function relativeTime(iso: string) {
    const diff = Date.now() - new Date(iso).getTime();
    const mins = Math.floor(diff / 60_000);
    if (mins < 1) return "just now";
    if (mins < 60) return `${mins}m ago`;
    const hrs = Math.floor(mins / 60);
    if (hrs < 24) return `${hrs}h ago`;
    return `${Math.floor(hrs / 24)}d ago`;
  }

  return (
    <div ref={panelRef} style={{ position: "relative" as const }}>
      <button
        onClick={() => setOpen((x) => !x)}
        style={{
          ...s.btnGhost,
          position: "relative" as const,
          padding: "0.45rem 0.6rem",
          fontSize: "1.05rem",
          lineHeight: 1,
        }}
        title={zh("notifications")}
        aria-label={zh("notifications")}
      >
        🔔
        {unreadCount > 0 && (
          <span style={{
            position: "absolute" as const,
            top: 2,
            right: 2,
            background: "#ef4444",
            color: "#fff",
            borderRadius: "50%",
            fontSize: "0.6rem",
            fontWeight: 700,
            width: 14,
            height: 14,
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
            lineHeight: 1,
          }}>
            {unreadCount > 9 ? "9+" : unreadCount}
          </span>
        )}
      </button>

      {open && (
        <div style={{
          position: "absolute" as const,
          right: 0,
          top: "calc(100% + 6px)",
          width: 340,
          background: "#fff",
          border: "1px solid #e5e7eb",
          borderRadius: 10,
          boxShadow: "0 8px 32px rgba(0,0,0,0.14)",
          zIndex: 100,
          overflow: "hidden",
        }}>
          <div style={{ padding: "0.75rem 1rem", borderBottom: "1px solid #f3f4f6", display: "flex", alignItems: "center", justifyContent: "space-between" }}>
            <span style={{ fontWeight: 600, fontSize: "0.875rem" }}>
              {bi("notifications")}{unreadCount > 0 ? ` · ${unreadCount} unread` : ""}
            </span>
          </div>

          <div style={{ maxHeight: 380, overflowY: "auto" as const }}>
            {notifications.length === 0 && (
              <p style={{ padding: "1rem", color: "#9ca3af", fontSize: "0.875rem", margin: 0, textAlign: "center" as const }}>
                {bi("no_notifications")}
              </p>
            )}
            {notifications.map((n) => {
              const isUnread = !n.read_at;
              return (
                <div
                  key={n.id}
                  onClick={() => isUnread && handleMarkRead(n.id)}
                  style={{
                    padding: "0.65rem 1rem",
                    borderBottom: "1px solid #f9fafb",
                    cursor: isUnread ? "pointer" : "default",
                    background: isUnread ? "#eff6ff" : "#fff",
                    transition: "background 0.1s",
                  }}
                >
                  <div style={{ display: "flex", alignItems: "flex-start", gap: 8 }}>
                    <span style={{ fontSize: "0.6rem", color: isUnread ? "#2563eb" : "#d1d5db", marginTop: 5, flexShrink: 0 }}>●</span>
                    <div style={{ flex: 1, minWidth: 0 }}>
                      {n.subject && (
                        <p style={{ margin: "0 0 2px", fontSize: "0.8rem", fontWeight: 600, color: "#111827" }}>
                          {n.subject}
                        </p>
                      )}
                      <p style={{ margin: 0, fontSize: "0.78rem", color: "#374151", lineHeight: 1.4, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" as const }}>
                        {n.body}
                      </p>
                    </div>
                    <span style={{ fontSize: "0.7rem", color: "#9ca3af", flexShrink: 0, marginTop: 1 }}>
                      {relativeTime(n.scheduled_for)}
                    </span>
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      )}
    </div>
  );
}

// ── Create modal ──────────────────────────────────────────────────────────────

function CreateStudyModal({ onClose }: { onClose: () => void }) {
  const navigate = useNavigate();
  const qc = useQueryClient();

  const [form, setForm] = useState<StudyCreate>({
    code: "",
    title: "",
    method: "discrimination",
    description: "",
  });
  const [error, setError] = useState<string | null>(null);

  const mutation = useMutation({
    mutationFn: studiesApi.create,
    onSuccess: async (study) => {
      await qc.invalidateQueries({ queryKey: ["studies"] });
      onClose();
      navigate({ to: "/studies/$studyId", params: { studyId: study.id } });
    },
    onError: (err: Error) => setError(err.message),
  });

  function set<K extends keyof StudyCreate>(k: K, v: StudyCreate[K]) {
    setForm((f) => ({ ...f, [k]: v }));
    setError(null);
  }

  function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    const payload: StudyCreate = {
      ...form,
      code: form.code.toUpperCase(),
      description: form.description || undefined,
    };
    mutation.mutate(payload);
  }

  return (
    <div style={s.overlay} onClick={onClose}>
      <div style={s.modal} onClick={(e) => e.stopPropagation()}>
        <h2 style={s.modalTitle}>{bi("new_study")}</h2>
        <form onSubmit={handleSubmit} style={s.form}>
          <label style={s.label}>
            {bi("code")} <span style={s.hint}>(uppercase, e.g. STUDY_001)</span>
            <input
              value={form.code}
              onChange={(e) => set("code", e.target.value.toUpperCase())}
              pattern="[A-Z0-9_\-]+"
              required
              autoFocus
              style={s.input}
            />
          </label>
          <label style={s.label}>
            {bi("title")}
            <input
              value={form.title}
              onChange={(e) => set("title", e.target.value)}
              required
              style={s.input}
            />
          </label>
          <label style={s.label}>
            {bi("method")}
            <select
              value={form.method}
              onChange={(e) => set("method", e.target.value)}
              style={s.input}
            >
              {METHODS.map((m) => (
                <option key={m.value} value={m.value}>{m.label}</option>
              ))}
            </select>
          </label>
          <label style={s.label}>
            {bi("description")} <span style={s.hint}>({bi("optional")})</span>
            <textarea
              value={form.description}
              onChange={(e) => set("description", e.target.value)}
              rows={2}
              style={{ ...s.input, resize: "vertical" }}
            />
          </label>
          {error && <p style={s.error}>{error}</p>}
          <div style={s.modalActions}>
            <button type="button" onClick={onClose} style={s.btnGhost}>
              {bi("cancel")}
            </button>
            <button type="submit" disabled={mutation.isPending} style={s.btnPrimary}>
              {mutation.isPending ? bi("submitting") : bi("create")}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}

// ── Clone modal ───────────────────────────────────────────────────────────────

function CloneStudyModal({
  source,
  onClose,
}: {
  source: { id: string; code: string; title: string };
  onClose: () => void;
}) {
  const navigate = useNavigate();
  const qc = useQueryClient();

  const [code, setCode] = useState(`${source.code}_COPY`);
  const [title, setTitle] = useState(`${source.title} (Copy)`);
  const [error, setError] = useState<string | null>(null);

  const mutation = useMutation({
    mutationFn: () => studiesApi.clone(source.id, { code: code.toUpperCase(), title }),
    onSuccess: async (study) => {
      await qc.invalidateQueries({ queryKey: ["studies"] });
      onClose();
      navigate({ to: "/studies/$studyId", params: { studyId: study.id } });
    },
    onError: (err: Error) => setError(err.message),
  });

  function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    mutation.mutate();
  }

  return (
    <div style={s.overlay} onClick={onClose}>
      <div style={s.modal} onClick={(e) => e.stopPropagation()}>
        <h2 style={s.modalTitle}>{bi("clone")} Study</h2>
        <p style={{ ...s.hint, marginBottom: "1rem", fontSize: "0.85rem" }}>
          Copies questions, options, and samples from <strong>{source.code}</strong> into a new draft study.
          Design matrices and deployments are not copied.
        </p>
        <form onSubmit={handleSubmit} style={s.form}>
          <label style={s.label}>
            New {bi("code")} <span style={s.hint}>(uppercase)</span>
            <input
              value={code}
              onChange={(e) => { setCode(e.target.value.toUpperCase()); setError(null); }}
              pattern="[A-Z0-9_\-]+"
              required
              autoFocus
              style={s.input}
            />
          </label>
          <label style={s.label}>
            New {bi("title")}
            <input
              value={title}
              onChange={(e) => { setTitle(e.target.value); setError(null); }}
              required
              style={s.input}
            />
          </label>
          {error && <p style={s.error}>{error}</p>}
          <div style={s.modalActions}>
            <button type="button" onClick={onClose} style={s.btnGhost}>
              {bi("cancel")}
            </button>
            <button type="submit" disabled={mutation.isPending} style={s.btnPrimary}>
              {mutation.isPending ? bi("submitting") : bi("clone")}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}

// ── Compare Studies Modal ─────────────────────────────────────────────────────

const METRICS = [
  { value: "anova_means",       label: "ANOVA Means (hedonic / QDA)" },
  { value: "anova_mixed_means", label: "Mixed-model ANOVA Means" },
  { value: "descriptive_stats", label: "Raw Descriptive Means" },
  { value: "completion_rate",   label: "Session Completion Rate" },
];
const COLORS = ["#3b82f6", "#ef4444", "#10b981", "#f59e0b", "#8b5cf6"];

function CompareStudiesModal({ studies, onClose }: { studies: Study[]; onClose: () => void }) {
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [metric, setMetric] = useState<CompareRequest["metric"]>("anova_means");
  const [qCode, setQCode] = useState("");
  const [result, setResult] = useState<CompareResult | null>(null);
  const [loading, setLoading] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  function toggleStudy(id: string) {
    setSelected((prev) => {
      const next = new Set(prev);
      next.has(id) ? next.delete(id) : next.add(id);
      return next;
    });
    setResult(null);
  }

  async function handleCompare() {
    setLoading(true); setErr(null);
    try {
      const data = await comparisonApi.compare({
        study_ids: Array.from(selected),
        metric,
        question_code: qCode || undefined,
      });
      setResult(data);
    } catch (e: unknown) {
      setErr(e instanceof Error ? e.message : "Comparison failed");
    } finally {
      setLoading(false);
    }
  }

  const cmStyle: Record<string, React.CSSProperties> = {
    overlay: { position: "fixed", inset: 0, background: "rgba(0,0,0,.5)", display: "flex", alignItems: "flex-start", justifyContent: "center", zIndex: 50, overflowY: "auto", padding: "40px 12px" },
    box: { background: "#fff", borderRadius: 12, padding: 28, width: 700, maxWidth: "98vw", boxShadow: "0 8px 40px rgba(0,0,0,.2)" },
    studyChip: { display: "inline-flex", alignItems: "center", gap: 6, padding: "4px 10px", borderRadius: 20, border: "1.5px solid #d1d5db", cursor: "pointer", fontSize: 12, marginRight: 6, marginBottom: 6 },
    studyChipActive: { borderColor: "#3b82f6", background: "#eff6ff", color: "#1d4ed8" },
    th: { padding: "5px 8px", fontSize: 11, fontWeight: 700, background: "#f9fafb", borderBottom: "1px solid #e5e7eb", textAlign: "left" as const },
    td: { padding: "4px 8px", fontSize: 11, borderBottom: "1px solid #f3f4f6" },
    bar: { height: 14, borderRadius: 3, display: "inline-block", verticalAlign: "middle" },
  };

  const studyCodes = result?.studies.map((s) => s.study_code) ?? [];
  const maxVal = result
    ? Math.max(...Object.values(result.data).flatMap((bySample) => Object.values(bySample).map((v) => v ?? 0)))
    : 0;

  return (
    <div style={cmStyle.overlay} role="dialog" aria-modal="true" aria-label="Compare Studies">
      <div style={cmStyle.box}>
        <h3 style={{ margin: "0 0 16px", fontSize: 17 }}>{bi("compare_studies")}</h3>

        <p style={{ fontSize: 12, fontWeight: 700, color: "#6b7280", textTransform: "uppercase" as const, letterSpacing: ".04em", marginBottom: 6 }}>
          Select Studies (2–5)
        </p>
        <div style={{ marginBottom: 14 }}>
          {studies.map((st) => {
            const active = selected.has(st.id);
            return (
              <span
                key={st.id}
                onClick={() => toggleStudy(st.id)}
                style={{ ...cmStyle.studyChip, ...(active ? cmStyle.studyChipActive : {}) }}
              >
                {active ? "✓ " : ""}{st.code} — {st.title}
              </span>
            );
          })}
        </div>

        <div style={{ display: "flex", gap: 10, marginBottom: 14 }}>
          <div style={{ flex: 2 }}>
            <label style={{ fontSize: 11, fontWeight: 700, color: "#6b7280", display: "block", marginBottom: 4 }}>Metric</label>
            <select value={metric} onChange={(e) => { setMetric(e.target.value as typeof metric); setResult(null); }}
              style={{ width: "100%", padding: "6px 8px", borderRadius: 6, border: "1px solid #d1d5db", fontSize: 13 }}>
              {METRICS.map((m) => <option key={m.value} value={m.value}>{m.label}</option>)}
            </select>
          </div>
          <div style={{ flex: 1 }}>
            <label style={{ fontSize: 11, fontWeight: 700, color: "#6b7280", display: "block", marginBottom: 4 }}>Question Code (optional)</label>
            <input value={qCode} onChange={(e) => setQCode(e.target.value)} placeholder="e.g. OVERALL"
              style={{ width: "100%", padding: "6px 8px", borderRadius: 6, border: "1px solid #d1d5db", fontSize: 13 }} />
          </div>
        </div>

        {err && <p style={{ color: "#dc2626", fontSize: 12, marginBottom: 8 }}>{err}</p>}

        <div style={{ display: "flex", gap: 8, marginBottom: 20 }}>
          <button
            disabled={selected.size < 2 || loading}
            onClick={handleCompare}
            style={{ background: "#2563eb", color: "#fff", border: "none", borderRadius: 7, padding: "8px 18px", fontWeight: 600, cursor: "pointer", opacity: selected.size < 2 ? .5 : 1 }}
          >
            {loading ? bi("submitting") : bi("compare")}
          </button>
          <button onClick={onClose} style={{ background: "transparent", border: "1px solid #d1d5db", borderRadius: 7, padding: "8px 14px", cursor: "pointer" }}>
            {bi("close")}
          </button>
        </div>

        {result && (
          <>
            <div style={{ marginBottom: 8 }}>
              <span style={{ fontSize: 11, fontWeight: 700, color: "#6b7280", textTransform: "uppercase" as const, letterSpacing: ".04em" }}>
                {METRICS.find((m) => m.value === result.metric)?.label}
                {result.question_code ? ` · ${result.question_code}` : ""}
              </span>
            </div>

            {/* Legend */}
            <div style={{ display: "flex", flexWrap: "wrap" as const, gap: "6px 14px", marginBottom: 10 }}>
              {studyCodes.map((code, i) => (
                <span key={code} style={{ fontSize: 11, display: "flex", alignItems: "center", gap: 5 }}>
                  <span style={{ width: 10, height: 10, borderRadius: 2, background: COLORS[i % COLORS.length], display: "inline-block" }} />
                  {code}
                </span>
              ))}
            </div>

            {/* Comparison table + inline bar chart */}
            <div style={{ overflowX: "auto" as const }}>
              <table style={{ width: "100%", borderCollapse: "collapse" as const }}>
                <thead>
                  <tr>
                    <th style={cmStyle.th}>Sample</th>
                    {studyCodes.map((code, i) => (
                      <th key={code} style={{ ...cmStyle.th, color: COLORS[i % COLORS.length] }}>{code}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {result.samples.map((sample) => (
                    <tr key={sample}>
                      <td style={{ ...cmStyle.td, fontWeight: 600 }}>{sample}</td>
                      {studyCodes.map((code, i) => {
                        const val = result.data[sample]?.[code];
                        const w = maxVal > 0 && val != null ? Math.round((val / maxVal) * 80) : 0;
                        return (
                          <td key={code} style={cmStyle.td}>
                            {val != null ? (
                              <span style={{ display: "flex", alignItems: "center", gap: 6 }}>
                                <span style={{ ...cmStyle.bar, width: w, background: COLORS[i % COLORS.length], opacity: 0.7 }} />
                                <span>{typeof val === "number" ? val.toFixed(2) : val}</span>
                              </span>
                            ) : "—"}
                          </td>
                        );
                      })}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </>
        )}
      </div>
    </div>
  );
}

// ── Styles ────────────────────────────────────────────────────────────────────

const s = {
  page: { maxWidth: 900, margin: "0 auto", padding: "2rem 1.5rem" },
  header: { display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: "1.5rem" },
  h1: { margin: 0, fontSize: "1.5rem", fontWeight: 700 },
  headerRight: { display: "flex", alignItems: "center", gap: "0.75rem" },
  userLabel: { fontSize: "0.875rem", color: "#6b7280" },
  muted: { color: "#9ca3af" },
  table: { width: "100%", borderCollapse: "collapse" as const },
  th: { textAlign: "left" as const, padding: "0.5rem 0.75rem", fontSize: "0.75rem", fontWeight: 600, color: "#6b7280", borderBottom: "1px solid #e5e7eb", textTransform: "uppercase" as const, letterSpacing: "0.05em" },
  td: { padding: "0.75rem", borderBottom: "1px solid #f3f4f6", fontSize: "0.9rem" },
  tdMono: { padding: "0.75rem", borderBottom: "1px solid #f3f4f6", fontFamily: "monospace", fontSize: "0.875rem", fontWeight: 600 },
  tdBadge: { padding: "0.75rem", borderBottom: "1px solid #f3f4f6" },
  tdMuted: { padding: "0.75rem", borderBottom: "1px solid #f3f4f6", fontSize: "0.875rem", color: "#6b7280" },
  row: { cursor: "pointer" },
  badge: { background: "#eff6ff", color: "#2563eb", borderRadius: 4, padding: "0.15rem 0.5rem", fontSize: "0.75rem", fontWeight: 600 },
  btnPrimary: { padding: "0.45rem 1rem", background: "#2563eb", color: "#fff", border: "none", borderRadius: 6, fontSize: "0.875rem", fontWeight: 500, cursor: "pointer" },
  btnGhost: { padding: "0.45rem 0.75rem", background: "transparent", color: "#374151", border: "1px solid #d1d5db", borderRadius: 6, fontSize: "0.875rem", cursor: "pointer" },
  btnDanger: { padding: "0.45rem 0.75rem", background: "transparent", color: "#dc2626", border: "1px solid #fca5a5", borderRadius: 6, fontSize: "0.875rem", cursor: "pointer" },
  input: { padding: "0.45rem 0.75rem", border: "1px solid #d1d5db", borderRadius: 6, fontSize: "0.875rem", fontFamily: "inherit" },
  navLink: { fontSize: "0.875rem", color: "#2563eb", textDecoration: "none", fontWeight: 500 },
  overlay: { position: "fixed" as const, inset: 0, background: "rgba(0,0,0,0.4)", display: "flex", alignItems: "center", justifyContent: "center", zIndex: 50 },
  modal: { background: "#fff", borderRadius: 10, padding: "2rem", width: "100%", maxWidth: 480, boxShadow: "0 8px 32px rgba(0,0,0,0.18)" },
  modalTitle: { margin: "0 0 1.25rem", fontSize: "1.15rem", fontWeight: 700 },
  form: { display: "flex", flexDirection: "column" as const, gap: "0.9rem" },
  label: { display: "flex", flexDirection: "column" as const, gap: "0.3rem", fontSize: "0.875rem", fontWeight: 500 },
  hint: { fontWeight: 400, color: "#9ca3af" },
  inputModal: { padding: "0.45rem 0.75rem", border: "1px solid #d1d5db", borderRadius: 6, fontSize: "0.9rem", fontFamily: "inherit" },
  error: { color: "#dc2626", fontSize: "0.875rem", margin: 0 },
  modalActions: { display: "flex", justifyContent: "flex-end", gap: "0.75rem", marginTop: "0.5rem" },
} as const;
