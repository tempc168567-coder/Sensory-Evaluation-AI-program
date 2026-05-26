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

// ── Constants ─────────────────────────────────────────────────────────────────

const IG = "linear-gradient(45deg, #f09433 0%, #e6683c 25%, #dc2743 50%, #cc2366 75%, #bc1888 100%)";
const IG_STOPS = ["#f09433", "#e6683c", "#dc2743", "#cc2366", "#bc1888"];

const METHOD_ACCENT: Record<string, string> = {
  discrimination: "linear-gradient(90deg, #7c3aed, #bc1888)",
  descriptive:    "linear-gradient(90deg, #2563eb, #06b6d4)",
  consumer:       "linear-gradient(90deg, #f59e0b, #ef4444)",
  tds:            "linear-gradient(90deg, #ec4899, #bc1888)",
  ti:             "linear-gradient(90deg, #14b8a6, #3b82f6)",
  mixed:          IG,
};

const METHOD_COLOR: Record<string, string> = {
  discrimination: "#7c3aed",
  descriptive:    "#2563eb",
  consumer:       "#ea580c",
  tds:            "#db2777",
  ti:             "#0d9488",
  mixed:          "#bc1888",
};

// ── Main page ─────────────────────────────────────────────────────────────────

function StudiesPage() {
  const { user, logout } = useAuth();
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

  const q = search.toLowerCase();
  const filtered = studies.filter(
    (s) => !q || s.code.toLowerCase().includes(q) || s.title.toLowerCase().includes(q),
  );

  const initials = user?.email?.charAt(0).toUpperCase() ?? "U";

  return (
    <div style={s.page}>

      {/* ── Nav ── */}
      <header style={s.nav}>
        <div style={s.navLeft}>
          <Link to="/dashboard" style={{ textDecoration: "none" }}>
            <span style={s.logoText}>SensoryLab</span>
          </Link>
        </div>

        <nav style={s.navCenter}>
          <Link to="/dashboard" style={s.navLink}>{bi("nav_dashboard")}</Link>
          <span style={s.navActive}>{bi("nav_studies")}</span>
          <Link to="/panelists" style={s.navLink}>{bi("nav_panelists")}</Link>
          <Link to="/lexicons" style={s.navLink}>{bi("nav_lexicons")}</Link>
          <Link to="/report-templates" style={s.navLink}>{bi("nav_templates")}</Link>
          {user?.role === "admin" && (
            <Link to="/admin" style={s.navLink}>{bi("nav_admin")}</Link>
          )}
        </nav>

        <div style={s.navRight}>
          <NotificationBell />
          <div style={s.avatarRing}>
            <div style={s.avatar}>{initials}</div>
          </div>
          <button onClick={logout} style={s.btnGhost}>{bi("sign_out")}</button>
        </div>
      </header>

      <main style={s.main}>

        {/* ── Toolbar ── */}
        <div style={s.toolbar}>
          <div style={s.toolbarLeft}>
            <h1 style={s.h1}>{bi("studies")}</h1>
            {!isLoading && (
              <span style={s.countBadge}>{filtered.length}</span>
            )}
          </div>
          <div style={s.toolbarRight}>
            <div style={s.searchWrap}>
              <span style={s.searchIcon}>⌕</span>
              <input
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder={zh("search_placeholder")}
                aria-label={zh("search")}
                style={s.searchInput}
              />
            </div>
            <button onClick={() => setShowCompare(true)} style={s.btnGhost}>
              {bi("compare_studies")}
            </button>
            <button onClick={() => setShowCreate(true)} style={s.btnIG}>
              + {bi("new_study")}
            </button>
          </div>
        </div>

        {isLoading && <p style={s.muted}>{bi("loading")}</p>}
        {isError  && <p style={s.error}>{bi("failed_load")}.</p>}

        {/* ── Card Grid ── */}
        {!isLoading && !isError && (
          <>
            {filtered.length === 0 ? (
              <div style={s.empty}>
                <div style={s.emptyIcon}>📋</div>
                <p style={s.emptyText}>
                  {studies.length === 0 ? bi("no_studies_create") : bi("no_matches")}
                </p>
                {studies.length === 0 && (
                  <button onClick={() => setShowCreate(true)} style={s.btnIG}>
                    + {bi("new_study")}
                  </button>
                )}
              </div>
            ) : (
              <div style={s.grid}>
                {filtered.map((study) => (
                  <StudyCard
                    key={study.id}
                    study={study}
                    onClone={() => setCloneSource({ id: study.id, code: study.code, title: study.title })}
                    onDelete={() => {
                      if (!confirm(`Delete "${study.title}" (${study.code})? This cannot be undone.`)) return;
                      deleteMutation.mutate(study.id);
                    }}
                    isPendingDelete={deleteMutation.isPending}
                  />
                ))}
              </div>
            )}
          </>
        )}
      </main>

      {showCreate && <CreateStudyModal onClose={() => setShowCreate(false)} />}
      {cloneSource && (
        <CloneStudyModal source={cloneSource} onClose={() => setCloneSource(null)} />
      )}
      {showCompare && (
        <CompareStudiesModal studies={studies} onClose={() => setShowCompare(false)} />
      )}
    </div>
  );
}

