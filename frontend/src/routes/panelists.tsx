import { createRoute } from "@tanstack/react-router";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useRef, useState } from "react";
import { authenticatedRoute } from "./_authenticated";
import {
  panelistsApi,
  panelsApi,
  type AnonymizeResponse,
  type BulkTagRequest,
  type ImportJobPublic,
  type MemberPublic,
  type PanelPublic,
  type PanelistPublic,
} from "../api/editor";
import { bi, zh } from "../lib/i18n";
import { AppShell } from "../components/AppShell";
import { mac } from "../styles/macos";

export const panelistsRoute = createRoute({
  getParentRoute: () => authenticatedRoute,
  path: "/panelists",
  component: PanelistsPage,
});

type Tab = "panelists" | "panels" | "import";

// ── Page shell ────────────────────────────────────────────────────────────────

function PanelistsPage() {
  const [tab, setTab] = useState<Tab>("panelists");

  return (
    <AppShell active="panelists" title={bi("nav_panelists")}>
      <div style={s.tabs}>
        {(["panelists", "panels", "import"] as Tab[]).map((t) => (
          <button
            key={t}
            onClick={() => setTab(t)}
            style={{ ...s.tabBtn, ...(tab === t ? s.tabActive : {}) }}
          >
            {t === "panelists" ? bi("panelists") : t === "panels" ? bi("panels") : bi("import")}
          </button>
        ))}
      </div>

      {tab === "panelists" && <PanelistsTab />}
      {tab === "panels" && <PanelsTab />}
      {tab === "import" && <ImportTab />}
    </AppShell>
  );
}

// ── Panelists tab ─────────────────────────────────────────────────────────────

function PanelistsTab() {
  const qc = useQueryClient();
  const [q, setQ] = useState("");
  const [activeOnly, setActiveOnly] = useState(false);
  const [tagFilter, setTagFilter] = useState<string | null>(null);
  const [expandedId, setExpandedId] = useState<string | null>(null);
  const [selectedIds, setSelectedIds] = useState<Set<string>>(new Set());
  const [showBulkTag, setShowBulkTag] = useState(false);

  const { data: panelists = [], isLoading } = useQuery({
    queryKey: ["panelists", q, activeOnly, tagFilter],
    queryFn: () => panelistsApi.list(q || undefined, activeOnly, tagFilter ?? undefined),
    staleTime: 10_000,
  });

  const { data: allTags = [] } = useQuery({
    queryKey: ["panelist-tags"],
    queryFn: panelistsApi.listTags,
  });

  const deleteMutation = useMutation({
    mutationFn: (id: string) => panelistsApi.delete(id),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["panelists"] }),
  });

  function toggleRow(id: string) {
    setExpandedId((prev) => (prev === id ? null : id));
  }

  function toggleSelect(id: string, e: React.MouseEvent) {
    e.stopPropagation();
    setSelectedIds((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id); else next.add(id);
      return next;
    });
  }

  function toggleSelectAll() {
    setSelectedIds((prev) =>
      prev.size === panelists.length
        ? new Set()
        : new Set(panelists.map((p) => p.id))
    );
  }

  return (
    <section style={s.card}>
      {/* Toolbar */}
      <div style={s.toolbar}>
        <input
          value={q}
          onChange={(e) => setQ(e.target.value)}
          placeholder={zh("search")}
          aria-label={zh("search")}
          style={{ ...s.input, minWidth: 220 }}
        />
        <label style={s.checkLabel}>
          <input type="checkbox" checked={activeOnly} onChange={(e) => setActiveOnly(e.target.checked)} />
          {bi("active")} only
        </label>
        <span style={s.muted}>{panelists.length} {bi("panelists")}</span>
        {selectedIds.size > 0 && (
          <button onClick={() => setShowBulkTag(true)} style={s.btnSm}>
            🏷 Tag {selectedIds.size} selected
          </button>
        )}
      </div>

      {/* Tag filter chips */}
      {allTags.length > 0 && (
        <div style={s.tagBar}>
          <span style={s.tagBarLabel}>Filter:</span>
          <button
            onClick={() => setTagFilter(null)}
            style={{ ...s.tagChip, ...(tagFilter === null ? s.tagChipActive : {}) }}
          >All</button>
          {allTags.map((tag) => (
            <button
              key={tag}
              onClick={() => setTagFilter(tagFilter === tag ? null : tag)}
              style={{ ...s.tagChip, ...(tagFilter === tag ? s.tagChipActive : {}) }}
            >{tag}</button>
          ))}
        </div>
      )}

      {isLoading && <p style={s.muted}>{bi("loading")}</p>}
      {!isLoading && panelists.length === 0 && (
        <p style={s.muted}>No panelists found. Use the {bi("import")} tab to upload a CSV.</p>
      )}

      {/* Select all header */}
      {panelists.length > 0 && (
        <div style={{ ...s.row, background: "#f9fafb", fontSize: "0.75rem", color: "#6b7280" }}>
          <input type="checkbox"
            checked={selectedIds.size === panelists.length && panelists.length > 0}
            onChange={toggleSelectAll}
            style={{ marginRight: 8 }}
          />
          <span style={s.extId}>Ext ID</span>
          <span style={{ flex: 1 }}>Name</span>
          <span style={{ minWidth: 160 }}>Email</span>
          <span style={{ minWidth: 100 }}>Tags</span>
          <span style={{ minWidth: 60 }}>Status</span>
        </div>
      )}

      {panelists.map((p) => (
        <div key={p.id}>
          <div
            style={{ ...s.row, cursor: "pointer", background: expandedId === p.id ? "#f0f9ff" : selectedIds.has(p.id) ? "#eff6ff" : undefined }}
            onClick={() => toggleRow(p.id)}
          >
            <input type="checkbox" checked={selectedIds.has(p.id)} onClick={(e) => toggleSelect(p.id, e)} onChange={() => {}} style={{ marginRight: 8 }} />
            <span style={s.extId}>{p.external_id ?? "—"}</span>
            <span style={{ flex: 1, fontSize: "0.875rem" }}>{p.display_name ?? <em style={s.muted}>no name</em>}</span>
            <span style={{ ...s.muted, fontSize: "0.8rem", minWidth: 160 }}>{p.email ?? ""}</span>
            <span style={{ minWidth: 100 }}>
              {p.tags.map((tag) => (
                <span key={tag} style={s.tagPill}>{tag}</span>
              ))}
            </span>
            {p.anonymized_at ? (
              <span style={{ ...s.badge, background: "#fef3c7", color: "#92400e" }}>Anonymized</span>
            ) : (
              <span style={{
                ...s.badge,
                background: p.is_active ? "#dcfce7" : "#f3f4f6",
                color: p.is_active ? "#166534" : "#6b7280",
              }}>
                {p.is_active ? bi("active") : bi("inactive")}
              </span>
            )}
            <span style={s.chevron}>{expandedId === p.id ? "▲" : "▼"}</span>
          </div>

          {expandedId === p.id && (
            <PanelistEditPanel
              panelist={p}
              onClose={() => setExpandedId(null)}
              onUpdated={() => qc.invalidateQueries({ queryKey: ["panelists"] })}
              onDelete={() => {
                if (confirm(`Delete panelist ${p.external_id ?? p.id}? This cannot be undone.`)) {
                  deleteMutation.mutate(p.id);
                  setExpandedId(null);
                }
              }}
            />
          )}
        </div>
      ))}

      {showBulkTag && (
        <BulkTagModal
          selectedIds={[...selectedIds]}
          onClose={() => setShowBulkTag(false)}
          onDone={() => {
            setShowBulkTag(false);
            setSelectedIds(new Set());
            qc.invalidateQueries({ queryKey: ["panelists"] });
            qc.invalidateQueries({ queryKey: ["panelist-tags"] });
          }}
        />
      )}
    </section>
  );
}

