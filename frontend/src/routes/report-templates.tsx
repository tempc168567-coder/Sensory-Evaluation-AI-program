import { createRoute, Link } from "@tanstack/react-router";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { authenticatedRoute } from "./_authenticated";
import {
  reportTemplatesApi,
  type ReportTemplatePublic,
} from "../api/editor";
import { bi, zh } from "../lib/i18n";

export const reportTemplatesRoute = createRoute({
  getParentRoute: () => authenticatedRoute,
  path: "/report-templates",
  component: ReportTemplatesPage,
});

// ── Page ──────────────────────────────────────────────────────────────────────

function ReportTemplatesPage() {
  const qc = useQueryClient();
  const [showForm, setShowForm] = useState(false);
  const [editing, setEditing] = useState<ReportTemplatePublic | null>(null);

  const { data: templates = [], isLoading } = useQuery({
    queryKey: ["report-templates"],
    queryFn: reportTemplatesApi.list,
  });

  const deleteMutation = useMutation({
    mutationFn: (id: string) => reportTemplatesApi.delete(id),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["report-templates"] }),
  });

  const setDefaultMutation = useMutation({
    mutationFn: (id: string) => reportTemplatesApi.update(id, { is_default: true }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["report-templates"] }),
  });

  return (
    <div style={s.page}>
      <header style={s.nav}>
        <div style={s.navBrand}>{bi("app_name")}</div>
        <nav style={s.navLinks}>
          <Link to="/dashboard" style={s.navLink}>{bi("nav_dashboard")}</Link>
          <Link to="/studies" style={s.navLink}>{bi("nav_studies")}</Link>
          <Link to="/panelists" style={s.navLink}>{bi("nav_panelists")}</Link>
          <span style={s.navActive}>{bi("nav_templates")}</span>
        </nav>
      </header>

      <main style={s.main}>
        <div style={s.pageHeader}>
          <div>
            <h1 style={s.h1}>{bi("report_templates")}</h1>
            <p style={s.subtitle}>
              Customize PDF exports with org-level CSS overrides and header branding.
              The <strong>default</strong> template is automatically applied to all exports.
            </p>
          </div>
          <button onClick={() => { setEditing(null); setShowForm(true); }} style={s.btnPrimary}>
            + New {bi("template")}
          </button>
        </div>

        {isLoading ? (
          <p style={s.muted}>{bi("loading")}</p>
        ) : templates.length === 0 ? (
          <div style={s.emptyState}>
            <p>No templates yet. Create one to override the default PDF styling.</p>
          </div>
        ) : (
          <div style={s.grid}>
            {templates.map((t) => (
              <TemplateCard
                key={t.id}
                template={t}
                onEdit={() => { setEditing(t); setShowForm(true); }}
                onDelete={() => {
                  if (confirm(`Delete template "${t.name}"?`)) {
                    deleteMutation.mutate(t.id);
                  }
                }}
                onSetDefault={() => setDefaultMutation.mutate(t.id)}
              />
            ))}
          </div>
        )}
      </main>

      {showForm && (
        <TemplateFormModal
          initial={editing}
          onClose={() => { setShowForm(false); setEditing(null); }}
          onSaved={() => {
            setShowForm(false);
            setEditing(null);
            qc.invalidateQueries({ queryKey: ["report-templates"] });
          }}
        />
      )}
    </div>
  );
}

// ── Template Card ─────────────────────────────────────────────────────────────

function TemplateCard({
  template,
  onEdit,
  onDelete,
  onSetDefault,
}: {
  template: ReportTemplatePublic;
  onEdit: () => void;
  onDelete: () => void;
  onSetDefault: () => void;
}) {
  const hasCss = !!template.css_override?.trim();
  const hasHeader = !!template.header_html?.trim();

  return (
    <div style={{ ...s.card, ...(template.is_default ? s.cardDefault : {}) }}>
      <div style={s.cardHeader}>
        <div style={s.cardTitle}>
          {template.name}
          {template.is_default && <span style={s.badge}>Default</span>}
        </div>
        <div style={s.cardActions}>
          {!template.is_default && (
            <button onClick={onSetDefault} style={s.btnGhost} title={zh("set_as_default")}>
              ☆ {bi("set_as_default")}
            </button>
          )}
          <button onClick={onEdit} style={s.btnGhost}>{bi("edit")}</button>
          <button onClick={onDelete} style={s.btnDanger}>{bi("delete")}</button>
        </div>
      </div>
      <div style={s.cardMeta}>
        <span style={hasCss ? s.tagActive : s.tagInactive}>CSS override {hasCss ? "✓" : "—"}</span>
        <span style={hasHeader ? s.tagActive : s.tagInactive}>Header HTML {hasHeader ? "✓" : "—"}</span>
        <span style={s.tagInactive}>
          Created {new Date(template.created_at).toLocaleDateString()}
        </span>
      </div>
      {hasCss && (
        <pre style={s.cssPreview}>{(template.css_override ?? "").slice(0, 200)}{(template.css_override ?? "").length > 200 ? "…" : ""}</pre>
      )}
    </div>
  );
}

