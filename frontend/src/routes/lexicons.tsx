import { createRoute } from "@tanstack/react-router";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { authenticatedRoute } from "./_authenticated";
import {
  attributeImportTemplate,
  attributesApi,
  lexiconsApi,
  type AttributeImportResult,
  type AttributePublic,
  type LexiconCreate,
  type LexiconPublic,
} from "../api/lexicons";
import { bi } from "../lib/i18n";
import { AppShell } from "../components/AppShell";
import { mac } from "../styles/macos";

export const lexiconsRoute = createRoute({
  getParentRoute: () => authenticatedRoute,
  path: "/lexicons",
  component: LexiconsPage,
});

type Tab = "lexicons" | "attributes";

function LexiconsPage() {
  const [tab, setTab] = useState<Tab>("lexicons");

  return (
    <AppShell active="lexicons" title={bi("nav_lexicons")}>
      <div style={s.tabs}>
        {(["lexicons", "attributes"] as Tab[]).map((t) => (
          <button
            key={t}
            onClick={() => setTab(t)}
            style={{ ...s.tabBtn, ...(tab === t ? s.tabActive : {}) }}
          >
            {t === "lexicons" ? bi("lexicons") : bi("attributes")}
          </button>
        ))}
      </div>

      {tab === "lexicons" && <LexiconsTab />}
      {tab === "attributes" && <AttributesTab />}
    </AppShell>
  );
}

// ── Lexicons tab ──────────────────────────────────────────────────────────────

function LexiconsTab() {
  const qc = useQueryClient();
  const [q, setQ] = useState("");
  const [showCreate, setShowCreate] = useState(false);
  const [expandedId, setExpandedId] = useState<string | null>(null);

  const { data: lexicons = [], isLoading } = useQuery({
    queryKey: ["lexicons", q],
    queryFn: () => lexiconsApi.list(q ? { q } : undefined),
    staleTime: 10_000,
  });

  const createMutation = useMutation({
    mutationFn: (data: LexiconCreate) => lexiconsApi.create(data),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["lexicons"] });
      setShowCreate(false);
    },
  });

  const deleteMutation = useMutation({
    mutationFn: (id: string) => lexiconsApi.delete(id),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["lexicons"] });
      setExpandedId(null);
    },
  });

  const publishMutation = useMutation({
    mutationFn: (id: string) => lexiconsApi.publish(id),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["lexicons"] }),
  });

  const cloneMutation = useMutation({
    mutationFn: (id: string) => lexiconsApi.clone(id),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["lexicons"] }),
  });

  return (
    <section style={s.card}>
      <div style={s.toolbar}>
        <input
          value={q}
          onChange={(e) => setQ(e.target.value)}
          placeholder="Search lexicons…"
          style={{ ...s.input, minWidth: 220 }}
        />
        <button onClick={() => setShowCreate((v) => !v)} style={s.btnPrimary}>
          + New {bi("lexicons")}
        </button>
      </div>

      {showCreate && (
        <CreateLexiconForm
          onSubmit={(data) => createMutation.mutate(data)}
          onCancel={() => setShowCreate(false)}
          isPending={createMutation.isPending}
        />
      )}

      {isLoading && <p style={s.muted}>{bi("loading")}</p>}
      {!isLoading && lexicons.length === 0 && <p style={s.muted}>No {bi("lexicons")} yet.</p>}

      {lexicons.map((lex) => (
        <div key={lex.id} style={s.lexCard}>
          <div
            style={{ display: "flex", alignItems: "center", gap: 10, cursor: "pointer" }}
            onClick={() => setExpandedId((id) => (id === lex.id ? null : lex.id))}
          >
            <div style={{ flex: 1 }}>
              <span style={{ fontWeight: 600 }}>{lex.name}</span>
              {lex.domain && <span style={{ ...s.badge, marginLeft: 8 }}>{lex.domain}</span>}
              {lex.is_published && <span style={{ ...s.badge, ...s.publishedBadge, marginLeft: 6 }}>已發布 (Published)</span>}
              <span style={{ ...s.muted, marginLeft: 10 }}>{lex.attribute_count} attrs</span>
            </div>
            <div style={{ display: "flex", gap: 6 }} onClick={(e) => e.stopPropagation()}>
              {!lex.is_published && (
                <button
                  onClick={() => publishMutation.mutate(lex.id)}
                  disabled={publishMutation.isPending}
                  style={s.btnGhost}
                >
                  發布 (Publish)
                </button>
              )}
              <button
                onClick={() => cloneMutation.mutate(lex.id)}
                disabled={cloneMutation.isPending}
                style={s.btnGhost}
              >
                {bi("clone")}
              </button>
              <button
                onClick={() => { if (confirm(`Delete "${lex.name}"?`)) deleteMutation.mutate(lex.id); }}
                style={s.btnRemove}
              >
                ✕
              </button>
            </div>
            <span style={s.chevron}>{expandedId === lex.id ? "▲" : "▼"}</span>
          </div>

          {expandedId === lex.id && <LexiconDetailPanel lexicon={lex} />}
        </div>
      ))}
    </section>
  );
}