// ── Bulk Tag Modal ────────────────────────────────────────────────────────────

function BulkTagModal({
  selectedIds,
  onClose,
  onDone,
}: {
  selectedIds: string[];
  onClose: () => void;
  onDone: () => void;
}) {
  const { data: allTags = [] } = useQuery({
    queryKey: ["panelist-tags"],
    queryFn: panelistsApi.listTags,
  });

  const [addInput, setAddInput] = useState("");
  const [addTags, setAddTags] = useState<string[]>([]);
  const [removeTags, setRemoveTags] = useState<string[]>([]);
  const [error, setError] = useState("");

  const mutation = useMutation({
    mutationFn: (data: BulkTagRequest) => panelistsApi.bulkTag(data),
    onSuccess: onDone,
    onError: (e: Error) => setError(e.message),
  });

  function addTag(tag: string) {
    const t = tag.trim().toLowerCase();
    if (t && !addTags.includes(t)) setAddTags((prev) => [...prev, t]);
    setAddInput("");
  }

  function handleAddKeyDown(e: React.KeyboardEvent<HTMLInputElement>) {
    if (e.key === "Enter" || e.key === ",") {
      e.preventDefault();
      addTag(addInput);
    }
  }

  function toggleRemoveTag(tag: string) {
    setRemoveTags((prev) => prev.includes(tag) ? prev.filter((t) => t !== tag) : [...prev, tag]);
  }

  return (
    <div style={sm.overlay} onClick={onClose}>
      <div style={sm.modal} onClick={(e) => e.stopPropagation()}>
        <div style={sm.header}>
          <h3 style={sm.title}>Bulk Tag — {selectedIds.length} panelists</h3>
          <button onClick={onClose} style={sm.closeBtn}>✕</button>
        </div>

        <div style={sm.section}>
          <label style={sm.label}>Add tags</label>
          <p style={sm.hint}>Type a tag and press Enter or comma to add</p>
          <div style={sm.tagInputRow}>
            <input
              value={addInput}
              onChange={(e) => setAddInput(e.target.value)}
              onKeyDown={handleAddKeyDown}
              placeholder="e.g. heavy-user"
              style={sm.input}
              autoFocus
            />
            <button onClick={() => addTag(addInput)} style={sm.btnSm}>Add</button>
          </div>
          <div style={sm.chipRow}>
            {addTags.map((tag) => (
              <span key={tag} style={sm.chipAdd}>
                {tag} <button onClick={() => setAddTags((p) => p.filter((t) => t !== tag))} style={sm.chipClose}>×</button>
              </span>
            ))}
          </div>
        </div>

        {allTags.length > 0 && (
          <div style={sm.section}>
            <label style={sm.label}>Remove tags</label>
            <p style={sm.hint}>Click tags to remove from selected panelists</p>
            <div style={sm.chipRow}>
              {allTags.map((tag) => (
                <button
                  key={tag}
                  onClick={() => toggleRemoveTag(tag)}
                  style={{ ...sm.chipRemove, ...(removeTags.includes(tag) ? sm.chipRemoveActive : {}) }}
                >
                  {tag}
                </button>
              ))}
            </div>
          </div>
        )}

        {error && <p style={sm.error}>{error}</p>}

        <div style={sm.footer}>
          <button onClick={onClose} style={sm.btnGhost}>{bi("cancel")}</button>
          <button
            disabled={mutation.isPending || (addTags.length === 0 && removeTags.length === 0)}
            onClick={() => mutation.mutate({ panelist_ids: selectedIds, add_tags: addTags, remove_tags: removeTags })}
            style={sm.btnPrimary}
          >
            {mutation.isPending ? bi("submitting") : bi("confirm")}
          </button>
        </div>
      </div>
    </div>
  );
}

