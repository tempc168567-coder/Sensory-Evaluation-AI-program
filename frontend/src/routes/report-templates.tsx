import { createRoute } from "@tanstack/react-router";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { authenticatedRoute } from "./_authenticated";
import {
  reportTemplatesApi,
  type ReportTemplatePublic,
} from "../api/editor";
import { bi, zh } from "../lib/i18n";
import { AppShell } from "../components/AppShell";
import { mac } from "../styles/macos";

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
    <AppShell active="templates" title={bi("nav_templates")}>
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
    </AppShell>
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
  main: { maxWidth: 900 },
  pageHeader: { display: "flex", justifyContent: "space-between", alignItems: "flex-start", marginBottom: 24 },
  h1: { fontSize: 20, fontWeight: 700, color: mac.color.label, margin: "0 0 4px" },
  subtitle: { fontSize: 13, color: mac.color.secondaryLabel, margin: 0, maxWidth: 520 },
  muted: { color: mac.color.tertiaryLabel, fontSize: 14 },
  emptyState: { padding: "40px 24px", textAlign: "center", background: mac.color.windowBg, borderRadius: mac.radius.card, border: `1px dashed ${mac.color.controlBorder}`, color: mac.color.secondaryLabel },
  grid: { display: "flex", flexDirection: "column", gap: 16 },

  card: { background: mac.color.windowBg, borderRadius: mac.radius.card, border: `1px solid ${mac.color.hairline}`, padding: 20, boxShadow: mac.shadow.card },
  cardDefault: { border: `2px solid ${mac.color.accent}` },
  cardHeader: { display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 8 },
  cardTitle: { fontWeight: 600, fontSize: 15, color: mac.color.label, display: "flex", alignItems: "center", gap: 10 },
  cardActions: { display: "flex", gap: 8 },
  cardMeta: { display: "flex", gap: 10, flexWrap: "wrap" as const, marginBottom: 8 },
  badge: { background: mac.color.accentSoft, color: mac.color.accent, fontSize: 11, fontWeight: 700, padding: "2px 8px", borderRadius: mac.radius.pill },
  tagActive: { background: mac.color.greenSoft, color: "#067a3a", fontSize: 11, padding: "2px 8px", borderRadius: 4 },
  tagInactive: { background: mac.color.controlFill, color: mac.color.secondaryLabel, fontSize: 11, padding: "2px 8px", borderRadius: 4 },
  cssPreview: { background: mac.color.controlFill, border: `1px solid ${mac.color.hairline}`, borderRadius: 4, padding: "8px 12px", fontSize: 11, color: mac.color.secondaryLabel, overflowX: "auto" as const, margin: 0, fontFamily: mac.font.mono },

  overlay: { position: "fixed" as const, inset: 0, background: "rgba(0,0,0,0.4)", display: "flex", alignItems: "center", justifyContent: "center", zIndex: 1000 },
  modal: { background: mac.color.windowBg, borderRadius: mac.radius.window, width: "min(680px, 96vw)", maxHeight: "90vh", overflowY: "auto" as const, padding: 28, boxShadow: mac.shadow.popover },
  modalHeader: { display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 20 },
  modalTitle: { fontSize: 16, fontWeight: 700, color: mac.color.label, margin: 0 },
  modalFooter: { display: "flex", justifyContent: "flex-end", gap: 10, marginTop: 20, paddingTop: 16, borderTop: `1px solid ${mac.color.hairline}` },

  field: { marginBottom: 16 },
  label: { display: "block", fontSize: 12, fontWeight: 600, color: mac.color.secondaryLabel, marginBottom: 4, textTransform: "uppercase" as const, letterSpacing: "0.04em" },
  checkboxLabel: { fontSize: 13, color: mac.color.label, display: "flex", alignItems: "center", cursor: "pointer" },
  hint: { fontSize: 11, color: mac.color.tertiaryLabel, margin: "0 0 6px" },
  input: { width: "100%", padding: "8px 10px", border: `1px solid ${mac.color.controlBorder}`, borderRadius: mac.radius.control, fontSize: 13, boxSizing: "border-box" as const },
  textarea: { width: "100%", padding: "8px 10px", border: `1px solid ${mac.color.controlBorder}`, borderRadius: mac.radius.control, fontSize: 12, fontFamily: mac.font.mono, resize: "vertical" as const, boxSizing: "border-box" as const },
  errorMsg: { color: mac.color.red, fontSize: 13, margin: "8px 0 0" },

  btnPrimary: { background: mac.color.accent, color: "#fff", border: "none", borderRadius: mac.radius.control, padding: "8px 18px", fontSize: 13, fontWeight: 600, cursor: "pointer" },
  btnGhost: { background: "transparent", border: `1px solid ${mac.color.controlBorder}`, borderRadius: mac.radius.control, padding: "6px 12px", fontSize: 12, cursor: "pointer", color: mac.color.label },
  btnDanger: { background: "transparent", border: "1px solid rgba(255,59,48,0.4)", borderRadius: mac.radius.control, padding: "6px 12px", fontSize: 12, cursor: "pointer", color: mac.color.red },
};