function CreateLexiconForm({
  onSubmit,
  onCancel,
  isPending,
}: {
  onSubmit: (data: LexiconCreate) => void;
  onCancel: () => void;
  isPending: boolean;
}) {
  const [name, setName] = useState("");
  const [domain, setDomain] = useState("");
  const [description, setDescription] = useState("");

  function handleSubmit() {
    if (!name.trim()) return;
    onSubmit({ name: name.trim(), domain: domain.trim() || undefined, description: description.trim() || undefined });
  }

  return (
    <div style={s.createForm}>
      <div style={s.formGrid}>
        <label style={s.label}>
          Name *
          <input value={name} onChange={(e) => setName(e.target.value)} style={s.input} placeholder="e.g. Dairy Aroma Panel" />
        </label>
        <label style={s.label}>
          Domain
          <input value={domain} onChange={(e) => setDomain(e.target.value)} style={s.input} placeholder="e.g. dairy, coffee, wine" />
        </label>
      </div>
      <label style={s.label}>
        Description
        <input value={description} onChange={(e) => setDescription(e.target.value)} style={s.input} placeholder="Optional description" />
      </label>
      <div style={{ display: "flex", gap: 8 }}>
        <button onClick={handleSubmit} disabled={!name.trim() || isPending} style={{ ...s.btnPrimary, opacity: !name.trim() || isPending ? 0.5 : 1 }}>
          {isPending ? bi("submitting") : bi("create")}
        </button>
        <button onClick={onCancel} style={s.btnGhost}>{bi("cancel")}</button>
      </div>
    </div>
  );
}