const sm: Record<string, React.CSSProperties> = {
  overlay: { position: "fixed" as const, inset: 0, background: "rgba(0,0,0,.4)", display: "flex", alignItems: "center", justifyContent: "center", zIndex: 1000 },
  modal: { background: "#fff", borderRadius: 12, width: "min(520px,96vw)", padding: 24, boxShadow: "0 20px 60px rgba(0,0,0,.2)" },
  header: { display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 16 },
  title: { fontSize: 16, fontWeight: 700, margin: 0 },
  closeBtn: { background: "none", border: "none", fontSize: 18, cursor: "pointer", color: "#6b7280" },
  section: { marginBottom: 16 },
  label: { display: "block", fontSize: 11, fontWeight: 700, textTransform: "uppercase" as const, letterSpacing: ".04em", color: "#374151", marginBottom: 4 },
  hint: { fontSize: 11, color: "#9ca3af", margin: "0 0 6px" },
  tagInputRow: { display: "flex", gap: 8, marginBottom: 8 },
  input: { flex: 1, padding: "7px 10px", border: "1px solid #d1d5db", borderRadius: 6, fontSize: 13 },
  chipRow: { display: "flex", flexWrap: "wrap" as const, gap: 6 },
  chipAdd: { display: "inline-flex", alignItems: "center", gap: 4, background: "#dbeafe", color: "#1d4ed8", fontSize: 12, padding: "2px 8px", borderRadius: 99 },
  chipClose: { background: "none", border: "none", cursor: "pointer", fontSize: 14, lineHeight: 1, color: "#1d4ed8", padding: 0 },
  chipRemove: { background: "#f3f4f6", color: "#374151", border: "1px solid #d1d5db", borderRadius: 99, padding: "2px 10px", fontSize: 12, cursor: "pointer" },
  chipRemoveActive: { background: "#fee2e2", color: "#dc2626", borderColor: "#fca5a5" },
  footer: { display: "flex", justifyContent: "flex-end", gap: 10, paddingTop: 16, borderTop: "1px solid #e5e7eb" },
  btnSm: { padding: "6px 12px", background: "#2563eb", color: "#fff", border: "none", borderRadius: 6, fontSize: 12, cursor: "pointer" },
  btnGhost: { background: "transparent", border: "1px solid #d1d5db", borderRadius: 6, padding: "7px 14px", fontSize: 13, cursor: "pointer" },
  btnPrimary: { background: "#2563eb", color: "#fff", border: "none", borderRadius: 6, padding: "7px 14px", fontSize: 13, fontWeight: 600, cursor: "pointer" },
  error: { color: "#dc2626", fontSize: 13, margin: "8px 0 0" },
};

