import { useEffect, useState } from "react";
import {
  getPortalData,
  updatePortalProfile,
  type PortalData,
  type PortalUpdate,
} from "./api/portal";

// ── Styles ────────────────────────────────────────────────────────────────────

const s = {
  shell: {
    minHeight: "100vh",
    background: "#f8fafc",
    display: "flex",
    alignItems: "flex-start",
    justifyContent: "center",
    padding: "2rem 1rem",
  },
  card: {
    background: "#fff",
    borderRadius: 16,
    padding: "2rem 1.75rem",
    width: "100%",
    maxWidth: 560,
    boxShadow: "0 4px 24px rgba(0,0,0,0.09)",
  },
  logo: {
    fontSize: "0.72rem",
    fontWeight: 700,
    letterSpacing: "0.1em",
    textTransform: "uppercase" as const,
    color: "#9ca3af",
    marginBottom: "1.5rem",
  },
  h1: {
    margin: "0 0 0.25rem",
    fontSize: "1.5rem",
    fontWeight: 700,
    color: "#111827",
  },
  subtitle: {
    margin: "0 0 1.5rem",
    color: "#6b7280",
    fontSize: "0.875rem",
  },
  section: {
    marginBottom: "1.75rem",
  },
  sectionTitle: {
    fontSize: "0.8rem",
    fontWeight: 700,
    letterSpacing: "0.07em",
    textTransform: "uppercase" as const,
    color: "#6b7280",
    marginBottom: "0.75rem",
    paddingBottom: "0.4rem",
    borderBottom: "1px solid #e5e7eb",
  },
  row: {
    display: "flex",
    justifyContent: "space-between",
    alignItems: "center",
    padding: "0.5rem 0",
    borderBottom: "1px solid #f3f4f6",
    fontSize: "0.875rem",
    gap: "0.5rem",
  },
  label: {
    color: "#6b7280",
    flexShrink: 0,
    minWidth: 100,
  },
  value: {
    color: "#111827",
    fontWeight: 500,
    flex: 1,
    textAlign: "right" as const,
  },
  form: {
    display: "flex",
    flexDirection: "column" as const,
    gap: "0.75rem",
  },
  fieldLabel: {
    display: "flex",
    flexDirection: "column" as const,
    gap: "0.25rem",
    fontSize: "0.875rem",
    fontWeight: 500,
    color: "#374151",
  },
  input: {
    padding: "0.55rem 0.75rem",
    border: "1px solid #d1d5db",
    borderRadius: 8,
    fontSize: "0.9rem",
    fontFamily: "inherit",
    outline: "none",
  },
  btnRow: {
    display: "flex",
    gap: 8,
    marginTop: "0.5rem",
  },
  btnPrimary: {
    padding: "0.6rem 1.25rem",
    background: "#2563eb",
    color: "#fff",
    border: "none",
    borderRadius: 8,
    fontSize: "0.9rem",
    fontWeight: 600,
    cursor: "pointer",
  },
  btnGhost: {
    padding: "0.6rem 1.25rem",
    background: "transparent",
    color: "#374151",
    border: "1px solid #d1d5db",
    borderRadius: 8,
    fontSize: "0.9rem",
    fontWeight: 500,
    cursor: "pointer",
  },
  badge: {
    display: "inline-block",
    padding: "0.15rem 0.6rem",
    borderRadius: 999,
    fontSize: "0.75rem",
    fontWeight: 600,
    flexShrink: 0,
  },
  sessionRow: {
    padding: "0.65rem 0",
    borderBottom: "1px solid #f3f4f6",
    fontSize: "0.875rem",
  },
  sessionTitle: {
    fontWeight: 600,
    color: "#111827",
    marginBottom: "0.2rem",
  },
  sessionMeta: {
    color: "#6b7280",
    fontSize: "0.8rem",
  },
  slotRow: {
    padding: "0.65rem 0",
    borderBottom: "1px solid #f3f4f6",
    fontSize: "0.875rem",
  },
  slotTitle: {
    fontWeight: 600,
    color: "#111827",
    marginBottom: "0.2rem",
  },
  slotMeta: {
    color: "#6b7280",
    fontSize: "0.8rem",
  },
  error: {
    color: "#dc2626",
    fontSize: "0.875rem",
    marginTop: "0.5rem",
  },
  spinner: {
    width: 36,
    height: 36,
    border: "4px solid #e5e7eb",
    borderTopColor: "#2563eb",
    borderRadius: "50%",
    margin: "2rem auto",
    animation: "spin 0.8s linear infinite",
  },
  muted: {
    color: "#9ca3af",
    fontSize: "0.875rem",
    padding: "0.5rem 0",
  },
} as const;

const STATUS_COLORS: Record<string, { bg: string; color: string }> = {
  completed: { bg: "#dcfce7", color: "#166534" },
  in_progress: { bg: "#dbeafe", color: "#1e40af" },
  abandoned: { bg: "#f3f4f6", color: "#6b7280" },
  assigned: { bg: "#eff6ff", color: "#1d4ed8" },
  open: { bg: "#f3f4f6", color: "#374151" },
};

function statusStyle(status: string) {
  return STATUS_COLORS[status] ?? { bg: "#f3f4f6", color: "#374151" };
}

function fmt(iso: string) {
  return new Date(iso).toLocaleString(undefined, {
    dateStyle: "medium", timeStyle: "short",
  });
}