function LexiconDetailPanel({ lexicon }: { lexicon: LexiconPublic }) {
  const qc = useQueryClient();
  const [attrSearch, setAttrSearch] = useState("");
  const [editName, setEditName] = useState(lexicon.name);
  const [editing, setEditing] = useState(false);

  const { data: detail } = useQuery({
    queryKey: ["lexicon", lexicon.id],
    queryFn: () => lexiconsApi.get(lexicon.id),
    staleTime: 5_000,
  });

  const { data: allAttrs = [] } = useQuery({
    queryKey: ["attributes", attrSearch],
    queryFn: () => attributesApi.list(attrSearch ? { q: attrSearch } : undefined),
    staleTime: 10_000,
    enabled: attrSearch.length > 0,
  });

  const patchMutation = useMutation({
    mutationFn: (name: string) => lexiconsApi.patch(lexicon.id, { name }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["lexicons"] });
      qc.invalidateQueries({ queryKey: ["lexicon", lexicon.id] });
      setEditing(false);
    },
  });

  const addAttrMutation = useMutation({
    mutationFn: (attrId: string) => lexiconsApi.addAttribute(lexicon.id, attrId),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["lexicon", lexicon.id] });
      qc.invalidateQueries({ queryKey: ["lexicons"] });
      setAttrSearch("");
    },
  });

  const removeAttrMutation = useMutation({
    mutationFn: (attrId: string) => lexiconsApi.removeAttribute(lexicon.id, attrId),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["lexicon", lexicon.id] });
      qc.invalidateQueries({ queryKey: ["lexicons"] });
    },
  });

  const currentIds = new Set(detail?.attributes.map((a) => a.id) ?? []);
  const candidates = allAttrs.filter((a) => !currentIds.has(a.id)).slice(0, 8);

  return (
    <div style={s.detailPanel}>
      {/* Rename */}
      <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: "0.75rem" }}>
        {editing ? (
          <>
            <input value={editName} onChange={(e) => setEditName(e.target.value)} style={{ ...s.input, flex: 1 }} />
            <button onClick={() => patchMutation.mutate(editName)} disabled={patchMutation.isPending} style={s.btnPrimary}>{bi("save")}</button>
            <button onClick={() => setEditing(false)} style={s.btnGhost}>{bi("cancel")}</button>
          </>
        ) : (
          <button onClick={() => setEditing(true)} style={{ ...s.btnGhost, fontSize: "0.8rem" }}>{bi("edit")}</button>
        )}
      </div>

      {/* Current attributes */}
      <p style={{ ...s.cardTitle, marginBottom: "0.5rem" }}>Attributes in this lexicon</p>
      {!detail && <p style={s.muted}>{bi("loading")}</p>}
      {detail && detail.attributes.length === 0 && <p style={s.muted}>No attributes yet. Search below to add.</p>}
      {detail?.attributes.map((attr) => (
        <AttributeRow
          key={attr.id}
          attr={attr}
          onRemove={() => removeAttrMutation.mutate(attr.id)}
        />
      ))}

      {/* Add attribute search */}
      <div style={{ marginTop: "0.75rem", borderTop: "1px solid #e5e7eb", paddingTop: "0.75rem" }}>
        <p style={{ ...s.muted, fontWeight: 600, marginBottom: 6 }}>{bi("add")} {bi("attributes")}</p>
        <input
          value={attrSearch}
          onChange={(e) => setAttrSearch(e.target.value)}
          placeholder="Search by term…"
          style={{ ...s.input, width: "100%", marginBottom: 6 }}
        />
        {attrSearch.length > 0 && candidates.length === 0 && (
          <p style={s.muted}>No matching attributes found.</p>
        )}
        {candidates.length > 0 && (
          <div style={s.candidateList}>
            {candidates.map((attr) => (
              <button
                key={attr.id}
                onClick={() => addAttrMutation.mutate(attr.id)}
                style={s.candidateRow}
              >
                <span style={{ fontWeight: 600, fontSize: "0.875rem" }}>{attr.term}</span>
                {attr.modality && <span style={s.badge}>{attr.modality}</span>}
                {attr.definition && <span style={{ ...s.muted, flex: 1, textAlign: "left" as const }}>{attr.definition.slice(0, 60)}</span>}
              </button>
            ))}
          </div>
        )}
      </div>

      <ImportAttributesPanel lexiconId={lexicon.id} />
    </div>
  );
}