// ── Study Card ────────────────────────────────────────────────────────────────

function StudyCard({
  study, onClone, onDelete, isPendingDelete,
}: {
  study: Study;
  onClone: () => void;
  onDelete: () => void;
  isPendingDelete: boolean;
}) {
  const [hovered, setHovered] = useState(false);
  const accent = METHOD_ACCENT[study.method] ?? IG;
  const color  = METHOD_COLOR[study.method] ?? "#bc1888";

  return (
    <div
      style={{
        ...s.card,
        boxShadow: hovered
          ? "0 4px 20px rgba(0,0,0,0.10)"
          : "0 1px 3px rgba(0,0,0,0.05)",
        transform: hovered ? "translateY(-2px)" : "translateY(0)",
      }}
      onMouseEnter={() => setHovered(true)}
      onMouseLeave={() => setHovered(false)}
    >
      {/* Accent bar */}
      <div style={{ height: 4, background: accent, borderRadius: "10px 10px 0 0" }} />

      {/* Card body — real anchor for a11y + right-click / cmd-click */}
      <Link
        to="/studies/$studyId"
        params={{ studyId: study.id }}
        style={{ ...s.cardBody, display: "block", textDecoration: "none", color: "inherit" }}
      >
        {/* Top row: code + live badge */}
        <div style={s.cardTop}>
          <code style={s.studyCode}>{study.code}</code>
          <div style={{ display: "flex", gap: 5, alignItems: "center" }}>
            {study.has_active_deployment && (
              <span style={s.livePill}>
                <span style={s.liveDot} /> live
              </span>
            )}
            {study.version_status && (
              <span style={{
                ...s.statusPill,
                background: study.version_status === "locked" ? "#eff6ff" : "#f5f5f5",
                color:      study.version_status === "locked" ? "#2563eb" : "#9ca3af",
              }}>
                {study.version_status}
              </span>
            )}
          </div>
        </div>

        {/* Title */}
        <h3 style={s.studyTitle}>{study.title}</h3>

        {/* Method + date */}
        <div style={s.cardMeta}>
          <span style={{ ...s.methodPill, background: `${color}18`, color }}>
            {study.method}
          </span>
          <span style={s.cardDate}>
            {new Date(study.created_at).toLocaleDateString(undefined, { month: "short", day: "numeric", year: "numeric" })}
          </span>
        </div>
      </Link>

      {/* Action row */}
      <div style={s.cardActions}>
        <button
          onClick={(e) => { e.stopPropagation(); onClone(); }}
          style={s.actionBtn}
        >
          {bi("clone")}
        </button>
        <button
          onClick={(e) => { e.stopPropagation(); onDelete(); }}
          disabled={isPendingDelete}
          style={s.actionBtnDanger}
        >
          {bi("delete")}
        </button>
        <Link
          to="/studies/$studyId"
          params={{ studyId: study.id }}
          style={{ ...s.actionBtn, marginLeft: "auto", color, textDecoration: "none" }}
        >
          {bi("view_all").replace("→", "")} →
        </Link>
      </div>
    </div>
  );
}