function PanelistEditPanel({
  panelist,
  onClose,
  onUpdated,
  onDelete,
}: {
  panelist: PanelistPublic;
  onClose: () => void;
  onUpdated: () => void;
  onDelete: () => void;
}) {
  const [form, setForm] = useState({
    display_name: panelist.display_name ?? "",
    email: panelist.email ?? "",
    phone: panelist.phone ?? "",
    is_active: panelist.is_active,
  });
  const [error, setError] = useState<string | null>(null);
  const [anonymizeResult, setAnonymizeResult] = useState<AnonymizeResponse | null>(null);

  const isAnonymized = !!panelist.anonymized_at;

  const updateMutation = useMutation({
    mutationFn: () =>
      panelistsApi.update(panelist.id, {
        display_name: form.display_name || undefined,
        email: form.email || undefined,
        phone: form.phone || undefined,
        is_active: form.is_active,
      }),
    onSuccess: () => { onUpdated(); onClose(); },
    onError: (err: unknown) => setError(err instanceof Error ? err.message : "Update failed."),
  });

  const anonymizeMutation = useMutation({
    mutationFn: () => panelistsApi.anonymize(panelist.id),
    onSuccess: (result) => {
      setAnonymizeResult(result);
      onUpdated();
    },
    onError: (err: unknown) => setError(err instanceof Error ? err.message : "Anonymization failed."),
  });

  function handleAnonymize() {
    if (!confirm(
      "GDPR Anonymization — irreversible\n\n" +
      "This will permanently erase all PII for this panelist:\n" +
      "name, email, phone, demographics, consent records.\n\n" +
      "Response data is preserved with the panelist ID intact.\n\n" +
      "Continue?"
    )) return;
    setError(null);
    anonymizeMutation.mutate();
  }

  if (anonymizeResult) {
    return (
      <div style={s.editPanel}>
        <p style={{ margin: "0 0 0.75rem", fontWeight: 600, color: "#065f46" }}>
          Panelist anonymized successfully.
        </p>
        <ul style={{ margin: "0 0 1rem", paddingLeft: "1.25rem", fontSize: "0.875rem", color: "#374151" }}>
          <li>Anonymized at: {new Date(anonymizeResult.anonymized_at).toLocaleString()}</li>
          <li>Notifications deleted: {anonymizeResult.notifications_deleted}</li>
          <li>Invitations deleted: {anonymizeResult.invitations_deleted}</li>
          <li>Schedule slots cancelled: {anonymizeResult.slots_cancelled}</li>
        </ul>
        <button onClick={onClose} style={s.btnGhost}>{bi("close")}</button>
      </div>
    );
  }

  return (
    <div style={s.editPanel}>
      {isAnonymized && (
        <div style={s.anonymizedBanner}>
          This panelist was anonymized on {new Date(panelist.anonymized_at!).toLocaleDateString()}.
          All PII has been erased. Response data is preserved.
        </div>
      )}

      {!isAnonymized && (
        <>
          <div style={s.editGrid}>
            <label style={s.label}>
              {bi("display_name")}
              <input
                value={form.display_name}
                onChange={(e) => setForm((f) => ({ ...f, display_name: e.target.value }))}
                style={s.input}
              />
            </label>
            <label style={s.label}>
              {bi("email")}
              <input
                type="email"
                value={form.email}
                onChange={(e) => setForm((f) => ({ ...f, email: e.target.value }))}
                style={s.input}
              />
            </label>
            <label style={s.label}>
              {bi("phone")}
              <input
                value={form.phone}
                onChange={(e) => setForm((f) => ({ ...f, phone: e.target.value }))}
                style={s.input}
              />
            </label>
            <label style={{ ...s.checkLabel, alignSelf: "flex-end", paddingBottom: "0.5rem" }}>
              <input
                type="checkbox"
                checked={form.is_active}
                onChange={(e) => setForm((f) => ({ ...f, is_active: e.target.checked }))}
              />
              {bi("active")}
            </label>
          </div>
          {error && <p style={s.error}>{error}</p>}
          <div style={{ display: "flex", gap: 8, marginTop: "0.75rem", flexWrap: "wrap" }}>
            <button onClick={() => updateMutation.mutate()} disabled={updateMutation.isPending} style={s.btnPrimary}>
              {updateMutation.isPending ? bi("saving") : bi("save")}
            </button>
            <button onClick={onClose} style={s.btnGhost}>{bi("cancel")}</button>
            {panelist.portal_token && (
              <button
                onClick={() => {
                  const url = `${window.location.origin}/run?portal=${panelist.portal_token}`;
                  navigator.clipboard.writeText(url).catch(() => {});
                }}
                style={s.btnGhost}
                title="Copy panelist self-service portal link to clipboard"
              >
                Copy Portal Link
              </button>
            )}
            <button
              onClick={handleAnonymize}
              disabled={anonymizeMutation.isPending}
              style={{ ...s.btnGhost, color: "#b45309", borderColor: "#fcd34d", marginLeft: "auto" }}
              title="GDPR right-to-erasure: permanently erase all PII"
            >
              {anonymizeMutation.isPending ? bi("submitting") : "Anonymize (GDPR)"}
            </button>
            <button onClick={onDelete} style={{ ...s.btnGhost, color: "#dc2626", borderColor: "#fca5a5" }}>
              {bi("delete")}
            </button>
          </div>
        </>
      )}

      {isAnonymized && (
        <div style={{ display: "flex", gap: 8, marginTop: "0.75rem" }}>
          <button onClick={onClose} style={s.btnGhost}>{bi("close")}</button>
        </div>
      )}
    </div>
  );
}