function ImportAttributesPanel({ lexiconId }: { lexiconId: string }) {
  const qc = useQueryClient();
  const [file, setFile] = useState<File | null>(null);
  const [result, setResult] = useState<AttributeImportResult | null>(null);
  const [showErrors, setShowErrors] = useState(false);

  const importMutation = useMutation({
    mutationFn: () => lexiconsApi.importAttributes(lexiconId, file!),
    onSuccess: (res) => {
      setResult(res);
      setFile(null);
      qc.invalidateQueries({ queryKey: ["lexicon", lexiconId] });
      qc.invalidateQueries({ queryKey: ["lexicons"] });
      qc.invalidateQueries({ queryKey: ["attributes"] });
    },
  });

  return (
    <div style={{ marginTop: "0.75rem", borderTop: "1px solid #e5e7eb", paddingTop: "0.75rem" }}>
      <p style={{ ...s.muted, fontWeight: 600, marginBottom: 6 }}>{bi("import_from_excel")}</p>
      <p style={{ ...s.muted, marginBottom: 6 }}>
        {bi("import_excel_help")}
        {" "}
        <button onClick={() => attributeImportTemplate.download()} style={{ ...s.btnGhost, padding: "0.1rem 0.4rem", fontSize: "0.75rem" }}>
          {bi("download_template")}
        </button>
      </p>
      <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
        <input
          type="file"
          accept=".xlsx,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
          onChange={(e) => { setFile(e.target.files?.[0] ?? null); setResult(null); }}
          style={{ fontSize: "0.8rem" }}
        />
        <button
          onClick={() => importMutation.mutate()}
          disabled={!file || importMutation.isPending}
          style={{ ...s.btnPrimary, opacity: !file || importMutation.isPending ? 0.5 : 1 }}
        >
          {importMutation.isPending ? bi("submitting") : bi("import")}
        </button>
      </div>
      {importMutation.isError && (
        <p style={{ color: mac.color.red, fontSize: "0.8rem", marginTop: 6 }}>
          {(importMutation.error as Error).message}
        </p>
      )}
      {result && (
        <div style={{ marginTop: 8, fontSize: "0.8rem" }}>
          <span style={{ ...s.badge, ...s.publishedBadge, marginRight: 6 }}>
            {result.imported_rows} / {result.total_rows} {bi("imported")}
          </span>
          {result.failed_rows > 0 && (
            <button onClick={() => setShowErrors((v) => !v)} style={{ ...s.btnGhost, padding: "0.1rem 0.4rem", fontSize: "0.75rem" }}>
              {result.failed_rows} {bi("failed")} {showErrors ? "▲" : "▼"}
            </button>
          )}
          {showErrors && (
            <table style={{ width: "100%", borderCollapse: "collapse" as const, fontSize: "0.78rem", marginTop: 6 }}>
              <thead><tr>
                {["Row", "Field", "Message"].map((h) => (
                  <th key={h} style={{ padding: "3px 6px", background: mac.color.controlFill, textAlign: "left" as const, borderBottom: `1px solid ${mac.color.hairline}` }}>{h}</th>
                ))}
              </tr></thead>
              <tbody>
                {result.errors.map((e, i) => (
                  <tr key={i}>
                    <td style={{ padding: "3px 6px" }}>{e.row}</td>
                    <td style={{ padding: "3px 6px" }}>{e.field ?? "—"}</td>
                    <td style={{ padding: "3px 6px", color: mac.color.red }}>{e.message}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      )}
    </div>
  );
}

function AttributeRow({ attr, onRemove }: { attr: AttributePublic; onRemove: () => void }) {
  return (
    <div style={s.attrRow}>
      <span style={{ fontWeight: 600, fontSize: "0.875rem", minWidth: 140 }}>{attr.term}</span>
      {attr.modality && <span style={s.badge}>{attr.modality}</span>}
      {attr.definition && <span style={{ ...s.muted, flex: 1 }}>{attr.definition.slice(0, 80)}</span>}
      <button onClick={onRemove} style={s.btnRemove}>✕</button>
    </div>
  );
}

// ── Attributes tab ────────────────────────────────────────────────────────────

const MODALITIES = ["aroma", "taste", "texture", "appearance", "mouthfeel", "aftertaste", "overall"];

function AttributesTab() {
  const qc = useQueryClient();
  const [q, setQ] = useState("");
  const [modality, setModality] = useState("");
  const [showCreate, setShowCreate] = useState(false);
  const [editingId, setEditingId] = useState<string | null>(null);

  const { data: attrs = [], isLoading } = useQuery({
    queryKey: ["attributes", q, modality],
    queryFn: () => attributesApi.list({ q: q || undefined, modality: modality || undefined }),
    staleTime: 10_000,
  });

  const createMutation = useMutation({
    mutationFn: (data: { term: string; modality?: string; definition?: string }) =>
      attributesApi.create(data),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["attributes"] });
      setShowCreate(false);
    },
  });

  const deleteMutation = useMutation({
    mutationFn: (id: string) => attributesApi.delete(id),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["attributes"] }),
  });

  return (
    <section style={s.card}>
      <div style={s.toolbar}>
        <input
          value={q}
          onChange={(e) => setQ(e.target.value)}
          placeholder="Search attributes…"
          style={{ ...s.input, minWidth: 200 }}
        />
        <select value={modality} onChange={(e) => setModality(e.target.value)} style={s.input}>
          <option value="">All modalities</option>
          {MODALITIES.map((m) => <option key={m} value={m}>{m}</option>)}
        </select>
        <button onClick={() => setShowCreate((v) => !v)} style={s.btnPrimary}>
          + New {bi("attributes")}
        </button>
      </div>

      {showCreate && (
        <CreateAttributeForm
          onSubmit={(data) => createMutation.mutate(data)}
          onCancel={() => setShowCreate(false)}
          isPending={createMutation.isPending}
        />
      )}

      {isLoading && <p style={s.muted}>{bi("loading")}</p>}
      {!isLoading && attrs.length === 0 && <p style={s.muted}>No {bi("attributes")} found.</p>}

      {attrs.map((attr) => (
        <div key={attr.id}>
          <div style={s.attrRow}>
            <span
              style={{ fontWeight: 600, fontSize: "0.875rem", minWidth: 140, cursor: "pointer" }}
              onClick={() => setEditingId((id) => (id === attr.id ? null : attr.id))}
            >
              {attr.term}
            </span>
            {attr.modality && <span style={s.badge}>{attr.modality}</span>}
            {attr.definition && <span style={{ ...s.muted, flex: 1 }}>{attr.definition.slice(0, 100)}</span>}
            <button onClick={() => setEditingId((id) => (id === attr.id ? null : attr.id))} style={s.btnGhost}>
              {bi("edit")}
            </button>
            <button
              onClick={() => { if (confirm(`Delete "${attr.term}"?`)) deleteMutation.mutate(attr.id); }}
              style={s.btnRemove}
            >
              ✕
            </button>
          </div>
          {editingId === attr.id && (
            <EditAttributeForm
              attr={attr}
              onDone={() => {
                qc.invalidateQueries({ queryKey: ["attributes"] });
                setEditingId(null);
              }}
            />
          )}
        </div>
      ))}
    </section>
  );
}