// ── Notification Bell ─────────────────────────────────────────────────────────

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

  useEffect(() => {
    if (!open) return;
    function onClick(e: MouseEvent) {
      if (panelRef.current && !panelRef.current.contains(e.target as Node)) setOpen(false);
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
        style={{ ...s.btnGhost, padding: "0.45rem 0.6rem", fontSize: "1.05rem", lineHeight: 1, position: "relative" as const }}
        title={zh("notifications")}
        aria-label={zh("notifications")}
      >
        🔔
        {unreadCount > 0 && (
          <span style={{
            position: "absolute" as const, top: 2, right: 2,
            background: "#ef4444", color: "#fff", borderRadius: "50%",
            fontSize: "0.6rem", fontWeight: 700,
            width: 14, height: 14,
            display: "flex", alignItems: "center", justifyContent: "center",
          }}>
            {unreadCount > 9 ? "9+" : unreadCount}
          </span>
        )}
      </button>

      {open && (
        <div style={{
          position: "absolute" as const, right: 0, top: "calc(100% + 6px)",
          width: 340, background: "#fff",
          border: "1px solid #dbdbdb", borderRadius: 12,
          boxShadow: "0 8px 32px rgba(0,0,0,0.12)", zIndex: 100, overflow: "hidden",
        }}>
          <div style={{ padding: "0.75rem 1rem", borderBottom: "1px solid #f3f4f6", display: "flex", alignItems: "center", justifyContent: "space-between" }}>
            <span style={{ fontWeight: 700, fontSize: "0.875rem", color: "#262626" }}>
              {bi("notifications")}{unreadCount > 0 ? ` · ${unreadCount} unread` : ""}
            </span>
          </div>
          <div style={{ maxHeight: 380, overflowY: "auto" as const }}>
            {notifications.length === 0 && (
              <p style={{ padding: "1rem", color: "#8e8e8e", fontSize: "0.875rem", margin: 0, textAlign: "center" as const }}>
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
                    padding: "0.65rem 1rem", borderBottom: "1px solid #f9fafb",
                    cursor: isUnread ? "pointer" : "default",
                    background: isUnread ? "#fdf2f8" : "#fff",
                  }}
                >
                  <div style={{ display: "flex", alignItems: "flex-start", gap: 8 }}>
                    <span style={{ fontSize: "0.6rem", color: isUnread ? "#bc1888" : "#d1d5db", marginTop: 5, flexShrink: 0 }}>●</span>
                    <div style={{ flex: 1, minWidth: 0 }}>
                      {n.subject && (
                        <p style={{ margin: "0 0 2px", fontSize: "0.8rem", fontWeight: 700, color: "#262626" }}>{n.subject}</p>
                      )}
                      <p style={{ margin: 0, fontSize: "0.78rem", color: "#374151", lineHeight: 1.4, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" as const }}>
                        {n.body}
                      </p>
                    </div>
                    <span style={{ fontSize: "0.7rem", color: "#8e8e8e", flexShrink: 0, marginTop: 1 }}>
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

// ── Create Modal ──────────────────────────────────────────────────────────────

function CreateStudyModal({ onClose }: { onClose: () => void }) {
  const navigate = useNavigate();
  const qc = useQueryClient();
  const [form, setForm] = useState<StudyCreate>({ code: "", title: "", method: "discrimination", description: "" });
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
    mutation.mutate({ ...form, code: form.code.toUpperCase(), description: form.description || undefined });
  }

  return (
    <div style={s.overlay} role="dialog" aria-modal="true" onClick={onClose}>
      <div style={s.modal} onClick={(e) => e.stopPropagation()}>
        <div style={s.modalAccent} />
        <div style={s.modalInner}>
          <h2 style={s.modalTitle}>{bi("new_study")}</h2>
          <form onSubmit={handleSubmit} style={s.form}>
            <label style={s.label}>
              {bi("code")} <span style={s.hint}>(uppercase, e.g. STUDY_001)</span>
              <input value={form.code} onChange={(e) => set("code", e.target.value.toUpperCase())}
                pattern="[A-Z0-9_\-]+" required autoFocus style={s.input} />
            </label>
            <label style={s.label}>
              {bi("title")}
              <input value={form.title} onChange={(e) => set("title", e.target.value)} required style={s.input} />
            </label>
            <label style={s.label}>
              {bi("method")}
              <select value={form.method} onChange={(e) => set("method", e.target.value)} style={s.input}>
                {METHODS.map((m) => <option key={m.value} value={m.value}>{m.label}</option>)}
              </select>
            </label>
            <label style={s.label}>
              {bi("description")} <span style={s.hint}>({bi("optional")})</span>
              <textarea value={form.description} onChange={(e) => set("description", e.target.value)}
                rows={2} style={{ ...s.input, resize: "vertical" }} />
            </label>
            {error && <p style={s.errorText} role="alert">{error}</p>}
            <div style={s.modalActions}>
              <button type="button" onClick={onClose} style={s.btnGhost}>{bi("cancel")}</button>
              <button type="submit" disabled={mutation.isPending} style={s.btnIG}>
                {mutation.isPending ? bi("submitting") : bi("create")}
              </button>
            </div>
          </form>
        </div>
      </div>
    </div>
  );
}

// ── Clone Modal ───────────────────────────────────────────────────────────────

function CloneStudyModal({ source, onClose }: { source: { id: string; code: string; title: string }; onClose: () => void }) {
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

  return (
    <div style={s.overlay} role="dialog" aria-modal="true" onClick={onClose}>
      <div style={s.modal} onClick={(e) => e.stopPropagation()}>
        <div style={s.modalAccent} />
        <div style={s.modalInner}>
          <h2 style={s.modalTitle}>{bi("clone")} Study</h2>
          <p style={{ ...s.hint, marginBottom: "1rem", fontSize: "0.85rem" }}>
            Copies questions, options, and samples from <strong>{source.code}</strong> into a new draft study.
          </p>
          <form onSubmit={(e) => { e.preventDefault(); setError(null); mutation.mutate(); }} style={s.form}>
            <label style={s.label}>
              New {bi("code")} <span style={s.hint}>(uppercase)</span>
              <input value={code} onChange={(e) => { setCode(e.target.value.toUpperCase()); setError(null); }}
                pattern="[A-Z0-9_\-]+" required autoFocus style={s.input} />
            </label>
            <label style={s.label}>
              New {bi("title")}
              <input value={title} onChange={(e) => { setTitle(e.target.value); setError(null); }}
                required style={s.input} />
            </label>
            {error && <p style={s.errorText} role="alert">{error}</p>}
            <div style={s.modalActions}>
              <button type="button" onClick={onClose} style={s.btnGhost}>{bi("cancel")}</button>
              <button type="submit" disabled={mutation.isPending} style={s.btnIG}>
                {mutation.isPending ? bi("submitting") : bi("clone")}
              </button>
            </div>
          </form>
        </div>
      </div>
    </div>
  );
}

// ── Compare Studies Modal ─────────────────────────────────────────────────────

const METRICS = [
  { value: "anova_means",       label: "單因子ANOVA均值 (ANOVA Means)" },
  { value: "anova_mixed_means", label: "混合ANOVA均值 (Mixed-model ANOVA Means)" },
  { value: "descriptive_stats", label: "描述統計均值 (Descriptive Means)" },
  { value: "completion_rate",   label: "測評完成率 (Completion Rate)" },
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
    setSelected((prev) => { const next = new Set(prev); next.has(id) ? next.delete(id) : next.add(id); return next; });
    setResult(null);
  }

  async function handleCompare() {
    setLoading(true); setErr(null);
    try {
      setResult(await comparisonApi.compare({ study_ids: Array.from(selected), metric, question_code: qCode || undefined }));
    } catch (e: unknown) {
      setErr(e instanceof Error ? e.message : "Comparison failed");
    } finally { setLoading(false); }
  }

  const cm: Record<string, React.CSSProperties> = {
    overlay: { position: "fixed", inset: 0, background: "rgba(0,0,0,.5)", display: "flex", alignItems: "flex-start", justifyContent: "center", zIndex: 50, overflowY: "auto", padding: "40px 12px" },
    box: { background: "#fff", borderRadius: 14, padding: 28, width: 700, maxWidth: "98vw", boxShadow: "0 8px 40px rgba(0,0,0,.18)" },
    chip: { display: "inline-flex", alignItems: "center", gap: 6, padding: "4px 12px", borderRadius: 20, border: "1.5px solid #dbdbdb", cursor: "pointer", fontSize: 12, marginRight: 6, marginBottom: 6 },
    chipActive: { borderColor: "#bc1888", background: "#fdf2f8", color: "#9d174d" },
    th: { padding: "5px 8px", fontSize: 11, fontWeight: 700, background: "#f9fafb", borderBottom: "1px solid #e5e7eb", textAlign: "left" as const },
    td: { padding: "4px 8px", fontSize: 11, borderBottom: "1px solid #f3f4f6" },
    bar: { height: 14, borderRadius: 3, display: "inline-block", verticalAlign: "middle" },
  };

  const studyCodes = result?.studies.map((s) => s.study_code) ?? [];
  const maxVal = result ? Math.max(...Object.values(result.data).flatMap((bySample) => Object.values(bySample).map((v) => v ?? 0))) : 0;

  return (
    <div style={cm.overlay} role="dialog" aria-modal="true" aria-label="Compare Studies">
      <div style={cm.box}>
        <h3 style={{ margin: "0 0 16px", fontSize: 17, fontWeight: 700, color: "#262626" }}>{bi("compare_studies")}</h3>

        <p style={{ fontSize: 11, fontWeight: 700, color: "#8e8e8e", textTransform: "uppercase" as const, letterSpacing: ".05em", marginBottom: 6 }}>選擇研究 (Select Studies) (2–5)</p>
        <div style={{ marginBottom: 14 }}>
          {studies.map((st) => {
            const active = selected.has(st.id);
            return (
              <span key={st.id} onClick={() => toggleStudy(st.id)}
                style={{ ...cm.chip, ...(active ? cm.chipActive : {}) }}>
                {active ? "✓ " : ""}{st.code} — {st.title}
              </span>
            );
          })}
        </div>

        <div style={{ display: "flex", gap: 10, marginBottom: 14 }}>
          <div style={{ flex: 2 }}>
            <label style={{ fontSize: 11, fontWeight: 700, color: "#8e8e8e", display: "block", marginBottom: 4 }}>指標 (Metric)</label>
            <select value={metric} onChange={(e) => { setMetric(e.target.value as typeof metric); setResult(null); }}
              style={{ width: "100%", padding: "6px 8px", borderRadius: 8, border: "1px solid #dbdbdb", fontSize: 13 }}>
              {METRICS.map((m) => <option key={m.value} value={m.value}>{m.label}</option>)}
            </select>
          </div>
          <div style={{ flex: 1 }}>
            <label style={{ fontSize: 11, fontWeight: 700, color: "#8e8e8e", display: "block", marginBottom: 4 }}>問題代碼（選填）(Question Code, optional)</label>
            <input value={qCode} onChange={(e) => setQCode(e.target.value)} placeholder="e.g. OVERALL"
              style={{ width: "100%", padding: "6px 8px", borderRadius: 8, border: "1px solid #dbdbdb", fontSize: 13 }} />
          </div>
        </div>

        {err && <p style={{ color: "#dc2626", fontSize: 12, marginBottom: 8 }} role="alert">{err}</p>}

        <div style={{ display: "flex", gap: 8, marginBottom: 20 }}>
          <button disabled={selected.size < 2 || loading} onClick={handleCompare}
            style={{ background: selected.size < 2 ? "#e5e7eb" : IG, color: selected.size < 2 ? "#9ca3af" : "#fff", border: "none", borderRadius: 8, padding: "8px 18px", fontWeight: 700, cursor: selected.size < 2 ? "default" : "pointer" }}>
            {loading ? bi("submitting") : bi("compare")}
          </button>
          <button onClick={onClose}
            style={{ background: "transparent", border: "1px solid #dbdbdb", borderRadius: 8, padding: "8px 14px", cursor: "pointer" }}>
            {bi("close")}
          </button>
        </div>

        {result && (
          <>
            <div style={{ marginBottom: 8 }}>
              <span style={{ fontSize: 11, fontWeight: 700, color: "#8e8e8e", textTransform: "uppercase" as const, letterSpacing: ".04em" }}>
                {METRICS.find((m) => m.value === result.metric)?.label}
                {result.question_code ? ` · ${result.question_code}` : ""}
              </span>
            </div>
            <div style={{ display: "flex", flexWrap: "wrap" as const, gap: "6px 14px", marginBottom: 10 }}>
              {studyCodes.map((code, i) => (
                <span key={code} style={{ fontSize: 11, display: "flex", alignItems: "center", gap: 5 }}>
                  <span style={{ width: 10, height: 10, borderRadius: 2, background: COLORS[i % COLORS.length], display: "inline-block" }} />
                  {code}
                </span>
              ))}
            </div>
            <div style={{ overflowX: "auto" as const }}>
              <table style={{ width: "100%", borderCollapse: "collapse" as const }}>
                <thead>
                  <tr>
                    <th style={cm.th}>Sample</th>
                    {studyCodes.map((code, i) => (
                      <th key={code} style={{ ...cm.th, color: COLORS[i % COLORS.length] }}>{code}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {result.samples.map((sample) => (
                    <tr key={sample}>
                      <td style={{ ...cm.td, fontWeight: 600 }}>{sample}</td>
                      {studyCodes.map((code, i) => {
                        const val = result.data[sample]?.[code];
                        const w = maxVal > 0 && val != null ? Math.round((val / maxVal) * 80) : 0;
                        return (
                          <td key={code} style={cm.td}>
                            {val != null ? (
                              <span style={{ display: "flex", alignItems: "center", gap: 6 }}>
                                <span style={{ ...cm.bar, width: w, background: COLORS[i % COLORS.length], opacity: 0.7 }} />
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
  page: { minHeight: "100vh", background: "#fafafa", fontFamily: "-apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif", color: "#262626" },

  nav: {
    display: "flex", alignItems: "center", justifyContent: "space-between",
    padding: "0 1.75rem", height: 56,
    background: "#ffffff", borderBottom: "1px solid #dbdbdb",
    position: "sticky" as const, top: 0, zIndex: 100,
  },
  navLeft:   { display: "flex", alignItems: "center" },
  navCenter: { display: "flex", gap: 2 },
  navRight:  { display: "flex", alignItems: "center", gap: 10 },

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
  avatarRing: { padding: 2, borderRadius: "50%", background: IG },
  avatar: {
    width: 30, height: 30, borderRadius: "50%", background: "#fff",
    display: "flex", alignItems: "center", justifyContent: "center",
    fontSize: "0.85rem", fontWeight: 800, color: "#bc1888",
  },

  main: { maxWidth: 1120, margin: "0 auto", padding: "1.75rem 1.25rem 4rem" },

  toolbar: { display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: "1.5rem", gap: 12 },
  toolbarLeft:  { display: "flex", alignItems: "center", gap: 10 },
  toolbarRight: { display: "flex", alignItems: "center", gap: 10 },

  h1: { margin: 0, fontSize: "1.3rem", fontWeight: 800, color: "#262626" },
  countBadge: {
    background: "#f5f5f5", color: "#8e8e8e",
    padding: "0.1rem 0.55rem", borderRadius: 12,
    fontSize: "0.8rem", fontWeight: 700,
  },

  searchWrap: { position: "relative" as const, display: "flex", alignItems: "center" },
  searchIcon: { position: "absolute" as const, left: 10, color: "#8e8e8e", fontSize: "1rem", pointerEvents: "none" as const },
  searchInput: {
    padding: "0.42rem 0.75rem 0.42rem 2rem",
    border: "1px solid #dbdbdb", borderRadius: 8,
    fontSize: "0.875rem", fontFamily: "inherit",
    background: "#fafafa", color: "#262626",
    outline: "none", width: 220,
  },

  btnIG: {
    padding: "0.42rem 1rem",
    background: IG, color: "#fff",
    border: "none", borderRadius: 8,
    fontSize: "0.875rem", fontWeight: 700, cursor: "pointer",
  },
  btnGhost: {
    padding: "0.42rem 0.75rem",
    background: "transparent", color: "#262626",
    border: "1px solid #dbdbdb", borderRadius: 8,
    fontSize: "0.875rem", cursor: "pointer", fontWeight: 500,
  },

  grid: {
    display: "grid",
    gridTemplateColumns: "repeat(auto-fill, minmax(300px, 1fr))",
    gap: 16,
  },

  card: {
    background: "#fff", borderRadius: 10,
    border: "1px solid #dbdbdb",
    overflow: "hidden",
    transition: "box-shadow 0.2s, transform 0.2s",
    cursor: "pointer",
  },
  cardBody: { padding: "1rem 1rem 0.75rem" },
  cardTop: { display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: 8 },

  studyCode: { fontSize: "0.72rem", fontFamily: "monospace", color: "#8e8e8e", fontWeight: 700 },
  studyTitle: { margin: "0 0 10px", fontSize: "0.95rem", fontWeight: 700, color: "#262626", lineHeight: 1.35 },

  cardMeta: { display: "flex", alignItems: "center", justifyContent: "space-between" },
  methodPill: { padding: "0.18rem 0.55rem", borderRadius: 6, fontSize: "0.7rem", fontWeight: 700 },
  cardDate: { fontSize: "0.7rem", color: "#8e8e8e" },

  cardActions: {
    display: "flex", alignItems: "center", gap: 6,
    padding: "0.6rem 1rem",
    borderTop: "1px solid #f0f0f0",
    background: "#fafafa",
  },
  actionBtn: {
    padding: "0.25rem 0.6rem", background: "transparent",
    color: "#8e8e8e", border: "1px solid #e5e7eb",
    borderRadius: 6, fontSize: "0.75rem", cursor: "pointer", fontWeight: 500,
  },
  actionBtnDanger: {
    padding: "0.25rem 0.6rem", background: "transparent",
    color: "#dc2626", border: "1px solid #fca5a5",
    borderRadius: 6, fontSize: "0.75rem", cursor: "pointer", fontWeight: 500,
  },

  livePill: {
    display: "inline-flex", alignItems: "center", gap: 4,
    background: "#d1fae5", color: "#065f46",
    padding: "0.1rem 0.45rem", borderRadius: 12,
    fontSize: "0.65rem", fontWeight: 700,
  },
  liveDot: { width: 6, height: 6, borderRadius: "50%", background: "#10b981" },
  statusPill: { padding: "0.1rem 0.45rem", borderRadius: 12, fontSize: "0.65rem", fontWeight: 600 },

  empty: { display: "flex", flexDirection: "column" as const, alignItems: "center", justifyContent: "center", padding: "5rem 1rem", gap: 12 },
  emptyIcon: { fontSize: "2.5rem" },
  emptyText: { color: "#8e8e8e", fontSize: "0.95rem", margin: 0 },

  overlay: { position: "fixed" as const, inset: 0, background: "rgba(0,0,0,0.45)", display: "flex", alignItems: "center", justifyContent: "center", zIndex: 50 },
  modal: { background: "#fff", borderRadius: 14, width: "100%", maxWidth: 480, boxShadow: "0 8px 40px rgba(0,0,0,0.20)", overflow: "hidden" },
  modalAccent: { height: 4, background: IG },
  modalInner: { padding: "1.75rem 2rem 2rem" },
  modalTitle: { margin: "0 0 1.25rem", fontSize: "1.1rem", fontWeight: 800, color: "#262626" },
  form: { display: "flex", flexDirection: "column" as const, gap: "0.9rem" },
  label: { display: "flex", flexDirection: "column" as const, gap: "0.3rem", fontSize: "0.875rem", fontWeight: 600, color: "#262626" },
  hint: { fontWeight: 400, color: "#8e8e8e" },
  input: { padding: "0.45rem 0.75rem", border: "1px solid #dbdbdb", borderRadius: 8, fontSize: "0.875rem", fontFamily: "inherit", color: "#262626" },
  errorText: { color: "#dc2626", fontSize: "0.875rem", margin: 0 },
  modalActions: { display: "flex", justifyContent: "flex-end", gap: "0.75rem", marginTop: "0.5rem" },

  muted: { color: "#8e8e8e", fontSize: "0.875rem" },
  error: { color: "#dc2626", fontSize: "0.875rem" },
} as const;
