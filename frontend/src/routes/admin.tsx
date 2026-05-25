import { createRoute, Link } from "@tanstack/react-router";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { authenticatedRoute } from "./_authenticated";
import { useAuth } from "../auth/context";
import {
  adminApi,
  auditApi,
  type OrgMemberPublic,
  type UserInvitationPublic,
  type UsageStats,
  type AuditLogEntry,
} from "../api/editor";
import { bi, zh } from "../lib/i18n";

export const adminRoute = createRoute({
  getParentRoute: () => authenticatedRoute,
  path: "/admin",
  component: AdminPage,
});

type Tab = "members" | "invitations" | "stats" | "settings" | "audit";

function AdminPage() {
  const { user, logout } = useAuth();
  const [tab, setTab] = useState<Tab>("members");

  if (user?.role !== "admin") {
    return (
      <div style={s.page}>
        <p style={s.error}>{bi("unauthorized")}</p>
        <Link to="/studies" style={{ color: "#2563eb" }}>← {bi("back")} to {bi("studies")}</Link>
      </div>
    );
  }

  return (
    <div style={s.page}>
      <header style={s.header}>
        <h1 style={s.h1}>{bi("nav_admin")} Console</h1>
        <div style={s.headerRight}>
          <span style={s.userLabel}>{user?.email}</span>
          <Link to="/studies" style={s.navLink}>{bi("studies")}</Link>
          <button onClick={logout} style={s.btnGhost}>{bi("sign_out")}</button>
        </div>
      </header>

      <div style={s.tabs}>
        {(["members", "invitations", "stats", "settings", "audit"] as Tab[]).map((t) => (
          <button
            key={t}
            onClick={() => setTab(t)}
            style={{ ...s.tabBtn, ...(tab === t ? s.tabActive : {}) }}
          >
            {t.charAt(0).toUpperCase() + t.slice(1)}
          </button>
        ))}
      </div>

      <main id="main-content" style={s.main}>
        {tab === "members" && <MembersTab />}
        {tab === "invitations" && <InvitationsTab />}
        {tab === "stats" && <StatsTab />}
        {tab === "settings" && <SettingsTab />}
        {tab === "audit" && <AuditTab />}
      </main>
    </div>
  );
}

// ── Members Tab ───────────────────────────────────────────────────────────────