function CreateAttributeForm({
  onSubmit,
  onCancel,
  isPending,
}: {
  onSubmit: (data: { term: string; modality?: string; definition?: string }) => void;
  onCancel: () => void;
  isPending: boolean;
}) {
  const [term, setTerm] = useState("");
  const [modality, setModality] = useState("");
  const [definition, setDefinition] = useState("");

  return (
    <div style={s.createForm}>
      <div style={s.formGrid}>
        <label style={s.label}>
          Term *
          <input value={term} onChange={(e) => setTerm(e.target.value)} style={s.input} placeholder="e.g. vanilla" />
        </label>
        <label style={s.label}>
          Modality
          <select value={modality} onChange={(e) => setModality(e.target.value)} style={s.input}>
            <option value="">—</option>
            {MODALITIES.map((m) => <option key={m} value={m}>{m}</option>)}
          </select>
        </label>
      </div>
      <label style={s.label}>
        Definition
        <input value={definition} onChange={(e) => setDefinition(e.target.value)} style={s.input} placeholder="Optional short definition" />
      </label>
      <div style={{ display: "flex", gap: 8 }}>
        <button
          onClick={() => onSubmit({ term: term.trim(), modality: modality || undefined, definition: definition.trim() || undefined })}
          disabled={!term.trim() || isPending}
          style={{ ...s.btnPrimary, opacity: !term.trim() || isPending ? 0.5 : 1 }}
        >
          {isPending ? bi("submitting") : bi("create")}
        </button>
        <button onClick={onCancel} style={s.btnGhost}>{bi("cancel")}</button>
      </div>
    </div>
  );
}