// ── Form Modal ────────────────────────────────────────────────────────────────

function TemplateFormModal({
  initial,
  onClose,
  onSaved,
}: {
  initial: ReportTemplatePublic | null;
  onClose: () => void;
  onSaved: () => void;
}) {
  const [name, setName] = useState(initial?.name ?? "");
  const [cssOverride, setCssOverride] = useState(initial?.css_override ?? "");
  const [headerHtml, setHeaderHtml] = useState(initial?.header_html ?? "");
  const [isDefault, setIsDefault] = useState(initial?.is_default ?? false);
  const [error, setError] = useState("");

  const createMutation = useMutation({
    mutationFn: () =>
      reportTemplatesApi.create({
        name: name.trim(),
        css_override: cssOverride.trim() || null,
        header_html: headerHtml.trim() || null,
        is_default: isDefault,
      }),
    onSuccess: onSaved,
    onError: (e: Error) => setError(e.message),
  });

  const updateMutation = useMutation({
    mutationFn: () =>
      reportTemplatesApi.update(initial!.id, {
        name: name.trim(),
        css_override: cssOverride.trim() || null,
        header_html: headerHtml.trim() || null,
        is_default: isDefault,
      }),
    onSuccess: onSaved,
    onError: (e: Error) => setError(e.message),
  });

  const isPending = createMutation.isPending || updateMutation.isPending;

  function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    if (!name.trim()) { setError("Name is required"); return; }
    if (initial) updateMutation.mutate();
    else createMutation.mutate();
  }

  return (
    <div style={s.overlay} onClick={onClose}>
      <div style={s.modal} onClick={(e) => e.stopPropagation()}>
        <div style={s.modalHeader}>
          <h2 style={s.modalTitle}>{initial ? `${bi("edit")} ${bi("template")}` : `New ${bi("template")}`}</h2>
          <button onClick={onClose} style={s.btnGhost}>✕</button>
        </div>

        <form onSubmit={handleSubmit}>
          <div style={s.field}>
            <label style={s.label}>Template Name *</label>
            <input
              value={name}
              onChange={(e) => setName(e.target.value)}
              style={s.input}
              placeholder="e.g. Company Branding"
              autoFocus
            />
          </div>

          <div style={s.field}>
            <label style={s.label}>CSS Override</label>
            <p style={s.hint}>Appended after the base stylesheet. Use to override colours, fonts, margins.</p>
            <textarea
              value={cssOverride}
              onChange={(e) => setCssOverride(e.target.value)}
              style={s.textarea}
              rows={8}
              placeholder={"h1 { color: #c0392b; }\nh2 { color: #c0392b; border-color: #f1948a; }\n.page { font-family: Georgia, serif; }"}
              spellCheck={false}
            />
          </div>

          <div style={s.field}>
            <label style={s.label}>Header HTML</label>
            <p style={s.hint}>Inserted at the top of every report page. Use inline styles or base64 images.</p>
            <textarea
              value={headerHtml}
              onChange={(e) => setHeaderHtml(e.target.value)}
              style={s.textarea}
              rows={4}
              placeholder={'<div style="display:flex;align-items:center;gap:12px;margin-bottom:16px">\n  <img src="data:image/png;base64,..." style="height:36px">\n  <span style="font-size:18px;font-weight:700">Acme Corp</span>\n</div>'}
              spellCheck={false}
            />
          </div>

          <div style={s.field}>
            <label style={s.checkboxLabel}>
              <input
                type="checkbox"
                checked={isDefault}
                onChange={(e) => setIsDefault(e.target.checked)}
                style={{ marginRight: 8 }}
              />
              Set as default template for all PDF exports
            </label>
          </div>

          {error && <p style={s.errorMsg}>{error}</p>}

          <div style={s.modalFooter}>
            <button type="button" onClick={onClose} style={s.btnGhost}>{bi("cancel")}</button>
            <button type="submit" disabled={isPending} style={s.btnPrimary}>
              {isPending ? bi("saving") : initial ? bi("save") : `${bi("create")} ${bi("template")}`}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}

// ── Styles ────────────────────────────────────────────────────────────────────