function MembersTab() {
  const qc = useQueryClient();
  const { data: members = [], isLoading } = useQuery({
    queryKey: ["admin", "members"],
    queryFn: adminApi.listMembers,
  });

  const patchMutation = useMutation({
    mutationFn: ({ userId, role }: { userId: string; role: string }) =>
      adminApi.patchMember(userId, role),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["admin", "members"] }),
  });

  const deactivateMutation = useMutation({
    mutationFn: (userId: string) => adminApi.deactivateMember(userId),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["admin", "members"] }),
  });

  if (isLoading) return <p style={s.muted}>{bi("loading")}</p>;

  return (
    <section>
      <h2 style={s.sectionTitle}>{bi("members")}</h2>
      <table style={s.table}>
        <thead>
          <tr>
            {[bi("name"), bi("email"), bi("role"), bi("status"), "Joined", bi("actions")].map((h) => (
              <th key={h} style={s.th}>{h}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {members.map((m) => (
            <MemberRow
              key={m.user_id}
              member={m}
              onRoleChange={(role) => patchMutation.mutate({ userId: m.user_id, role })}
              onDeactivate={() => {
                if (confirm(`Deactivate ${m.email}?`)) deactivateMutation.mutate(m.user_id);
              }}
            />
          ))}
        </tbody>
      </table>
    </section>
  );
}

function MemberRow({
  member,
  onRoleChange,
  onDeactivate,
}: {
  member: OrgMemberPublic;
  onRoleChange: (role: string) => void;
  onDeactivate: () => void;
}) {
  return (
    <tr style={s.tr}>
      <td style={s.td}>{member.full_name}</td>
      <td style={s.td}>{member.email}</td>
      <td style={s.td}>
        <select
          value={member.role}
          onChange={(e) => onRoleChange(e.target.value)}
          style={s.select}
        >
          {[
            { value: "researcher", label: bi("researcher") },
            { value: "panel_manager", label: bi("panel_manager") },
            { value: "viewer", label: bi("viewer") },
            { value: "admin", label: bi("admin") },
          ].map((r) => (
            <option key={r.value} value={r.value}>{r.label}</option>
          ))}
        </select>
      </td>
      <td style={s.td}>
        <span style={member.is_active ? s.badgeGreen : s.badgeGray}>
          {member.is_active ? bi("active") : bi("inactive")}
        </span>
      </td>
      <td style={s.td}>{new Date(member.joined_at).toLocaleDateString()}</td>
      <td style={s.td}>
        {member.is_active && (
          <button onClick={onDeactivate} style={s.btnDanger}>{bi("inactive")}</button>
        )}
      </td>
    </tr>
  );
}

// ── Invitations Tab ───────────────────────────────────────────────────────────

function InvitationsTab() {
  const qc = useQueryClient();
  const { data: invitations = [], isLoading } = useQuery({
    queryKey: ["admin", "invitations"],
    queryFn: adminApi.listInvitations,
  });

  const [email, setEmail] = useState("");
  const [role, setRole] = useState("researcher");
  const [err, setErr] = useState("");

  const createMutation = useMutation({
    mutationFn: adminApi.createInvitation,
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["admin", "invitations"] });
      setEmail("");
      setErr("");
    },
    onError: (e: Error) => setErr(e.message),
  });

  const revokeMutation = useMutation({
    mutationFn: adminApi.revokeInvitation,
    onSuccess: () => qc.invalidateQueries({ queryKey: ["admin", "invitations"] }),
  });

  function handleSend() {
    if (!email.trim()) { setErr("Email is required"); return; }
    setErr("");
    createMutation.mutate({ email: email.trim(), role });
  }

  return (
    <section>
      <h2 style={s.sectionTitle}>{bi("invite")} User</h2>
      <div style={s.formRow}>
        <input
          type="email"
          placeholder={zh("email")}
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          style={s.input}
        />
        <select value={role} onChange={(e) => setRole(e.target.value)} style={s.select}>
          {[
            { value: "researcher", label: bi("researcher") },
            { value: "panel_manager", label: bi("panel_manager") },
            { value: "viewer", label: bi("viewer") },
            { value: "admin", label: bi("admin") },
          ].map((r) => (
            <option key={r.value} value={r.value}>{r.label}</option>
          ))}
        </select>
        <button
          onClick={handleSend}
          disabled={createMutation.isPending}
          style={s.btnPrimary}
        >
          {createMutation.isPending ? bi("submitting") : bi("send_invitation")}
        </button>
      </div>
      {err && <p style={s.error}>{err}</p>}
      {createMutation.isSuccess && (
        <p style={s.success}>Invitation sent to {email}.</p>
      )}

      <h2 style={{ ...s.sectionTitle, marginTop: "2rem" }}>Pending {bi("send_invitation")}s</h2>
      {isLoading && <p style={s.muted}>{bi("loading")}</p>}
      {!isLoading && invitations.length === 0 && (
        <p style={s.muted}>No pending invitations.</p>
      )}
      {invitations.length > 0 && (
        <table style={s.table}>
          <thead>
            <tr>
              {[bi("email"), bi("role"), bi("sent"), bi("expires"), bi("actions")].map((h) => (
                <th key={h} style={s.th}>{h}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {invitations.map((inv) => (
              <InvitationRow
                key={inv.id}
                invitation={inv}
                onRevoke={() => {
                  if (confirm(`Revoke invitation for ${inv.email}?`))
                    revokeMutation.mutate(inv.id);
                }}
              />
            ))}
          </tbody>
        </table>
      )}
    </section>
  );
}

function InvitationRow({
  invitation,
  onRevoke,
}: {
  invitation: UserInvitationPublic;
  onRevoke: () => void;
}) {
  return (
    <tr style={s.tr}>
      <td style={s.td}>{invitation.email}</td>
      <td style={s.td}>{invitation.role}</td>
      <td style={s.td}>{new Date(invitation.created_at).toLocaleDateString()}</td>
      <td style={s.td}>{new Date(invitation.expires_at).toLocaleDateString()}</td>
      <td style={s.td}>
        <button onClick={onRevoke} style={s.btnDanger}>{bi("revoke")}</button>
      </td>
    </tr>
  );
}

// ── Stats Tab ─────────────────────────────────────────────────────────────────

function StatsTab() {
  const { data: stats, isLoading } = useQuery<UsageStats>({
    queryKey: ["admin", "stats"],
    queryFn: adminApi.getStats,
  });

  if (isLoading) return <p style={s.muted}>{bi("loading")}</p>;
  if (!stats) return null;

  const statCards = [
    { label: bi("studies"), value: stats.total_studies },
    { label: bi("panelists"), value: stats.total_panelists },
    { label: `${bi("sessions")} (total)`, value: stats.total_sessions },
    { label: `${bi("sessions")} (30 d)`, value: stats.sessions_last_30d },
    { label: bi("analyses"), value: stats.total_analyses },
    { label: bi("exports"), value: stats.total_exports },
    { label: bi("members"), value: stats.total_members },
  ];

  const maxSessions = Math.max(...stats.daily_sessions.map((d) => d.sessions), 1);

  return (
    <section>
      <h2 style={s.sectionTitle}>{bi("statistics")}</h2>
      <div style={s.statGrid}>
        {statCards.map(({ label, value }) => (
          <div key={label} style={s.statCard}>
            <div style={s.statValue}>{value.toLocaleString()}</div>
            <div style={s.statLabel}>{label}</div>
          </div>
        ))}
      </div>

      {stats.daily_sessions.length > 0 && (
        <>
          <h3 style={{ margin: "2rem 0 1rem", fontSize: "0.875rem", fontWeight: 600, color: "#374151" }}>
            Daily Sessions (last 30 days)
          </h3>
          <div style={s.chartWrap}>
            {stats.daily_sessions.map((d) => (
              <div key={d.date} style={s.bar} title={`${d.date}: ${d.sessions}`}>
                <div
                  style={{
                    ...s.barFill,
                    height: `${Math.round((d.sessions / maxSessions) * 100)}%`,
                  }}
                />
                <span style={s.barLabel}>{d.date.slice(5)}</span>
              </div>
            ))}
          </div>
        </>
      )}
    </section>
  );
}

// ── Settings Tab ──────────────────────────────────────────────────────────────

function SettingsTab() {
  const qc = useQueryClient();
  const { data: org } = useQuery({
    queryKey: ["admin", "org"],
    queryFn: adminApi.getOrg,
  });

  const [name, setName] = useState("");
  const [msg, setMsg] = useState("");

  const patchMutation = useMutation({
    mutationFn: (n: string) => adminApi.patchOrg(n),
    onSuccess: (updated) => {
      qc.invalidateQueries({ queryKey: ["admin", "org"] });
      setMsg(`Organization name updated to "${updated.name}"`);
    },
  });

  return (
    <section>
      <h2 style={s.sectionTitle}>{bi("organization")} {bi("settings")}</h2>
      {org && (
        <div style={s.card}>
          <p style={{ margin: "0 0 0.5rem", fontSize: "0.813rem", color: "#6b7280" }}>
            Slug: <code>{org.slug}</code>
          </p>
          <label style={s.label}>{bi("organization")} {bi("name")}</label>
          <div style={s.formRow}>
            <input
              type="text"
              defaultValue={org.name}
              onChange={(e) => setName(e.target.value)}
              style={s.input}
            />
            <button
              onClick={() => {
                const n = name.trim() || org.name;
                patchMutation.mutate(n);
              }}
              disabled={patchMutation.isPending}
              style={s.btnPrimary}
            >
              {patchMutation.isPending ? bi("saving") : bi("save")}
            </button>
          </div>
          {msg && <p style={s.success}>{msg}</p>}
        </div>
      )}
    </section>
  );
}

// ── Audit Log Tab ─────────────────────────────────────────────────────────────

const ENTITY_TYPES = [
  "studies", "study_versions", "deployments", "sessions",
  "analyses", "exports", "users", "organization_members",
  "user_invitations", "panelist_import_jobs",
];

function AuditTab() {
  const [entityType, setEntityType] = useState("");
  const [offset, setOffset] = useState(0);
  const limit = 50;

  const { data: entries = [], isLoading, isFetching } = useQuery<AuditLogEntry[]>({
    queryKey: ["admin", "audit", entityType, offset],
    queryFn: () =>
      auditApi.list({
        entity_type: entityType || undefined,
        limit,
        offset,
      }),
  });

  function relTime(iso: string) {
    const diff = Date.now() - new Date(iso).getTime();
    const m = Math.floor(diff / 60000);
    if (m < 1) return "just now";
    if (m < 60) return `${m}m ago`;
    const h = Math.floor(m / 60);
    if (h < 24) return `${h}h ago`;
    return `${Math.floor(h / 24)}d ago`;
  }

  function short(id: string | null) {
    return id ? `…${id.slice(-8)}` : "—";
  }

  function diffBadge(entry: AuditLogEntry) {
    if (!entry.before && !entry.after) return null;
    const parts: string[] = [];
    const all = { ...entry.before, ...entry.after };
    for (const key of Object.keys(all)) {
      const b = entry.before?.[key];
      const a = entry.after?.[key];
      if (b !== a) {
        parts.push(b != null ? `${key}: ${JSON.stringify(b)} → ${JSON.stringify(a)}` : `${key}: ${JSON.stringify(a)}`);
      }
    }
    if (!parts.length) return null;
    return (
      <span style={s.diffBadge} title={parts.join(" | ")}>
        {parts.slice(0, 2).join("  ")}
        {parts.length > 2 && " …"}
      </span>
    );
  }

  return (
    <section>
      <div style={{ display: "flex", alignItems: "center", gap: "1rem", marginBottom: "1rem" }}>
        <h2 style={{ ...s.sectionTitle, margin: 0 }}>Audit Log</h2>
        <select
          value={entityType}
          onChange={(e) => { setEntityType(e.target.value); setOffset(0); }}
          style={s.select}
        >
          <option value="">All entity types</option>
          {ENTITY_TYPES.map((t) => <option key={t} value={t}>{t}</option>)}
        </select>
        {isFetching && <span style={s.muted}>Refreshing…</span>}
      </div>

      {isLoading && <p style={s.muted}>{bi("loading")}</p>}
      {!isLoading && entries.length === 0 && (
        <p style={s.muted}>No audit entries found.</p>
      )}

      {entries.length > 0 && (
        <table style={s.table}>
          <thead>
            <tr>
              {[bi("time"), "Actor", "Action", "Entity Type", "Entity ID", "Changes"].map((h) => (
                <th key={h} style={s.th}>{h}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {entries.map((e) => (
              <tr key={e.id} style={s.tr}>
                <td style={s.td}>
                  <span title={new Date(e.at).toLocaleString()}>{relTime(e.at)}</span>
                </td>
                <td style={{ ...s.td, fontFamily: "monospace", fontSize: "0.75rem" }}>
                  {short(e.actor_id)}
                </td>
                <td style={s.td}>
                  <span style={s.actionBadge}>{e.action}</span>
                </td>
                <td style={{ ...s.td, color: "#6b7280" }}>{e.entity_type}</td>
                <td style={{ ...s.td, fontFamily: "monospace", fontSize: "0.75rem" }}>
                  {short(e.entity_id)}
                </td>
                <td style={s.td}>{diffBadge(e)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}

      <div style={{ display: "flex", gap: "0.5rem", marginTop: "1rem", alignItems: "center" }}>
        <button
          onClick={() => setOffset(Math.max(0, offset - limit))}
          disabled={offset === 0}
          style={s.btnGhost}
        >← {bi("previous")}</button>
        <span style={s.muted}>{offset + 1}–{offset + entries.length}</span>
        <button
          onClick={() => setOffset(offset + limit)}
          disabled={entries.length < limit}
          style={s.btnGhost}
        >{bi("next")} →</button>
      </div>
    </section>
  );
}

// ── Styles ─────────────────────────────────────────────────────────────────────

const s: Record<string, React.CSSProperties> = {
  page: { minHeight: "100vh", background: "#f8fafc", fontFamily: "system-ui,sans-serif" },
  header: {
    display: "flex", alignItems: "center", justifyContent: "space-between",
    padding: "0 2rem", height: "56px", background: "#fff",
    borderBottom: "1px solid #e5e7eb", position: "sticky", top: 0, zIndex: 10,
  },
  h1: { margin: 0, fontSize: "1.125rem", fontWeight: 700, color: "#111827" },
  headerRight: { display: "flex", alignItems: "center", gap: "0.75rem" },
  userLabel: { fontSize: "0.813rem", color: "#6b7280" },
  navLink: { fontSize: "0.875rem", color: "#2563eb", textDecoration: "none" },
  btnGhost: {
    background: "none", border: "none", cursor: "pointer",
    fontSize: "0.875rem", color: "#374151", padding: "0.25rem 0.5rem",
  },
  btnPrimary: {
    background: "#2563eb", color: "#fff", border: "none", borderRadius: "6px",
    padding: "0.5rem 1.25rem", cursor: "pointer", fontSize: "0.875rem", fontWeight: 600,
    whiteSpace: "nowrap" as const,
  },
  btnDanger: {
    background: "none", border: "1px solid #ef4444", borderRadius: "4px",
    color: "#ef4444", cursor: "pointer", fontSize: "0.75rem", padding: "2px 8px",
  },
  tabs: {
    display: "flex", gap: "0", borderBottom: "1px solid #e5e7eb",
    background: "#fff", padding: "0 2rem",
  },
  tabBtn: {
    padding: "0.75rem 1.25rem", background: "none", border: "none",
    borderBottom: "2px solid transparent", cursor: "pointer",
    fontSize: "0.875rem", color: "#6b7280",
  },
  tabActive: { color: "#2563eb", borderBottom: "2px solid #2563eb", fontWeight: 600 },
  main: { padding: "2rem", maxWidth: "1100px", margin: "0 auto" },
  sectionTitle: { fontSize: "1rem", fontWeight: 700, color: "#111827", margin: "0 0 1rem" },
  table: { width: "100%", borderCollapse: "collapse", background: "#fff", borderRadius: "8px", overflow: "hidden", boxShadow: "0 1px 3px rgba(0,0,0,0.08)" },
  th: { background: "#f9fafb", padding: "0.625rem 1rem", textAlign: "left" as const, fontSize: "0.75rem", fontWeight: 600, color: "#374151", borderBottom: "1px solid #e5e7eb" },
  tr: { borderBottom: "1px solid #f3f4f6" },
  td: { padding: "0.625rem 1rem", fontSize: "0.875rem", color: "#111827" },
  select: { border: "1px solid #d1d5db", borderRadius: "4px", padding: "0.25rem 0.5rem", fontSize: "0.813rem" },
  input: { flex: 1, border: "1px solid #d1d5db", borderRadius: "6px", padding: "0.5rem 0.75rem", fontSize: "0.875rem" },
  formRow: { display: "flex", gap: "0.75rem", alignItems: "center" },
  label: { display: "block", marginBottom: "0.375rem", fontSize: "0.813rem", fontWeight: 500, color: "#374151" },
  card: { background: "#fff", borderRadius: "8px", padding: "1.5rem", boxShadow: "0 1px 3px rgba(0,0,0,0.08)", maxWidth: "480px" },
  badgeGreen: { display: "inline-block", background: "#d1fae5", color: "#065f46", borderRadius: "9999px", padding: "1px 8px", fontSize: "0.75rem", fontWeight: 500 },
  badgeGray: { display: "inline-block", background: "#f3f4f6", color: "#6b7280", borderRadius: "9999px", padding: "1px 8px", fontSize: "0.75rem", fontWeight: 500 },
  muted: { color: "#9ca3af", fontSize: "0.875rem" },
  error: { color: "#ef4444", fontSize: "0.875rem", margin: "0.5rem 0" },
  success: { color: "#059669", fontSize: "0.875rem", margin: "0.5rem 0" },
  statGrid: { display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(160px, 1fr))", gap: "1rem", marginBottom: "1.5rem" },
  statCard: { background: "#fff", borderRadius: "8px", padding: "1.25rem", boxShadow: "0 1px 3px rgba(0,0,0,0.08)", textAlign: "center" as const },
  statValue: { fontSize: "1.75rem", fontWeight: 700, color: "#2563eb" },
  statLabel: { fontSize: "0.75rem", color: "#6b7280", marginTop: "0.25rem" },
  chartWrap: { display: "flex", alignItems: "flex-end", gap: "4px", height: "120px", background: "#fff", borderRadius: "8px", padding: "1rem 1rem 2rem", boxShadow: "0 1px 3px rgba(0,0,0,0.08)" },
  bar: { flex: 1, display: "flex", flexDirection: "column" as const, alignItems: "center", justifyContent: "flex-end", height: "100%", position: "relative" as const },
  barFill: { width: "100%", background: "#2563eb", borderRadius: "2px 2px 0 0", minHeight: "2px" },
  barLabel: { position: "absolute" as const, bottom: "-1.25rem", fontSize: "0.5rem", color: "#9ca3af", whiteSpace: "nowrap" as const },
  actionBadge: { display: "inline-block", background: "#eff6ff", color: "#1d4ed8", borderRadius: "4px", padding: "1px 6px", fontSize: "0.75rem", fontFamily: "monospace" },
  diffBadge: { display: "inline-block", background: "#f9fafb", border: "1px solid #e5e7eb", borderRadius: "4px", padding: "1px 6px", fontSize: "0.75rem", color: "#374151", maxWidth: "320px", overflow: "hidden" as const, textOverflow: "ellipsis" as const, whiteSpace: "nowrap" as const },
};