// ── Panels tab ────────────────────────────────────────────────────────────────

const PANEL_TYPES = ["consumer", "descriptive", "expert", "screening_pool"] as const;

function PanelsTab() {
  const qc = useQueryClient();
  const [showCreate, setShowCreate] = useState(false);
  const [newPanel, setNewPanel] = useState({ name: "", type: "consumer", description: "" });
  const [createError, setCreateError] = useState<string | null>(null);
  const [expandedPanelId, setExpandedPanelId] = useState<string | null>(null);

  const { data: panels = [], isLoading } = useQuery({
    queryKey: ["panels"],
    queryFn: panelsApi.list,
  });

  const createMutation = useMutation({
    mutationFn: () => panelsApi.create(newPanel),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["panels"] });
      setShowCreate(false);
      setNewPanel({ name: "", type: "consumer", description: "" });
      setCreateError(null);
    },
    onError: (err: unknown) => setCreateError(err instanceof Error ? err.message : "Create failed."),
  });

  return (
    <section style={s.card}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "1rem" }}>
        <span style={s.muted}>{panels.length} {bi("panels")}</span>
        <button onClick={() => setShowCreate((v) => !v)} style={s.btnPrimary}>
          {showCreate ? bi("cancel") : `+ New ${bi("panel")}`}
        </button>
      </div>

      {showCreate && (
        <div style={s.createForm}>
          <label style={s.label}>
            {bi("name")}
            <input value={newPanel.name} onChange={(e) => setNewPanel((f) => ({ ...f, name: e.target.value }))} style={s.input} />
          </label>
          <label style={s.label}>
            {bi("type")}
            <select value={newPanel.type} onChange={(e) => setNewPanel((f) => ({ ...f, type: e.target.value }))} style={s.input}>
              {PANEL_TYPES.map((t) => <option key={t} value={t}>{t}</option>)}
            </select>
          </label>
          <label style={s.label}>
            {bi("description")} <span style={s.optional}>({bi("optional")})</span>
            <input value={newPanel.description} onChange={(e) => setNewPanel((f) => ({ ...f, description: e.target.value }))} style={s.input} />
          </label>
          {createError && <p style={s.error}>{createError}</p>}
          <button onClick={() => createMutation.mutate()} disabled={!newPanel.name || createMutation.isPending} style={s.btnPrimary}>
            {createMutation.isPending ? bi("submitting") : `${bi("create")} ${bi("panel")}`}
          </button>
        </div>
      )}

      {isLoading && <p style={s.muted}>{bi("loading")}</p>}
      {!isLoading && panels.length === 0 && <p style={s.muted}>No {bi("panels")} yet.</p>}

      {panels.map((panel) => (
        <div key={panel.id} style={s.panelCard}>
          <div
            style={{ display: "flex", alignItems: "center", gap: 10, cursor: "pointer" }}
            onClick={() => setExpandedPanelId((id) => (id === panel.id ? null : panel.id))}
          >
            <div style={{ flex: 1 }}>
              <span style={{ fontWeight: 600, fontSize: "0.95rem" }}>{panel.name}</span>
              <span style={{ ...s.badge, marginLeft: 8 }}>{panel.type}</span>
              {panel.description && <p style={{ ...s.muted, marginTop: 2 }}>{panel.description}</p>}
            </div>
            <span style={{ ...s.muted, fontSize: "0.8rem" }}>{panel.member_count} members</span>
            <span style={s.chevron}>{expandedPanelId === panel.id ? "▲" : "▼"}</span>
          </div>

          {expandedPanelId === panel.id && (
            <PanelMembersPanel panel={panel} />
          )}
        </div>
      ))}
    </section>
  );
}