// ── PortalApp ─────────────────────────────────────────────────────────────────

export default function PortalApp({ portalToken }: { portalToken: string }) {
  const [data, setData] = useState<PortalData | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [editing, setEditing] = useState(false);
  const [form, setForm] = useState<PortalUpdate>({});
  const [saveError, setSaveError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    getPortalData(portalToken)
      .then((d) => {
        setData(d);
        setForm({ display_name: d.display_name ?? "", email: d.email ?? "", phone: d.phone ?? "" });
      })
      .catch((err: unknown) => setLoadError(err instanceof Error ? err.message : "Failed to load portal."));
  }, [portalToken]);

  async function handleSave() {
    setSaveError(null);
    setSaving(true);
    try {
      const updated = await updatePortalProfile(portalToken, form);
      setData(updated);
      setEditing(false);
    } catch (err: unknown) {
      setSaveError(err instanceof Error ? err.message : "Save failed.");
    } finally {
      setSaving(false);
    }
  }

  if (loadError) {
    return (
      <div style={s.shell}>
        <div style={s.card}>
          <div style={s.logo}>Sensory Platform</div>
          <h1 style={{ ...s.h1, color: "#dc2626" }}>Access Error</h1>
          <p style={s.subtitle}>{loadError}</p>
        </div>
      </div>
    );
  }

  if (!data) {
    return (
      <div style={s.shell}>
        <div style={s.card}>
          <div style={s.logo}>Sensory Platform</div>
          <div style={s.spinner} />
        </div>
      </div>
    );
  }

  return (
    <div style={s.shell}>
      <div style={s.card}>
        <div style={s.logo}>Sensory Platform — My Portal</div>
        <h1 style={s.h1}>{data.display_name ?? "My Profile"}</h1>
        <p style={s.subtitle}>View your evaluation history and manage your contact information.</p>

        {/* Profile */}
        <section style={s.section}>
          <div style={s.sectionTitle}>Profile</div>
          {editing ? (
            <div style={s.form}>
              <label style={s.fieldLabel}>
                Display name
                <input
                  value={form.display_name ?? ""}
                  onChange={(e) => setForm((f) => ({ ...f, display_name: e.target.value }))}
                  style={s.input}
                />
              </label>
              <label style={s.fieldLabel}>
                Email
                <input
                  type="email"
                  value={form.email ?? ""}
                  onChange={(e) => setForm((f) => ({ ...f, email: e.target.value }))}
                  style={s.input}
                />
              </label>
              <label style={s.fieldLabel}>
                Phone
                <input
                  value={form.phone ?? ""}
                  onChange={(e) => setForm((f) => ({ ...f, phone: e.target.value }))}
                  style={s.input}
                />
              </label>
              {saveError && <p style={s.error}>{saveError}</p>}
              <div style={s.btnRow}>
                <button onClick={handleSave} disabled={saving} style={s.btnPrimary}>
                  {saving ? "Saving…" : "Save"}
                </button>
                <button onClick={() => setEditing(false)} style={s.btnGhost}>Cancel</button>
              </div>
            </div>
          ) : (
            <>
              <div style={s.row}>
                <span style={s.label}>Name</span>
                <span style={s.value}>{data.display_name ?? "—"}</span>
              </div>
              <div style={s.row}>
                <span style={s.label}>Email</span>
                <span style={s.value}>{data.email ?? "—"}</span>
              </div>
              <div style={s.row}>
                <span style={s.label}>Phone</span>
                <span style={s.value}>{data.phone ?? "—"}</span>
              </div>
              <div style={{ marginTop: "0.75rem" }}>
                <button onClick={() => setEditing(true)} style={s.btnGhost}>Edit Profile</button>
              </div>
            </>
          )}
        </section>

        {/* Upcoming slots */}
        <section style={s.section}>
          <div style={s.sectionTitle}>Upcoming Sessions</div>
          {data.upcoming_slots.length === 0 ? (
            <p style={s.muted}>No upcoming sessions scheduled.</p>
          ) : (
            data.upcoming_slots.map((slot) => {
              const c = statusStyle(slot.status);
              return (
                <div key={slot.id} style={s.slotRow}>
                  <div style={s.slotTitle}>{slot.deployment_name}</div>
                  <div style={s.slotMeta}>
                    Booth {slot.booth_label} · {fmt(slot.slot_time)}{" "}
                    <span style={{ ...s.badge, ...c }}>{slot.status}</span>
                  </div>
                </div>
              );
            })
          )}
        </section>

        {/* Recent sessions */}
        <section style={s.section}>
          <div style={s.sectionTitle}>Evaluation History</div>
          {data.recent_sessions.length === 0 ? (
            <p style={s.muted}>No evaluation history yet.</p>
          ) : (
            data.recent_sessions.map((sess) => {
              const c = statusStyle(sess.status);
              return (
                <div key={sess.id} style={s.sessionRow}>
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                    <div style={s.sessionTitle}>{sess.study_title}</div>
                    <span style={{ ...s.badge, ...c }}>{sess.status}</span>
                  </div>
                  <div style={s.sessionMeta}>
                    {sess.deployment_name} · {fmt(sess.started_at)}
                    {sess.completed_at ? ` → ${fmt(sess.completed_at)}` : ""}
                  </div>
                </div>
              );
            })
          )}
        </section>
      </div>
    </div>
  );
}
