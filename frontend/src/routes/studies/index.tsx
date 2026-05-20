import { createRoute, Link, useNavigate } from "@tanstack/react-router";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { authenticatedRoute } from "../_authenticated";
import { studiesApi, METHODS, type Study, type StudyCreate } from "../../api/studies";
import { useAuth } from "../../auth/context";
import { notificationsApi, type NotificationPublic } from "../../api/editor";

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
        <h1 style={s.h1}>Studies</h1>
        <div style={s.headerRight}>
          <span style={s.userLabel}>{user?.email}</span>
          <Link to="/dashboard" style={s.navLink}>Dashboard</Link>
          <Link to="/panelists" style={s.navLink}>Panelists</Link>
          <Link to="/lexicons" style={s.navLink}>Lexicons</Link>
          <Link to="/report-templates" style={s.navLink}>Templates</Link>
          <NotificationBell />
          <button onClick={logout} style={s.btnGhost}>Sign out</button>
          <button onClick={() => setShowCreate(true)} style={s.btnPrimary}>
            + New Study
          </button>
        </div>
      </header>

      {isLoading && <p style={s.muted}>Loading…</p>}
      {isError && <p style={s.error}>Failed to load studies.</p>}

      {!isLoading && !isError && (
        <>
          <div style={{ marginBottom: "0.875rem" }}>
            <input
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search by code or title…"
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
                <th style={s.th}>Code</th>
                <th style={s.th}>Title</th>
                <th style={s.th}>Method</th>
                <th style={s.th}>Created</th>
                <th style={s.th}></th>
              </tr>
            </thead>
            <tbody>
              {filtered.length === 0 && (
                <tr>
                  <td colSpan={5} style={{ ...s.td, color: "#9ca3af", textAlign: "center" }}>
                    {studies.length === 0 ? "No studies yet — create one to get started." : "No matches."}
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
                      title="Clone this study"
                    >
                      Clone
                    </button>
                    <button
                      onClick={(e) => handleDelete(e, study)}
                      disabled={deleteMutation.isPending}
                      style={{ ...s.btnDanger, fontSize: "0.78rem", padding: "0.25rem 0.6rem", marginLeft: 6 }}
                      title="Delete this study"
                    >
                      Delete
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
        title="Notifications"
        aria-label="Notifications"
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
              Notifications{unreadCount > 0 ? ` · ${unreadCount} unread` : ""}
            </span>
          </div>

          <div style={{ maxHeight: 380, overflowY: "auto" as const }}>
            {notifications.length === 0 && (
              <p style={{ padding: "1rem", color: "#9ca3af", fontSize: "0.875rem", margin: 0, textAlign: "center" as const }}>
                No notifications yet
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
        <h2 style={s.modalTitle}>New Study</h2>
        <form onSubmit={handleSubmit} style={s.form}>
          <label style={s.label}>
            Code <span style={s.hint}>(uppercase, e.g. STUDY_001)</span>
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
            Title
            <input
              value={form.title}
              onChange={(e) => set("title", e.target.value)}
              required
              style={s.input}
            />
          </label>
          <label style={s.label}>
            Method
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
            Description <span style={s.hint}>(optional)</span>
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
              Cancel
            </button>
            <button type="submit" disabled={mutation.isPending} style={s.btnPrimary}>
              {mutation.isPending ? "Creating…" : "Create"}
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
        <h2 style={s.modalTitle}>Clone Study</h2>
        <p style={{ ...s.hint, marginBottom: "1rem", fontSize: "0.85rem" }}>
          Copies questions, options, and samples from <strong>{source.code}</strong> into a new draft study.
          Design matrices and deployments are not copied.
        </p>
        <form onSubmit={handleSubmit} style={s.form}>
          <label style={s.label}>
            New Code <span style={s.hint}>(uppercase)</span>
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
            New Title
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
              Cancel
            </button>
            <button type="submit" disabled={mutation.isPending} style={s.btnPrimary}>
              {mutation.isPending ? "Cloning…" : "Clone"}
            </button>
          </div>
        </form>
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
  input: { padding: "0.45rem 0.75rem", border: "1px solid #d1d5db", borderRadius: 6, fontSize: "0.9rem", fontFamily: "inherit" },
  error: { color: "#dc2626", fontSize: "0.875rem", margin: 0 },
  modalActions: { display: "flex", justifyContent: "flex-end", gap: "0.75rem", marginTop: "0.5rem" },
} as const;