function PanelMembersPanel({ panel }: { panel: PanelPublic }) {
  const qc = useQueryClient();
  const [addSearch, setAddSearch] = useState("");
  const [addError, setAddError] = useState<string | null>(null);

  const { data: members = [], isLoading: membersLoading } = useQuery({
    queryKey: ["panel-members", panel.id],
    queryFn: () => panelsApi.getMembers(panel.id),
  });

  const { data: allPanelists = [] } = useQuery({
    queryKey: ["panelists", addSearch, false],
    queryFn: () => panelistsApi.list(addSearch || undefined),
    staleTime: 10_000,
  });

  const memberIds = new Set(members.map((m) => m.panelist_id));
  const candidates = allPanelists.filter((p) => !memberIds.has(p.id)).slice(0, 8);

  const addMutation = useMutation({
    mutationFn: (panelistId: string) => panelsApi.addMember(panel.id, panelistId),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["panel-members", panel.id] });
      qc.invalidateQueries({ queryKey: ["panels"] });
      setAddSearch("");
      setAddError(null);
    },
    onError: (err: unknown) => setAddError(err instanceof Error ? err.message : "Add failed."),
  });

  const removeMutation = useMutation({
    mutationFn: (membershipId: string) => panelsApi.removeMember(panel.id, membershipId),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["panel-members", panel.id] });
      qc.invalidateQueries({ queryKey: ["panels"] });
    },
  });

  return (
    <div style={s.membersPanel}>
      {/* Members list */}
      {membersLoading && <p style={s.muted}>{bi("loading")}</p>}
      {!membersLoading && members.length === 0 && <p style={s.muted}>No {bi("members")} yet.</p>}
      {members.map((m) => (
        <MemberRow key={m.membership_id} member={m} onRemove={() => removeMutation.mutate(m.membership_id)} />
      ))}

      {/* Add member */}
      <div style={{ marginTop: "0.75rem", borderTop: "1px solid #e5e7eb", paddingTop: "0.75rem" }}>
        <p style={{ ...s.muted, fontWeight: 600, marginBottom: 6 }}>{bi("add_members")}</p>
        <input
          value={addSearch}
          onChange={(e) => setAddSearch(e.target.value)}
          placeholder={zh("search")}
          style={{ ...s.input, width: "100%", marginBottom: 6 }}
        />
        {addError && <p style={s.error}>{addError}</p>}
        {candidates.length > 0 && (
          <div style={s.candidateList}>
            {candidates.map((p) => (
              <button
                key={p.id}
                onClick={() => addMutation.mutate(p.id)}
                disabled={addMutation.isPending}
                style={s.candidateRow}
              >
                <span style={{ fontWeight: 600, fontFamily: "monospace", fontSize: "0.8rem" }}>{p.external_id}</span>
                <span style={{ flex: 1, fontSize: "0.85rem", color: "#374151" }}>{p.display_name ?? "—"}</span>
                <span style={{ fontSize: "0.8rem", color: "#9ca3af" }}>{p.email ?? ""}</span>
                <span style={{ color: "#2563eb", fontSize: "0.8rem", flexShrink: 0 }}>+ Add</span>
              </button>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}

function MemberRow({ member, onRemove }: { member: MemberPublic; onRemove: () => void }) {
  return (
    <div style={{ display: "flex", alignItems: "center", gap: 8, padding: "0.35rem 0", borderBottom: "1px solid #f3f4f6" }}>
      <span style={{ fontFamily: "monospace", fontSize: "0.8rem", color: "#374151", minWidth: 100 }}>{member.external_id ?? "—"}</span>
      <span style={{ flex: 1, fontSize: "0.85rem" }}>{member.display_name ?? "—"}</span>
      <span style={{ fontSize: "0.8rem", color: "#9ca3af", minWidth: 140 }}>{member.email ?? ""}</span>
      <span style={{ ...s.badge }}>{member.status}</span>
      <button onClick={onRemove} style={s.btnRemove}>×</button>
    </div>
  );
}

// ── Import tab ────────────────────────────────────────────────────────────────

function ImportTab() {
  const qc = useQueryClient();
  const fileRef = useRef<HTMLInputElement>(null);
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [uploadError, setUploadError] = useState<string | null>(null);

  const { data: jobs = [], isLoading } = useQuery({
    queryKey: ["panelist-imports"],
    queryFn: panelistsApi.listImports,
    refetchInterval: (query) => {
      const data = query.state.data as ImportJobPublic[] | undefined;
      return data?.some((j) => j.status === "queued" || j.status === "running") ? 2000 : false;
    },
  });

  const uploadMutation = useMutation({
    mutationFn: (file: File) => panelistsApi.uploadCsv(file),
    onSuccess: () => {
      setSelectedFile(null);
      setUploadError(null);
      if (fileRef.current) fileRef.current.value = "";
      qc.invalidateQueries({ queryKey: ["panelist-imports"] });
      qc.invalidateQueries({ queryKey: ["panelists"] });
    },
    onError: (err: unknown) => setUploadError(err instanceof Error ? err.message : "Upload failed."),
  });

  return (
    <section style={s.card}>
      <h2 style={s.cardTitle}>{bi("import")} via CSV</h2>
      <p style={s.muted}>
        Required column: <code style={s.code}>external_id</code>. Optional:{" "}
        <code style={s.code}>display_name</code>, <code style={s.code}>email</code>, <code style={s.code}>phone</code>.
        Additional columns → demographics. Existing panelists (matched by external_id) will be updated.
      </p>
      <div style={{ display: "flex", alignItems: "center", gap: "0.75rem", marginTop: "1rem", flexWrap: "wrap" as const }}>
        <input ref={fileRef} type="file" accept=".csv,text/csv" onChange={(e) => { setSelectedFile(e.target.files?.[0] ?? null); setUploadError(null); }} />
        <button
          onClick={() => selectedFile && uploadMutation.mutate(selectedFile)}
          disabled={!selectedFile || uploadMutation.isPending}
          style={{ ...s.btnPrimary, opacity: !selectedFile || uploadMutation.isPending ? 0.5 : 1 }}
        >
          {uploadMutation.isPending ? bi("submitting") : bi("import")}
        </button>
      </div>
      {uploadError && <p style={s.error}>{uploadError}</p>}

      <h2 style={{ ...s.cardTitle, marginTop: "1.5rem" }}>Recent {bi("import")}s</h2>
      {isLoading && <p style={s.muted}>{bi("loading")}</p>}
      {!isLoading && jobs.length === 0 && <p style={s.muted}>No {bi("import")}s yet.</p>}
      {jobs.map((job) => <ImportJobRow key={job.id} job={job} />)}
    </section>
  );
}

function ImportJobRow({ job }: { job: ImportJobPublic }) {
  const [showErrors, setShowErrors] = useState(false);
  const isDone = job.status === "completed" || job.status === "failed";
  const statusColor: Record<string, string> = { queued: "#6b7280", running: "#2563eb", completed: "#16a34a", failed: "#dc2626" };

  return (
    <div style={{ borderTop: "1px solid #f3f4f6", padding: "0.75rem 0" }}>
      <div style={{ display: "flex", alignItems: "center", gap: "0.75rem", flexWrap: "wrap" as const }}>
        <span style={{ fontSize: "0.7rem", fontWeight: 700, letterSpacing: "0.06em", color: statusColor[job.status] ?? "#374151" }}>
          {job.status.toUpperCase()}
        </span>
        <span style={{ fontSize: "0.8rem", color: "#9ca3af" }}>{new Date(job.created_at).toLocaleString()}</span>
        {isDone && (
          <span style={{ fontSize: "0.875rem", color: "#374151" }}>
            {job.imported_rows} imported{job.failed_rows > 0 && <span style={{ color: "#dc2626" }}> · {job.failed_rows} failed</span>}
            {job.total_rows > 0 && <span style={{ color: "#9ca3af" }}> / {job.total_rows} total</span>}
          </span>
        )}
      </div>
      {job.errors.length > 0 && (
        <>
          <button onClick={() => setShowErrors((v) => !v)} style={{ background: "none", border: "none", padding: 0, fontSize: "0.8rem", color: "#dc2626", cursor: "pointer", textDecoration: "underline" }}>
            {showErrors ? "Hide" : "Show"} {job.errors.length} error{job.errors.length !== 1 ? "s" : ""}
          </button>
          {showErrors && (
            <table style={{ width: "100%", borderCollapse: "collapse" as const, fontSize: "0.78rem", marginTop: 6 }}>
              <thead><tr>
                {["Row", "Field", "Message"].map((h) => <th key={h} style={{ padding: "3px 6px", background: "#f9fafb", textAlign: "left" as const, borderBottom: "1px solid #e5e7eb" }}>{h}</th>)}
              </tr></thead>
              <tbody>
                {job.errors.map((err, i) => (
                  <tr key={i}>
                    <td style={{ padding: "3px 6px" }}>{err.row}</td>
                    <td style={{ padding: "3px 6px" }}>{err.field ?? "—"}</td>
                    <td style={{ padding: "3px 6px", color: "#dc2626" }}>{err.message}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </>
      )}
    </div>
  );
}

// ── Styles ────────────────────────────────────────────────────────────────────

const s = {
  tabs: {
    display: "flex", gap: 4, background: mac.color.controlFill,
    borderRadius: mac.radius.control + 2, padding: 3, marginBottom: "1.25rem", width: "fit-content",
  },
  tabBtn: { padding: "0.4rem 1rem", border: "none", borderRadius: mac.radius.control, background: "transparent", fontSize: "0.85rem", fontWeight: 500, color: mac.color.secondaryLabel, cursor: "pointer" },
  tabActive: { color: mac.color.label, background: mac.color.windowBg, fontWeight: 600, boxShadow: mac.shadow.card },
  card: { background: mac.color.windowBg, border: `1px solid ${mac.color.hairline}`, borderRadius: mac.radius.card, padding: "1.25rem 1.5rem", boxShadow: mac.shadow.card },
  cardTitle: { margin: "0 0 0.75rem", fontSize: "0.82rem", fontWeight: 700, textTransform: "uppercase" as const, letterSpacing: "0.05em", color: mac.color.tertiaryLabel },
  toolbar: { display: "flex", alignItems: "center", gap: "0.75rem", marginBottom: "0.75rem", flexWrap: "wrap" as const },
  input: { padding: "0.45rem 0.75rem", border: `1px solid ${mac.color.controlBorder}`, borderRadius: mac.radius.control, fontSize: "0.875rem", fontFamily: "inherit", outline: "none" },
  label: { display: "flex", flexDirection: "column" as const, gap: "0.3rem", fontSize: "0.875rem", fontWeight: 500, color: mac.color.label },
  checkLabel: { display: "flex", alignItems: "center", gap: "0.4rem", fontSize: "0.875rem", color: mac.color.label, cursor: "pointer" },
  optional: { fontWeight: 400, color: mac.color.tertiaryLabel },
  row: { display: "flex", alignItems: "center", gap: 10, padding: "0.55rem 0.5rem", borderBottom: `1px solid ${mac.color.hairline}`, borderRadius: 4 },
  extId: { fontFamily: mac.font.mono, fontSize: "0.8rem", color: mac.color.label, fontWeight: 600, minWidth: 110 },
  badge: { background: mac.color.controlFill, color: mac.color.label, padding: "0.15rem 0.5rem", borderRadius: mac.radius.pill, fontSize: "0.72rem", fontWeight: 600, whiteSpace: "nowrap" as const },
  chevron: { color: mac.color.tertiaryLabel, fontSize: "0.7rem", flexShrink: 0 },
  editPanel: { background: mac.color.accentSoft, border: "1px solid rgba(0,122,255,0.25)", borderRadius: mac.radius.control, padding: "1rem 1.25rem", margin: "0.25rem 0 0.5rem" },
  anonymizedBanner: { background: mac.color.orangeSoft, border: "1px solid rgba(255,149,0,0.35)", borderRadius: mac.radius.control, padding: "0.625rem 1rem", marginBottom: "0.75rem", fontSize: "0.875rem", color: "#9a5b00" },
  editGrid: { display: "grid", gridTemplateColumns: "1fr 1fr 1fr auto", gap: "0.75rem", alignItems: "start" },
  panelCard: { border: `1px solid ${mac.color.hairline}`, borderRadius: mac.radius.control + 1, padding: "0.875rem 1rem", marginBottom: "0.75rem" },
  membersPanel: { marginTop: "0.75rem", paddingTop: "0.75rem", borderTop: `1px solid ${mac.color.hairline}` },
  candidateList: { border: `1px solid ${mac.color.hairline}`, borderRadius: mac.radius.control, overflow: "hidden" },
  candidateRow: { display: "flex", alignItems: "center", gap: 10, width: "100%", padding: "0.45rem 0.75rem", background: "transparent", border: "none", borderBottom: `1px solid ${mac.color.hairline}`, cursor: "pointer", textAlign: "left" as const },
  createForm: { background: mac.color.controlFill, border: `1px solid ${mac.color.hairline}`, borderRadius: mac.radius.control + 1, padding: "1rem", marginBottom: "1rem", display: "flex", flexDirection: "column" as const, gap: "0.75rem", maxWidth: 560 },
  muted: { color: mac.color.tertiaryLabel, fontSize: "0.875rem", margin: "0.25rem 0" },
  error: { color: mac.color.red, fontSize: "0.875rem", margin: "0.25rem 0" },
  code: { background: mac.color.controlFill, border: `1px solid ${mac.color.hairline}`, borderRadius: 4, padding: "0.1rem 0.3rem", fontSize: "0.8rem", fontFamily: mac.font.mono },
  btnPrimary: { padding: "0.5rem 1.25rem", background: mac.color.accent, color: "#fff", border: "none", borderRadius: mac.radius.control, fontSize: "0.875rem", fontWeight: 600, cursor: "pointer", whiteSpace: "nowrap" as const },
  btnGhost: { padding: "0.45rem 0.75rem", background: "transparent", color: mac.color.label, border: `1px solid ${mac.color.controlBorder}`, borderRadius: mac.radius.control, fontSize: "0.875rem", cursor: "pointer" },
  btnRemove: { padding: "0.1rem 0.45rem", background: "transparent", color: mac.color.red, border: "1px solid rgba(255,59,48,0.4)", borderRadius: 4, fontSize: "0.875rem", cursor: "pointer", flexShrink: 0 },
  btnSm: { padding: "5px 12px", background: mac.color.accent, color: "#fff", border: "none", borderRadius: mac.radius.control, fontSize: "0.8rem", fontWeight: 600, cursor: "pointer", whiteSpace: "nowrap" as const },
  tagBar: { display: "flex", alignItems: "center", gap: 6, flexWrap: "wrap" as const, marginBottom: "0.75rem", padding: "6px 0" },
  tagBarLabel: { fontSize: "0.75rem", color: mac.color.tertiaryLabel, fontWeight: 600 },
  tagChip: { padding: "3px 10px", borderRadius: mac.radius.pill, border: `1px solid ${mac.color.controlBorder}`, background: mac.color.controlFill, color: mac.color.label, fontSize: "0.75rem", cursor: "pointer" },
  tagChipActive: { background: mac.color.accentSoft, color: mac.color.accent, borderColor: "rgba(0,122,255,0.4)" },
  tagPill: { display: "inline-block", background: mac.color.accentSoft, color: mac.color.accent, fontSize: "0.7rem", padding: "1px 6px", borderRadius: mac.radius.pill, marginRight: 3 },
} as const;