const s: Record<string, React.CSSProperties> = {
  page: { minHeight: "100vh", background: "#f9fafb", fontFamily: "system-ui, sans-serif" },
  nav: { display: "flex", alignItems: "center", gap: 24, padding: "12px 32px", background: "#fff", borderBottom: "1px solid #e5e7eb" },
  navBrand: { fontWeight: 700, fontSize: 16, color: "#1e40af", marginRight: 8 },
  navLinks: { display: "flex", gap: 20, flex: 1 },
  navLink: { color: "#6b7280", textDecoration: "none", fontSize: 14 },
  navActive: { color: "#1d4ed8", fontWeight: 600, fontSize: 14 },
  main: { maxWidth: 900, margin: "0 auto", padding: "32px 24px" },
  pageHeader: { display: "flex", justifyContent: "space-between", alignItems: "flex-start", marginBottom: 24 },
  h1: { fontSize: 22, fontWeight: 700, color: "#111", margin: "0 0 4px" },
  subtitle: { fontSize: 13, color: "#6b7280", margin: 0 },
  muted: { color: "#9ca3af", fontSize: 14 },
  emptyState: { padding: "40px 24px", textAlign: "center", background: "#fff", borderRadius: 8, border: "1px dashed #d1d5db", color: "#6b7280" },
  grid: { display: "flex", flexDirection: "column", gap: 16 },

  card: { background: "#fff", borderRadius: 8, border: "1px solid #e5e7eb", padding: 20 },
  cardDefault: { border: "2px solid #2563eb" },
  cardHeader: { display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 8 },
  cardTitle: { fontWeight: 600, fontSize: 15, color: "#111", display: "flex", alignItems: "center", gap: 10 },
  cardActions: { display: "flex", gap: 8 },
  cardMeta: { display: "flex", gap: 10, flexWrap: "wrap" as const, marginBottom: 8 },
  badge: { background: "#dbeafe", color: "#1d4ed8", fontSize: 11, fontWeight: 700, padding: "2px 8px", borderRadius: 99 },
  tagActive: { background: "#dcfce7", color: "#15803d", fontSize: 11, padding: "2px 8px", borderRadius: 4 },
  tagInactive: { background: "#f3f4f6", color: "#6b7280", fontSize: 11, padding: "2px 8px", borderRadius: 4 },
  cssPreview: { background: "#f8fafc", border: "1px solid #e5e7eb", borderRadius: 4, padding: "8px 12px", fontSize: 11, color: "#374151", overflowX: "auto" as const, margin: 0, fontFamily: "monospace" },

  overlay: { position: "fixed" as const, inset: 0, background: "rgba(0,0,0,0.4)", display: "flex", alignItems: "center", justifyContent: "center", zIndex: 1000 },
  modal: { background: "#fff", borderRadius: 12, width: "min(680px, 96vw)", maxHeight: "90vh", overflowY: "auto" as const, padding: 28, boxShadow: "0 20px 60px rgba(0,0,0,.2)" },
  modalHeader: { display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 20 },
  modalTitle: { fontSize: 17, fontWeight: 700, color: "#111", margin: 0 },
  modalFooter: { display: "flex", justifyContent: "flex-end", gap: 10, marginTop: 20, paddingTop: 16, borderTop: "1px solid #e5e7eb" },

  field: { marginBottom: 16 },
  label: { display: "block", fontSize: 12, fontWeight: 600, color: "#374151", marginBottom: 4, textTransform: "uppercase" as const, letterSpacing: "0.04em" },
  checkboxLabel: { fontSize: 13, color: "#374151", display: "flex", alignItems: "center", cursor: "pointer" },
  hint: { fontSize: 11, color: "#9ca3af", margin: "0 0 6px" },
  input: { width: "100%", padding: "8px 10px", border: "1px solid #d1d5db", borderRadius: 6, fontSize: 13, boxSizing: "border-box" as const },
  textarea: { width: "100%", padding: "8px 10px", border: "1px solid #d1d5db", borderRadius: 6, fontSize: 12, fontFamily: "monospace", resize: "vertical" as const, boxSizing: "border-box" as const },
  errorMsg: { color: "#dc2626", fontSize: 13, margin: "8px 0 0" },

  btnPrimary: { background: "#2563eb", color: "#fff", border: "none", borderRadius: 6, padding: "8px 18px", fontSize: 13, fontWeight: 600, cursor: "pointer" },
  btnGhost: { background: "transparent", border: "1px solid #d1d5db", borderRadius: 6, padding: "6px 12px", fontSize: 12, cursor: "pointer", color: "#374151" },
  btnDanger: { background: "transparent", border: "1px solid #fca5a5", borderRadius: 6, padding: "6px 12px", fontSize: 12, cursor: "pointer", color: "#dc2626" },
};