function EditAttributeForm({ attr, onDone }: { attr: AttributePublic; onDone: () => void }) {
  const [term, setTerm] = useState(attr.term);
  const [modality, setModality] = useState(attr.modality ?? "");
  const [definition, setDefinition] = useState(attr.definition ?? "");

  const patchMutation = useMutation({
    mutationFn: () =>
      attributesApi.patch(attr.id, {
        term: term.trim(),
        modality: modality || undefined,
        definition: definition.trim() || undefined,
      }),
    onSuccess: onDone,
  });

  return (
    <div style={{ ...s.createForm, marginLeft: "2rem", marginBottom: "0.5rem" }}>
      <div style={s.formGrid}>
        <label style={s.label}>
          Term
          <input value={term} onChange={(e) => setTerm(e.target.value)} style={s.input} />
        </label>
        <label style={s.label}>
          Modality
          <select value={modality} onChange={(e) => setModality(e.target.value)} style={s.input}>
            <option value="">—</option>
            {MODALITIES.map((m) => <option key={m} value={m}>{m}</option>)}
          </select>
        </label>
      </div>
      <label style={s.label}>
        Definition
        <input value={definition} onChange={(e) => setDefinition(e.target.value)} style={s.input} />
      </label>
      <div style={{ display: "flex", gap: 8 }}>
        <button onClick={() => patchMutation.mutate()} disabled={patchMutation.isPending} style={s.btnPrimary}>
          {patchMutation.isPending ? bi("saving") : bi("save")}
        </button>
        <button onClick={onDone} style={s.btnGhost}>{bi("cancel")}</button>
      </div>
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
  cardTitle: { margin: "0 0 0.5rem", fontSize: "0.8rem", fontWeight: 700, textTransform: "uppercase" as const, letterSpacing: "0.05em", color: mac.color.tertiaryLabel },
  toolbar: { display: "flex", alignItems: "center", gap: "0.75rem", marginBottom: "0.75rem", flexWrap: "wrap" as const },
  input: { padding: "0.45rem 0.75rem", border: `1px solid ${mac.color.controlBorder}`, borderRadius: mac.radius.control, fontSize: "0.875rem", fontFamily: "inherit", outline: "none" },
  label: { display: "flex", flexDirection: "column" as const, gap: "0.3rem", fontSize: "0.875rem", fontWeight: 500, color: mac.color.label },
  badge: { background: mac.color.controlFill, color: mac.color.label, padding: "0.15rem 0.5rem", borderRadius: mac.radius.pill, fontSize: "0.72rem", fontWeight: 600, whiteSpace: "nowrap" as const },
  publishedBadge: { background: mac.color.greenSoft, color: "#067a3a" },
  lexCard: { border: `1px solid ${mac.color.hairline}`, borderRadius: mac.radius.control + 1, padding: "0.875rem 1rem", marginBottom: "0.75rem" },
  detailPanel: { marginTop: "0.75rem", paddingTop: "0.75rem", borderTop: `1px solid ${mac.color.hairline}` },
  attrRow: { display: "flex", alignItems: "center", gap: 8, padding: "0.45rem 0.25rem", borderBottom: `1px solid ${mac.color.hairline}` },
  candidateList: { border: `1px solid ${mac.color.hairline}`, borderRadius: mac.radius.control, overflow: "hidden" },
  candidateRow: { display: "flex", alignItems: "center", gap: 10, width: "100%", padding: "0.45rem 0.75rem", background: "transparent", border: "none", borderBottom: `1px solid ${mac.color.hairline}`, cursor: "pointer", textAlign: "left" as const },
  createForm: { background: mac.color.controlFill, border: `1px solid ${mac.color.hairline}`, borderRadius: mac.radius.control + 1, padding: "1rem", marginBottom: "1rem", display: "flex", flexDirection: "column" as const, gap: "0.75rem" },
  formGrid: { display: "grid", gridTemplateColumns: "1fr 1fr", gap: "0.75rem" },
  chevron: { color: mac.color.tertiaryLabel, fontSize: "0.7rem", flexShrink: 0 },
  muted: { color: mac.color.tertiaryLabel, fontSize: "0.875rem", margin: "0.15rem 0" },
  btnPrimary: { padding: "0.5rem 1.25rem", background: mac.color.accent, color: "#fff", border: "none", borderRadius: mac.radius.control, fontSize: "0.875rem", fontWeight: 600, cursor: "pointer", whiteSpace: "nowrap" as const },
  btnGhost: { padding: "0.45rem 0.75rem", background: "transparent", color: mac.color.label, border: `1px solid ${mac.color.controlBorder}`, borderRadius: mac.radius.control, fontSize: "0.875rem", cursor: "pointer" },
  btnRemove: { padding: "0.1rem 0.45rem", background: "transparent", color: mac.color.red, border: "1px solid rgba(255,59,48,0.4)", borderRadius: 4, fontSize: "0.875rem", cursor: "pointer", flexShrink: 0 },
} as const;
