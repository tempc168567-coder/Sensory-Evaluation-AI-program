import { createRoute, Link, useNavigate } from "@tanstack/react-router";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, useCallback, useEffect } from "react";
import { productsApi } from "../../api/products";
import { bi, zh } from "../../lib/i18n";
import { STUDY_TEMPLATES, type StudyTemplate } from "../../data/studyTemplates";
import { authenticatedRoute } from "../_authenticated";
import { AppShell } from "../../components/AppShell";
import { mac } from "../../styles/macos";
import { studiesApi, type Study } from "../../api/studies";
import {
  versionsApi,
  questionsApi,
  samplesApi,
  designMatrixApi,
  deploymentsApi,
  analysesApi,
  exportsApi,
  scheduleApi,
  panelistsApi,
  scheduledReportsApi,
  ScheduledReportPublic,
  ScheduledReportCreate,
  panelMetricsApi,
  type StudyVersionSummary,
  type QuestionPublic,
  type StudySamplePublic,
  type DesignMatrixPublic,
  type DeploymentPublic,
  type DeploymentStats,
  type AnalysisPublic,
  type ExportPublic,
  type ScheduleSlotPublic,
  type AutoAssignResult,
  type SlotGenerateRequest,
  type SlotGenerateResult,
  type PanelistPublic,
  type PanelMetricPublic,
  invitationsApi,
  type InvitationPublic,
} from "../../api/editor";

export const studyEditorRoute = createRoute({
  getParentRoute: () => authenticatedRoute,
  path: "/studies/$studyId",
  component: StudyEditorPage,
});

// ── Page ──────────────────────────────────────────────────────────────────────

function StudyEditorPage() {
  const { studyId } = studyEditorRoute.useParams();

  const { data: study } = useQuery<Study>({
    queryKey: ["study", studyId],
    queryFn: () => studiesApi.get(studyId),
  });

  const { data: versions = [], isLoading: versionsLoading } = useQuery({
    queryKey: ["versions", studyId],
    queryFn: () => versionsApi.list(studyId),
  });
  const version = versions.find((v) => v.version_no === 1) ?? versions[0];

  const isDraft = version?.status === "draft";

  return (
    <AppShell active="studies" title={study?.title ?? bi("nav_studies")}>
      <div style={s.page}>
        {/* Header */}
        <div style={s.breadcrumb}>
          <Link to="/studies" style={s.backLink}>← {bi("studies")}</Link>
        </div>

        {versionsLoading && <p style={s.muted}>{bi("loading")}</p>}
        {!versionsLoading && !version && <p style={s.error}>{bi("version_not_found")}</p>}

        {version && (
          <>
            <div style={s.pageHeader}>
              <div>
                <h1 style={s.h1}>{study?.title ?? studyId}</h1>
                <span style={s.codePill}>{study?.code}</span>
                <span style={s.methodBadge}>{study?.method}</span>
              </div>
              <VersionPanel studyId={studyId} version={version} />
            </div>

            <QuestionsSection studyId={studyId} version={version} isDraft={!!isDraft} />
            <SamplesSection studyId={studyId} version={version} isDraft={!!isDraft} />
            <DesignMatrixSection studyId={studyId} version={version} isDraft={!!isDraft} />
            <DeploymentSection studyId={studyId} version={version} />
            <InvitationsSection studyId={studyId} version={version} />
            <ScheduleSection studyId={studyId} version={version} />
            <AnalyticsSection studyId={studyId} version={version} />
            <PanelMetricsSection studyId={studyId} version={version} />
            <ExportSection studyId={studyId} version={version} />
            <ScheduledReportsSection version={version} />
          </>
        )}
      </div>
    </AppShell>
  );
}

// ── Version panel ─────────────────────────────────────────────────────────────

function VersionPanel({ studyId, version }: { studyId: string; version: StudyVersionSummary }) {
  const qc = useQueryClient();
  const navigate = useNavigate();

  const lockMutation = useMutation({
    mutationFn: () => versionsApi.lock(studyId, version.version_no),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["versions", studyId] }),
  });

  function handleLock() {
    if (!confirm(`${bi("lock_version")}? Questions and samples cannot be changed after locking.`)) return;
    lockMutation.mutate();
  }

  const isLocked = version.status === "locked";

  return (
    <div style={s.versionPanel}>
      <span style={{ ...s.statusBadge, ...(isLocked ? s.statusLocked : s.statusDraft) }}>
        v{version.version_no} · {isLocked ? bi("locked") : bi("draft")}
      </span>
      {!isLocked && (
        <button onClick={handleLock} disabled={lockMutation.isPending} style={s.btnWarning}>
          {lockMutation.isPending ? bi("locking") : bi("lock_version")}
        </button>
      )}
      {isLocked && (
        <button onClick={() => navigate({ to: "/studies" })} style={s.btnGhost}>
          ← {bi("back")}
        </button>
      )}
    </div>
  );
}

// ── Questions section ─────────────────────────────────────────────────────────

function QuestionsSection({
  studyId,
  version,
  isDraft,
}: {
  studyId: string;
  version: StudyVersionSummary;
  isDraft: boolean;
}) {
  const qc = useQueryClient();
  const qKey = ["questions", studyId, version.version_no];

  const { data: questions = [] } = useQuery({
    queryKey: qKey,
    queryFn: () => questionsApi.list(studyId, version.version_no),
  });

  const addMutation = useMutation({
    mutationFn: ({ prompt, type, config }: { prompt: string; type: string; config: Record<string, unknown> }) =>
      questionsApi.create(studyId, version.version_no, {
        order_no: questions.length + 1,
        type,
        prompt,
        config,
        per_sample: ["line_scale", "dfc", "tds", "tcata", "ti"].includes(type),
        is_required: true,
      }),
    onSuccess: () => qc.invalidateQueries({ queryKey: qKey }),
  });

  const deleteMutation = useMutation({
    mutationFn: (qId: string) => questionsApi.delete(studyId, version.version_no, qId),
    onSuccess: () => qc.invalidateQueries({ queryKey: qKey }),
  });

  const [prompt, setPrompt] = useState(bi("default_odd_prompt"));
  const [newType, setNewType] = useState("triangle");
  const [showTemplates, setShowTemplates] = useState(false);
  const [applying, setApplying] = useState<string | null>(null);

  function handleAdd(e: React.FormEvent) {
    e.preventDefault();
    const defaultConfig = newType === "line_scale"
      ? { scale_min: 0, scale_max: 15, scale_type: "unstructured_line", step: 0.5, anchors: [{ at: 0, label: "none" }, { at: 15, label: "intense" }] }
      : newType === "dfc"
      ? { scale_min: 0, scale_max: 10, control_sample: "CONTROL", scale_labels: ["無差異 No difference", "極大差異 Extremely different"] }
      : newType === "tcata"
      ? { duration_ms: 60000, attribute_pool: [] }
      : newType === "tds"
      ? { duration_ms: 60000, attribute_pool: [] }
      : newType === "ti"
      ? { duration_ms: 60000, intensity_scale: { min: 0, max: 10 } }
      : {};
    addMutation.mutate({ prompt, type: newType, config: defaultConfig });
  }

  const applyTemplate = useCallback(async (template: StudyTemplate) => {
    if (questions.length > 0) {
      const ok = confirm(
        `This will replace the ${questions.length} existing question(s) with the "${template.name}" template. Continue?`
      );
      if (!ok) return;
    }
    setApplying(template.id);
    try {
      for (const q of questions) {
        await questionsApi.delete(studyId, version.version_no, q.id);
      }
      for (const tq of template.questions) {
        await questionsApi.create(studyId, version.version_no, tq);
      }
      await qc.invalidateQueries({ queryKey: qKey });
      setShowTemplates(false);
    } finally {
      setApplying(null);
    }
  }, [questions, studyId, version.version_no, qc, qKey]);

  return (
    <>
      <SectionCard title={bi("questions")}>
        {questions.map((q) => (
          <QuestionRow
            key={q.id}
            question={q}
            isDraft={isDraft}
            studyId={studyId}
            versionNo={version.version_no}
            allQuestions={questions}
            onDelete={() => deleteMutation.mutate(q.id)}
            onUpdated={() => qc.invalidateQueries({ queryKey: qKey })}
          />
        ))}
        {questions.length === 0 && <p style={s.muted}>{bi("no_questions_yet")}</p>}
        {isDraft && (
          <>
            <form onSubmit={handleAdd} style={s.inlineForm}>
              <input
                value={prompt}
                onChange={(e) => setPrompt(e.target.value)}
                placeholder={zh("question_prompt_placeholder")}
                required
                style={{ ...s.input, flex: 1 }}
              />
              <select
                value={newType}
                onChange={(e) => setNewType(e.target.value)}
                style={s.input}
              >
                <optgroup label={zh("descriptive")}>
                  <option value="line_scale">線刻度量表 (Line Scale)</option>
                </optgroup>
                <optgroup label={zh("consumer")}>
                  <option value="hedonic_9pt">9分喜好量表 (Hedonic 9-pt)</option>
                  <option value="hedonic_face">臉譜喜好量表 (Hedonic Face)</option>
                  <option value="cata">CATA 選擇適合分析法</option>
                  <option value="rata">RATA 強度評分選擇法</option>
                  <option value="jar">JAR 恰好適合量表</option>
                  <option value="category">類別量表 (Category)</option>
                  <option value="rank">排名 (Ranking)</option>
                  <option value="free_text">自由填寫 (Free Text)</option>
                  <option value="demographic">人口統計 (Demographic)</option>
                </optgroup>
                <optgroup label={zh("discrimination")}>
                  <option value="triangle">三角測試 (Triangle)</option>
                  <option value="duo_trio">雙三角測試 (Duo-Trio)</option>
                  <option value="tetrad">四組測試 (Tetrad)</option>
                  <option value="two_afc">二選一強迫選擇 (2-AFC)</option>
                  <option value="three_afc">三選一強迫選擇 (3-AFC)</option>
                </optgroup>
                <optgroup label="品管 (QC)">
                  <option value="dfc">對照差異 (DFC / DOD)</option>
                </optgroup>
                <optgroup label="時序 (Temporal)">
                  <option value="tds">TDS 時域主導性</option>
                  <option value="tcata">TCATA 時序勾選</option>
                  <option value="ti">TI 時域強度</option>
                </optgroup>
              </select>
              <button type="submit" disabled={addMutation.isPending} style={s.btnPrimary}>
                {addMutation.isPending ? bi("adding") : `+ ${bi("add")}`}
              </button>
            </form>
            <div style={{ marginTop: 10, paddingTop: 10, borderTop: "1px dashed #e5e7eb" }}>
              <button onClick={() => setShowTemplates(true)} style={s.btnGhost}>
                {bi("use_template")}
              </button>
              <span style={{ ...s.muted, fontSize: "0.75rem", marginLeft: 10 }}>
                {bi("prefill_questions")}
              </span>
            </div>
          </>
        )}
      </SectionCard>

      {showTemplates && (
        <TemplateModal
          applying={applying}
          onApply={applyTemplate}
          onClose={() => setShowTemplates(false)}
        />
      )}
    </>
  );
}

const TRANSLATION_LOCALES = [
  { code: "zh-TW", label: "繁體中文" },
  { code: "fr", label: "Français" },
  { code: "ja", label: "日本語" },
  { code: "es", label: "Español" },
  { code: "de", label: "Deutsch" },
];

const DISC_CONFIG_TYPES = new Set(["triangle", "duo_trio", "tetrad", "two_afc", "three_afc"]);

function QuestionRow({
  question,
  isDraft,
  studyId,
  versionNo,
  allQuestions,
  onDelete,
  onUpdated,
}: {
  question: QuestionPublic;
  isDraft: boolean;
  studyId: string;
  versionNo: number;
  allQuestions: QuestionPublic[];
  onDelete: () => void;
  onUpdated: () => void;
}) {
  const [showTranslations, setShowTranslations] = useState(false);
  const [showConfig, setShowConfig] = useState(false);
  const [showCondition, setShowCondition] = useState(false);
  const [drafts, setDrafts] = useState<Record<string, string>>(question.prompt_localized ?? {});
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState<string | null>(null);

  // show_when editor state
  const existingCond = question.show_when as { question_code?: string; op?: string; value?: unknown } | null;
  const [condCode, setCondCode] = useState(existingCond?.question_code ?? "");
  const [condOp, setCondOp] = useState(existingCond?.op ?? "eq");
  const [condValue, setCondValue] = useState(String(existingCond?.value ?? ""));
  const [condSaving, setCondSaving] = useState(false);
  const [condError, setCondError] = useState<string | null>(null);

  async function handleSaveTranslations() {
    setSaving(true);
    setSaveError(null);
    try {
      await questionsApi.patch(studyId, versionNo, question.id, { prompt_localized: drafts });
      onUpdated();
      setShowTranslations(false);
    } catch (err: unknown) {
      setSaveError(err instanceof Error ? err.message : bi("save_failed"));
    } finally {
      setSaving(false);
    }
  }

  async function handleSaveCondition() {
    setCondSaving(true);
    setCondError(null);
    try {
      const show_when = condCode
        ? { question_code: condCode, op: condOp, value: condValue }
        : null;
      await questionsApi.patch(studyId, versionNo, question.id, { show_when } as never);
      onUpdated();
      setShowCondition(false);
    } catch (err: unknown) {
      setCondError(err instanceof Error ? err.message : bi("save_failed"));
    } finally {
      setCondSaving(false);
    }
  }

  async function handleClearCondition() {
    setCondSaving(true);
    try {
      await questionsApi.patch(studyId, versionNo, question.id, { show_when: null } as never);
      setCondCode("");
      setCondValue("");
      onUpdated();
      setShowCondition(false);
    } catch (err: unknown) {
      setCondError(err instanceof Error ? err.message : bi("clear_failed"));
    } finally {
      setCondSaving(false);
    }
  }

  const hasCondition = !!question.show_when;

  return (
    <div>
      <div style={s.listRow}>
        <span style={s.rowNum}>{question.order_no}.</span>
        <span style={{ flex: 1 }}>
          {question.prompt}
          {hasCondition && (
            <span style={{ marginLeft: 8, fontSize: "0.72rem", color: "#7c3aed", background: "#ede9fe", borderRadius: 4, padding: "1px 6px" }}>
              conditional
            </span>
          )}
        </span>
        <span style={s.typeTag}>{question.type}</span>
        {isDraft && (
          <>
            {(question.type === "line_scale" || question.type === "rata" || DISC_CONFIG_TYPES.has(question.type)) && (
              <button
                onClick={() => setShowConfig((v) => !v)}
                style={{ ...s.btnGhost, fontSize: "0.75rem", padding: "0.2rem 0.5rem" }}
                title={zh("edit_question_config")}
              >
                ⚙
              </button>
            )}
            <button
              onClick={() => setShowCondition((v) => !v)}
              style={{ ...s.btnGhost, fontSize: "0.75rem", padding: "0.2rem 0.5rem", color: hasCondition ? "#7c3aed" : undefined }}
              title={zh("edit_show_condition")}
            >
              ⟳
            </button>
            <button
              onClick={() => setShowTranslations((v) => !v)}
              style={{ ...s.btnGhost, fontSize: "0.75rem", padding: "0.2rem 0.5rem" }}
              title={zh("edit_translations")}
            >
              🌐
            </button>
            <button onClick={onDelete} style={s.btnDanger}>×</button>
          </>
        )}
      </div>

      {showConfig && question.type === "line_scale" && (
        <LineScaleConfigEditor
          question={question}
          studyId={studyId}
          versionNo={versionNo}
          onSaved={() => { onUpdated(); setShowConfig(false); }}
          onCancel={() => setShowConfig(false)}
        />
      )}
      {showConfig && DISC_CONFIG_TYPES.has(question.type) && (
        <DiscriminationConfigEditor
          question={question}
          studyId={studyId}
          versionNo={versionNo}
          onSaved={() => { onUpdated(); setShowConfig(false); }}
          onCancel={() => setShowConfig(false)}
        />
      )}
      {showConfig && question.type === "rata" && (
        <RataConfigEditor
          question={question}
          studyId={studyId}
          versionNo={versionNo}
          onSaved={() => { onUpdated(); setShowConfig(false); }}
          onCancel={() => setShowConfig(false)}
        />
      )}

      {showCondition && (
        <div style={{ padding: "0.75rem 1rem", background: "#faf5ff", borderBottom: "1px solid #ddd6fe" }}>
          <p style={{ margin: "0 0 0.6rem", fontSize: "0.78rem", fontWeight: 600, color: "#6d28d9" }}>
            {bi("show_when")}
          </p>
          <div style={{ display: "flex", gap: 8, flexWrap: "wrap" as const, alignItems: "center" }}>
            <select
              value={condCode}
              onChange={(e) => setCondCode(e.target.value)}
              style={{ ...sInline.input, minWidth: 140 }}
            >
              <option value="">(always show)</option>
              {allQuestions
                .filter((q) => q.id !== question.id && q.code)
                .sort((a, b) => a.order_no - b.order_no)
                .map((q) => (
                  <option key={q.id} value={q.code!}>
                    Q{q.order_no}: {q.code}
                  </option>
                ))}
            </select>
            {condCode && (
              <>
                <select
                  value={condOp}
                  onChange={(e) => setCondOp(e.target.value)}
                  style={{ ...sInline.input, width: 90 }}
                >
                  <option value="eq">= equals</option>
                  <option value="ne">≠ not equal</option>
                  <option value="gt">&gt; greater</option>
                  <option value="gte">≥ ≥</option>
                  <option value="lt">&lt; less</option>
                  <option value="lte">≤ ≤</option>
                  <option value="contains">contains</option>
                </select>
                <input
                  value={condValue}
                  onChange={(e) => setCondValue(e.target.value)}
                  placeholder="value"
                  style={{ ...sInline.input, width: 120 }}
                />
              </>
            )}
          </div>
          {condError && <p style={{ color: "#dc2626", fontSize: "0.78rem", margin: "0.4rem 0 0" }}>{condError}</p>}
          <div style={{ display: "flex", gap: 8, marginTop: "0.6rem" }}>
            <button onClick={handleSaveCondition} disabled={condSaving} style={sInline.btnPrimary}>
              {condSaving ? bi("saving") : bi("save")}
            </button>
            {hasCondition && (
              <button onClick={handleClearCondition} disabled={condSaving} style={{ ...sInline.btnGhost, color: "#dc2626", borderColor: "#fca5a5" }}>
                {bi("clear_condition")}
              </button>
            )}
            <button onClick={() => setShowCondition(false)} style={sInline.btnGhost}>{bi("cancel")}</button>
          </div>
        </div>
      )}

      {showTranslations && (
        <div style={{ padding: "0.75rem 1rem", background: "#f8fafc", borderBottom: "1px solid #e5e7eb" }}>
          <p style={{ margin: "0 0 0.6rem", fontSize: "0.78rem", fontWeight: 600, color: "#374151" }}>
            {bi("prompt_translations")} <span style={{ fontWeight: 400, color: "#9ca3af" }}>(leave blank to use English)</span>
          </p>
          <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
            {TRANSLATION_LOCALES.map(({ code, label }) => (
              <label key={code} style={{ display: "flex", alignItems: "center", gap: 8, fontSize: "0.8rem" }}>
                <span style={{ width: 90, flexShrink: 0, color: "#6b7280" }}>{label}</span>
                <input
                  value={drafts[code] ?? ""}
                  onChange={(e) => setDrafts((d) => ({ ...d, [code]: e.target.value }))}
                  placeholder={question.prompt}
                  style={{ flex: 1, padding: "0.3rem 0.5rem", border: "1px solid #d1d5db", borderRadius: 5, fontSize: "0.82rem" }}
                />
              </label>
            ))}
          </div>
          {saveError && <p style={{ color: "#dc2626", fontSize: "0.78rem", margin: "0.4rem 0 0" }}>{saveError}</p>}
          <div style={{ display: "flex", gap: 8, marginTop: "0.6rem", justifyContent: "flex-end" }}>
            <button onClick={() => setShowTranslations(false)} style={{ ...s.btnGhost, fontSize: "0.78rem", padding: "0.25rem 0.6rem" }}>
              {bi("cancel")}
            </button>
            <button onClick={handleSaveTranslations} disabled={saving} style={{ ...s.btnPrimary, fontSize: "0.78rem", padding: "0.25rem 0.75rem" }}>
              {saving ? bi("saving") : bi("save")}
            </button>
          </div>
        </div>
      )}
    </div>
  );
}

// ── Line scale config editor ──────────────────────────────────────────────────

interface ScaleAnchor { at: number; label: string; reference: string }

function LineScaleConfigEditor({
  question,
  studyId,
  versionNo,
  onSaved,
  onCancel,
}: {
  question: QuestionPublic;
  studyId: string;
  versionNo: number;
  onSaved: () => void;
  onCancel: () => void;
}) {
  const cfg = question.config as {
    scale_min?: number; scale_max?: number; step?: number;
    scale_type?: string; show_reference_anchors_in_ui?: boolean;
    anchors?: Array<{ at: number; label: string; reference?: string }>;
  };

  const [scaleMin, setScaleMin] = useState(String(cfg.scale_min ?? 0));
  const [scaleMax, setScaleMax] = useState(String(cfg.scale_max ?? 15));
  const [step, setStep] = useState(String(cfg.step ?? 0.5));
  const [scaleType, setScaleType] = useState(cfg.scale_type ?? "unstructured_line");
  const [showRefs, setShowRefs] = useState(cfg.show_reference_anchors_in_ui ?? false);
  const [anchors, setAnchors] = useState<ScaleAnchor[]>(
    (cfg.anchors ?? []).map((a) => ({ at: a.at, label: a.label, reference: a.reference ?? "" }))
  );
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  function addAnchor() {
    setAnchors((prev) => [...prev, { at: 0, label: "", reference: "" }]);
  }

  function updateAnchor(i: number, field: keyof ScaleAnchor, val: string) {
    setAnchors((prev) => prev.map((a, idx) =>
      idx === i ? { ...a, [field]: field === "at" ? parseFloat(val) || 0 : val } : a
    ));
  }

  function removeAnchor(i: number) {
    setAnchors((prev) => prev.filter((_, idx) => idx !== i));
  }

  async function handleSave() {
    setSaving(true);
    setError(null);
    try {
      const config: Record<string, unknown> = {
        scale_min: parseFloat(scaleMin),
        scale_max: parseFloat(scaleMax),
        step: parseFloat(step),
        scale_type: scaleType,
        show_reference_anchors_in_ui: showRefs,
        anchors: anchors.map((a) => ({
          at: a.at,
          label: a.label,
          ...(a.reference ? { reference: a.reference } : {}),
        })),
      };
      await questionsApi.patch(studyId, versionNo, question.id, { config });
      onSaved();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : bi("save_failed"));
    } finally {
      setSaving(false);
    }
  }

  return (
    <div style={{ padding: "0.75rem 1rem", background: "#f0f9ff", borderBottom: "1px solid #bae6fd" }}>
      <p style={{ margin: "0 0 0.75rem", fontSize: "0.78rem", fontWeight: 700, color: "#0369a1" }}>
        {bi("line_scale_config")}
      </p>

      {/* Scale bounds */}
      <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr 1fr 1fr", gap: "0.6rem", marginBottom: "0.75rem" }}>
        <label style={sInline.label}>
          {bi("min")}
          <input value={scaleMin} onChange={(e) => setScaleMin(e.target.value)} type="number" style={sInline.input} />
        </label>
        <label style={sInline.label}>
          {bi("max")}
          <input value={scaleMax} onChange={(e) => setScaleMax(e.target.value)} type="number" style={sInline.input} />
        </label>
        <label style={sInline.label}>
          步進 (Step)
          <input value={step} onChange={(e) => setStep(e.target.value)} type="number" step="0.1" min="0.01" style={sInline.input} />
        </label>
        <label style={sInline.label}>
          量表類型 (Scale type)
          <select value={scaleType} onChange={(e) => setScaleType(e.target.value)} style={sInline.input}>
            <option value="unstructured_line">非結構線 (Unstructured Line)</option>
            <option value="structured_line">結構線 (Structured Line)</option>
            <option value="continuous">連續 (Continuous)</option>
          </select>
        </label>
      </div>

      <label style={{ display: "flex", alignItems: "center", gap: 6, fontSize: "0.8rem", marginBottom: "0.75rem", cursor: "pointer" }}>
        <input type="checkbox" checked={showRefs} onChange={(e) => setShowRefs(e.target.checked)} />
        {bi("show_reference")}
      </label>

      {/* Anchors */}
      <p style={{ margin: "0 0 0.4rem", fontSize: "0.78rem", fontWeight: 600, color: "#374151" }}>
        {bi("anchors_label")} <span style={{ fontWeight: 400, color: "#9ca3af" }}>(位置, 標籤, 選填參考 / position, label, optional reference)</span>
      </p>
      {anchors.map((a, i) => (
        <div key={i} style={{ display: "flex", gap: 6, marginBottom: 4, alignItems: "center" }}>
          <input
            type="number"
            value={a.at}
            onChange={(e) => updateAnchor(i, "at", e.target.value)}
            style={{ ...sInline.input, width: 64 }}
            placeholder="pos"
          />
          <input
            value={a.label}
            onChange={(e) => updateAnchor(i, "label", e.target.value)}
            style={{ ...sInline.input, flex: 1 }}
            placeholder="label (e.g. none)"
          />
          <input
            value={a.reference}
            onChange={(e) => updateAnchor(i, "reference", e.target.value)}
            style={{ ...sInline.input, flex: 2 }}
            placeholder="reference (e.g. water)"
          />
          <button onClick={() => removeAnchor(i)} style={{ ...sInline.btnRemove }}>✕</button>
        </div>
      ))}
      <button onClick={addAnchor} style={{ ...sInline.btnLink, marginBottom: "0.75rem" }}>
        + {bi("add_anchor")}
      </button>

      {error && <p style={{ color: "#dc2626", fontSize: "0.78rem", margin: "0.3rem 0" }}>{error}</p>}
      <div style={{ display: "flex", gap: 8 }}>
        <button onClick={handleSave} disabled={saving} style={{ ...sInline.btnPrimary }}>
          {saving ? bi("saving") : bi("save_config")}
        </button>
        <button onClick={onCancel} style={{ ...sInline.btnGhost }}>{bi("cancel")}</button>
      </div>
    </div>
  );
}

// ── Discrimination question config editor ─────────────────────────────────────

function DiscriminationConfigEditor({
  question,
  studyId,
  versionNo,
  onSaved,
  onCancel,
}: {
  question: QuestionPublic;
  studyId: string;
  versionNo: number;
  onSaved: () => void;
  onCancel: () => void;
}) {
  const cfg = question.config as {
    sample_pair?: string[];
    reference_sample?: string;
    test_samples?: string[];
    reference_mode?: string;
    criterion?: string;
    mode?: string;
  };

  const { data: samples = [] } = useQuery({
    queryKey: ["samples", studyId, versionNo],
    queryFn: () => samplesApi.list(studyId, versionNo),
  });

  // Shared state — each field is only used by the types that need it
  const [sampleA, setSampleA] = useState(cfg.sample_pair?.[0] ?? "");
  const [sampleB, setSampleB] = useState(cfg.sample_pair?.[1] ?? "");
  const [refSample, setRefSample] = useState(cfg.reference_sample ?? "");
  const [testS0, setTestS0] = useState(cfg.test_samples?.[0] ?? "");
  const [testS1, setTestS1] = useState(cfg.test_samples?.[1] ?? "");
  const [referenceMode, setReferenceMode] = useState(cfg.reference_mode ?? "balanced");
  const [criterion, setCriterion] = useState(cfg.criterion ?? "");
  const [tetradMode, setTetradMode] = useState(cfg.mode ?? "unspecified");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const t = question.type;
  const validationError = (() => {
    if (t === "duo_trio") {
      if (!refSample) return bi("validation_ref_required");
      if (!testS0 || !testS1) return bi("validation_both_test_required");
      if (testS0 === testS1) return bi("validation_test_different");
    } else {
      if (!sampleA || !sampleB) return bi("validation_both_samples_required");
      if (sampleA === sampleB) return bi("validation_samples_different");
      if ((t === "two_afc" || t === "three_afc") && !criterion.trim())
        return bi("validation_criterion_required");
    }
    return null;
  })();

  async function handleSave() {
    if (validationError) return;
    setSaving(true);
    setError(null);
    try {
      let config: Record<string, unknown>;
      if (t === "triangle") {
        config = { sample_pair: [sampleA, sampleB] };
      } else if (t === "duo_trio") {
        config = { reference_sample: refSample, test_samples: [testS0, testS1], reference_mode: referenceMode };
      } else if (t === "tetrad") {
        config = { sample_pair: [sampleA, sampleB], mode: tetradMode };
      } else {
        // two_afc | three_afc
        config = { sample_pair: [sampleA, sampleB], criterion };
      }
      await questionsApi.patch(studyId, versionNo, question.id, { config });
      onSaved();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : bi("save_failed"));
    } finally {
      setSaving(false);
    }
  }

  const sampleOptions = samples.map((s) => (
    <option key={s.id} value={s.id}>{s.internal_code}{s.default_blind_code ? ` (${s.default_blind_code})` : ""}</option>
  ));
  const emptyOpt = <option value="">— select —</option>;

  return (
    <div style={{ padding: "0.75rem 1rem", background: "#f0fdf4", borderBottom: "1px solid #bbf7d0" }}>
      <p style={{ margin: "0 0 0.75rem", fontSize: "0.78rem", fontWeight: 700, color: "#15803d" }}>
        {question.type.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase())} Config
      </p>

      {question.type === "duo_trio" ? (
        <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr 1fr auto", gap: "0.6rem", marginBottom: "0.75rem", alignItems: "end" }}>
          <label style={sInline.label}>
            {bi("reference_sample")}
            <select value={refSample} onChange={(e) => setRefSample(e.target.value)} style={sInline.input}>
              {emptyOpt}{sampleOptions}
            </select>
          </label>
          <label style={sInline.label}>
            {bi("test_sample_a")}
            <select value={testS0} onChange={(e) => setTestS0(e.target.value)} style={sInline.input}>
              {emptyOpt}{sampleOptions}
            </select>
          </label>
          <label style={sInline.label}>
            {bi("test_sample_b")}
            <select value={testS1} onChange={(e) => setTestS1(e.target.value)} style={sInline.input}>
              {emptyOpt}{sampleOptions}
            </select>
          </label>
          <label style={sInline.label}>
            {bi("reference_mode")}
            <select value={referenceMode} onChange={(e) => setReferenceMode(e.target.value)} style={sInline.input}>
              <option value="balanced">balanced</option>
              <option value="constant">constant</option>
            </select>
          </label>
        </div>
      ) : (
        <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "0.6rem", marginBottom: "0.75rem" }}>
          <label style={sInline.label}>
            {question.type === "two_afc" ? bi("target_sample") : bi("sample_a")}
            <select value={sampleA} onChange={(e) => setSampleA(e.target.value)} style={sInline.input}>
              {emptyOpt}{sampleOptions}
            </select>
          </label>
          <label style={sInline.label}>
            {question.type === "two_afc" ? bi("reference_sample") : bi("sample_b")}
            <select value={sampleB} onChange={(e) => setSampleB(e.target.value)} style={sInline.input}>
              {emptyOpt}{sampleOptions}
            </select>
          </label>
        </div>
      )}

      {(question.type === "two_afc" || question.type === "three_afc") && (
        <label style={{ ...sInline.label, marginBottom: "0.75rem" }}>
          Criterion (e.g. "sweeter", "more intense")
          <input
            value={criterion}
            onChange={(e) => setCriterion(e.target.value)}
            placeholder="sweeter"
            style={sInline.input}
          />
        </label>
      )}

      {question.type === "tetrad" && (
        <label style={{ ...sInline.label, marginBottom: "0.75rem", maxWidth: 200 }}>
          Mode
          <select value={tetradMode} onChange={(e) => setTetradMode(e.target.value)} style={sInline.input}>
            <option value="unspecified">unspecified</option>
            <option value="specified">specified</option>
          </select>
        </label>
      )}

      {samples.length === 0 && (
        <p style={{ fontSize: "0.78rem", color: "#92400e", background: "#fef3c7", padding: "0.4rem 0.6rem", borderRadius: 4, marginBottom: "0.75rem" }}>
          No samples added to this study version yet. Add samples in the Samples section first.
        </p>
      )}

      {validationError && (
        <p style={{ fontSize: "0.78rem", color: "#b45309", background: "#fffbeb", border: "1px solid #fcd34d", padding: "0.35rem 0.6rem", borderRadius: 4, marginBottom: "0.5rem" }}>
          {validationError}
        </p>
      )}
      {error && <p style={{ color: "#dc2626", fontSize: "0.78rem", margin: "0.3rem 0" }}>{error}</p>}
      <div style={{ display: "flex", gap: 8 }}>
        <button onClick={handleSave} disabled={saving || !!validationError} style={{ ...sInline.btnPrimary, opacity: validationError ? 0.5 : 1 }}>
          {saving ? bi("saving") : bi("save_config")}
        </button>
        <button onClick={onCancel} style={sInline.btnGhost}>{bi("cancel")}</button>
      </div>
    </div>
  );
}

// ── RATA config editor ────────────────────────────────────────────────────────

function RataConfigEditor({
  question,
  studyId,
  versionNo,
  onSaved,
  onCancel,
}: {
  question: QuestionPublic;
  studyId: string;
  versionNo: number;
  onSaved: () => void;
  onCancel: () => void;
}) {
  const cfg = question.config as { intensity_levels?: number; randomize?: boolean };
  const [intensityLevels, setIntensityLevels] = useState(cfg.intensity_levels ?? 5);
  const [randomize, setRandomize] = useState(cfg.randomize ?? true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleSave() {
    if (intensityLevels < 2 || intensityLevels > 10) return;
    setSaving(true);
    setError(null);
    try {
      await questionsApi.patch(studyId, versionNo, question.id, {
        config: { intensity_levels: intensityLevels, randomize },
      });
      onSaved();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : bi("save_failed"));
    } finally {
      setSaving(false);
    }
  }

  return (
    <div style={{ padding: "0.75rem 1rem", background: "#fefce8", borderBottom: "1px solid #fde68a" }}>
      <p style={{ margin: "0 0 0.75rem", fontSize: "0.78rem", fontWeight: 700, color: "#b45309" }}>
        {bi("rata_config")}
      </p>
      <div style={{ display: "flex", gap: "1rem", flexWrap: "wrap" as const, alignItems: "flex-end", marginBottom: "0.75rem" }}>
        <label style={sInline.label}>
          {bi("intensity_levels")}
          <input
            type="number"
            min={2}
            max={10}
            value={intensityLevels}
            onChange={(e) => setIntensityLevels(parseInt(e.target.value, 10) || 5)}
            style={{ ...sInline.input, width: 70 }}
          />
        </label>
        <label style={{ ...sInline.label, flexDirection: "row" as const, alignItems: "center", gap: 6, cursor: "pointer" }}>
          <input
            type="checkbox"
            checked={randomize}
            onChange={(e) => setRandomize(e.target.checked)}
          />
          {bi("randomize_options")}
        </label>
      </div>
      {error && <p style={{ color: "#dc2626", fontSize: "0.78rem", margin: "0.3rem 0" }}>{error}</p>}
      <div style={{ display: "flex", gap: 8 }}>
        <button
          onClick={handleSave}
          disabled={saving || intensityLevels < 2 || intensityLevels > 10}
          style={{ ...sInline.btnPrimary, opacity: intensityLevels < 2 || intensityLevels > 10 ? 0.5 : 1 }}
        >
          {saving ? bi("saving") : bi("save_config")}
        </button>
        <button onClick={onCancel} style={sInline.btnGhost}>{bi("cancel")}</button>
      </div>
    </div>
  );
}

const sInline = {
  label: { display: "flex", flexDirection: "column" as const, gap: 2, fontSize: "0.78rem", fontWeight: 500, color: "#374151" },
  input: { padding: "0.3rem 0.5rem", border: "1px solid #d1d5db", borderRadius: 5, fontSize: "0.82rem", fontFamily: "inherit" },
  btnPrimary: { padding: "0.35rem 0.9rem", background: "#2563eb", color: "#fff", border: "none", borderRadius: 5, fontSize: "0.8rem", fontWeight: 600, cursor: "pointer" },
  btnGhost: { padding: "0.35rem 0.75rem", background: "transparent", border: "1px solid #d1d5db", borderRadius: 5, fontSize: "0.8rem", cursor: "pointer", color: "#374151" },
  btnRemove: { padding: "0.1rem 0.4rem", background: "transparent", color: "#dc2626", border: "1px solid #fca5a5", borderRadius: 4, fontSize: "0.8rem", cursor: "pointer", flexShrink: 0 },
  btnLink: { background: "none", border: "none", color: "#2563eb", fontSize: "0.78rem", cursor: "pointer", padding: 0, display: "block" },
} as const;

// ── Template modal ────────────────────────────────────────────────────────────

function TemplateModal({
  applying,
  onApply,
  onClose,
}: {
  applying: string | null;
  onApply: (t: StudyTemplate) => void;
  onClose: () => void;
}) {
  return (
    <div
      style={{
        position: "fixed", inset: 0, zIndex: 50,
        background: "rgba(0,0,0,0.45)",
        display: "flex", alignItems: "flex-start", justifyContent: "center",
        padding: "2.5rem 1rem", overflowY: "auto",
      }}
      onClick={onClose}
    >
      <div
        style={{
          background: "white", borderRadius: 12, padding: "1.5rem",
          maxWidth: 680, width: "100%",
          boxShadow: "0 25px 60px rgba(0,0,0,0.25)",
        }}
        onClick={(e) => e.stopPropagation()}
      >
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "1.25rem" }}>
          <div>
            <h2 style={{ margin: 0, fontSize: "1.1rem", color: "#111" }}>{bi("study_templates")}</h2>
            <p style={{ ...s.muted, margin: "4px 0 0", fontSize: "0.8rem" }}>
              Pick a template to pre-fill your questionnaire. You can edit or add questions after applying.
            </p>
          </div>
          <button onClick={onClose} style={{ ...s.btnGhost, fontSize: "1rem", lineHeight: 1 }}>✕</button>
        </div>

        <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
          {STUDY_TEMPLATES.map((t) => (
            <TemplateCard
              key={t.id}
              template={t}
              applying={applying === t.id}
              disabled={applying !== null}
              onApply={() => onApply(t)}
            />
          ))}
        </div>
      </div>
    </div>
  );
}

function TemplateCard({
  template,
  applying,
  disabled,
  onApply,
}: {
  template: StudyTemplate;
  applying: boolean;
  disabled: boolean;
  onApply: () => void;
}) {
  const [expanded, setExpanded] = useState(false);

  return (
    <div style={{
      border: "1px solid #e5e7eb", borderRadius: 8, padding: "0.875rem 1rem",
      background: applying ? "#f0fdf4" : "white",
    }}>
      <div style={{ display: "flex", alignItems: "flex-start", gap: 10 }}>
        <div style={{ flex: 1 }}>
          <div style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 4 }}>
            <strong style={{ fontSize: "0.925rem" }}>{template.name}</strong>
            <span style={{ ...s.typeTag, background: "#dbeafe", color: "#1e40af" }}>
              {template.method_hint}
            </span>
          </div>
          <p style={{ margin: 0, fontSize: "0.8rem", color: "#6b7280" }}>{template.description}</p>
        </div>
        <div style={{ display: "flex", gap: 8, flexShrink: 0 }}>
          <button
            onClick={() => setExpanded((x) => !x)}
            style={{ ...s.btnGhost, fontSize: "0.78rem", padding: "0.3rem 0.6rem" }}
          >
            {expanded ? bi("collapse") : `${template.questions.length} Q`}
          </button>
          <button
            onClick={onApply}
            disabled={disabled}
            style={{ ...s.btnPrimary, fontSize: "0.78rem", padding: "0.3rem 0.75rem" }}
          >
            {applying ? bi("applying") : bi("apply")}
          </button>
        </div>
      </div>

      {expanded && (
        <div style={{ marginTop: 10, paddingTop: 10, borderTop: "1px solid #f3f4f6" }}>
          {template.questions.map((q) => (
            <div key={q.order_no} style={{ display: "flex", gap: 8, padding: "4px 0", fontSize: "0.8rem" }}>
              <span style={{ color: "#9ca3af", minWidth: 18, textAlign: "right" as const }}>{q.order_no}.</span>
              <span style={{ flex: 1, color: "#374151" }}>{q.prompt}</span>
              <span style={{ ...s.typeTag, fontSize: "0.7rem", padding: "1px 6px" }}>{q.type}</span>
              <span style={{ color: q.per_sample ? "#2563eb" : "#9ca3af", fontSize: "0.72rem", minWidth: 72 }}>
                {q.per_sample ? bi("per_sample") : bi("sessions")}
              </span>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

// ── Samples section ───────────────────────────────────────────────────────────

function SamplesSection({
  studyId,
  version,
  isDraft,
}: {
  studyId: string;
  version: StudyVersionSummary;
  isDraft: boolean;
}) {
  const qc = useQueryClient();
  const qKey = ["samples", studyId, version.version_no];

  const { data: samples = [] } = useQuery({
    queryKey: qKey,
    queryFn: () => samplesApi.list(studyId, version.version_no),
  });

  const { data: catalogSamples = [] } = useQuery({
    queryKey: ["catalog-samples"],
    queryFn: () => productsApi.listCatalogSamples(),
    enabled: isDraft,
  });

  // 'select' = pick from catalog; 'create' = quick-create new product+sample
  const [mode, setMode] = useState<"select" | "create">("select");
  useEffect(() => {
    if (isDraft && catalogSamples.length === 0) setMode("create");
  }, [isDraft, catalogSamples.length]);

  const [form, setForm] = useState({ sampleId: "", code: "", blindCode: "" });
  const [createForm, setCreateForm] = useState({ productName: "", lotCode: "" });
  const [formError, setFormError] = useState<string | null>(null);
  const [copyFromId, setCopyFromId] = useState("");
  const [copyMsg, setCopyMsg] = useState<string | null>(null);

  const addMutation = useMutation({
    mutationFn: (data: { sampleId: string; code: string; blindCode: string }) =>
      samplesApi.add(studyId, version.version_no, {
        sample_id: data.sampleId,
        internal_code: data.code.toUpperCase(),
        default_blind_code: data.blindCode || undefined,
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: qKey });
      setForm({ sampleId: "", code: "", blindCode: "" });
      setFormError(null);
    },
    onError: (err: Error) => setFormError(err.message),
  });

  const createAndAddMutation = useMutation({
    mutationFn: async (data: { productName: string; lotCode: string; code: string; blindCode: string }) => {
      const catalogSample = await productsApi.createCatalogSample({
        product_name: data.productName,
        lot_code: data.lotCode || undefined,
      });
      return samplesApi.add(studyId, version.version_no, {
        sample_id: catalogSample.id,
        internal_code: data.code.toUpperCase(),
        default_blind_code: data.blindCode || undefined,
      });
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: qKey });
      qc.invalidateQueries({ queryKey: ["catalog-samples"] });
      setCreateForm({ productName: "", lotCode: "" });
      setForm({ sampleId: "", code: "", blindCode: "" });
      setFormError(null);
    },
    onError: (err: Error) => setFormError(err.message),
  });

  const removeMutation = useMutation({
    mutationFn: (sampleId: string) => samplesApi.remove(studyId, version.version_no, sampleId),
    onSuccess: () => qc.invalidateQueries({ queryKey: qKey }),
  });

  const { data: allVersions = [] } = useQuery<StudyVersionSummary[]>({
    queryKey: ["versions", studyId],
    queryFn: () => versionsApi.list(studyId),
    enabled: isDraft,
  });
  const otherVersions = allVersions.filter((v) => v.version_no !== version.version_no);

  const copyFromMutation = useMutation({
    mutationFn: (sourceVersionId: string) =>
      fetch(
        `${(import.meta.env.VITE_API_BASE as string | undefined) ?? "/api/v1"}/studies/${studyId}/versions/${version.version_no}/samples/copy-from`,
        {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            Authorization: `Bearer ${localStorage.getItem("access_token") ?? ""}`,
          },
          body: JSON.stringify({ source_version_id: sourceVersionId }),
        }
      ).then((r) => r.json()),
    onSuccess: (data: unknown[]) => {
      qc.invalidateQueries({ queryKey: qKey });
      setCopyMsg(`Copied ${data.length} sample${data.length !== 1 ? "s" : ""}.`);
      setCopyFromId("");
    },
    onError: (e: Error) => setCopyMsg(e.message),
  });

  function handleSelectAdd(e: React.FormEvent) {
    e.preventDefault();
    setFormError(null);
    addMutation.mutate(form);
  }

  function handleCreateAdd(e: React.FormEvent) {
    e.preventDefault();
    setFormError(null);
    createAndAddMutation.mutate({ ...createForm, code: form.code, blindCode: form.blindCode });
  }

  return (
    <SectionCard title={bi("samples")}>
      {samples.map((s_) => (
        <SampleRow
          key={s_.id}
          sample={s_}
          isDraft={isDraft}
          onDelete={() => removeMutation.mutate(s_.id)}
        />
      ))}
      {samples.length === 0 && <p style={s.muted}>{bi("no_samples_yet")}</p>}
      {isDraft && (
        <div style={{ marginTop: 10 }}>
          {catalogSamples.length > 0 && (
            <div style={{ display: "flex", gap: 8, marginBottom: 10 }}>
              <button
                type="button"
                style={mode === "select" ? s.btnPrimary : s.btnGhost}
                onClick={() => { setMode("select"); setFormError(null); }}
              >
                {bi("select_existing")}
              </button>
              <button
                type="button"
                style={mode === "create" ? s.btnPrimary : s.btnGhost}
                onClick={() => { setMode("create"); setFormError(null); }}
              >
                + {bi("new_sample")}
              </button>
            </div>
          )}

          {mode === "select" && catalogSamples.length > 0 && (
            <form onSubmit={handleSelectAdd} style={s.addForm}>
              <label style={s.label}>
                {bi("catalog_sample")}
                <select
                  value={form.sampleId}
                  onChange={(e) => setForm((f) => ({ ...f, sampleId: e.target.value }))}
                  required
                  style={s.input}
                >
                  <option value="">— {bi("select_sample")} —</option>
                  {catalogSamples.map((cs) => (
                    <option key={cs.id} value={cs.id}>
                      {cs.product_name}{cs.lot_code ? ` (${cs.lot_code})` : ""}
                    </option>
                  ))}
                </select>
              </label>
              <label style={s.label}>
                {bi("internal_code")} <span style={s.optional}>(e.g. PROD_A)</span>
                <input
                  value={form.code}
                  onChange={(e) => setForm((f) => ({ ...f, code: e.target.value.toUpperCase() }))}
                  pattern="^[A-Z0-9_]+$"
                  required
                  style={s.input}
                />
              </label>
              <label style={s.label}>
                {bi("blind_code")} <span style={s.optional}>(optional, e.g. 101)</span>
                <input
                  value={form.blindCode}
                  onChange={(e) => setForm((f) => ({ ...f, blindCode: e.target.value }))}
                  style={s.input}
                />
              </label>
              {formError && <p style={s.error}>{formError}</p>}
              <button type="submit" disabled={addMutation.isPending} style={s.btnPrimary}>
                {addMutation.isPending ? bi("adding") : `+ ${bi("add_sample")}`}
              </button>
            </form>
          )}

          {mode === "create" && (
            <form onSubmit={handleCreateAdd} style={s.addForm}>
              <label style={s.label}>
                {bi("product_name")}
                <input
                  value={createForm.productName}
                  onChange={(e) => setCreateForm((f) => ({ ...f, productName: e.target.value }))}
                  placeholder="e.g. Orange Juice"
                  required
                  style={s.input}
                />
              </label>
              <label style={s.label}>
                {bi("lot_code")} <span style={s.optional}>(optional, e.g. LOT-001)</span>
                <input
                  value={createForm.lotCode}
                  onChange={(e) => setCreateForm((f) => ({ ...f, lotCode: e.target.value }))}
                  style={s.input}
                />
              </label>
              <label style={s.label}>
                {bi("internal_code")} <span style={s.optional}>(e.g. PROD_A)</span>
                <input
                  value={form.code}
                  onChange={(e) => setForm((f) => ({ ...f, code: e.target.value.toUpperCase() }))}
                  pattern="^[A-Z0-9_]+$"
                  required
                  style={s.input}
                />
              </label>
              <label style={s.label}>
                {bi("blind_code")} <span style={s.optional}>(optional, e.g. 101)</span>
                <input
                  value={form.blindCode}
                  onChange={(e) => setForm((f) => ({ ...f, blindCode: e.target.value }))}
                  style={s.input}
                />
              </label>
              {formError && <p style={s.error}>{formError}</p>}
              <button type="submit" disabled={createAndAddMutation.isPending} style={s.btnPrimary}>
                {createAndAddMutation.isPending ? bi("adding") : `+ ${bi("create_and_add")}`}
              </button>
            </form>
          )}
        </div>
      )}

      {isDraft && otherVersions.length > 0 && (
        <div style={{ marginTop: 14, paddingTop: 14, borderTop: "1px dashed #e5e7eb" }}>
          <span style={{ fontSize: 12, fontWeight: 700, color: "#6b7280", textTransform: "uppercase" as const, letterSpacing: ".04em" }}>
            {bi("copy_from_version")}
          </span>
          <div style={{ display: "flex", gap: 8, marginTop: 6, alignItems: "center" }}>
            <select
              value={copyFromId}
              onChange={(e) => { setCopyFromId(e.target.value); setCopyMsg(null); }}
              style={{ ...s.input, flex: 1 }}
            >
              <option value="">— select version —</option>
              {otherVersions.map((v) => (
                <option key={v.id} value={v.id}>v{v.version_no} ({v.status})</option>
              ))}
            </select>
            <button
              disabled={!copyFromId || copyFromMutation.isPending}
              onClick={() => copyFromMutation.mutate(copyFromId)}
              style={s.btnPrimary}
            >
              {copyFromMutation.isPending ? bi("copying") : bi("copy_samples")}
            </button>
          </div>
          {copyMsg && (
            <p style={{ fontSize: 12, color: "#16a34a", margin: "6px 0 0" }}>{copyMsg}</p>
          )}
        </div>
      )}
    </SectionCard>
  );
}

function SampleRow({
  sample,
  isDraft,
  onDelete,
}: {
  sample: StudySamplePublic;
  isDraft: boolean;
  onDelete: () => void;
}) {
  return (
    <div style={s.listRow}>
      <span style={{ ...s.rowNum, fontFamily: "monospace", fontWeight: 700 }}>{sample.internal_code}</span>
      {sample.default_blind_code && (
        <span style={s.muted}>blind: <strong>{sample.default_blind_code}</strong></span>
      )}
      <span style={{ ...s.muted, fontFamily: "monospace", fontSize: "0.75rem", flex: 1 }}>
        {sample.sample_id}
      </span>
      {isDraft && (
        <button onClick={onDelete} style={s.btnDanger}>×</button>
      )}
    </div>
  );
}

// ── Design matrix section ─────────────────────────────────────────────────────

function DesignMatrixSection({
  studyId,
  version,
  isDraft,
}: {
  studyId: string;
  version: StudyVersionSummary;
  isDraft: boolean;
}) {
  const qc = useQueryClient();
  const qKey = ["design-matrices", studyId, version.version_no];

  const { data: matrices = [] } = useQuery({
    queryKey: qKey,
    queryFn: () => designMatrixApi.list(studyId, version.version_no),
  });
  const matrix = matrices[0] as DesignMatrixPublic | undefined;

  const [designType, setDesignType] = useState("triangle");
  const [nPerSession, setNPerSession] = useState(3);
  const isBib = designType === "balanced_incomplete_block";

  const generateMutation = useMutation({
    mutationFn: ({ n, dt }: { n: number; dt: string }) =>
      designMatrixApi.generate(studyId, version.version_no, {
        design_type: dt,
        parameters: isBib ? { n_per_session: nPerSession } : {},
        n_panelists: n,
      }),
    onSuccess: () => qc.invalidateQueries({ queryKey: qKey }),
    onError: (err: Error) => setGenError(err.message),
  });

  const [nPanelists, setNPanelists] = useState(12);
  const [genError, setGenError] = useState<string | null>(null);

  function handleGenerate(e: React.FormEvent) {
    e.preventDefault();
    setGenError(null);
    generateMutation.mutate({ n: nPanelists, dt: designType });
  }

  return (
    <SectionCard title={bi("design_matrix")}>
      {matrix ? (
        <div>
          <p style={s.muted}>
            Type: <strong>{matrix.design_type}</strong> ·{" "}
            {matrix.assignment_table.length} assignments · generated{" "}
            {new Date(matrix.generated_at).toLocaleString()}
          </p>
          <details style={{ marginTop: 8 }}>
            <summary style={{ cursor: "pointer", fontSize: "0.875rem", color: "#6b7280" }}>
              Show assignment table ({matrix.assignment_table.length} rows)
            </summary>
            <pre style={s.pre}>
              {JSON.stringify(matrix.assignment_table.slice(0, 5), null, 2)}
              {matrix.assignment_table.length > 5 ? "\n  … " + (matrix.assignment_table.length - 5) + " more" : ""}
            </pre>
          </details>
        </div>
      ) : (
        <p style={s.muted}>{bi("no_design_matrix")}</p>
      )}
      {isDraft && (
        <form onSubmit={handleGenerate} style={s.inlineForm}>
          <label style={{ ...s.label, flexDirection: "row", alignItems: "center", gap: 8 }}>
            {bi("design_type")}
            <select
              value={designType}
              onChange={(e) => setDesignType(e.target.value)}
              style={{ ...s.input, width: 200 }}
            >
              <optgroup label={zh("discrimination")}>
                <option value="triangle">三角測試 (Triangle)</option>
                <option value="duo_trio">雙三角測試 (Duo-Trio)</option>
                <option value="tetrad">四組測試 (Tetrad)</option>
                <option value="two_afc">二選一 (2-AFC)</option>
                <option value="three_afc">三選一 (3-AFC)</option>
                <option value="paired_comparison">{bi("design_paired_comparison")}</option>
              </optgroup>
              <optgroup label={`${zh("descriptive")} / ${zh("consumer")}`}>
                <option value="williams">威廉斯拉丁方格 (Williams Latin Square)</option>
                <option value="complete_block">{bi("design_complete_block")}</option>
                <option value="balanced_incomplete_block">平衡不完全區塊 (Balanced Incomplete Block)</option>
                <option value="random">隨機 (Random)</option>
              </optgroup>
            </select>
          </label>
          {isBib && (
            <label style={{ ...s.label, flexDirection: "row", alignItems: "center", gap: 8 }}>
              {bi("samples_per_session")}
              <input
                type="number"
                min={2}
                value={nPerSession}
                onChange={(e) => setNPerSession(Number(e.target.value))}
                style={{ ...s.input, width: 70 }}
              />
            </label>
          )}
          <label style={{ ...s.label, flexDirection: "row", alignItems: "center", gap: 8 }}>
            {bi("n_panelists_label")}
            <input
              type="number"
              min={1}
              value={nPanelists}
              onChange={(e) => setNPanelists(Number(e.target.value))}
              style={{ ...s.input, width: 80 }}
            />
          </label>
          {genError && <p style={s.error}>{genError}</p>}
          <button type="submit" disabled={generateMutation.isPending} style={s.btnPrimary}>
            {generateMutation.isPending ? bi("generating") : matrix ? bi("regenerate") : bi("generate_matrix")}
          </button>
        </form>
      )}
    </SectionCard>
  );
}

// ── Deployment section ────────────────────────────────────────────────────────

function DeploymentSection({ studyId, version }: { studyId: string; version: StudyVersionSummary }) {
  const qc = useQueryClient();
  const depsKey = ["deployments", studyId, version.version_no];

  const { data: deployments = [] } = useQuery({
    queryKey: depsKey,
    queryFn: () => deploymentsApi.list(studyId, version.version_no),
    enabled: version.status === "locked",
  });
  const deployment = deployments[0] as DeploymentPublic | undefined;

  const { data: stats } = useQuery<DeploymentStats>({
    queryKey: ["deployment-stats", deployment?.id],
    queryFn: () => deploymentsApi.stats(deployment!.id),
    enabled: !!deployment && deployment.status !== "scheduled",
    refetchInterval: deployment?.status === "open" ? 15_000 : false,
  });

  const createMutation = useMutation({
    mutationFn: (data: { name: string; mode: string; opens_at: string; closes_at: string; target_n: string }) =>
      deploymentsApi.create(studyId, version.version_no, {
        name: data.name,
        mode: data.mode,
        opens_at: new Date(data.opens_at).toISOString(),
        closes_at: new Date(data.closes_at).toISOString(),
        target_n: data.target_n ? Number(data.target_n) : undefined,
      }),
    onSuccess: () => qc.invalidateQueries({ queryKey: depsKey }),
    onError: (err: Error) => setCreateError(err.message),
  });

  const [reopenError, setReopenError] = useState<string | null>(null);
  const [showReopen, setShowReopen] = useState(false);

  const openMutation = useMutation({
    mutationFn: (closesAt?: string) => deploymentsApi.open(deployment!.id, closesAt),
    onSuccess: () => {
      setShowReopen(false);
      setReopenError(null);
      qc.invalidateQueries({ queryKey: depsKey });
    },
    onError: (err: Error) => setReopenError(err.message),
  });

  const closeMutation = useMutation({
    mutationFn: () => deploymentsApi.close(deployment!.id),
    onSuccess: () => qc.invalidateQueries({ queryKey: depsKey }),
  });

  const [deleteError, setDeleteError] = useState<string | null>(null);
  const deleteMutation = useMutation({
    mutationFn: (deploymentId: string) => deploymentsApi.delete(deploymentId),
    onSuccess: () => {
      setDeleteError(null);
      qc.invalidateQueries({ queryKey: depsKey });
    },
    onError: (err: Error) => setDeleteError(err.message),
  });

  function handleDelete(deploymentId: string) {
    if (!confirm(bi("delete_deployment_confirm"))) return;
    setDeleteError(null);
    deleteMutation.mutate(deploymentId);
  }

  const now = new Date();
  const nextWeek = new Date(now.getTime() + 7 * 24 * 60 * 60 * 1000);
  const toLocal = (d: Date) => d.toISOString().slice(0, 16);
  const [newClosesAt, setNewClosesAt] = useState(toLocal(nextWeek));

  const [depForm, setDepForm] = useState({
    name: "Deployment 1",
    mode: "in_booth",
    opens_at: toLocal(now),
    closes_at: toLocal(nextWeek),
    target_n: "",
  });
  const [createError, setCreateError] = useState<string | null>(null);

  if (version.status !== "locked") {
    return (
      <SectionCard title={bi("deployments")}>
        <p style={s.muted}>{bi("lock_first_deploy")}</p>
      </SectionCard>
    );
  }

  function handleCreate(e: React.FormEvent) {
    e.preventDefault();
    setCreateError(null);
    createMutation.mutate(depForm);
  }

  function runnerUrl(token: string) {
    return `${window.location.origin}/run/?token=${token}`;
  }

  async function copyLink(token: string) {
    await navigator.clipboard.writeText(runnerUrl(token));
    alert(bi("panelist_link_copied"));
  }

  return (
    <SectionCard title={bi("deployments")}>
      {!deployment && (
        <form onSubmit={handleCreate} style={s.addForm}>
          <label style={s.label}>
            {bi("name")}
            <input
              value={depForm.name}
              onChange={(e) => setDepForm((f) => ({ ...f, name: e.target.value }))}
              required
              style={s.input}
            />
          </label>
          <label style={s.label}>
            {bi("method")}
            <select
              value={depForm.mode}
              onChange={(e) => setDepForm((f) => ({ ...f, mode: e.target.value }))}
              style={s.input}
            >
              <option value="in_booth">{bi("in_booth")}</option>
              <option value="online">線上 (Online)</option>
              <option value="hybrid">混合 (Hybrid)</option>
            </select>
          </label>
          <div style={{ display: "flex", gap: 12 }}>
            <label style={{ ...s.label, flex: 1 }}>
              開放時間 (Opens at)
              <input
                type="datetime-local"
                value={depForm.opens_at}
                onChange={(e) => setDepForm((f) => ({ ...f, opens_at: e.target.value }))}
                required
                style={s.input}
              />
            </label>
            <label style={{ ...s.label, flex: 1 }}>
              關閉時間 (Closes at)
              <input
                type="datetime-local"
                value={depForm.closes_at}
                onChange={(e) => setDepForm((f) => ({ ...f, closes_at: e.target.value }))}
                required
                style={s.input}
              />
            </label>
          </div>
          <label style={s.label}>
            目標人數 (Target N) <span style={s.optional}>({bi("optional")})</span>
            <input
              type="number"
              min={1}
              value={depForm.target_n}
              onChange={(e) => setDepForm((f) => ({ ...f, target_n: e.target.value }))}
              style={{ ...s.input, width: 100 }}
            />
          </label>
          {createError && <p style={s.error}>{createError}</p>}
          <button type="submit" disabled={createMutation.isPending} style={s.btnPrimary}>
            {createMutation.isPending ? bi("creating") : bi("create_deployment")}
          </button>
        </form>
      )}

      {deployment && (
        <div>
          <div style={s.listRow}>
            <strong>{deployment.name}</strong>
            <span style={s.typeTag}>{deployment.mode}</span>
            <span style={{
              ...s.statusBadge,
              ...(deployment.status === "open" ? s.statusLocked : s.statusDraft),
            }}>
              {deployment.status}
            </span>
          </div>
          {deployment.access_token && (
            <div style={s.tokenBox}>
              <span style={s.tokenLabel}>{bi("panelist_link")}</span>
              <div style={s.tokenRow}>
                <code style={s.tokenCode}>{runnerUrl(deployment.access_token)}</code>
                <button onClick={() => copyLink(deployment.access_token!)} style={s.btnGhost}>
                  {bi("copy_btn")}
                </button>
              </div>
            </div>
          )}
          {stats && (
            <div style={{ marginTop: 10 }}>
              <div style={{ display: "flex", justifyContent: "space-between", fontSize: "0.78rem", color: "#6b7280", marginBottom: 4 }}>
                <span>
                  <strong style={{ color: "#111" }}>{stats.completed_count}</strong> completed
                  {" · "}
                  <strong style={{ color: "#111" }}>{stats.session_count}</strong> started
                  {deployment.target_n ? ` · target ${deployment.target_n}` : ""}
                </span>
                {deployment.target_n && (
                  <span style={{ fontWeight: 600, color: stats.completed_count >= deployment.target_n ? "#16a34a" : "#374151" }}>
                    {Math.round((stats.completed_count / deployment.target_n) * 100)}%
                  </span>
                )}
              </div>
              <div style={{ height: 6, background: "#e5e7eb", borderRadius: 3, overflow: "hidden" }}>
                <div style={{
                  height: "100%",
                  borderRadius: 3,
                  background: "#2563eb",
                  width: deployment.target_n
                    ? `${Math.min(100, (stats.completed_count / deployment.target_n) * 100)}%`
                    : stats.session_count > 0 ? "100%" : "0%",
                  transition: "width 0.4s",
                }} />
              </div>
            </div>
          )}

          <div style={{ display: "flex", gap: 8, marginTop: 12, flexWrap: "wrap" as const }}>
            {deployment.status === "scheduled" && (
              <button onClick={() => openMutation.mutate(undefined)} disabled={openMutation.isPending} style={s.btnPrimary}>
                {openMutation.isPending ? bi("opening") : bi("open_deployment")}
              </button>
            )}
            {deployment.status === "open" && (
              <button onClick={() => closeMutation.mutate()} disabled={closeMutation.isPending} style={s.btnWarning}>
                {closeMutation.isPending ? bi("closing") : bi("close_deployment_btn")}
              </button>
            )}
            {deployment.status === "closed" && !showReopen && (
              <>
                <span style={s.muted}>{bi("deployment_closed")}</span>
                <button onClick={() => { setShowReopen(true); setReopenError(null); }} style={s.btnPrimary}>
                  {bi("reopen_deployment")}
                </button>
              </>
            )}
            {(deployment.status === "scheduled" || (stats && stats.session_count === 0)) && (
              <button
                onClick={() => handleDelete(deployment.id)}
                disabled={deleteMutation.isPending}
                style={s.btnDanger}
              >
                {deleteMutation.isPending ? bi("deleting_deployment") : bi("delete_deployment")}
              </button>
            )}
          </div>
          {deleteError && <p style={s.error}>{deleteError}</p>}

          {deployment.status === "closed" && showReopen && (
            <div style={{ display: "flex", gap: 8, alignItems: "flex-end", marginTop: 10, flexWrap: "wrap" as const }}>
              <label style={s.label}>
                {bi("reopen_new_closes_at")}
                <input
                  type="datetime-local"
                  value={newClosesAt}
                  onChange={(e) => setNewClosesAt(e.target.value)}
                  style={s.input}
                />
              </label>
              <button
                onClick={() => openMutation.mutate(new Date(newClosesAt).toISOString())}
                disabled={openMutation.isPending}
                style={s.btnPrimary}
              >
                {openMutation.isPending ? bi("reopening") : bi("reopen_confirm")}
              </button>
              <button onClick={() => setShowReopen(false)} style={s.btnGhost}>{bi("cancel")}</button>
            </div>
          )}
          {reopenError && <p style={s.error}>{reopenError}</p>}
        </div>
      )}

      {deployments.length > 1 && (
        <div style={{ marginTop: 16, paddingTop: 12, borderTop: "1px solid #e5e7eb" }}>
          <p style={s.muted}>{bi("other_deployments")}</p>
          {(deployments as DeploymentPublic[]).slice(1).map((d) => (
            <div key={d.id} style={{ ...s.listRow, marginTop: 6 }}>
              <strong>{d.name}</strong>
              <span style={s.statusBadge}>{d.status}</span>
              <button
                onClick={() => handleDelete(d.id)}
                disabled={deleteMutation.isPending}
                style={{ ...s.btnDanger, marginLeft: "auto" }}
              >
                {deleteMutation.isPending ? bi("deleting_deployment") : bi("delete_deployment")}
              </button>
            </div>
          ))}
        </div>
      )}
    </SectionCard>
  );
}

// ── Invitations section ───────────────────────────────────────────────────────

const STATUS_COLORS: Record<string, { bg: string; color: string }> = {
  queued:  { bg: "#fef9c3", color: "#854d0e" },
  sent:    { bg: "#dcfce7", color: "#15803d" },
  failed:  { bg: "#fee2e2", color: "#b91c1c" },
};

function InvitationsSection({ studyId, version }: { studyId: string; version: StudyVersionSummary }) {
  const { data: deployments = [] } = useQuery<DeploymentPublic[]>({
    queryKey: ["deployments", studyId, version.version_no],
    queryFn: () => deploymentsApi.list(studyId, version.version_no),
    enabled: version.status === "locked",
  });

  const deployment = deployments.find(
    (d) => (d.mode === "online" || d.mode === "hybrid") && d.status === "open",
  );

  if (!deployment) return null;
  return <InvitePanel deployment={deployment} />;
}

function InvitePanel({ deployment }: { deployment: DeploymentPublic }) {
  const qc = useQueryClient();
  const invKey = ["invitations", deployment.id];

  const { data: invitations = [], isLoading: invLoading } = useQuery<InvitationPublic[]>({
    queryKey: invKey,
    queryFn: () => invitationsApi.list(deployment.id),
    refetchInterval: 5000,
  });

  const { data: allPanelists = [] } = useQuery<PanelistPublic[]>({
    queryKey: ["panelists"],
    queryFn: () => panelistsApi.list(),
  });

  const eligible = allPanelists.filter((p) => p.email && p.is_active);
  const [search, setSearch] = useState("");
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [sending, setSending] = useState(false);
  const [sendError, setSendError] = useState<string | null>(null);

  const filtered = eligible.filter((p) => {
    const q = search.toLowerCase();
    return (
      !q ||
      p.email?.toLowerCase().includes(q) ||
      p.display_name?.toLowerCase().includes(q) ||
      p.external_id?.toLowerCase().includes(q)
    );
  });

  const alreadySent = new Set(invitations.filter((i) => i.status === "sent").map((i) => i.panelist_id));

  function togglePanelist(id: string) {
    setSelected((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id); else next.add(id);
      return next;
    });
  }

  async function handleSend() {
    if (selected.size === 0) return;
    setSending(true);
    setSendError(null);
    try {
      await invitationsApi.send(deployment.id, [...selected]);
      setSelected(new Set());
      await qc.invalidateQueries({ queryKey: invKey });
    } catch (err: unknown) {
      setSendError(err instanceof Error ? err.message : bi("send_invitations_failed"));
    } finally {
      setSending(false);
    }
  }

  return (
    <SectionCard title={bi("email_invitations")}>
      {/* Existing invitations table */}
      {invLoading && <p style={s.muted}>{bi("loading")}</p>}
      {invitations.length > 0 && (
        <table style={cs.table}>
          <thead>
            <tr>
              {[bi("panelist_id"), bi("email"), bi("status"), bi("sent_at")].map((h) => (
                <th key={h} style={cs.th}>{h}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {invitations.map((inv) => {
              const colors = STATUS_COLORS[inv.status] ?? STATUS_COLORS.queued;
              return (
                <tr key={inv.id}>
                  <td style={cs.td}>{inv.panelist_name ?? "—"}</td>
                  <td style={{ ...cs.td, fontFamily: "monospace", fontSize: "0.8rem" }}>{inv.email}</td>
                  <td style={cs.td}>
                    <span style={{ ...cs.badge, background: colors.bg, color: colors.color }}>
                      {inv.status}
                    </span>
                    {inv.error_detail && (
                      <span style={{ marginLeft: 6, fontSize: "0.72rem", color: "#b91c1c" }} title={inv.error_detail}>
                        ⚠
                      </span>
                    )}
                  </td>
                  <td style={{ ...cs.td, color: "#6b7280", fontSize: "0.8rem" }}>
                    {inv.sent_at
                      ? new Date(inv.sent_at).toLocaleString(undefined, { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" })
                      : "—"}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      )}

      {/* Panelist selector */}
      <div style={{ marginTop: invitations.length > 0 ? 20 : 0 }}>
        <p style={{ ...s.label, marginBottom: 8, display: "block" }}>
          {bi("send_invitations")} — {bi("panelists")} <span style={s.muted}>({eligible.length} with email)</span>
        </p>
        <input
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          placeholder={zh("search_placeholder")}
          style={{ ...s.input, marginBottom: 8, width: "100%", boxSizing: "border-box" as const }}
        />
        <div style={{ maxHeight: 200, overflowY: "auto", border: "1px solid #e5e7eb", borderRadius: 6, marginBottom: 10 }}>
          {filtered.length === 0 && (
            <p style={{ ...s.muted, padding: "0.75rem 1rem", margin: 0 }}>
              {eligible.length === 0 ? `${bi("no_data")} (email)` : bi("no_matches")}
            </p>
          )}
          {filtered.map((p) => {
            const isSent = alreadySent.has(p.id);
            const isSelected = selected.has(p.id);
            return (
              <label
                key={p.id}
                style={{
                  display: "flex", alignItems: "center", gap: 10,
                  padding: "0.5rem 0.75rem", cursor: isSent ? "default" : "pointer",
                  borderBottom: "1px solid #f3f4f6",
                  background: isSelected ? "#eff6ff" : "white",
                  opacity: isSent ? 0.5 : 1,
                }}
              >
                <input
                  type="checkbox"
                  checked={isSelected}
                  disabled={isSent}
                  onChange={() => togglePanelist(p.id)}
                  style={{ accentColor: "#2563eb", flexShrink: 0 }}
                />
                <span style={{ flex: 1, minWidth: 0 }}>
                  <span style={{ fontSize: "0.875rem", color: "#111" }}>
                    {p.display_name || p.external_id || p.id.slice(0, 8)}
                  </span>
                  <span style={{ marginLeft: 8, fontSize: "0.78rem", color: "#6b7280" }}>{p.email}</span>
                </span>
                {isSent && <span style={{ ...cs.badge, background: "#dcfce7", color: "#15803d", fontSize: "0.68rem" }}>{bi("sent")}</span>}
              </label>
            );
          })}
        </div>

        {sendError && <p style={s.error}>{sendError}</p>}
        <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
          <button
            onClick={handleSend}
            disabled={sending || selected.size === 0}
            style={{ ...s.btnPrimary, opacity: selected.size === 0 ? 0.5 : 1 }}
          >
            {sending ? bi("sending") : `${bi("send_invitations")}${selected.size > 0 ? ` (${selected.size})` : ""}`}
          </button>
          {selected.size > 0 && (
            <button onClick={() => setSelected(new Set())} style={s.btnGhost}>
              {bi("deselect_all")}
            </button>
          )}
        </div>
      </div>
    </SectionCard>
  );
}

// ── Schedule section ──────────────────────────────────────────────────────────

function ScheduleSection({ studyId, version }: { studyId: string; version: StudyVersionSummary }) {
  const { data: deployments = [] } = useQuery<DeploymentPublic[]>({
    queryKey: ["deployments", studyId, version.version_no],
    queryFn: () => deploymentsApi.list(studyId, version.version_no),
    enabled: version.status === "locked",
  });

  const deployment = deployments.find((d) => d.mode === "in_booth" || d.mode === "hybrid");

  if (version.status !== "locked" || !deployment) return null;

  return <ScheduleGrid deployment={deployment} />;
}

function ScheduleGrid({ deployment }: { deployment: DeploymentPublic }) {
  const qc = useQueryClient();
  const sKey = ["schedule", deployment.id];

  const { data: slots = [], isLoading } = useQuery<ScheduleSlotPublic[]>({
    queryKey: sKey,
    queryFn: () => scheduleApi.list(deployment.id),
  });

  const { data: panelists = [] } = useQuery<PanelistPublic[]>({
    queryKey: ["panelists"],
    queryFn: () => panelistsApi.list(),
    enabled: slots.length > 0,
  });

  // Slot-creation form state (shown both when empty and in "Add More" mode)
  const [booths, setBooths] = useState("A1, A2, B1");
  const [times, setTimes] = useState<string[]>([new Date().toISOString().slice(0, 16)]);
  const [createErr, setCreateErr] = useState<string | null>(null);
  const [showAddForm, setShowAddForm] = useState(false);
  const [showGenerateModal, setShowGenerateModal] = useState(false);

  // Auto-assign state
  const [autoMsg, setAutoMsg] = useState<string | null>(null);

  const generateMutation = useMutation({
    mutationFn: (data: SlotGenerateRequest) => scheduleApi.generate(deployment.id, data),
    onSuccess: (res: SlotGenerateResult) => {
      qc.setQueryData(sKey, res.slots);
      setShowGenerateModal(false);
      setAutoMsg(`Generated ${res.generated} slot${res.generated !== 1 ? "s" : ""}${res.skipped > 0 ? ` (${res.skipped} already existed)` : ""}.`);
    },
    onError: (e: Error) => setAutoMsg(e.message),
  });

  const bulkMutation = useMutation({
    mutationFn: () =>
      scheduleApi.bulkCreate(deployment.id, {
        booths: booths.split(",").map((b) => b.trim()).filter(Boolean),
        slot_times: times.map((t) => new Date(t).toISOString()),
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: sKey });
      setCreateErr(null);
      setShowAddForm(false);
    },
    onError: (e: Error) => setCreateErr(e.message),
  });

  const updateMutation = useMutation({
    mutationFn: ({ slotId, panelistId }: { slotId: string; panelistId: string | null }) =>
      scheduleApi.update(deployment.id, slotId, { panelist_id: panelistId }),
    onSuccess: () => qc.invalidateQueries({ queryKey: sKey }),
    onError: (e: Error) => alert(e.message),
  });

  const deleteMutation = useMutation({
    mutationFn: (slotId: string) => scheduleApi.delete(deployment.id, slotId),
    onSuccess: () => qc.invalidateQueries({ queryKey: sKey }),
  });

  const autoAssignMutation = useMutation({
    mutationFn: () => scheduleApi.autoAssign(deployment.id, {}),
    onSuccess: (res: AutoAssignResult) => {
      qc.setQueryData(sKey, res.slots);
      setAutoMsg(
        res.assigned === 0
          ? bi("no_open_slots")
          : `Assigned ${res.assigned} slot${res.assigned !== 1 ? "s" : ""}${res.skipped > 0 ? ` (${res.skipped} skipped — time conflicts)` : ""}.`,
      );
    },
    onError: (e: Error) => setAutoMsg(e.message),
  });

  const clearMutation = useMutation({
    mutationFn: () => scheduleApi.clearAssignments(deployment.id),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: sKey });
      setAutoMsg(null);
    },
  });

  function addTime() {
    const last = times[times.length - 1];
    const next = last
      ? new Date(new Date(last).getTime() + 60 * 60 * 1000).toISOString().slice(0, 16)
      : new Date().toISOString().slice(0, 16);
    setTimes((t) => [...t, next]);
  }

  function exportCsv() {
    const header = ["time", "booth", "panelist_id", "panelist_name", "external_id", "status"];
    const rows = slots.map((sl) => [
      new Date(sl.slot_time).toISOString(),
      sl.booth_label,
      sl.panelist_id ?? "",
      sl.panelist_name ?? "",
      sl.panelist_external_id ?? "",
      sl.status,
    ]);
    const csv = [header, ...rows].map((r) => r.map((v) => `"${String(v).replace(/"/g, '""')}"`).join(",")).join("\n");
    const url = URL.createObjectURL(new Blob([csv], { type: "text/csv" }));
    const a = document.createElement("a");
    a.href = url;
    a.download = `schedule-${deployment.id.slice(0, 8)}.csv`;
    a.click();
    URL.revokeObjectURL(url);
  }

  // Build grid
  const slotTimes = [...new Set(slots.map((sl) => sl.slot_time))].sort();
  const boothLabels = [...new Set(slots.map((sl) => sl.booth_label))].sort();
  const grid: Record<string, Record<string, ScheduleSlotPublic>> = {};
  for (const sl of slots) {
    if (!grid[sl.slot_time]) grid[sl.slot_time] = {};
    grid[sl.slot_time][sl.booth_label] = sl;
  }

  // Summary counts
  const nOpen = slots.filter((sl) => sl.status === "open").length;
  const nAssigned = slots.filter((sl) => sl.status === "assigned").length;
  const nCompleted = slots.filter((sl) => sl.status === "completed").length;

  function boothUrl(booth: string) {
    if (!deployment.access_token) return "";
    return `${window.location.origin}/run/?token=${deployment.access_token}&booth=${encodeURIComponent(booth)}`;
  }

  async function copyBoothUrl(booth: string) {
    await navigator.clipboard.writeText(boothUrl(booth));
    alert(`Booth ${booth} link copied.`);
  }

  if (isLoading) return null;

  // Slot-creation form (reused for both initial and "Add More" cases)
  const slotForm = (
    <div style={{ display: "flex", flexDirection: "column", gap: 12, marginTop: slots.length > 0 ? 0 : 12 }}>
      <label style={s.label}>
        {bi("booths")} <span style={s.optional}>(comma-separated)</span>
        <input
          value={booths}
          onChange={(e) => setBooths(e.target.value)}
          placeholder="A1, A2, B1, B2"
          style={s.input}
        />
      </label>
      <div>
        <span style={s.label}>{bi("session_times_label")}</span>
        {times.map((t, i) => (
          <div key={i} style={{ display: "flex", gap: 8, marginBottom: 6 }}>
            <input
              type="datetime-local"
              value={t}
              onChange={(e) => setTimes((ts) => ts.map((v, j) => (j === i ? e.target.value : v)))}
              style={{ ...s.input, flex: 1 }}
            />
            {times.length > 1 && (
              <button onClick={() => setTimes((ts) => ts.filter((_, j) => j !== i))} style={s.btnDanger}>
                ✕
              </button>
            )}
          </div>
        ))}
        <button onClick={addTime} style={s.btnGhost}>+ {bi("add_time_slot")}</button>
      </div>
      {createErr && <p style={s.error}>{createErr}</p>}
      <div style={{ display: "flex", gap: 8 }}>
        <button onClick={() => bulkMutation.mutate()} disabled={bulkMutation.isPending} style={s.btnPrimary}>
          {bulkMutation.isPending ? bi("creating") : slots.length === 0 ? bi("generate_schedule_grid") : bi("add_slots")}
        </button>
        {slots.length > 0 && (
          <button onClick={() => setShowAddForm(false)} style={s.btnGhost}>{bi("cancel")}</button>
        )}
      </div>
    </div>
  );

  return (
    <SectionCard title={bi("in_booth_schedule")}>
      {slots.length === 0 && (
        <div>
          <p style={s.muted}>{bi("no_slots_yet")}</p>
          {slotForm}
        </div>
      )}

      {slots.length > 0 && (
        <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
          {/* Summary bar */}
          <div style={{ display: "flex", gap: 16, fontSize: "0.85rem", color: "#475569" }}>
            <span style={{ color: "#94a3b8" }}>{nOpen} open</span>
            <span style={{ color: "#16a34a", fontWeight: 600 }}>{nAssigned} assigned</span>
            <span style={{ color: "#64748b" }}>{nCompleted} completed</span>
            <span style={{ marginLeft: "auto", display: "flex", gap: 8 }}>
              <button onClick={exportCsv} style={{ ...s.btnGhost, fontSize: "0.78rem" }}>
                {bi("export_csv")}
              </button>
              {nAssigned > 0 && (
                <button
                  onClick={() => { if (confirm(`${bi("clear_assignments")}?`)) clearMutation.mutate(); }}
                  disabled={clearMutation.isPending}
                  style={{ ...s.btnDanger, fontSize: "0.78rem" }}
                >
                  {bi("clear_assignments")}
                </button>
              )}
            </span>
          </div>

          {/* Auto-assign toolbar */}
          <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
            <button
              onClick={() => { setAutoMsg(null); autoAssignMutation.mutate(); }}
              disabled={autoAssignMutation.isPending || nOpen === 0}
              style={s.btnPrimary}
            >
              {autoAssignMutation.isPending ? bi("assigning") : bi("auto_assign_panelists")}
            </button>
            {autoMsg && (
              <span style={{ fontSize: "0.82rem", color: autoMsg.includes("skipped") || autoMsg.includes("No open") ? "#b45309" : "#16a34a" }}>
                {autoMsg}
              </span>
            )}
          </div>

          {/* Grid */}
          <div style={{ overflowX: "auto" }}>
            <table style={cs.table}>
              <thead>
                <tr>
                  <th style={{ ...cs.th, minWidth: 130 }}>Time</th>
                  {boothLabels.map((b) => (
                    <th key={b} style={cs.th}>
                      <div>{b}</div>
                      {deployment.access_token && (
                        <button
                          onClick={() => copyBoothUrl(b)}
                          style={{ ...s.btnGhost, fontSize: "0.7rem", padding: "2px 6px", marginTop: 4 }}
                        >
                          {bi("copy_link_booth")}
                        </button>
                      )}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {slotTimes.map((t) => (
                  <tr key={t}>
                    <td style={{ ...cs.td, whiteSpace: "nowrap" }}>
                      {new Date(t).toLocaleString(undefined, {
                        month: "short", day: "numeric",
                        hour: "2-digit", minute: "2-digit",
                      })}
                    </td>
                    {boothLabels.map((b) => {
                      const slot = grid[t]?.[b];
                      if (!slot) return <td key={b} style={{ ...cs.td, color: "#aaa" }}>—</td>;
                      return (
                        <td
                          key={b}
                          style={{
                            ...cs.td,
                            background:
                              slot.status === "assigned" ? "#f0fdf4"
                              : slot.status === "completed" ? "#f1f5f9"
                              : "white",
                          }}
                        >
                          <select
                            value={slot.panelist_id ?? ""}
                            onChange={(e) =>
                              updateMutation.mutate({ slotId: slot.id, panelistId: e.target.value || null })
                            }
                            disabled={slot.status === "completed"}
                            style={{ fontSize: "0.8rem", width: "100%", padding: "2px 4px" }}
                          >
                            <option value="">— Open —</option>
                            {panelists.map((p) => (
                              <option key={p.id} value={p.id}>
                                {p.display_name ?? p.external_id ?? p.id.slice(0, 8)}
                              </option>
                            ))}
                          </select>
                          <div style={{ display: "flex", gap: 4, marginTop: 4, alignItems: "center" }}>
                            <span
                              style={{
                                fontSize: "0.68rem",
                                color:
                                  slot.status === "assigned" ? "#16a34a"
                                  : slot.status === "completed" ? "#64748b"
                                  : "#94a3b8",
                              }}
                            >
                              {slot.status}
                            </span>
                            {slot.status !== "completed" && (
                              <button
                                onClick={() => deleteMutation.mutate(slot.id)}
                                style={{ ...s.btnDanger, fontSize: "0.68rem", padding: "1px 4px", marginLeft: "auto" }}
                              >
                                ✕
                              </button>
                            )}
                          </div>
                        </td>
                      );
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {/* Add More Slots / Generate */}
          {showAddForm ? (
            slotForm
          ) : (
            <div style={{ display: "flex", gap: 8 }}>
              <button onClick={() => setShowAddForm(true)} style={{ ...s.btnGhost, alignSelf: "flex-start" }}>
                + {bi("add_more_slots")}
              </button>
              <button onClick={() => setShowGenerateModal(true)} style={{ ...s.btnGhost, alignSelf: "flex-start" }}>
                ⚡ {bi("generate_by_date_range")}
              </button>
            </div>
          )}
        </div>
      )}

      {showGenerateModal && (
        <SlotGenerateModal
          onClose={() => setShowGenerateModal(false)}
          onGenerate={(data) => generateMutation.mutate(data)}
          isPending={generateMutation.isPending}
          error={generateMutation.error instanceof Error ? generateMutation.error.message : null}
        />
      )}
    </SectionCard>
  );
}

// ── Slot Generate Modal ───────────────────────────────────────────────────────

const DOW_LABELS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];

function SlotGenerateModal({
  onClose,
  onGenerate,
  isPending,
  error,
}: {
  onClose: () => void;
  onGenerate: (data: SlotGenerateRequest) => void;
  isPending: boolean;
  error: string | null;
}) {
  const today = new Date().toISOString().slice(0, 10);
  const [startDate, setStartDate] = useState(today);
  const [endDate, setEndDate] = useState(today);
  const [dows, setDows] = useState<number[]>([0, 1, 2, 3, 4]); // Mon-Fri
  const [genTimes, setGenTimes] = useState(["09:00", "10:00"]);
  const [genBooths, setGenBooths] = useState("A1, A2");
  const [tz, setTz] = useState(Intl.DateTimeFormat().resolvedOptions().timeZone);
  const [timeInput, setTimeInput] = useState("");

  function toggleDow(d: number) {
    setDows((prev) => prev.includes(d) ? prev.filter((x) => x !== d) : [...prev, d].sort());
  }

  function addGenTime() {
    const t = timeInput.trim();
    if (t && /^\d{2}:\d{2}$/.test(t) && !genTimes.includes(t)) {
      setGenTimes((prev) => [...prev, t].sort());
    }
    setTimeInput("");
  }

  function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    onGenerate({
      start_date: startDate,
      end_date: endDate,
      days_of_week: dows,
      times: genTimes,
      booths: genBooths.split(",").map((b) => b.trim()).filter(Boolean),
      timezone: tz,
    });
  }

  return (
    <div style={mg.overlay} onClick={onClose}>
      <div style={mg.modal} onClick={(e) => e.stopPropagation()}>
        <div style={mg.header}>
          <h3 style={mg.title}>{bi("generate_slots_title")}</h3>
          <button onClick={onClose} style={mg.closeBtn}>✕</button>
        </div>
        <form onSubmit={handleSubmit} style={{ display: "flex", flexDirection: "column" as const, gap: 14 }}>
          <div style={mg.row2}>
            <label style={mg.label}>
              {bi("start_date")}
              <input type="date" value={startDate} onChange={(e) => setStartDate(e.target.value)} style={mg.input} required />
            </label>
            <label style={mg.label}>
              {bi("end_date")}
              <input type="date" value={endDate} min={startDate} onChange={(e) => setEndDate(e.target.value)} style={mg.input} required />
            </label>
          </div>

          <div>
            <span style={mg.label}>{bi("days_of_week")}</span>
            <div style={{ display: "flex", gap: 6, marginTop: 6 }}>
              {DOW_LABELS.map((label, i) => (
                <button
                  key={i} type="button"
                  onClick={() => toggleDow(i)}
                  style={{ ...mg.dowBtn, ...(dows.includes(i) ? mg.dowActive : {}) }}
                >{label}</button>
              ))}
            </div>
          </div>

          <div>
            <span style={mg.label}>{bi("session_times")} (HH:MM)</span>
            <div style={{ display: "flex", flexWrap: "wrap" as const, gap: 6, margin: "6px 0" }}>
              {genTimes.map((t) => (
                <span key={t} style={mg.timeChip}>
                  {t} <button type="button" onClick={() => setGenTimes((p) => p.filter((x) => x !== t))} style={mg.chipDel}>×</button>
                </span>
              ))}
            </div>
            <div style={{ display: "flex", gap: 8 }}>
              <input
                value={timeInput} onChange={(e) => setTimeInput(e.target.value)}
                onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); addGenTime(); } }}
                placeholder="14:30" style={{ ...mg.input, width: 90 }}
              />
              <button type="button" onClick={addGenTime} style={mg.btnSm}>Add</button>
            </div>
          </div>

          <label style={mg.label}>
            {bi("booths")} <span style={{ fontWeight: 400, color: "#9ca3af" }}>(comma-separated)</span>
            <input value={genBooths} onChange={(e) => setGenBooths(e.target.value)} style={mg.input} placeholder="A1, A2, B1" />
          </label>

          <label style={mg.label}>
            {bi("timezone")}
            <input value={tz} onChange={(e) => setTz(e.target.value)} style={mg.input} placeholder="Asia/Taipei" />
          </label>

          {error && <p style={{ color: "#dc2626", fontSize: 13, margin: 0 }}>{error}</p>}

          <div style={mg.footer}>
            <button type="button" onClick={onClose} style={mg.btnGhost}>{bi("cancel")}</button>
            <button type="submit" disabled={isPending || genTimes.length === 0 || dows.length === 0} style={mg.btnPrimary}>
              {isPending ? bi("generating") : bi("generate_slots")}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}

const mg: Record<string, React.CSSProperties> = {
  overlay: { position: "fixed" as const, inset: 0, background: "rgba(0,0,0,.4)", display: "flex", alignItems: "center", justifyContent: "center", zIndex: 1000 },
  modal: { background: "#fff", borderRadius: 12, width: "min(520px,96vw)", maxHeight: "90vh", overflowY: "auto" as const, padding: 24, boxShadow: "0 20px 60px rgba(0,0,0,.2)" },
  header: { display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 16 },
  title: { fontSize: 16, fontWeight: 700, color: "#111", margin: 0 },
  closeBtn: { background: "none", border: "none", fontSize: 18, cursor: "pointer", color: "#6b7280" },
  row2: { display: "grid", gridTemplateColumns: "1fr 1fr", gap: 12 },
  label: { display: "flex", flexDirection: "column" as const, gap: 4, fontSize: 12, fontWeight: 600, color: "#374151", textTransform: "uppercase" as const, letterSpacing: ".04em" },
  input: { padding: "7px 10px", border: "1px solid #d1d5db", borderRadius: 6, fontSize: 13, marginTop: 2 },
  dowBtn: { padding: "5px 10px", border: "1px solid #d1d5db", borderRadius: 6, background: "#f9fafb", color: "#374151", fontSize: 12, cursor: "pointer" },
  dowActive: { background: "#2563eb", color: "#fff", borderColor: "#2563eb" },
  timeChip: { display: "inline-flex", alignItems: "center", gap: 4, background: "#dbeafe", color: "#1d4ed8", fontSize: 12, padding: "2px 8px", borderRadius: 99 },
  chipDel: { background: "none", border: "none", cursor: "pointer", fontSize: 14, color: "#1d4ed8", lineHeight: 1, padding: 0 },
  btnSm: { padding: "6px 12px", background: "#e0e7ff", color: "#3730a3", border: "none", borderRadius: 6, fontSize: 12, cursor: "pointer" },
  footer: { display: "flex", justifyContent: "flex-end", gap: 10, paddingTop: 12, borderTop: "1px solid #e5e7eb" },
  btnGhost: { background: "transparent", border: "1px solid #d1d5db", borderRadius: 6, padding: "7px 14px", fontSize: 13, cursor: "pointer" },
  btnPrimary: { background: "#2563eb", color: "#fff", border: "none", borderRadius: 6, padding: "7px 14px", fontSize: 13, fontWeight: 600, cursor: "pointer" },
};

// ── Analytics section ─────────────────────────────────────────────────────────

const ANALYSIS_METHODS = [
  { value: "binomial_discrimination", label: "二項式辨別 (Binomial Discrimination)" },
  { value: "dprime_thurstonian", label: "d′ 瑟斯頓模型 (d′ Thurstonian)" },
  { value: "descriptive_stats", label: "描述統計 (Descriptive Statistics)" },
  { value: "anova_oneway", label: "單因子變異數分析 (One-way ANOVA, Hedonic)" },
  { value: "anova_mixed", label: "混合模型變異數分析 (Mixed-model ANOVA, QDA)" },
  { value: "cata_cochran", label: "CATA 科克倫Q (CATA — Cochran's Q)" },
  { value: "correspondence_analysis", label: "CATA 對應分析 (Correspondence Analysis)" },
  { value: "jar_penalty", label: "JAR 懲罰分析 (JAR — Penalty Analysis)" },
  { value: "spider_plot", label: "蜘蛛網圖 (Spider Plot, QDA)" },
  { value: "pca", label: "主成分分析雙標圖 (PCA Biplot, QDA)" },
  { value: "mfa", label: "MFA 多區塊分析 (MFA — Multi-block, QDA)" },
  { value: "friedman_rank", label: "弗里德曼排名檢定 (Friedman Rank Test)" },
  { value: "bradley_terry", label: "布雷德利-特里模型 (Bradley-Terry, Preference)" },
  { value: "preference_mapping", label: "偏好圖譜 (Preference Mapping, PREFMAP)" },
  { value: "tds_dominance_curves", label: "TDS 主導性曲線 (TDS — Dominance Curves)" },
  { value: "tcata_curves", label: "TCATA 引用比例曲線 (TCATA — Citation Curves)" },
  { value: "ti_parameters", label: "TI 參數與均值曲線 (TI — Parameters & Mean Curve)" },
  { value: "dfc", label: "對照差異分析 (DFC — Dunnett vs Control)" },
  { value: "text_frequency", label: "文字頻率 (Text — Word Frequency)" },
];

function AnalyticsSection({
  studyId,
  version,
}: {
  studyId: string;
  version: StudyVersionSummary;
}) {
  const qc = useQueryClient();
  const aKey = ["analyses", version.id];

  const { data: analyses = [] } = useQuery<AnalysisPublic[]>({
    queryKey: aKey,
    queryFn: () => analysesApi.list(version.id),
    enabled: version.status === "locked",
    refetchInterval: (query) => {
      const data = query.state.data as AnalysisPublic[] | undefined;
      const hasInFlight = data?.some(
        (a) => a.status === "queued" || a.status === "running"
      );
      return hasInFlight ? 2000 : false;
    },
  });

  const { data: deployments = [] } = useQuery<DeploymentPublic[]>({
    queryKey: ["deployments", studyId, version.version_no],
    queryFn: () => deploymentsApi.list(studyId, version.version_no),
    enabled: version.status === "locked",
  });

  const [form, setForm] = useState({
    method: "binomial_discrimination",
    deploymentId: "",
    testType: "triangle",
    chanceLevel: "0.333",
    alpha: "0.05",
    questionCode: "",
    jarQuestionCode: "",
    hedonicQuestionCode: "",
    nComponents: "2",
    attributeCodes: "",
    // MFA
    mfaBlocks: "Panel A: q1, q2\nPanel B: q3, q4",
    // Preference mapping
    qdaQuestionCodes: "",
    prefmapModel: "vector",
  });
  const [submitError, setSubmitError] = useState<string | null>(null);

  const DISC_METHODS = ["binomial_discrimination", "dprime_thurstonian"];
  const BIPLOT_METHODS = ["spider_plot", "pca"];
  const isJar    = form.method === "jar_penalty";
  const isCA     = form.method === "correspondence_analysis";
  const isBiplot = BIPLOT_METHODS.includes(form.method);
  const isMfa    = form.method === "mfa";
  const isPrefmap = form.method === "preference_mapping";

  function parseMfaBlocks(text: string): Record<string, string[]> {
    const out: Record<string, string[]> = {};
    for (const line of text.split("\n")) {
      const ci = line.indexOf(":");
      if (ci < 0) continue;
      const name = line.slice(0, ci).trim();
      const codes = line.slice(ci + 1).split(",").map((s) => s.trim()).filter(Boolean);
      if (name && codes.length > 0) out[name] = codes;
    }
    return out;
  }

  const submitMutation = useMutation({
    mutationFn: () =>
      analysesApi.submit({
        study_version_id: version.id,
        deployment_id: form.deploymentId || undefined,
        method: form.method,
        parameters: {
          alpha: Number(form.alpha),
          ...(DISC_METHODS.includes(form.method)
            ? {
                test_type: form.testType,
                ...(form.chanceLevel ? { chance_level: Number(form.chanceLevel) } : {}),
              }
            : {}),
          ...(isJar
            ? {
                jar_question_code: form.jarQuestionCode,
                hedonic_question_code: form.hedonicQuestionCode,
              }
            : isMfa
            ? {
                blocks: parseMfaBlocks(form.mfaBlocks),
                n_components: Number(form.nComponents),
              }
            : isPrefmap
            ? {
                qda_question_codes: form.qdaQuestionCodes
                  .split(",").map((s) => s.trim()).filter(Boolean),
                ...(form.hedonicQuestionCode
                  ? { hedonic_question_code: form.hedonicQuestionCode }
                  : {}),
                model: form.prefmapModel,
                n_components: Number(form.nComponents),
              }
            : isBiplot
            ? {
                question_codes: form.attributeCodes
                  .split(",").map((s) => s.trim()).filter(Boolean),
                ...(form.method === "pca" ? { n_components: Number(form.nComponents) } : {}),
              }
            : form.questionCode
            ? { question_code: form.questionCode }
            : {}),
          ...(isCA ? { n_components: Number(form.nComponents) } : {}),
        },
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: aKey });
      setSubmitError(null);
    },
    onError: (err: Error) => setSubmitError(err.message),
  });

  if (version.status !== "locked") {
    return (
      <SectionCard title={bi("analyses")}>
        <p style={s.muted}>{bi("lock_first_analytics")}</p>
      </SectionCard>
    );
  }

  return (
    <SectionCard title={bi("analyses")}>
      {/* Past analyses */}
      {analyses.length > 0 && (
        <div style={{ marginBottom: "1.25rem" }}>
          {analyses.map((a) => (
            <AnalysisRow key={a.id} analysis={a} />
          ))}
        </div>
      )}
      {analyses.length === 0 && (
        <p style={s.muted}>{bi("no_analysis_yet")}</p>
      )}

      {analyses.some((a) => a.status === "completed") && (
        <div style={{ marginBottom: "1rem" }}>
          <StudyReportButton versionId={version.id} />
        </div>
      )}

      {/* Submit form */}
      <div style={{ borderTop: analyses.length > 0 ? "1px solid #e5e7eb" : "none", paddingTop: analyses.length > 0 ? "1rem" : 0 }}>
        <p style={{ ...s.muted, fontWeight: 600, marginBottom: "0.75rem" }}>{bi("run_new_analysis")}</p>
        <div style={{ display: "flex", flexDirection: "column" as const, gap: "0.75rem", maxWidth: 480 }}>
          <label style={s.label}>
            {bi("method")}
            <select
              value={form.method}
              onChange={(e) => setForm((f) => ({ ...f, method: e.target.value }))}
              style={s.input}
            >
              {ANALYSIS_METHODS.map((m) => (
                <option key={m.value} value={m.value}>{m.label}</option>
              ))}
            </select>
          </label>
          {DISC_METHODS.includes(form.method) && (
            <label style={s.label}>
              {bi("test_type")}
              <select
                value={form.testType}
                onChange={(e) => {
                  const t = e.target.value;
                  const defaults: Record<string, string> = {
                    triangle: "0.333", duo_trio: "0.5", tetrad: "0.333",
                    two_afc: "0.5", three_afc: "0.333",
                  };
                  setForm((f) => ({ ...f, testType: t, chanceLevel: defaults[t] ?? "0.333" }));
                }}
                style={s.input}
              >
                <option value="triangle">三角測試 (Triangle, p=1/3)</option>
                <option value="duo_trio">雙三角測試 (Duo-Trio, p=1/2)</option>
                <option value="tetrad">四組測試 (Tetrad, p=1/3)</option>
                <option value="two_afc">二選一 (2-AFC, p=1/2)</option>
                <option value="three_afc">三選一 (3-AFC, p=1/3)</option>
              </select>
            </label>
          )}
          <label style={s.label}>
            {bi("deployment_filter")} <span style={s.optional}>(篩選單一部署 / filter to one deployment)</span>
            <select
              value={form.deploymentId}
              onChange={(e) => setForm((f) => ({ ...f, deploymentId: e.target.value }))}
              style={s.input}
            >
              <option value="">{bi("all_deployments")}</option>
              {deployments.map((d) => (
                <option key={d.id} value={d.id}>{d.name} ({d.status})</option>
              ))}
            </select>
          </label>
          <div style={{ display: "flex", gap: 12 }}>
            {DISC_METHODS.includes(form.method) && (
              <label style={{ ...s.label, flex: 1 }}>
                {bi("chance_level")} <span style={s.optional}>(依測試類型自動填入 / auto-filled from test type)</span>
                <input
                  type="number"
                  step="0.001"
                  min="0"
                  max="1"
                  value={form.chanceLevel}
                  onChange={(e) => setForm((f) => ({ ...f, chanceLevel: e.target.value }))}
                  style={s.input}
                />
              </label>
            )}
            <label style={{ ...s.label, flex: 1 }}>
              {bi("alpha_label")}
              <input
                type="number"
                step="0.01"
                min="0"
                max="1"
                value={form.alpha}
                onChange={(e) => setForm((f) => ({ ...f, alpha: e.target.value }))}
                style={s.input}
              />
            </label>
          </div>

          {/* Method-specific parameter inputs */}
          {isJar ? (
            <>
              <label style={s.label}>
                {bi("jar_question_code")}
                <input
                  value={form.jarQuestionCode}
                  onChange={(e) => setForm((f) => ({ ...f, jarQuestionCode: e.target.value }))}
                  placeholder="e.g. sweetness_jar"
                  style={s.input}
                />
              </label>
              <label style={s.label}>
                {bi("hedonic_question_code")}
                <input
                  value={form.hedonicQuestionCode}
                  onChange={(e) => setForm((f) => ({ ...f, hedonicQuestionCode: e.target.value }))}
                  placeholder="e.g. overall_liking"
                  style={s.input}
                />
              </label>
            </>
          ) : isMfa ? (
            <>
              <label style={s.label}>
                {bi("mfa_blocks")} <span style={s.optional}>(one block per line: Block Name: q1, q2, q3)</span>
                <textarea
                  value={form.mfaBlocks}
                  onChange={(e) => setForm((f) => ({ ...f, mfaBlocks: e.target.value }))}
                  rows={4}
                  placeholder={"Panel A: sweetness, bitterness, umami\nPanel B: fruity, floral, herbal"}
                  style={{ ...s.input, fontFamily: "monospace", fontSize: "0.8rem", resize: "vertical" }}
                />
              </label>
            </>
          ) : isPrefmap ? (
            <>
              <label style={s.label}>
                {bi("qda_question_codes")} <span style={s.optional}>(comma-separated; blank = all numeric)</span>
                <input
                  value={form.qdaQuestionCodes}
                  onChange={(e) => setForm((f) => ({ ...f, qdaQuestionCodes: e.target.value }))}
                  placeholder="e.g. sweetness, bitterness, fruity"
                  style={s.input}
                />
              </label>
              <label style={s.label}>
                {bi("consumer_hedonic_question")} <span style={s.optional}>(blank = all numeric)</span>
                <input
                  value={form.hedonicQuestionCode}
                  onChange={(e) => setForm((f) => ({ ...f, hedonicQuestionCode: e.target.value }))}
                  placeholder="e.g. overall_liking"
                  style={s.input}
                />
              </label>
              <label style={s.label}>
                {bi("prefmap_model")}
                <select
                  value={form.prefmapModel}
                  onChange={(e) => setForm((f) => ({ ...f, prefmapModel: e.target.value }))}
                  style={s.input}
                >
                  <option value="vector">{bi("prefmap_vector")}</option>
                  <option value="ideal">{bi("prefmap_ideal")}</option>
                </select>
              </label>
            </>
          ) : isBiplot ? (
            <label style={s.label}>
              {bi("attribute_codes")} <span style={s.optional}>(comma-separated, blank = all numeric)</span>
              <input
                value={form.attributeCodes}
                onChange={(e) => setForm((f) => ({ ...f, attributeCodes: e.target.value }))}
                placeholder="e.g. sweetness, bitterness, fruity"
                style={s.input}
              />
            </label>
          ) : (
            <label style={s.label}>
              {bi("question_code_optional")} <span style={s.optional}>({bi("optional")})</span>
              <input
                value={form.questionCode}
                onChange={(e) => setForm((f) => ({ ...f, questionCode: e.target.value }))}
                placeholder="Leave blank for all questions"
                style={s.input}
              />
            </label>
          )}

          {/* n_components for CA, PCA, MFA, preference mapping */}
          {(isCA || form.method === "pca" || isMfa || isPrefmap) && (
            <label style={s.label}>
              {bi("components")}
              <input
                type="number"
                min="2"
                max="10"
                value={form.nComponents}
                onChange={(e) => setForm((f) => ({ ...f, nComponents: e.target.value }))}
                style={s.input}
              />
            </label>
          )}
          {submitError && <p style={s.error}>{submitError}</p>}
          <button
            onClick={() => submitMutation.mutate()}
            disabled={submitMutation.isPending}
            style={s.btnPrimary}
          >
            {submitMutation.isPending ? bi("submitting") : bi("run_analysis")}
          </button>
        </div>
      </div>
    </SectionCard>
  );
}

function AnalysisRow({ analysis }: { analysis: AnalysisPublic }) {
  const [expanded, setExpanded] = useState(false);

  const statusColor: Record<string, React.CSSProperties> = {
    queued:    { background: "#f3f4f6", color: "#6b7280" },
    running:   { background: "#dbeafe", color: "#1d4ed8" },
    completed: { background: "#d1fae5", color: "#065f46" },
    failed:    { background: "#fee2e2", color: "#991b1b" },
  };

  return (
    <div style={{ borderBottom: "1px solid #f3f4f6", paddingBottom: "0.5rem", marginBottom: "0.5rem" }}>
      <div style={{ display: "flex", alignItems: "center", gap: 10, cursor: analysis.status === "completed" ? "pointer" : "default" }}
           onClick={() => analysis.status === "completed" && setExpanded((x) => !x)}>
        <span style={{ ...s.typeTag, ...(statusColor[analysis.status] ?? {}) }}>
          {analysis.status}
        </span>
        <span style={{ flex: 1, fontSize: "0.875rem", fontWeight: 500 }}>
          {ANALYSIS_METHODS.find((m) => m.value === analysis.method)?.label ?? analysis.method}
        </span>
        <span style={{ ...s.muted, fontSize: "0.75rem" }}>
          {new Date(analysis.created_at).toLocaleString()}
        </span>
        {analysis.status === "running" && (
          <span style={{ ...s.muted, fontSize: "0.75rem" }}>
            {Math.round(analysis.progress * 100)}%
          </span>
        )}
        {analysis.status === "completed" && (
          <span style={{ ...s.muted, fontSize: "0.75rem" }}>{expanded ? "▲" : "▼"}</span>
        )}
      </div>

      {analysis.status === "failed" && (
        <p style={{ ...s.error, fontSize: "0.75rem", marginTop: 4 }}>{analysis.error_detail}</p>
      )}

      {analysis.status === "completed" && (
        <div onClick={(e) => e.stopPropagation()} style={{ marginTop: 6 }}>
          <AnalysisPdfButton analysisId={analysis.id} />
        </div>
      )}

      {expanded && analysis.result && (
        <AnalysisResult method={analysis.method} result={analysis.result} />
      )}
    </div>
  );
}

function AnalysisPdfButton({ analysisId }: { analysisId: string }) {
  const [exportId, setExportId] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState<string | null>(null);
  const [downloading, setDownloading] = useState(false);
  const [fmt, setFmt] = useState<"pdf" | "pptx">("pdf");

  const { data: exportJob } = useQuery<ExportPublic>({
    queryKey: ["export", exportId],
    queryFn: () => exportsApi.get(exportId!),
    enabled: !!exportId,
    refetchInterval: (query) => {
      const d = query.state.data as ExportPublic | undefined;
      return d?.status === "queued" || d?.status === "running" ? 2000 : false;
    },
  });

  async function handleExport() {
    setSubmitting(true);
    setSubmitError(null);
    try {
      const job = await exportsApi.submit({
        resource_type: "analysis",
        resource_id: analysisId,
        export_type: fmt,
      });
      setExportId(job.id);
    } catch (e: unknown) {
      setSubmitError(e instanceof Error ? e.message : bi("export_failed"));
    } finally {
      setSubmitting(false);
    }
  }

  async function handleDownload() {
    if (!exportJob?.id) return;
    setDownloading(true);
    setSubmitError(null);
    try {
      await exportsApi.download(exportJob.id, `report_${analysisId.slice(0, 8)}.${fmt}`);
    } catch (e: unknown) {
      setSubmitError(e instanceof Error ? e.message : bi("export_failed"));
    } finally {
      setDownloading(false);
    }
  }

  const isRunning = exportJob?.status === "queued" || exportJob?.status === "running";
  const isDone = exportJob?.status === "completed";
  const isFailed = exportJob?.status === "failed";

  return (
    <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
      {!exportId && (
        <>
          <select value={fmt} onChange={(e) => setFmt(e.target.value as "pdf" | "pptx")}
            style={{ ...s.input, fontSize: "0.75rem", padding: "2px 4px" }}>
            <option value="pdf">PDF</option>
            <option value="pptx">PowerPoint (.pptx)</option>
          </select>
          <button onClick={handleExport} disabled={submitting} style={{ ...s.btnGhost, fontSize: "0.78rem", padding: "0.25rem 0.6rem" }}>
            {submitting ? bi("queuing") : bi("export_pdf")}
          </button>
        </>
      )}
      {isRunning && <span style={{ ...s.muted, fontSize: "0.75rem" }}>{bi("generating_pdf")}</span>}
      {isDone && exportJob?.id && (
        <button
          onClick={handleDownload}
          disabled={downloading}
          style={{ ...s.btnGhost, fontSize: "0.78rem", padding: "0.25rem 0.6rem", color: "#2563eb" }}
        >
          {downloading ? bi("queuing") : `${bi("download_pdf")} ↓`}
        </button>
      )}
      {isFailed && (
        <>
          <span style={{ ...s.error, fontSize: "0.75rem" }}>{exportJob?.error_detail ?? bi("error_occurred")}</span>
          <button onClick={() => setExportId(null)} style={{ ...s.btnGhost, fontSize: "0.75rem", padding: "0.2rem 0.5rem" }}>{bi("retry")}</button>
        </>
      )}
      {submitError && <span style={{ ...s.error, fontSize: "0.75rem" }}>{submitError}</span>}
    </div>
  );
}

function StudyReportButton({ versionId }: { versionId: string }) {
  const [exportId, setExportId] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState<string | null>(null);
  const [downloading, setDownloading] = useState(false);
  const [fmt, setFmt] = useState<"pdf" | "docx" | "xlsx">("pdf");

  const { data: exportJob } = useQuery<ExportPublic>({
    queryKey: ["export", exportId],
    queryFn: () => exportsApi.get(exportId!),
    enabled: !!exportId,
    refetchInterval: (query) => {
      const d = query.state.data as ExportPublic | undefined;
      return d?.status === "queued" || d?.status === "running" ? 2000 : false;
    },
  });

  async function handleExport() {
    setSubmitting(true);
    setSubmitError(null);
    try {
      const job = await exportsApi.submit({
        resource_type: "study_version",
        resource_id: versionId,
        export_type: fmt,
      });
      setExportId(job.id);
    } catch (e: unknown) {
      setSubmitError(e instanceof Error ? e.message : bi("export_failed"));
    } finally {
      setSubmitting(false);
    }
  }

  async function handleDownload() {
    if (!exportJob?.id) return;
    setDownloading(true);
    setSubmitError(null);
    try {
      await exportsApi.download(exportJob.id, `study_report_${versionId.slice(0, 8)}.${fmt}`);
    } catch (e: unknown) {
      setSubmitError(e instanceof Error ? e.message : bi("export_failed"));
    } finally {
      setDownloading(false);
    }
  }

  const isRunning = exportJob?.status === "queued" || exportJob?.status === "running";
  const isDone = exportJob?.status === "completed";
  const isFailed = exportJob?.status === "failed";

  return (
    <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
      {!exportId && (
        <>
          <select value={fmt} onChange={(e) => setFmt(e.target.value as "pdf" | "docx" | "xlsx")}
            style={{ ...s.input, fontSize: "0.8rem", padding: "3px 6px" }}>
            <option value="pdf">PDF</option>
            <option value="docx">Word (.docx)</option>
            <option value="xlsx">Excel (.xlsx)</option>
          </select>
          <button onClick={handleExport} disabled={submitting} style={{ ...s.btnGhost, fontSize: "0.8rem" }}>
            {submitting ? bi("queuing") : `${bi("download_study_report")} (${fmt.toUpperCase()})`}
          </button>
        </>
      )}
      {isRunning && <span style={{ ...s.muted, fontSize: "0.8rem" }}>{bi("generating_report")}</span>}
      {isDone && exportJob?.id && (
        <button
          onClick={handleDownload}
          disabled={downloading}
          style={{ ...s.btnPrimary, fontSize: "0.8rem" }}
        >
          {downloading ? bi("queuing") : `${bi("download_study_report")} ↓`}
        </button>
      )}
      {isFailed && (
        <>
          <span style={{ ...s.error, fontSize: "0.8rem" }}>{exportJob?.error_detail ?? bi("error_occurred")}</span>
          <button onClick={() => setExportId(null)} style={{ ...s.btnGhost, fontSize: "0.8rem" }}>{bi("retry")}</button>
        </>
      )}
      {submitError && <span style={{ ...s.error, fontSize: "0.8rem" }}>{submitError}</span>}
    </div>
  );
}

// ── Scheduled Reports section ─────────────────────────────────────────────────

function ScheduledReportsSection({ version }: { version: StudyVersionSummary }) {
  const qc = useQueryClient();
  const srKey = ["scheduled-reports", version.id];
  const { data: reports = [] } = useQuery<ScheduledReportPublic[]>({
    queryKey: srKey,
    queryFn: () => scheduledReportsApi.list(version.id),
    enabled: version.status === "locked",
  });

  const [showModal, setShowModal] = useState(false);
  const [name, setName] = useState("");
  const [fmt, setFmt] = useState<"pdf" | "docx" | "csv">("pdf");
  const [freq, setFreq] = useState<"daily" | "weekly" | "monthly">("weekly");
  const [recipientsRaw, setRecipientsRaw] = useState("");
  const [firstRun, setFirstRun] = useState("");
  const [saveErr, setSaveErr] = useState<string | null>(null);

  const createMutation = useMutation({
    mutationFn: () => {
      const recipients = recipientsRaw.split(/[,\s]+/).map((r) => r.trim()).filter(Boolean);
      const data: ScheduledReportCreate = {
        study_version_id: version.id,
        name,
        format: fmt,
        frequency: freq,
        recipients,
        first_run_at: new Date(firstRun).toISOString(),
      };
      return scheduledReportsApi.create(data);
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: srKey });
      setShowModal(false);
      setName(""); setRecipientsRaw(""); setFirstRun(""); setSaveErr(null);
    },
    onError: (e: unknown) => setSaveErr(e instanceof Error ? e.message : bi("error_occurred")),
  });

  const toggleMutation = useMutation({
    mutationFn: ({ id, is_active }: { id: string; is_active: boolean }) =>
      scheduledReportsApi.update(id, { is_active }),
    onSuccess: () => qc.invalidateQueries({ queryKey: srKey }),
  });

  const deleteMutation = useMutation({
    mutationFn: (id: string) => scheduledReportsApi.delete(id),
    onSuccess: () => qc.invalidateQueries({ queryKey: srKey }),
  });

  if (version.status !== "locked") {
    return (
      <SectionCard title={bi("scheduled_reports_section")}>
        <p style={s.muted}>{bi("lock_first_scheduled")}</p>
      </SectionCard>
    );
  }

  const srStyle: Record<string, React.CSSProperties> = {
    row: { display: "flex", alignItems: "center", gap: 8, padding: "6px 0", borderBottom: "1px solid #f3f4f6" },
    badge: { fontSize: 10, fontWeight: 700, padding: "2px 6px", borderRadius: 4, background: "#d1fae5", color: "#065f46" },
    badgeOff: { fontSize: 10, fontWeight: 700, padding: "2px 6px", borderRadius: 4, background: "#f3f4f6", color: "#6b7280" },
    label: { flex: 1, fontSize: 13 },
    sub: { fontSize: 11, color: "#6b7280" },
  };

  return (
    <SectionCard title={bi("scheduled_reports_section")}>
      {reports.map((r) => (
        <div key={r.id} style={srStyle.row}>
          <span style={r.is_active ? srStyle.badge : srStyle.badgeOff}>
            {r.is_active ? bi("active") : bi("pause")}
          </span>
          <div style={srStyle.label}>
            <strong>{r.name}</strong>
            <div style={srStyle.sub}>
              {r.format.toUpperCase()} · {r.frequency} · next: {new Date(r.next_run_at).toLocaleString()}
            </div>
            {r.recipients.length > 0 && (
              <div style={srStyle.sub}>To: {r.recipients.join(", ")}</div>
            )}
          </div>
          <button
            onClick={() => toggleMutation.mutate({ id: r.id, is_active: !r.is_active })}
            style={{ ...s.btnGhost, fontSize: "0.75rem", padding: "2px 8px" }}
          >
            {r.is_active ? bi("pause") : bi("resume")}
          </button>
          <button
            onClick={() => { if (confirm(`${bi("delete")} ${bi("scheduled_reports_section")}?`)) deleteMutation.mutate(r.id); }}
            style={{ ...s.btnGhost, fontSize: "0.75rem", padding: "2px 8px", color: "#dc2626" }}
          >
            {bi("delete")}
          </button>
        </div>
      ))}
      {reports.length === 0 && <p style={s.muted}>{bi("no_scheduled_reports")}</p>}

      <button onClick={() => setShowModal(true)} style={{ ...s.btnPrimary, marginTop: 12, fontSize: "0.85rem" }}>
        + {bi("new_scheduled_report")}
      </button>

      {showModal && (
        <div style={{ position: "fixed", inset: 0, background: "rgba(0,0,0,.45)", display: "flex", alignItems: "center", justifyContent: "center", zIndex: 50 }}
          role="dialog" aria-modal="true" aria-label={zh("new_scheduled_report")}>
          <div style={{ background: "#fff", borderRadius: 10, padding: 28, width: 440, maxWidth: "94vw", boxShadow: "0 8px 32px rgba(0,0,0,.18)" }}>
            <h3 style={{ margin: "0 0 16px", fontSize: 16 }}>{bi("new_scheduled_report")}</h3>
            <label style={s.label}>{bi("report_name")}</label>
            <input value={name} onChange={(e) => setName(e.target.value)} placeholder="Weekly Panel Summary"
              style={{ ...s.input, marginBottom: 10 }} />
            <div style={{ display: "flex", gap: 8, marginBottom: 10 }}>
              <div style={{ flex: 1 }}>
                <label style={s.label}>{bi("format")}</label>
                <select value={fmt} onChange={(e) => setFmt(e.target.value as typeof fmt)} style={s.input}>
                  <option value="pdf">PDF</option>
                  <option value="docx">Word (.docx)</option>
                  <option value="csv">CSV</option>
                </select>
              </div>
              <div style={{ flex: 1 }}>
                <label style={s.label}>{bi("frequency_label")}</label>
                <select value={freq} onChange={(e) => setFreq(e.target.value as typeof freq)} style={s.input}>
                  <option value="daily">Daily</option>
                  <option value="weekly">Weekly</option>
                  <option value="monthly">Monthly</option>
                </select>
              </div>
            </div>
            <label style={s.label}>{bi("first_run_at")}</label>
            <input type="datetime-local" value={firstRun} onChange={(e) => setFirstRun(e.target.value)}
              style={{ ...s.input, marginBottom: 10 }} />
            <label style={s.label}>{bi("recipients")} (comma-separated emails)</label>
            <input value={recipientsRaw} onChange={(e) => setRecipientsRaw(e.target.value)}
              placeholder="alice@lab.com, bob@lab.com"
              style={{ ...s.input, marginBottom: 16 }} />
            {saveErr && <p style={{ ...s.error, marginBottom: 8 }}>{saveErr}</p>}
            <div style={{ display: "flex", gap: 8, justifyContent: "flex-end" }}>
              <button onClick={() => { setShowModal(false); setSaveErr(null); }} style={s.btnGhost}>{bi("cancel")}</button>
              <button
                disabled={!name || !firstRun || createMutation.isPending}
                onClick={() => createMutation.mutate()}
                style={s.btnPrimary}
              >
                {createMutation.isPending ? bi("saving") : bi("create")}
              </button>
            </div>
          </div>
        </div>
      )}
    </SectionCard>
  );
}

function AnalysisResult({
  method,
  result,
}: {
  method: string;
  result: Record<string, unknown>;
}) {
  if (method === "descriptive_stats") {
    const tables = result.tables as Array<Record<string, unknown>> | undefined;
    return (
      <div style={{ marginTop: 8, overflowX: "auto" as const }}>
        <table style={{ width: "100%", fontSize: "0.8rem", borderCollapse: "collapse" as const }}>
          <thead>
            <tr style={{ background: "#f9fafb" }}>
              {["Question", "Sample", "N", "Mean", "SD"].map((h) => (
                <th key={h} style={{ padding: "4px 8px", textAlign: "left" as const, borderBottom: "1px solid #e5e7eb", fontWeight: 600, color: "#374151" }}>{h}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {(tables ?? []).map((row, i) => (
              <tr key={i} style={{ borderBottom: "1px solid #f3f4f6" }}>
                <td style={tdStyle}>{String(row.question_code ?? "—")}</td>
                <td style={tdStyle}>{String(row.sample_internal_code ?? "—")}</td>
                <td style={tdStyle}>{String(row.n ?? "—")}</td>
                <td style={tdStyle}>{typeof row.mean === "number" ? row.mean.toFixed(3) : "—"}</td>
                <td style={tdStyle}>{typeof row.sd === "number" ? row.sd.toFixed(3) : "—"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    );
  }

  if (method === "anova_oneway") return <AnovaResult result={result} />;
  if (method === "anova_mixed") return <MixedAnovaResult result={result} />;
  if (method === "cata_cochran") return <CataResult result={result} />;
  if (method === "correspondence_analysis") return <CorrespondenceResult result={result} />;
  if (method === "jar_penalty") return <JarPenaltyResult result={result} />;
  if (method === "spider_plot") return <SpiderResult result={result} />;
  if (method === "pca") return <PcaResult result={result} />;
  if (method === "mfa") return <MfaResult result={result} />;
  if (method === "friedman_rank") return <FriedmanResult result={result} />;
  if (method === "bradley_terry") return <BradleyTerryResult result={result} />;
  if (method === "preference_mapping") return <PrefmapResult result={result} />;
  if (method === "tds_dominance_curves") return <TdsCurvesResult result={result} />;
  if (method === "tcata_curves") return <TcataCurvesResult result={result} />;
  if (method === "ti_parameters") return <TiParametersResult result={result} />;
  if (method === "dfc") return <DfcResult result={result} />;
  if (method === "text_frequency") return <TextFrequencyResult result={result} />;

  // binomial_discrimination or dprime_thurstonian
  const n_total = result.n_total as number | undefined;
  const n_correct = result.n_correct as number | undefined;
  const p_value = result.p_value as number | undefined;
  const significant = result.significant as boolean | undefined;
  const d_prime = result.d_prime as number | undefined;

  return (
    <div style={{ display: "flex", flexWrap: "wrap" as const, gap: "0.75rem 1.5rem", marginTop: 10, padding: "0.75rem", background: "#f9fafb", borderRadius: 6 }}>
      <Stat label="N Total" value={n_total ?? "—"} />
      <Stat label="N Correct" value={n_correct ?? "—"} />
      <Stat label="p-value" value={typeof p_value === "number" ? p_value.toFixed(4) : "—"} />
      <Stat
        label={bi("significant")}
        value={significant === undefined ? "—" : significant ? bi("yes_check") : bi("no")}
        highlight={significant === true ? "green" : significant === false ? "red" : undefined}
      />
      {d_prime !== undefined && (
        <Stat label="d′" value={typeof d_prime === "number" ? d_prime.toFixed(3) : "—"} />
      )}
    </div>
  );
}

// ── ANOVA visualization ───────────────────────────────────────────────────────

function AnovaResult({ result }: { result: Record<string, unknown> }) {
  type DescRow = { n: number; mean: number; sd: number | null };
  type TukeyRow = { group1: string; group2: string; mean_diff: number; p_adj: number; significant: boolean };

  const descriptive = result.descriptive as Record<string, DescRow>;
  const tukey = (result.tukey_hsd as TukeyRow[]) ?? [];
  const fStat = result.f_statistic as number;
  const pValue = result.p_value as number;
  const significant = result.significant as boolean;

  const samples = Object.keys(descriptive);
  const maxBar = Math.max(...samples.map((s) => descriptive[s].mean + (descriptive[s].sd ?? 0)), 0.01);

  return (
    <div style={{ marginTop: 10 }}>
      <div style={cs.statRow}>
        <Stat label="F-statistic" value={fStat.toFixed(4)} />
        <Stat label="p-value" value={pValue.toFixed(4)} />
        <Stat label={bi("significant")} value={significant ? bi("yes_check") : bi("no")} highlight={significant ? "green" : "red"} />
      </div>

      <p style={cs.chartLabel}>Mean Score by Sample</p>
      {samples.map((sample) => {
        const { n, mean, sd } = descriptive[sample];
        const barW = (mean / maxBar) * 100;
        const sdW = sd != null ? (sd / maxBar) * 100 : 0;
        return (
          <div key={sample} style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 5 }}>
            <span style={{ width: 90, fontSize: "0.78rem", fontWeight: 600, textAlign: "right" as const, color: "#374151", flexShrink: 0 }}>{sample}</span>
            <div style={{ flex: 1, position: "relative", height: 20, background: "#f3f4f6", borderRadius: 3 }}>
              <div style={{ width: `${barW}%`, height: "100%", background: "#3b82f6", borderRadius: 3 }} />
              {sd != null && (
                <div style={{
                  position: "absolute",
                  top: 4, bottom: 4,
                  left: `${barW}%`,
                  width: `${sdW}%`,
                  borderLeft: "2px solid #1d4ed8",
                  borderRight: "2px solid #1d4ed8",
                  borderTop: "2px solid #1d4ed8",
                  borderBottom: "2px solid #1d4ed8",
                }} />
              )}
            </div>
            <span style={{ fontSize: "0.78rem", color: "#374151", minWidth: 80, flexShrink: 0 }}>
              {mean.toFixed(2)}{sd != null ? ` ±${sd.toFixed(2)}` : ""} <span style={{ color: "#9ca3af" }}>n={n}</span>
            </span>
          </div>
        );
      })}

      {tukey.length > 0 && (
        <>
          <p style={{ ...cs.chartLabel, marginTop: 16 }}>Tukey HSD Post-hoc</p>
          <table style={cs.table}>
            <thead><tr>
              {["Group 1", "Group 2", "Δ Mean", "p_adj", ""].map((h) => <th key={h} style={cs.th}>{h}</th>)}
            </tr></thead>
            <tbody>
              {tukey.map((row, i) => (
                <tr key={i} style={{ background: row.significant ? "#f0fdf4" : undefined }}>
                  <td style={cs.td}>{row.group1}</td>
                  <td style={cs.td}>{row.group2}</td>
                  <td style={cs.td}>{row.mean_diff > 0 ? "+" : ""}{row.mean_diff.toFixed(3)}</td>
                  <td style={cs.td}>{row.p_adj.toFixed(4)}</td>
                  <td style={{ ...cs.td, color: row.significant ? "#16a34a" : "#d1d5db", fontWeight: 700 }}>
                    {row.significant ? "✓" : "—"}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </>
      )}
    </div>
  );
}

// ── Mixed-model ANOVA visualization ──────────────────────────────────────────

function MixedAnovaResult({ result }: { result: Record<string, unknown> }) {
  type DescRow = { n: number; mean: number; sd: number | null };
  type AovRow = { source: string; df1?: number; df2?: number; F?: number; p_unc?: number; p_GG_corr?: number; eta2?: number; eps?: number; significant?: boolean };
  type PosthocRow = { A: string; B: string; mean_diff: number; p_corr: number; significant: boolean };

  const descriptive = (result.descriptive as Record<string, DescRow>) ?? {};
  const rmAnova = (result.rm_anova as AovRow[]) ?? [];
  const posthoc = (result.posthoc as PosthocRow[]) ?? [];
  const nPanelists = result.n_panelists as number;
  const correction = result.correction as string;

  const samples = Object.keys(descriptive);
  const maxBar = Math.max(...samples.map((s) => descriptive[s].mean + (descriptive[s].sd ?? 0)), 0.01);

  const effectRow = rmAnova.find((r) => r.source !== "Error");
  const fVal = effectRow?.F;
  const pVal = effectRow?.p_GG_corr ?? effectRow?.p_unc;
  const eta2Val = effectRow?.eta2;

  return (
    <div style={{ marginTop: 10 }}>
      <div style={cs.statRow}>
        <Stat label="Panelists" value={String(nPanelists)} />
        {fVal != null && <Stat label="F" value={fVal.toFixed(3)} />}
        {pVal != null && <Stat label={correction === "none" ? "p (unc)" : "p (GG-corr)"} value={pVal.toFixed(4)} />}
        {eta2Val != null && <Stat label="η²" value={eta2Val.toFixed(3)} />}
        {effectRow?.significant != null && (
          <Stat label={bi("significant")} value={effectRow.significant ? bi("yes_check") : bi("no")} highlight={effectRow.significant ? "green" : "red"} />
        )}
      </div>

      {rmAnova.length > 0 && (
        <>
          <p style={cs.chartLabel}>RM-ANOVA Table ({correction})</p>
          <table style={cs.table}>
            <thead><tr>
              {["Source", "df₁", "df₂", "F", "p-unc", "p-GG-corr", "η²", "eps", ""].map((h) => <th key={h} style={cs.th}>{h}</th>)}
            </tr></thead>
            <tbody>
              {rmAnova.map((row, i) => (
                <tr key={i} style={{ background: row.significant ? "#f0fdf4" : undefined }}>
                  <td style={cs.td}>{row.source}</td>
                  <td style={cs.td}>{row.df1 ?? "—"}</td>
                  <td style={cs.td}>{row.df2 != null ? row.df2.toFixed(1) : "—"}</td>
                  <td style={cs.td}>{row.F != null ? row.F.toFixed(3) : "—"}</td>
                  <td style={cs.td}>{row.p_unc != null ? row.p_unc.toFixed(4) : "—"}</td>
                  <td style={cs.td}>{row.p_GG_corr != null ? row.p_GG_corr.toFixed(4) : "—"}</td>
                  <td style={cs.td}>{row.eta2 != null ? row.eta2.toFixed(3) : "—"}</td>
                  <td style={cs.td}>{row.eps != null ? row.eps.toFixed(3) : "—"}</td>
                  <td style={{ ...cs.td, color: row.significant ? "#16a34a" : "#d1d5db", fontWeight: 700 }}>
                    {row.significant != null ? (row.significant ? "✓" : "—") : ""}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </>
      )}

      <p style={cs.chartLabel}>Mean Score by Sample</p>
      {samples.map((sample) => {
        const { n, mean, sd } = descriptive[sample];
        const barW = (mean / maxBar) * 100;
        const sdW = sd != null ? (sd / maxBar) * 100 : 0;
        return (
          <div key={sample} style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 5 }}>
            <span style={{ width: 90, fontSize: "0.78rem", fontWeight: 600, textAlign: "right" as const, color: "#374151", flexShrink: 0 }}>{sample}</span>
            <div style={{ flex: 1, position: "relative", height: 20, background: "#f3f4f6", borderRadius: 3 }}>
              <div style={{ width: `${barW}%`, height: "100%", background: "#8b5cf6", borderRadius: 3 }} />
              {sd != null && (
                <div style={{ position: "absolute", top: 4, bottom: 4, left: `${barW}%`, width: `${sdW}%`, borderLeft: "2px solid #6d28d9", borderRight: "2px solid #6d28d9", borderTop: "2px solid #6d28d9", borderBottom: "2px solid #6d28d9" }} />
              )}
            </div>
            <span style={{ fontSize: "0.78rem", color: "#374151", minWidth: 80, flexShrink: 0 }}>
              {mean.toFixed(2)}{sd != null ? ` ±${sd.toFixed(2)}` : ""} <span style={{ color: "#9ca3af" }}>n={n}</span>
            </span>
          </div>
        );
      })}

      {posthoc.length > 0 && (
        <>
          <p style={{ ...cs.chartLabel, marginTop: 16 }}>Post-hoc Pairwise (Holm correction)</p>
          <table style={cs.table}>
            <thead><tr>
              {["Sample A", "Sample B", "Δ Mean", "p (adj)", ""].map((h) => <th key={h} style={cs.th}>{h}</th>)}
            </tr></thead>
            <tbody>
              {posthoc.map((row, i) => (
                <tr key={i} style={{ background: row.significant ? "#f0fdf4" : undefined }}>
                  <td style={cs.td}>{row.A}</td>
                  <td style={cs.td}>{row.B}</td>
                  <td style={cs.td}>{row.mean_diff > 0 ? "+" : ""}{row.mean_diff.toFixed(3)}</td>
                  <td style={cs.td}>{row.p_corr.toFixed(4)}</td>
                  <td style={{ ...cs.td, color: row.significant ? "#16a34a" : "#d1d5db", fontWeight: 700 }}>
                    {row.significant ? "✓" : "—"}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </>
      )}
    </div>
  );
}

// ── Spider plot visualization ─────────────────────────────────────────────────

const SPIDER_COLORS = ["#3b82f6", "#ef4444", "#10b981", "#f59e0b", "#8b5cf6", "#ec4899"];

function SpiderResult({ result }: { result: Record<string, unknown> }) {
  const samples    = (result.samples    as string[]) ?? [];
  const attributes = (result.attributes as string[]) ?? [];
  const data       = (result.data       as Record<string, Record<string, number>>) ?? {};
  const scaleMax   = (result.scale_max  as number)   ?? 1;
  const scaleMin   = (result.scale_min  as number)   ?? 0;
  const range      = scaleMax - scaleMin || 1;

  if (attributes.length < 3) return <p style={s.muted}>Need ≥ 3 attributes to render spider chart.</p>;

  const W = 460, H = 420;
  const cx = W / 2, cy = H / 2 - 10;
  const R = Math.min(cx, cy) - 55;  // chart radius

  const N = attributes.length;
  // Start at top (-π/2), go clockwise
  const angle = (i: number) => (-Math.PI / 2) + (2 * Math.PI / N) * i;
  const toXY = (i: number, fraction: number) => ({
    x: cx + R * fraction * Math.cos(angle(i)),
    y: cy + R * fraction * Math.sin(angle(i)),
  });
  const polyPoints = (fractions: number[]) =>
    fractions.map((f, i) => { const p = toXY(i, f); return `${p.x},${p.y}`; }).join(" ");

  // Grid rings at 25 / 50 / 75 / 100 %
  const gridLevels = [0.25, 0.5, 0.75, 1.0];

  return (
    <div style={{ marginTop: 10 }}>
      <p style={cs.chartLabel}>Spider Plot — Mean scores by sample</p>
      <svg viewBox={`0 0 ${W} ${H}`} style={{ width: "100%", maxWidth: W, height: "auto" }}>
        {/* Grid polygons */}
        {gridLevels.map((lvl) => (
          <polygon
            key={lvl}
            points={polyPoints(attributes.map(() => lvl))}
            fill="none"
            stroke="#e5e7eb"
            strokeWidth={1}
          />
        ))}
        {/* Axis lines */}
        {attributes.map((_, i) => {
          const tip = toXY(i, 1.0);
          return <line key={i} x1={cx} y1={cy} x2={tip.x} y2={tip.y} stroke="#d1d5db" strokeWidth={1} />;
        })}
        {/* Grid level labels (at axis 0) */}
        {gridLevels.map((lvl) => {
          const p = toXY(0, lvl);
          return (
            <text key={lvl} x={p.x + 3} y={p.y - 2} fontSize={8} fill="#9ca3af">
              {(scaleMin + lvl * range).toFixed(1)}
            </text>
          );
        })}
        {/* Attribute labels */}
        {attributes.map((attr, i) => {
          const tip = toXY(i, 1.15);
          const anchor = tip.x < cx - 2 ? "end" : tip.x > cx + 2 ? "start" : "middle";
          return (
            <text key={i} x={tip.x} y={tip.y} textAnchor={anchor} fontSize={10} fill="#374151" fontWeight="500" style={{ userSelect: "none" as const }}>
              {attr}
            </text>
          );
        })}
        {/* Sample polygons */}
        {samples.map((sample, si) => {
          const fractions = attributes.map((attr) => {
            const v = data[sample]?.[attr] ?? 0;
            return Math.max(0, Math.min(1, (v - scaleMin) / range));
          });
          const color = SPIDER_COLORS[si % SPIDER_COLORS.length];
          return (
            <polygon
              key={sample}
              points={polyPoints(fractions)}
              fill={color}
              fillOpacity={0.12}
              stroke={color}
              strokeWidth={2}
            />
          );
        })}
        {/* Sample dots on axes */}
        {samples.map((sample, si) => {
          const color = SPIDER_COLORS[si % SPIDER_COLORS.length];
          return attributes.map((attr, ai) => {
            const v = data[sample]?.[attr] ?? 0;
            const f = Math.max(0, Math.min(1, (v - scaleMin) / range));
            const p = toXY(ai, f);
            return <circle key={`${si}-${ai}`} cx={p.x} cy={p.y} r={3} fill={color} />;
          });
        })}
      </svg>
      {/* Legend */}
      <div style={{ display: "flex", gap: 16, flexWrap: "wrap" as const, marginTop: 8 }}>
        {samples.map((sample, si) => (
          <span key={sample} style={{ fontSize: "0.78rem", display: "flex", alignItems: "center", gap: 4 }}>
            <span style={{ width: 12, height: 12, borderRadius: 2, background: SPIDER_COLORS[si % SPIDER_COLORS.length], display: "inline-block" }} />
            {sample}
          </span>
        ))}
      </div>
    </div>
  );
}

// ── PCA biplot visualization ──────────────────────────────────────────────────

function PcaResult({ result }: { result: Record<string, unknown> }) {
  type Coord2 = [number, number];
  const sampleCoords  = (result.sample_coords  as Record<string, Coord2>) ?? {};
  const loadings      = (result.loadings       as Record<string, Coord2>) ?? {};
  const explained     = (result.explained_variance as number[])           ?? [];

  const W = 480, H = 380, PAD = 56;

  const allPts = [
    ...Object.values(sampleCoords),
    ...Object.values(loadings),
    [0, 0] as Coord2,
  ];
  const allX = allPts.map((p) => p[0]);
  const allY = allPts.map((p) => p[1]);
  const xMin = Math.min(...allX), xMax = Math.max(...allX);
  const yMin = Math.min(...allY), yMax = Math.max(...allY);
  const xRange = (xMax - xMin) || 1;
  const yRange = (yMax - yMin) || 1;

  const toSvgX = (v: number) => PAD + ((v - xMin) / xRange) * (W - 2 * PAD);
  const toSvgY = (v: number) => H - PAD - ((v - yMin) / yRange) * (H - 2 * PAD);

  const ox = toSvgX(0), oy = toSvgY(0);
  const pc1Label = `PC 1 (${explained[0] != null ? (explained[0] * 100).toFixed(1) : "—"}%)`;
  const pc2Label = `PC 2 (${explained[1] != null ? (explained[1] * 100).toFixed(1) : "—"}%)`;

  return (
    <div style={{ marginTop: 10 }}>
      <p style={cs.chartLabel}>PCA Biplot — {pc1Label} × {pc2Label}</p>
      <svg viewBox={`0 0 ${W} ${H}`} style={{ width: "100%", maxWidth: W, height: "auto", border: "1px solid #e5e7eb", borderRadius: 6, background: "#fafafa" }}>
        {/* Axis dashes */}
        <line x1={ox} y1={PAD - 8} x2={ox} y2={H - PAD + 8} stroke="#d1d5db" strokeWidth={1} strokeDasharray="4 3" />
        <line x1={PAD - 8} y1={oy} x2={W - PAD + 8} y2={oy} stroke="#d1d5db" strokeWidth={1} strokeDasharray="4 3" />
        {/* Axis labels */}
        <text x={W / 2} y={H - 10} textAnchor="middle" fontSize={11} fill="#6b7280">{pc1Label}</text>
        <text x={13} y={H / 2} textAnchor="middle" fontSize={11} fill="#6b7280" transform={`rotate(-90,13,${H / 2})`}>{pc2Label}</text>
        {/* Loading arrows (orange) */}
        {Object.entries(loadings).map(([attr, coords]) => {
          const tx = toSvgX(coords[0]), ty = toSvgY(coords[1]);
          // Small arrowhead circle at tip
          return (
            <g key={`load-${attr}`}>
              <line x1={ox} y1={oy} x2={tx} y2={ty} stroke="#f97316" strokeWidth={1.5} markerEnd="none" />
              <circle cx={tx} cy={ty} r={3} fill="#f97316" />
              <text x={tx + (tx > ox ? 5 : -5)} y={ty + 4} textAnchor={tx > ox ? "start" : "end"} fontSize={9} fill="#c2410c" style={{ userSelect: "none" as const }}>{attr}</text>
            </g>
          );
        })}
        {/* Sample dots (blue) */}
        {Object.entries(sampleCoords).map(([label, coords]) => {
          const px = toSvgX(coords[0]), py = toSvgY(coords[1]);
          return (
            <g key={`samp-${label}`}>
              <circle cx={px} cy={py} r={7} fill="#3b82f6" fillOpacity={0.85} stroke="#1d4ed8" strokeWidth={1} />
              <text x={px + 9} y={py + 4} fontSize={10} fill="#1d4ed8" fontWeight="600" style={{ userSelect: "none" as const }}>{label}</text>
            </g>
          );
        })}
      </svg>
      <p style={{ fontSize: "0.72rem", color: "#9ca3af", marginTop: 4 }}>
        ● Samples (blue) · → Attributes (orange arrows). Proximity = similarity; arrow angle = correlation.
        Explained: {explained.slice(0, 2).map((v) => `${(v * 100).toFixed(1)}%`).join(" + ")}
      </p>
    </div>
  );
}

// ── TDS dominance curves visualization ───────────────────────────────────────

const TDS_LINE_COLORS = ["#3b82f6", "#ef4444", "#10b981", "#f59e0b", "#8b5cf6", "#ec4899", "#06b6d4"];

function TdsCurvesResult({ result }: { result: Record<string, unknown> }) {
  type SigBand = { chance_rate: number; critical_rate: number; n_attributes: number };
  const samples    = (result.samples     as string[]) ?? [];
  const attributes = (result.attributes  as string[]) ?? [];
  const timeAxisMs = (result.time_axis_ms as number[]) ?? [];
  const domRates   = (result.dominance_rates as Record<string, Record<string, number[]>>) ?? {};
  const sigBand    = result.significance_band as SigBand | undefined;
  const nPanelists = result.n_panelists as number;

  const [selSample, setSelSample] = useState(samples[0] ?? "");

  if (!samples.length || !attributes.length || !timeAxisMs.length) {
    return <p style={s.muted}>No TDS data to display.</p>;
  }

  const sampleRates = domRates[selSample] ?? {};
  const timeAxisSec = timeAxisMs.map((t) => t / 1000);
  const maxT = Math.max(...timeAxisSec, 1);

  const W = 520, H = 300, PL = 46, PB = 30, PT = 14, PR = 16;
  const pW = W - PL - PR, pH = H - PT - PB;
  const toX = (t: number) => PL + (t / maxT) * pW;
  const toY = (r: number) => PT + pH - r * pH;

  const chanceRate   = sigBand?.chance_rate   ?? 1 / (attributes.length || 1);
  const criticalRate = sigBand?.critical_rate ?? chanceRate;
  const yTicks  = [0, 0.2, 0.4, 0.6, 0.8, 1.0];
  const xTicks  = Array.from({ length: Math.ceil(maxT / 10) + 1 }, (_, i) => i * 10).filter((v) => v <= maxT);

  return (
    <div style={{ marginTop: 10 }}>
      <div style={{ display: "flex", alignItems: "center", gap: 12, marginBottom: 6 }}>
        <p style={{ ...cs.chartLabel, margin: 0 }}>TDS Dominance Curves — {nPanelists} panelists</p>
        {samples.length > 1 && (
          <select value={selSample} onChange={(e) => setSelSample(e.target.value)}
            style={{ fontSize: "0.78rem", padding: "2px 6px", border: "1px solid #d1d5db", borderRadius: 4 }}>
            {samples.map((s) => <option key={s} value={s}>{s}</option>)}
          </select>
        )}
      </div>

      <svg viewBox={`0 0 ${W} ${H}`} style={{ width: "100%", maxWidth: W, height: "auto", border: "1px solid #e5e7eb", borderRadius: 6, background: "#fafafa" }}>
        {/* Y grid */}
        {yTicks.map((tick) => (
          <g key={`y${tick}`}>
            <line x1={PL} y1={toY(tick)} x2={W - PR} y2={toY(tick)} stroke={tick === 0 ? "#d1d5db" : "#f3f4f6"} strokeWidth={1} />
            <text x={PL - 4} y={toY(tick) + 4} textAnchor="end" fontSize={9} fill="#9ca3af">{Math.round(tick * 100)}%</text>
          </g>
        ))}
        {/* X grid */}
        {xTicks.map((tick) => (
          <g key={`x${tick}`}>
            <line x1={toX(tick)} y1={PT} x2={toX(tick)} y2={H - PB} stroke="#f3f4f6" strokeWidth={1} />
            <text x={toX(tick)} y={H - PB + 12} textAnchor="middle" fontSize={9} fill="#9ca3af">{tick}s</text>
          </g>
        ))}
        {/* Chance rate */}
        <line x1={PL} y1={toY(chanceRate)} x2={W - PR} y2={toY(chanceRate)} stroke="#d1d5db" strokeWidth={1} strokeDasharray="4 3" />
        <text x={W - PR - 2} y={toY(chanceRate) - 3} textAnchor="end" fontSize={8} fill="#9ca3af">chance</text>
        {/* Significance threshold */}
        <line x1={PL} y1={toY(criticalRate)} x2={W - PR} y2={toY(criticalRate)} stroke="#f97316" strokeWidth={1.5} strokeDasharray="6 3" />
        <text x={W - PR - 2} y={toY(criticalRate) - 3} textAnchor="end" fontSize={8} fill="#f97316">sig.</text>
        {/* Dominance curves */}
        {attributes.map((attr, ai) => {
          const rates = sampleRates[attr];
          if (!rates?.length) return null;
          const pts = rates.map((r, i) => `${toX(timeAxisSec[i]).toFixed(1)},${toY(r).toFixed(1)}`).join(" ");
          return <polyline key={attr} points={pts} fill="none" stroke={TDS_LINE_COLORS[ai % TDS_LINE_COLORS.length]} strokeWidth={2} strokeLinejoin="round" />;
        })}
        {/* Axis labels */}
        <text x={PL + pW / 2} y={H - 3} textAnchor="middle" fontSize={9} fill="#6b7280">Time (s)</text>
        <text x={11} y={PT + pH / 2} textAnchor="middle" fontSize={9} fill="#6b7280" transform={`rotate(-90,11,${PT + pH / 2})`}>Dominance Rate</text>
      </svg>

      {/* Legend */}
      <div style={{ display: "flex", flexWrap: "wrap" as const, gap: "0.35rem 1rem", marginTop: 6 }}>
        {attributes.map((attr, ai) => (
          <div key={attr} style={{ display: "flex", alignItems: "center", gap: 5, fontSize: "0.74rem" }}>
            <span style={{ display: "inline-block", width: 18, height: 3, background: TDS_LINE_COLORS[ai % TDS_LINE_COLORS.length], borderRadius: 2 }} />
            {attr}
          </div>
        ))}
        <div style={{ display: "flex", alignItems: "center", gap: 5, fontSize: "0.74rem", color: "#f97316" }}>
          <span style={{ display: "inline-block", width: 18, borderTop: "2px dashed #f97316" }} />
          Significance (p = {criticalRate.toFixed(3)})
        </div>
      </div>
    </div>
  );
}

function TcataCurvesResult({ result }: { result: Record<string, unknown> }) {
  const samples    = (result.samples    as string[]) ?? [];
  const attributes = (result.attributes as string[]) ?? [];
  const timeGridMs = (result.time_grid_ms as number[]) ?? [];
  const curves     = (result.citation_proportions as Record<string, Record<string, number[]>>) ?? {};
  const nEvals     = (result.n_evaluations as Record<string, number>) ?? {};

  const [selSample, setSelSample] = useState(samples[0] ?? "");

  if (!samples.length || !attributes.length || !timeGridMs.length) {
    return <p style={s.muted}>No TCATA data to display.</p>;
  }

  const sampleCurves = curves[selSample] ?? {};
  const timeAxisSec = timeGridMs.map((t) => t / 1000);
  const maxT = Math.max(...timeAxisSec, 1);

  const W = 520, H = 300, PL = 46, PB = 30, PT = 14, PR = 16;
  const pW = W - PL - PR, pH = H - PT - PB;
  const toX = (t: number) => PL + (t / maxT) * pW;
  const toY = (r: number) => PT + pH - r * pH;

  const yTicks = [0, 0.2, 0.4, 0.6, 0.8, 1.0];
  const xTicks = Array.from({ length: Math.ceil(maxT / 10) + 1 }, (_, i) => i * 10).filter((v) => v <= maxT);

  return (
    <div style={{ marginTop: 10 }}>
      <div style={{ display: "flex", alignItems: "center", gap: 12, marginBottom: 6 }}>
        <p style={{ ...cs.chartLabel, margin: 0 }}>
          TCATA Citation Curves — {nEvals[selSample] ?? "?"} evaluations
        </p>
        {samples.length > 1 && (
          <select value={selSample} onChange={(e) => setSelSample(e.target.value)}
            style={{ fontSize: "0.78rem", padding: "2px 6px", border: "1px solid #d1d5db", borderRadius: 4 }}>
            {samples.map((s) => <option key={s} value={s}>{s}</option>)}
          </select>
        )}
      </div>

      <svg viewBox={`0 0 ${W} ${H}`} style={{ width: "100%", maxWidth: W, height: "auto", border: "1px solid #e5e7eb", borderRadius: 6, background: "#fafafa" }}>
        {yTicks.map((tick) => (
          <g key={`y${tick}`}>
            <line x1={PL} y1={toY(tick)} x2={W - PR} y2={toY(tick)} stroke={tick === 0 ? "#d1d5db" : "#f3f4f6"} strokeWidth={1} />
            <text x={PL - 4} y={toY(tick) + 4} textAnchor="end" fontSize={9} fill="#9ca3af">{Math.round(tick * 100)}%</text>
          </g>
        ))}
        {xTicks.map((tick) => (
          <g key={`x${tick}`}>
            <line x1={toX(tick)} y1={PT} x2={toX(tick)} y2={H - PB} stroke="#f3f4f6" strokeWidth={1} />
            <text x={toX(tick)} y={H - PB + 12} textAnchor="middle" fontSize={9} fill="#9ca3af">{tick}s</text>
          </g>
        ))}
        {attributes.map((attr, ai) => {
          const rates = sampleCurves[attr];
          if (!rates?.length) return null;
          const pts = rates.map((r, i) => `${toX(timeAxisSec[i]).toFixed(1)},${toY(r).toFixed(1)}`).join(" ");
          return <polyline key={attr} points={pts} fill="none" stroke={TDS_LINE_COLORS[ai % TDS_LINE_COLORS.length]} strokeWidth={2} strokeLinejoin="round" />;
        })}
        <text x={PL + pW / 2} y={H - 3} textAnchor="middle" fontSize={9} fill="#6b7280">Time (s)</text>
        <text x={11} y={PT + pH / 2} textAnchor="middle" fontSize={9} fill="#6b7280" transform={`rotate(-90,11,${PT + pH / 2})`}>Citation Proportion</text>
      </svg>

      <div style={{ display: "flex", flexWrap: "wrap" as const, gap: "0.35rem 1rem", marginTop: 6 }}>
        {attributes.map((attr, ai) => (
          <div key={attr} style={{ display: "flex", alignItems: "center", gap: 5, fontSize: "0.74rem" }}>
            <span style={{ display: "inline-block", width: 18, height: 3, background: TDS_LINE_COLORS[ai % TDS_LINE_COLORS.length], borderRadius: 2 }} />
            {attr}
          </div>
        ))}
      </div>
    </div>
  );
}

function DfcResult({ result }: { result: Record<string, unknown> }) {
  type DfcDesc = { n: number; mean: number; sd: number | null; adjusted_difference: number; is_control: boolean };
  type DfcComp = { sample: string; mean_diff_vs_control: number; statistic: number; p_adj: number; significant: boolean };
  const descriptive = (result.descriptive as Record<string, DfcDesc>) ?? {};
  const dunnett = (result.dunnett as DfcComp[]) ?? [];
  const controlSample = result.control_sample as string | undefined;
  const pValue = result.p_value as number | undefined;
  const significant = result.significant as boolean | undefined;

  const thStyle: React.CSSProperties = { textAlign: "left", padding: "4px 10px", fontSize: "0.74rem", color: "#6b7280", borderBottom: "1px solid #e5e7eb" };
  const tdStyle: React.CSSProperties = { padding: "4px 10px", fontSize: "0.8rem", borderBottom: "1px solid #f3f4f6" };

  return (
    <div style={{ marginTop: 10 }}>
      <div style={{ display: "flex", flexWrap: "wrap" as const, gap: "0.75rem 1.5rem", padding: "0.75rem", background: "#f9fafb", borderRadius: 6, marginBottom: 10 }}>
        <Stat label="Blind Control" value={controlSample ?? "—"} />
        <Stat label="ANOVA p-value" value={typeof pValue === "number" ? pValue.toFixed(4) : "—"} />
        <Stat
          label={bi("significant")}
          value={significant === undefined ? "—" : significant ? bi("yes_check") : bi("no")}
          highlight={significant === true ? "green" : significant === false ? "red" : undefined}
        />
      </div>

      <table style={{ borderCollapse: "collapse", width: "100%", maxWidth: 620 }}>
        <thead>
          <tr>
            <th style={thStyle}>Sample</th>
            <th style={thStyle}>n</th>
            <th style={thStyle}>Mean</th>
            <th style={thStyle}>SD</th>
            <th style={thStyle}>Adj. Diff vs Control</th>
          </tr>
        </thead>
        <tbody>
          {Object.entries(descriptive).map(([sample, d]) => (
            <tr key={sample} style={d.is_control ? { background: "#eff6ff" } : undefined}>
              <td style={tdStyle}>{sample}{d.is_control ? " (control)" : ""}</td>
              <td style={tdStyle}>{d.n}</td>
              <td style={tdStyle}>{d.mean.toFixed(3)}</td>
              <td style={tdStyle}>{d.sd != null ? d.sd.toFixed(3) : "—"}</td>
              <td style={tdStyle}>{d.adjusted_difference.toFixed(3)}</td>
            </tr>
          ))}
        </tbody>
      </table>

      {dunnett.length > 0 && (
        <table style={{ borderCollapse: "collapse", width: "100%", maxWidth: 620, marginTop: 12 }}>
          <thead>
            <tr>
              <th style={thStyle}>Sample vs Control (Dunnett)</th>
              <th style={thStyle}>Mean Diff</th>
              <th style={thStyle}>p (adj)</th>
              <th style={thStyle}>{bi("significant")}</th>
            </tr>
          </thead>
          <tbody>
            {dunnett.map((c) => (
              <tr key={c.sample}>
                <td style={tdStyle}>{c.sample}</td>
                <td style={tdStyle}>{c.mean_diff_vs_control.toFixed(3)}</td>
                <td style={tdStyle}>{c.p_adj.toFixed(4)}</td>
                <td style={{ ...tdStyle, color: c.significant ? "#16a34a" : "#9ca3af", fontWeight: c.significant ? 700 : 400 }}>
                  {c.significant ? bi("yes_check") : bi("no")}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}

// ── TI parameters + mean-curve visualization ─────────────────────────────────

function TiParametersResult({ result }: { result: Record<string, unknown> }) {
  type MeanCurve = { time_ms: number[]; intensity: number[] };
  const samples    = (result.samples     as string[]) ?? [];
  const parameters = (result.parameters  as Record<string, Record<string, number | null>>) ?? {};
  const meanCurves = (result.mean_curves  as Record<string, MeanCurve>) ?? {};
  const nPanelists = result.n_panelists as number;

  const [selSample, setSelSample] = useState(samples[0] ?? "");

  const PARAMS = ["Imax", "Tmax", "AUC", "onset_slope", "decay_slope"];
  const PARAM_LABELS: Record<string, string> = {
    Imax: "Imax", Tmax: "Tmax (s)", AUC: "AUC (I·s)",
    onset_slope: "Onset (I/s)", decay_slope: "Decay (I/s)",
  };

  if (!samples.length) return <p style={s.muted}>No TI data to display.</p>;

  // Mean curve SVG for the selected sample
  const curve = meanCurves[selSample];
  let curveEl: React.ReactNode = null;
  if (curve?.time_ms?.length) {
    const tSec   = curve.time_ms.map((t) => t / 1000);
    const maxT   = Math.max(...tSec, 1);
    const maxI   = Math.max(...curve.intensity, 1);
    const W = 520, H = 220, PL = 46, PB = 28, PT = 12, PR = 16;
    const pW = W - PL - PR, pH = H - PT - PB;
    const toX = (t: number) => PL + (t / maxT) * pW;
    const toY = (v: number) => PT + pH - (v / maxI) * pH;
    const pts = curve.intensity.map((v, i) => `${toX(tSec[i]).toFixed(1)},${toY(v).toFixed(1)}`).join(" ");
    const yTicks = [0, 25, 50, 75, 100].filter((t) => t <= maxI * 1.05);
    const xTicks = Array.from({ length: Math.ceil(maxT / 10) + 1 }, (_, i) => i * 10).filter((v) => v <= maxT);

    curveEl = (
      <svg viewBox={`0 0 ${W} ${H}`} style={{ width: "100%", maxWidth: W, height: "auto", border: "1px solid #e5e7eb", borderRadius: 6, background: "#fafafa" }}>
        {yTicks.map((tick) => (
          <g key={`y${tick}`}>
            <line x1={PL} y1={toY(tick)} x2={W - PR} y2={toY(tick)} stroke={tick === 0 ? "#d1d5db" : "#f3f4f6"} strokeWidth={1} />
            <text x={PL - 4} y={toY(tick) + 4} textAnchor="end" fontSize={9} fill="#9ca3af">{tick}</text>
          </g>
        ))}
        {xTicks.map((tick) => (
          <g key={`x${tick}`}>
            <line x1={toX(tick)} y1={PT} x2={toX(tick)} y2={H - PB} stroke="#f3f4f6" strokeWidth={1} />
            <text x={toX(tick)} y={H - PB + 12} textAnchor="middle" fontSize={9} fill="#9ca3af">{tick}s</text>
          </g>
        ))}
        <polyline points={pts} fill="none" stroke="#7c3aed" strokeWidth={2.5} strokeLinejoin="round" />
        <text x={PL + pW / 2} y={H - 3} textAnchor="middle" fontSize={9} fill="#6b7280">Time (s)</text>
        <text x={11} y={PT + pH / 2} textAnchor="middle" fontSize={9} fill="#6b7280" transform={`rotate(-90,11,${PT + pH / 2})`}>Intensity</text>
      </svg>
    );
  }

  return (
    <div style={{ marginTop: 10 }}>
      <div style={{ display: "flex", alignItems: "center", gap: 12, marginBottom: 6 }}>
        <p style={{ ...cs.chartLabel, margin: 0 }}>TI Parameters — {nPanelists} panelists</p>
        {samples.length > 1 && (
          <select value={selSample} onChange={(e) => setSelSample(e.target.value)}
            style={{ fontSize: "0.78rem", padding: "2px 6px", border: "1px solid #d1d5db", borderRadius: 4 }}>
            {samples.map((s) => <option key={s} value={s}>{s}</option>)}
          </select>
        )}
      </div>
      {curveEl}
      <div style={{ overflowX: "auto" as const, marginTop: curveEl ? 12 : 0 }}>
        <table style={{ ...cs.table, fontSize: "0.78rem" }}>
          <thead>
            <tr style={{ background: "#f9fafb" }}>
              <th style={{ ...cs.th, textAlign: "left" as const }}>Sample</th>
              {PARAMS.map((p) => <th key={p} style={{ ...cs.th, whiteSpace: "nowrap" as const }}>{PARAM_LABELS[p]}</th>)}
            </tr>
          </thead>
          <tbody>
            {samples.map((s) => {
              const pv = parameters[s] ?? {};
              return (
                <tr key={s} style={{ borderBottom: "1px solid #f3f4f6" }}>
                  <td style={{ ...tdStyle, fontWeight: 600 }}>{s}</td>
                  {PARAMS.map((p) => {
                    const mean = pv[`${p}_mean`];
                    const sd   = pv[`${p}_sd`];
                    return (
                      <td key={p} style={{ ...tdStyle, textAlign: "center" as const }}>
                        {typeof mean === "number" ? (
                          <>{mean.toFixed(2)}{typeof sd === "number" && sd > 0 && <span style={{ color: "#9ca3af", fontSize: "0.7em" }}> ±{sd.toFixed(2)}</span>}</>
                        ) : "—"}
                      </td>
                    );
                  })}
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <p style={{ fontSize: "0.72rem", color: "#9ca3af", marginTop: 4 }}>
        Mean ± SD across panelists. Tmax in seconds; AUC in intensity·seconds.
      </p>
    </div>
  );
}

// ── Friedman Rank Test result ─────────────────────────────────────────────────

function FriedmanResult({ result }: { result: Record<string, unknown> }) {
  type PostHocRow = { sample_a: string; sample_b: string; mean_rank_diff: number; significant: boolean };
  const stat      = result.statistic as number;
  const pval      = result.p_value as number;
  const df        = result.df as number;
  const sig       = result.significant as boolean;
  const cd        = result.critical_difference as number;
  const means     = (result.sample_means as Record<string, number>) ?? {};
  const ranked    = (result.ranked_samples as string[]) ?? [];
  const postHoc   = (result.post_hoc as PostHocRow[]) ?? [];
  const n         = result.n_panelists as number;

  const maxMean = Math.max(...Object.values(means), 1);

  return (
    <div style={{ marginTop: 10 }}>
      <div style={{ display: "flex", gap: 24, flexWrap: "wrap", marginBottom: 12 }}>
        {[
          ["χ²", typeof stat === "number" ? stat.toFixed(3) : "—"],
          ["df", String(df ?? "—")],
          ["p", typeof pval === "number" ? pval.toFixed(4) : "—"],
          ["CD (Nemenyi)", typeof cd === "number" ? cd.toFixed(3) : "—"],
          ["n panelists", String(n ?? "—")],
        ].map(([label, val]) => (
          <div key={label} style={{ textAlign: "center" }}>
            <div style={{ fontSize: "0.72rem", color: "#6b7280" }}>{label}</div>
            <div style={{ fontWeight: 700, fontSize: "1rem" }}>{val}</div>
          </div>
        ))}
        <div style={{ display: "flex", alignItems: "center", gap: 6 }}>
          <span style={{ fontSize: "0.85rem", fontWeight: 600, color: sig ? "#16a34a" : "#6b7280", background: sig ? "#f0fdf4" : "#f9fafb", borderRadius: 4, padding: "2px 8px", border: `1px solid ${sig ? "#86efac" : "#e5e7eb"}` }}>
            {sig ? bi("significant") : bi("not_significant")}
          </span>
        </div>
      </div>

      {/* Mean rank bar chart */}
      <p style={{ ...cs.chartLabel, marginBottom: 6 }}>{bi("mean_rank_chart_label")}</p>
      <div style={{ display: "flex", flexDirection: "column", gap: 6, marginBottom: 12 }}>
        {ranked.map((s, i) => (
          <div key={s} style={{ display: "flex", alignItems: "center", gap: 8 }}>
            <span style={{ width: 90, fontSize: "0.8rem", textAlign: "right", color: "#374151" }}>{s}</span>
            <div style={{ flex: 1, background: "#f1f5f9", borderRadius: 3, height: 18, position: "relative" }}>
              <div style={{ width: `${((means[s] ?? 0) / maxMean) * 100}%`, background: i === 0 ? "#22c55e" : "#60a5fa", height: "100%", borderRadius: 3 }} />
            </div>
            <span style={{ width: 36, fontSize: "0.75rem", color: "#6b7280" }}>{(means[s] ?? 0).toFixed(2)}</span>
          </div>
        ))}
      </div>

      {/* Post-hoc table */}
      {postHoc.length > 0 && (
        <>
          <p style={{ ...cs.chartLabel, marginBottom: 4 }}>Nemenyi post-hoc (CD = {cd?.toFixed(3)})</p>
          <div style={{ overflowX: "auto" }}>
            <table style={{ ...cs.table, fontSize: "0.78rem" }}>
              <thead>
                <tr style={{ background: "#f9fafb" }}>
                  {["Sample A", "Sample B", "|ΔR̄|", "Sig."].map((h) => <th key={h} style={cs.th}>{h}</th>)}
                </tr>
              </thead>
              <tbody>
                {postHoc.map((row, i) => (
                  <tr key={i} style={{ background: row.significant ? "#fef3c7" : "white", borderBottom: "1px solid #f3f4f6" }}>
                    <td style={tdStyle}>{row.sample_a}</td>
                    <td style={tdStyle}>{row.sample_b}</td>
                    <td style={{ ...tdStyle, textAlign: "center" }}>{row.mean_rank_diff.toFixed(3)}</td>
                    <td style={{ ...tdStyle, textAlign: "center" }}>{row.significant ? "✓" : ""}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </div>
  );
}

// ── Bradley-Terry result ──────────────────────────────────────────────────────

function BradleyTerryResult({ result }: { result: Record<string, unknown> }) {
  const items    = (result.items    as string[]) ?? [];
  const ranking  = (result.ranking  as string[]) ?? [];
  const worth    = (result.worth    as Record<string, number>) ?? {};
  const logWorth = (result.log_worth as Record<string, number>) ?? {};
  const winRate  = (result.win_rate as Record<string, Record<string, number>>) ?? {};
  const nComp    = result.n_comparisons as number;

  const maxW = Math.max(...Object.values(worth), 1e-6);

  return (
    <div style={{ marginTop: 10 }}>
      <p style={{ ...cs.chartLabel, marginBottom: 6 }}>
        Bradley-Terry worth scores — {items.length} items, {nComp} comparisons
      </p>

      {/* Worth bar chart */}
      <div style={{ display: "flex", flexDirection: "column", gap: 6, marginBottom: 14 }}>
        {ranking.map((item, i) => (
          <div key={item} style={{ display: "flex", alignItems: "center", gap: 8 }}>
            <span style={{ width: 24, fontSize: "0.72rem", color: "#9ca3af", textAlign: "right" }}>#{i + 1}</span>
            <span style={{ width: 80, fontSize: "0.8rem", color: "#374151", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{item}</span>
            <div style={{ flex: 1, background: "#f1f5f9", borderRadius: 3, height: 18, position: "relative" }}>
              <div style={{ width: `${((worth[item] ?? 0) / maxW) * 100}%`, background: i === 0 ? "#f59e0b" : "#60a5fa", height: "100%", borderRadius: 3 }} />
            </div>
            <span style={{ width: 56, fontSize: "0.75rem", color: "#6b7280", textAlign: "right" }}>
              {(worth[item] ?? 0).toFixed(4)}
            </span>
            <span style={{ width: 60, fontSize: "0.72rem", color: "#9ca3af" }}>
              {logWorth[item] !== undefined ? `(${logWorth[item] > 0 ? "+" : ""}${logWorth[item].toFixed(3)})` : ""}
            </span>
          </div>
        ))}
      </div>

      {/* Win rate matrix */}
      {items.length > 0 && (
        <>
          <p style={{ ...cs.chartLabel, marginBottom: 4 }}>Win rate matrix (row beats column)</p>
          <div style={{ overflowX: "auto" }}>
            <table style={{ ...cs.table, fontSize: "0.75rem" }}>
              <thead>
                <tr style={{ background: "#f9fafb" }}>
                  <th style={cs.th}>↓ beats →</th>
                  {ranking.map((b) => <th key={b} style={cs.th}>{b}</th>)}
                </tr>
              </thead>
              <tbody>
                {ranking.map((a) => (
                  <tr key={a} style={{ borderBottom: "1px solid #f3f4f6" }}>
                    <td style={{ ...tdStyle, fontWeight: 600 }}>{a}</td>
                    {ranking.map((b) => {
                      if (a === b) return <td key={b} style={{ ...tdStyle, background: "#f9fafb", textAlign: "center" }}>—</td>;
                      const wr = winRate[a]?.[b];
                      return (
                        <td key={b} style={{ ...tdStyle, textAlign: "center", background: wr !== undefined && wr > 0.5 ? "#f0fdf4" : wr !== undefined && wr < 0.5 ? "#fef2f2" : "white" }}>
                          {wr !== undefined ? (wr * 100).toFixed(0) + "%" : "—"}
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
  );
}

// ── Preference Mapping (PREFMAP) result ───────────────────────────────────────

function PrefmapResult({ result }: { result: Record<string, unknown> }) {
  type Coord2 = [number, number];
  const samples   = (result.samples as string[]) ?? [];
  const coords    = (result.sample_coords as Record<string, Coord2>) ?? {};
  const loadings  = (result.loadings as Record<string, Coord2>) ?? {};
  const vectors   = (result.consumer_vectors as Record<string, Coord2>) ?? {};
  const idealPts  = (result.consumer_ideal_points as Record<string, Coord2>) ?? {};
  const expVar    = (result.explained_variance as number[]) ?? [];
  const r2Map     = (result.consumer_r2 as Record<string, number>) ?? {};
  const model     = result.model as string;
  const nMapped   = result.n_mapped as number;
  const nConsumers = result.n_consumers as number;

  const W = 540, H = 380, PL = 48, PB = 32, PT = 16, PR = 20;
  const pW = W - PL - PR, pH = H - PT - PB;

  const allX = [
    ...Object.values(coords).map((c) => c[0]),
    ...Object.values(loadings).map((c) => c[0]),
    ...Object.values(vectors).map((c) => c[0]),
    ...Object.values(idealPts).map((c) => c[0]),
  ];
  const allY = [
    ...Object.values(coords).map((c) => c[1]),
    ...Object.values(loadings).map((c) => c[1]),
    ...Object.values(vectors).map((c) => c[1]),
    ...Object.values(idealPts).map((c) => c[1]),
  ];
  const xRange = Math.max(...allX.map(Math.abs), 0.5) * 1.2;
  const yRange = Math.max(...allY.map(Math.abs), 0.5) * 1.2;

  const toSvgX = (v: number) => PL + ((v + xRange) / (2 * xRange)) * pW;
  const toSvgY = (v: number) => PT + pH - ((v + yRange) / (2 * yRange)) * pH;
  const cx = toSvgX(0), cy = toSvgY(0);

  const SAMPLE_COLORS = ["#3b82f6", "#ef4444", "#10b981", "#f59e0b", "#8b5cf6", "#06b6d4", "#f97316", "#6366f1"];
  const meanR2 = Object.keys(r2Map).length > 0
    ? Object.values(r2Map).reduce((a, b) => a + b, 0) / Object.values(r2Map).length
    : null;

  return (
    <div style={{ marginTop: 10 }}>
      <div style={{ display: "flex", gap: 20, marginBottom: 8, flexWrap: "wrap" }}>
        <div>
          <div style={{ fontSize: "0.72rem", color: "#6b7280" }}>{bi("prefmap_model")}</div>
          <div style={{ fontWeight: 700 }}>{model === "ideal" ? bi("prefmap_model_ideal") : bi("prefmap_model_vector")}</div>
        </div>
        <div>
          <div style={{ fontSize: "0.72rem", color: "#6b7280" }}>PC1 var.</div>
          <div style={{ fontWeight: 700 }}>{expVar[0] !== undefined ? (expVar[0] * 100).toFixed(1) + "%" : "—"}</div>
        </div>
        <div>
          <div style={{ fontSize: "0.72rem", color: "#6b7280" }}>PC2 var.</div>
          <div style={{ fontWeight: 700 }}>{expVar[1] !== undefined ? (expVar[1] * 100).toFixed(1) + "%" : "—"}</div>
        </div>
        <div>
          <div style={{ fontSize: "0.72rem", color: "#6b7280" }}>Consumers mapped</div>
          <div style={{ fontWeight: 700 }}>{nMapped} / {nConsumers}</div>
        </div>
        {meanR2 !== null && (
          <div>
            <div style={{ fontSize: "0.72rem", color: "#6b7280" }}>Mean R²</div>
            <div style={{ fontWeight: 700 }}>{meanR2.toFixed(3)}</div>
          </div>
        )}
      </div>

      <svg viewBox={`0 0 ${W} ${H}`} style={{ width: "100%", maxWidth: W, height: "auto", border: "1px solid #e5e7eb", borderRadius: 6, background: "#fafafa" }}>
        {/* Axes */}
        <line x1={PL} y1={cy} x2={W - PR} y2={cy} stroke="#d1d5db" strokeWidth={1} strokeDasharray="4 3" />
        <line x1={cx} y1={PT} x2={cx} y2={H - PB} stroke="#d1d5db" strokeWidth={1} strokeDasharray="4 3" />
        <text x={W - PR} y={cy - 4} textAnchor="end" fontSize={9} fill="#9ca3af">
          PC1 {expVar[0] !== undefined ? `(${(expVar[0] * 100).toFixed(1)}%)` : ""}
        </text>
        <text x={cx + 4} y={PT + 10} textAnchor="start" fontSize={9} fill="#9ca3af">
          PC2 {expVar[1] !== undefined ? `(${(expVar[1] * 100).toFixed(1)}%)` : ""}
        </text>

        {/* QDA attribute loadings (grey arrows) */}
        {Object.entries(loadings).map(([attr, [ax, ay]]) => (
          <g key={attr}>
            <line x1={cx} y1={cy} x2={toSvgX(ax)} y2={toSvgY(ay)} stroke="#d1d5db" strokeWidth={1} markerEnd="url(#arrowGrey)" />
            <text x={toSvgX(ax * 1.08)} y={toSvgY(ay * 1.08)} textAnchor="middle" fontSize={8} fill="#9ca3af">{attr}</text>
          </g>
        ))}

        {/* Consumer vectors (thin orange arrows) */}
        {Object.values(vectors).map((vec, i) => {
          const scale = Math.min(pW, pH) * 0.35;
          return (
            <line key={i} x1={cx} y1={cy}
              x2={cx + vec[0] * scale} y2={cy - vec[1] * scale}
              stroke="#f97316" strokeWidth={0.8} opacity={0.5} />
          );
        })}

        {/* Consumer ideal points (small orange ×) */}
        {Object.values(idealPts).map(([ix, iy], i) => (
          <text key={i} x={toSvgX(ix)} y={toSvgY(iy)} textAnchor="middle" dominantBaseline="middle"
            fontSize={9} fill="#f97316" opacity={0.7}>×</text>
        ))}

        {/* Sample circles */}
        {samples.map((s, i) => {
          const c = coords[s]; if (!c) return null;
          const color = SAMPLE_COLORS[i % SAMPLE_COLORS.length];
          return (
            <g key={s}>
              <circle cx={toSvgX(c[0])} cy={toSvgY(c[1])} r={9} fill={color} opacity={0.85} />
              <text x={toSvgX(c[0])} y={toSvgY(c[1]) + 3} textAnchor="middle" fontSize={8} fill="white" fontWeight={700}>{s.slice(0, 4)}</text>
            </g>
          );
        })}

        <defs>
          <marker id="arrowGrey" markerWidth={6} markerHeight={6} refX={5} refY={3} orient="auto">
            <path d="M0,0 L6,3 L0,6 Z" fill="#d1d5db" />
          </marker>
        </defs>
      </svg>
      <p style={{ fontSize: "0.72rem", color: "#9ca3af", marginTop: 4 }}>
        Blue circles = products · Grey arrows = QDA attributes · {model === "ideal" ? "Orange × = consumer ideal points" : "Orange lines = consumer preference vectors (direction only)"}
      </p>
    </div>
  );
}

// ── MFA result ────────────────────────────────────────────────────────────────

function MfaResult({ result }: { result: Record<string, unknown> }) {
  type Coord2 = [number, number];
  const samples      = (result.samples as string[]) ?? [];
  const blockNames   = (result.block_names as string[]) ?? [];
  const globalCoords = (result.global_coords as Record<string, Coord2>) ?? {};
  const partialCoords = (result.partial_coords as Record<string, Record<string, Coord2>>) ?? {};
  const loadings     = (result.loadings as Record<string, Coord2>) ?? {};
  const expVar       = (result.explained_variance as number[]) ?? [];
  const blockContrib = (result.block_contributions as Record<string, number>) ?? {};
  const [showBlock, setShowBlock] = useState<string | null>(null);

  const W = 540, H = 380, PL = 48, PB = 32, PT = 16, PR = 20;
  const pW = W - PL - PR, pH = H - PT - PB;

  const displayCoords = showBlock ? (partialCoords[showBlock] ?? globalCoords) : globalCoords;
  const allX = [...Object.values(displayCoords).map((c) => c[0]), ...Object.values(loadings).map((c) => c[0])];
  const allY = [...Object.values(displayCoords).map((c) => c[1]), ...Object.values(loadings).map((c) => c[1])];
  const xR = Math.max(...allX.map(Math.abs), 0.5) * 1.2;
  const yR = Math.max(...allY.map(Math.abs), 0.5) * 1.2;

  const toSvgX = (v: number) => PL + ((v + xR) / (2 * xR)) * pW;
  const toSvgY = (v: number) => PT + pH - ((v + yR) / (2 * yR)) * pH;
  const cx = toSvgX(0), cy = toSvgY(0);

  const SAMPLE_COLORS = ["#3b82f6", "#ef4444", "#10b981", "#f59e0b", "#8b5cf6", "#06b6d4", "#f97316", "#6366f1"];
  const BLOCK_COLORS  = ["#a78bfa", "#34d399", "#fb923c", "#f472b6", "#60a5fa"];

  return (
    <div style={{ marginTop: 10 }}>
      {/* Summary stats */}
      <div style={{ display: "flex", gap: 20, marginBottom: 8, flexWrap: "wrap" }}>
        {[
          ["Dim 1", expVar[0] !== undefined ? (expVar[0] * 100).toFixed(1) + "%" : "—"],
          ["Dim 2", expVar[1] !== undefined ? (expVar[1] * 100).toFixed(1) + "%" : "—"],
          ["Blocks", String(blockNames.length)],
          ["Samples", String(samples.length)],
        ].map(([label, val]) => (
          <div key={label} style={{ textAlign: "center" }}>
            <div style={{ fontSize: "0.72rem", color: "#6b7280" }}>{label}</div>
            <div style={{ fontWeight: 700 }}>{val}</div>
          </div>
        ))}
      </div>

      {/* Block selector */}
      <div style={{ display: "flex", gap: 6, marginBottom: 8, flexWrap: "wrap" }}>
        <button
          onClick={() => setShowBlock(null)}
          style={{ ...s.btnGhost, fontSize: "0.75rem", padding: "2px 8px", fontWeight: showBlock === null ? 700 : 400 }}
        >
          Global
        </button>
        {blockNames.map((bn) => (
          <button key={bn}
            onClick={() => setShowBlock(bn === showBlock ? null : bn)}
            style={{ ...s.btnGhost, fontSize: "0.75rem", padding: "2px 8px", fontWeight: showBlock === bn ? 700 : 400 }}
          >
            {bn}
          </button>
        ))}
      </div>

      <svg viewBox={`0 0 ${W} ${H}`} style={{ width: "100%", maxWidth: W, height: "auto", border: "1px solid #e5e7eb", borderRadius: 6, background: "#fafafa" }}>
        <line x1={PL} y1={cy} x2={W - PR} y2={cy} stroke="#d1d5db" strokeWidth={1} strokeDasharray="4 3" />
        <line x1={cx} y1={PT} x2={cx} y2={H - PB} stroke="#d1d5db" strokeWidth={1} strokeDasharray="4 3" />
        <text x={W - PR} y={cy - 4} textAnchor="end" fontSize={9} fill="#9ca3af">
          Dim 1 {expVar[0] !== undefined ? `(${(expVar[0] * 100).toFixed(1)}%)` : ""}
        </text>

        {/* Attribute loadings */}
        {Object.entries(loadings).map(([attr, [ax, ay]]) => (
          <g key={attr}>
            <line x1={cx} y1={cy} x2={toSvgX(ax)} y2={toSvgY(ay)} stroke="#d1d5db" strokeWidth={1} markerEnd="url(#arrowMfa)" />
            <text x={toSvgX(ax * 1.1)} y={toSvgY(ay * 1.1)} textAnchor="middle" fontSize={8} fill="#9ca3af">{attr}</text>
          </g>
        ))}

        {/* Partial trajectories when showing a block */}
        {showBlock && samples.map((s) => {
          const gCoord = globalCoords[s];
          const pCoord = displayCoords[s];
          if (!gCoord || !pCoord) return null;
          return (
            <line key={`traj-${s}`}
              x1={toSvgX(gCoord[0])} y1={toSvgY(gCoord[1])}
              x2={toSvgX(pCoord[0])} y2={toSvgY(pCoord[1])}
              stroke="#e2e8f0" strokeWidth={1} strokeDasharray="3 2" />
          );
        })}

        {/* Samples */}
        {samples.map((s, i) => {
          const c = displayCoords[s]; if (!c) return null;
          const color = showBlock ? (BLOCK_COLORS[blockNames.indexOf(showBlock) % BLOCK_COLORS.length]) : (SAMPLE_COLORS[i % SAMPLE_COLORS.length]);
          return (
            <g key={s}>
              <circle cx={toSvgX(c[0])} cy={toSvgY(c[1])} r={9} fill={color} opacity={0.85} />
              <text x={toSvgX(c[0])} y={toSvgY(c[1]) + 3} textAnchor="middle" fontSize={8} fill="white" fontWeight={700}>{s.slice(0, 4)}</text>
            </g>
          );
        })}

        <defs>
          <marker id="arrowMfa" markerWidth={6} markerHeight={6} refX={5} refY={3} orient="auto">
            <path d="M0,0 L6,3 L0,6 Z" fill="#d1d5db" />
          </marker>
        </defs>
      </svg>

      {/* Block contributions */}
      <div style={{ marginTop: 10 }}>
        <p style={{ ...cs.chartLabel, marginBottom: 4 }}>Block inertia contributions</p>
        {blockNames.map((bn, i) => (
          <div key={bn} style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 4 }}>
            <span style={{ width: 80, fontSize: "0.8rem", color: "#374151" }}>{bn}</span>
            <div style={{ flex: 1, background: "#f1f5f9", borderRadius: 3, height: 14 }}>
              <div style={{ width: `${((blockContrib[bn] ?? 0) * 100).toFixed(1)}%`, background: BLOCK_COLORS[i % BLOCK_COLORS.length], height: "100%", borderRadius: 3 }} />
            </div>
            <span style={{ width: 44, fontSize: "0.75rem", color: "#6b7280" }}>{((blockContrib[bn] ?? 0) * 100).toFixed(1)}%</span>
          </div>
        ))}
      </div>
      <p style={{ fontSize: "0.72rem", color: "#9ca3af", marginTop: 4 }}>
        Click block buttons to show partial factor scores. Dashed lines connect partial to global position.
      </p>
    </div>
  );
}

// ── CATA visualization ────────────────────────────────────────────────────────

function CataResult({ result }: { result: Record<string, unknown> }) {
  type FreqTable = Record<string, Record<string, number>>;
  type QRow = { Q_statistic: number | null; df: number; p_value: number | null; significant: boolean };

  const samples = (result.samples as string[]) ?? [];
  const terms = (result.terms as string[]) ?? [];
  const freqTable = (result.frequency_table as FreqTable) ?? {};
  const cochranQ = (result.cochran_q as Record<string, QRow>) ?? {};
  const nPanelists = result.n_panelists as number;

  const termsSorted = [...terms].sort((a, b) => {
    const maxA = Math.max(...samples.map((s) => freqTable[a]?.[s] ?? 0));
    const maxB = Math.max(...samples.map((s) => freqTable[b]?.[s] ?? 0));
    return maxB - maxA;
  });

  return (
    <div style={{ marginTop: 10 }}>
      <p style={cs.chartLabel}>
        CATA Frequency Heatmap — {nPanelists} panelists · {samples.length} samples · {terms.length} terms
      </p>
      <div style={{ overflowX: "auto" as const }}>
        <table style={{ ...cs.table, borderCollapse: "collapse" as const, fontSize: "0.75rem" }}>
          <thead>
            <tr>
              <th style={{ ...cs.th, textAlign: "left" as const }}>Term</th>
              {samples.map((s) => <th key={s} style={{ ...cs.th, minWidth: 52 }}>{s}</th>)}
              <th style={{ ...cs.th, minWidth: 52 }}>Q</th>
              <th style={{ ...cs.th, minWidth: 44 }}>p</th>
              <th style={{ ...cs.th }}>Sig</th>
            </tr>
          </thead>
          <tbody>
            {termsSorted.map((term) => {
              const q = cochranQ[term];
              return (
                <tr key={term} style={{ background: q?.significant ? "#fefce8" : undefined }}>
                  <td style={{ ...cs.td, fontWeight: 500 }}>{term}</td>
                  {samples.map((s) => {
                    const freq = freqTable[term]?.[s] ?? 0;
                    const intensity = Math.round(freq * 220);
                    const bg = `rgb(${255 - intensity}, ${255 - Math.round(intensity * 0.6)}, 255)`;
                    return (
                      <td key={s} style={{ ...cs.td, textAlign: "center" as const, background: bg, color: freq > 0.6 ? "#fff" : "#374151", fontWeight: 600 }}>
                        {(freq * 100).toFixed(0)}%
                      </td>
                    );
                  })}
                  <td style={{ ...cs.td, textAlign: "center" as const }}>
                    {q?.Q_statistic != null ? q.Q_statistic.toFixed(2) : "—"}
                  </td>
                  <td style={{ ...cs.td, textAlign: "center" as const }}>
                    {q?.p_value != null ? q.p_value.toFixed(3) : "—"}
                  </td>
                  <td style={{ ...cs.td, textAlign: "center" as const, color: q?.significant ? "#16a34a" : "#d1d5db", fontWeight: 700 }}>
                    {q?.significant ? "✓" : "—"}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <p style={{ fontSize: "0.72rem", color: "#9ca3af", marginTop: 4 }}>
        Cell colour intensity = selection frequency. Yellow row = term differs significantly across samples (Cochran's Q).
      </p>
    </div>
  );
}

// ── Correspondence Analysis biplot ────────────────────────────────────────────

function CorrespondenceResult({ result }: { result: Record<string, unknown> }) {
  type Coords = Record<string, number[]>;

  const rowCoords = (result.row_coords as Coords) ?? {};
  const colCoords = (result.col_coords as Coords) ?? {};
  const explained = (result.explained_inertia as number[]) ?? [];

  const W = 480, H = 360;
  const PAD = 48;

  // Collect all coords to find range
  const allX = [
    ...Object.values(rowCoords).map((c) => c[0] ?? 0),
    ...Object.values(colCoords).map((c) => c[0] ?? 0),
  ];
  const allY = [
    ...Object.values(rowCoords).map((c) => c[1] ?? 0),
    ...Object.values(colCoords).map((c) => c[1] ?? 0),
  ];
  if (allX.length === 0) return <p style={s.muted}>{bi("no_coordinates")}</p>;

  const xMin = Math.min(...allX), xMax = Math.max(...allX);
  const yMin = Math.min(...allY), yMax = Math.max(...allY);
  const xRange = xMax - xMin || 1;
  const yRange = yMax - yMin || 1;

  function toSvgX(v: number) {
    return PAD + ((v - xMin) / xRange) * (W - 2 * PAD);
  }
  function toSvgY(v: number) {
    return H - PAD - ((v - yMin) / yRange) * (H - 2 * PAD);
  }

  const ox = toSvgX(0), oy = toSvgY(0);

  const dim1Label = `Dim 1 (${explained[0] != null ? (explained[0] * 100).toFixed(1) : "—"}%)`;
  const dim2Label = `Dim 2 (${explained[1] != null ? (explained[1] * 100).toFixed(1) : "—"}%)`;

  return (
    <div style={{ marginTop: 10 }}>
      <p style={cs.chartLabel}>CA Biplot — {dim1Label} × {dim2Label}</p>
      <svg viewBox={`0 0 ${W} ${H}`} style={{ width: "100%", maxWidth: W, height: "auto", border: "1px solid #e5e7eb", borderRadius: 6, background: "#fafafa" }}>
        {/* Grid lines at origin */}
        <line x1={ox} y1={PAD - 8} x2={ox} y2={H - PAD + 8} stroke="#d1d5db" strokeWidth={1} strokeDasharray="4 3" />
        <line x1={PAD - 8} y1={oy} x2={W - PAD + 8} y2={oy} stroke="#d1d5db" strokeWidth={1} strokeDasharray="4 3" />
        {/* Axis labels */}
        <text x={W / 2} y={H - 8} textAnchor="middle" fontSize={11} fill="#6b7280">{dim1Label}</text>
        <text x={12} y={H / 2} textAnchor="middle" fontSize={11} fill="#6b7280" transform={`rotate(-90, 12, ${H / 2})`}>{dim2Label}</text>
        {/* Term points (×, orange) */}
        {Object.entries(colCoords).map(([label, coords]) => {
          const cx = toSvgX(coords[0] ?? 0), cy = toSvgY(coords[1] ?? 0);
          return (
            <g key={`col-${label}`}>
              <line x1={cx - 5} y1={cy - 5} x2={cx + 5} y2={cy + 5} stroke="#f97316" strokeWidth={2} />
              <line x1={cx + 5} y1={cy - 5} x2={cx - 5} y2={cy + 5} stroke="#f97316" strokeWidth={2} />
              <text x={cx + 6} y={cy - 4} fontSize={9} fill="#c2410c" style={{ userSelect: "none" as const }}>{label}</text>
            </g>
          );
        })}
        {/* Sample points (circles, blue) */}
        {Object.entries(rowCoords).map(([label, coords]) => {
          const cx = toSvgX(coords[0] ?? 0), cy = toSvgY(coords[1] ?? 0);
          return (
            <g key={`row-${label}`}>
              <circle cx={cx} cy={cy} r={7} fill="#3b82f6" fillOpacity={0.85} stroke="#1d4ed8" strokeWidth={1} />
              <text x={cx + 9} y={cy + 4} fontSize={10} fill="#1d4ed8" fontWeight="600" style={{ userSelect: "none" as const }}>{label}</text>
            </g>
          );
        })}
      </svg>
      <p style={{ fontSize: "0.72rem", color: "#9ca3af", marginTop: 4 }}>
        ● Samples (blue) · × Terms (orange). Proximity indicates association.
        Total inertia: {typeof result.total_inertia === "number" ? result.total_inertia.toFixed(4) : "—"} ·
        Explained: {explained.slice(0, 2).map((v) => `${(v * 100).toFixed(1)}%`).join(" + ")}
      </p>
    </div>
  );
}

// ── JAR Penalty Map ───────────────────────────────────────────────────────────

function JarPenaltyResult({ result }: { result: Record<string, unknown> }) {
  type GroupResult = { n: number; proportion: number; mean_liking: number | null; penalty_drop: number | null; p_value: number | null; significant: boolean };
  type SampleResult = { n_total: number; n_jar: number; mean_jar_liking: number | null; too_little: GroupResult; too_much: GroupResult };

  const samples = (result.samples as string[]) ?? [];
  const results = (result.results as Record<string, SampleResult>) ?? {};
  const jarLevels = result.jar_levels as number;

  // Collect all data points for the penalty map
  type Point = { id: string; proportion: number; penalty: number; significant: boolean; sample: string; direction: string };
  const points: Point[] = [];
  for (const sample of samples) {
    const sr = results[sample];
    if (!sr) continue;
    for (const dir of ["too_little", "too_much"] as const) {
      const g = sr[dir];
      if (g.penalty_drop != null && g.proportion > 0) {
        points.push({
          id: `${sample} ${dir === "too_little" ? "↓" : "↑"}`,
          proportion: g.proportion,
          penalty: g.penalty_drop,
          significant: g.significant,
          sample,
          direction: dir === "too_little" ? "Too little" : "Too much",
        });
      }
    }
  }

  const W = 460, H = 320, PAD = 52;
  const PROP_THRESH = 0.2, PEN_THRESH = 1.0;

  const maxProp = Math.max(...points.map((p) => p.proportion), PROP_THRESH + 0.05, 0.5);
  const maxPen = Math.max(...points.map((p) => p.penalty), PEN_THRESH + 0.2, 2.0);

  function sx(v: number) { return PAD + (v / maxProp) * (W - 2 * PAD); }
  function sy(v: number) { return H - PAD - (v / maxPen) * (H - 2 * PAD); }

  const thX = sx(PROP_THRESH), thY = sy(PEN_THRESH);

  return (
    <div style={{ marginTop: 10 }}>
      <p style={cs.chartLabel}>JAR Penalty Map ({jarLevels}-pt scale)</p>
      <svg viewBox={`0 0 ${W} ${H}`} style={{ width: "100%", maxWidth: W, height: "auto", border: "1px solid #e5e7eb", borderRadius: 6, background: "#fafafa" }}>
        {/* Quadrant shading */}
        <rect x={thX} y={PAD} width={W - PAD - thX} height={thY - PAD} fill="#fef2f2" fillOpacity={0.7} />
        <rect x={PAD} y={PAD} width={thX - PAD} height={thY - PAD} fill="#fff7ed" fillOpacity={0.5} />
        {/* Threshold lines */}
        <line x1={thX} y1={PAD} x2={thX} y2={H - PAD} stroke="#fca5a5" strokeWidth={1} strokeDasharray="5 3" />
        <line x1={PAD} y1={thY} x2={W - PAD} y2={thY} stroke="#fca5a5" strokeWidth={1} strokeDasharray="5 3" />
        {/* Axis labels */}
        <text x={W / 2} y={H - 6} textAnchor="middle" fontSize={11} fill="#6b7280">Proportion of panelists</text>
        <text x={13} y={H / 2} textAnchor="middle" fontSize={11} fill="#6b7280" transform={`rotate(-90, 13, ${H / 2})`}>Penalty drop (mean)</text>
        {/* Axis ticks X */}
        {[0, 0.2, 0.4, 0.6, 0.8, 1.0].filter((v) => v <= maxProp + 0.01).map((v) => (
          <g key={`tx-${v}`}>
            <line x1={sx(v)} y1={H - PAD} x2={sx(v)} y2={H - PAD + 4} stroke="#9ca3af" strokeWidth={1} />
            <text x={sx(v)} y={H - PAD + 14} textAnchor="middle" fontSize={9} fill="#9ca3af">{(v * 100).toFixed(0)}%</text>
          </g>
        ))}
        {/* Axis ticks Y */}
        {[0, 0.5, 1.0, 1.5, 2.0, 2.5, 3.0].filter((v) => v <= maxPen + 0.01).map((v) => (
          <g key={`ty-${v}`}>
            <line x1={PAD - 4} y1={sy(v)} x2={PAD} y2={sy(v)} stroke="#9ca3af" strokeWidth={1} />
            <text x={PAD - 6} y={sy(v) + 4} textAnchor="end" fontSize={9} fill="#9ca3af">{v.toFixed(1)}</text>
          </g>
        ))}
        {/* Quadrant labels */}
        <text x={thX + 6} y={PAD + 14} fontSize={9} fill="#dc2626" fontWeight="600">Action required</text>
        <text x={PAD + 4} y={PAD + 14} fontSize={9} fill="#d97706">Monitor</text>
        <text x={PAD + 4} y={thY + 14} fontSize={9} fill="#9ca3af">OK</text>
        {/* Data points */}
        {points.map((pt) => (
          <g key={pt.id}>
            <circle
              cx={sx(pt.proportion)} cy={sy(pt.penalty)}
              r={8}
              fill={pt.significant ? "#ef4444" : "#94a3b8"}
              fillOpacity={0.8}
              stroke={pt.significant ? "#dc2626" : "#64748b"}
              strokeWidth={1}
            />
            <text x={sx(pt.proportion) + 10} y={sy(pt.penalty) + 4} fontSize={9} fill={pt.significant ? "#dc2626" : "#64748b"} style={{ userSelect: "none" as const }}>
              {pt.id}
            </text>
          </g>
        ))}
      </svg>
      <p style={{ fontSize: "0.72rem", color: "#9ca3af", marginTop: 4 }}>
        ● Red = significant penalty · Grey = not significant.
        Threshold: proportion &gt; 20%, penalty drop &gt; 1.0.
      </p>

      {/* Per-sample table */}
      <p style={{ ...cs.chartLabel, marginTop: 16 }}>Per-sample Summary</p>
      <table style={cs.table}>
        <thead><tr>
          {["Sample", "N", "N JAR", "Mean JAR liking", "Too little — drop / p", "Too much — drop / p"].map((h) => (
            <th key={h} style={cs.th}>{h}</th>
          ))}
        </tr></thead>
        <tbody>
          {samples.map((sample) => {
            const sr = results[sample];
            if (!sr) return null;
            const fmtGroup = (g: GroupResult) =>
              g.penalty_drop != null
                ? `${g.penalty_drop.toFixed(2)} / p=${g.p_value?.toFixed(3) ?? "—"}${g.significant ? " ✓" : ""}`
                : "—";
            return (
              <tr key={sample}>
                <td style={{ ...cs.td, fontWeight: 600 }}>{sample}</td>
                <td style={cs.td}>{sr.n_total}</td>
                <td style={cs.td}>{sr.n_jar}</td>
                <td style={cs.td}>{sr.mean_jar_liking?.toFixed(2) ?? "—"}</td>
                <td style={{ ...cs.td, color: sr.too_little.significant ? "#dc2626" : undefined }}>{fmtGroup(sr.too_little)}</td>
                <td style={{ ...cs.td, color: sr.too_much.significant ? "#dc2626" : undefined }}>{fmtGroup(sr.too_much)}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

// ── Text frequency result ─────────────────────────────────────────────────────

function TextFrequencyResult({ result }: { result: Record<string, unknown> }) {
  type WordRow = { word: string; count: number; pct: number };
  const wordFreq    = (result.word_freq as WordRow[]) ?? [];
  const total       = result.total_responses as number;
  const nonEmpty    = result.non_empty_responses as number;
  const uniqueWords = result.unique_words as number;
  const responses   = (result.responses as string[]) ?? [];
  const [showAll, setShowAll] = useState(false);

  const maxCount = Math.max(...wordFreq.map((w) => w.count), 1);

  return (
    <div style={{ marginTop: 10 }}>
      <div style={{ display: "flex", gap: 20, flexWrap: "wrap", marginBottom: 12 }}>
        {[
          [bi("total_responses"), String(total ?? "—")],
          [bi("non_empty"), String(nonEmpty ?? "—")],
          [bi("unique_words"), String(uniqueWords ?? "—")],
        ].map(([label, val]) => (
          <div key={label} style={{ textAlign: "center" }}>
            <div style={{ fontSize: "0.72rem", color: "#6b7280" }}>{label}</div>
            <div style={{ fontWeight: 700, fontSize: "1rem" }}>{val}</div>
          </div>
        ))}
      </div>

      {wordFreq.length > 0 && (
        <>
          <p style={{ margin: "0 0 6px", fontSize: "0.78rem", fontWeight: 700, color: "#6b7280", textTransform: "uppercase", letterSpacing: "0.04em" }}>
            {bi("top_words")}
          </p>
          <div style={{ display: "flex", flexDirection: "column", gap: 5, marginBottom: 16 }}>
            {wordFreq.map(({ word, count, pct }) => (
              <div key={word} style={{ display: "flex", alignItems: "center", gap: 8 }}>
                <span style={{ width: 100, fontSize: "0.82rem", fontWeight: 600, color: "#374151", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{word}</span>
                <div style={{ flex: 1, background: "#f1f5f9", borderRadius: 3, height: 16, position: "relative" }}>
                  <div style={{ width: `${(count / maxCount) * 100}%`, background: "#2563eb", height: "100%", borderRadius: 3 }} />
                </div>
                <span style={{ fontSize: "0.75rem", color: "#6b7280", minWidth: 52, textAlign: "right" }}>{count} ({pct}%)</span>
              </div>
            ))}
          </div>
        </>
      )}

      {responses.length > 0 && (
        <>
          <p style={{ margin: "0 0 4px", fontSize: "0.78rem", fontWeight: 700, color: "#6b7280", textTransform: "uppercase", letterSpacing: "0.04em" }}>
            {bi("responses")} ({responses.length})
          </p>
          <div style={{ maxHeight: showAll ? "none" : 200, overflow: "hidden", position: "relative" }}>
            <ul style={{ margin: 0, paddingLeft: "1.2rem", fontSize: "0.82rem", color: "#374151", lineHeight: 1.7 }}>
              {responses.map((r, i) => <li key={i}>{r}</li>)}
            </ul>
            {!showAll && responses.length > 6 && (
              <div style={{ position: "absolute", bottom: 0, left: 0, right: 0, height: 40, background: "linear-gradient(transparent, white)" }} />
            )}
          </div>
          {responses.length > 6 && (
            <button onClick={() => setShowAll((v) => !v)} style={{ marginTop: 4, background: "none", border: "none", color: "#2563eb", fontSize: "0.78rem", cursor: "pointer", padding: 0 }}>
              {showAll ? `${bi("show_less_responses")} ▲` : `${bi("show_all_responses").replace("{n}", String(responses.length))} ▼`}
            </button>
          )}
        </>
      )}
    </div>
  );
}

// ── Shared chart styles ───────────────────────────────────────────────────────

const cs = {
  statRow: { display: "flex", flexWrap: "wrap" as const, gap: "0.75rem 1.5rem", padding: "0.75rem", background: "#f9fafb", borderRadius: 6, marginBottom: 12 },
  chartLabel: { margin: "0 0 6px", fontSize: "0.78rem", fontWeight: 700, color: "#6b7280", textTransform: "uppercase" as const, letterSpacing: "0.04em" },
  table: { width: "100%", borderCollapse: "collapse" as const, fontSize: "0.78rem" },
  th: { padding: "4px 8px", textAlign: "left" as const, background: "#f9fafb", borderBottom: "1px solid #e5e7eb", fontWeight: 600, color: "#374151", whiteSpace: "nowrap" as const },
  td: { padding: "4px 8px", borderBottom: "1px solid #f3f4f6", color: "#374151" },
  badge: { padding: "0.15rem 0.5rem", borderRadius: 4, fontSize: "0.72rem", fontWeight: 600 },
} as const;

const tdStyle: React.CSSProperties = { padding: "4px 8px", color: "#374151" };

function Stat({
  label,
  value,
  highlight,
}: {
  label: string;
  value: string | number;
  highlight?: "green" | "red";
}) {
  const color = highlight === "green" ? "#065f46" : highlight === "red" ? "#991b1b" : "#111827";
  return (
    <div style={{ minWidth: 80 }}>
      <div style={{ fontSize: "0.7rem", color: "#9ca3af", fontWeight: 600, textTransform: "uppercase" as const, letterSpacing: "0.04em" }}>{label}</div>
      <div style={{ fontSize: "1rem", fontWeight: 700, color }}>{value}</div>
    </div>
  );
}

// ── Panel metrics section ─────────────────────────────────────────────────────

function PanelMetricsSection({
  studyId: _studyId,
  version,
}: {
  studyId: string;
  version: StudyVersionSummary;
}) {
  const qc = useQueryClient();
  const [deploymentId, setDeploymentId] = useState("");
  const [questionCode, setQuestionCode] = useState("");

  const { data: deployments = [] } = useQuery<DeploymentPublic[]>({
    queryKey: ["deployments", _studyId, version.version_no],
    queryFn: () => deploymentsApi.list(_studyId, version.version_no),
    enabled: version.status === "locked",
  });

  const mKey = ["panel-metrics", deploymentId, questionCode];
  const { data: metrics = [], isFetching } = useQuery<PanelMetricPublic[]>({
    queryKey: mKey,
    queryFn: () => panelMetricsApi.list(deploymentId, questionCode || undefined),
    enabled: !!deploymentId,
  });

  if (version.status !== "locked") {
    return (
      <SectionCard title={bi("panel_performance")}>
        <p style={s.muted}>{bi("lock_first_panel_metrics")}</p>
      </SectionCard>
    );
  }

  // Group by question_code for display
  const byQuestion: Record<string, PanelMetricPublic[]> = {};
  for (const m of metrics) {
    byQuestion[m.question_code] ??= [];
    byQuestion[m.question_code].push(m);
  }

  const rColor = (r: number | null): React.CSSProperties => {
    if (r == null) return {};
    if (r >= 0.7) return { color: "#16a34a", fontWeight: 600 };
    if (r >= 0.4) return { color: "#d97706" };
    return { color: "#dc2626" };
  };

  return (
    <SectionCard title={bi("panel_performance")}>
      <div style={{ display: "flex", gap: 12, alignItems: "flex-end", flexWrap: "wrap" as const, marginBottom: "1rem" }}>
        <label style={{ ...s.label, marginBottom: 0 }}>
          {bi("deployment_filter")}
          <select
            value={deploymentId}
            onChange={(e) => setDeploymentId(e.target.value)}
            style={{ ...s.input, marginTop: 2 }}
          >
            <option value="">{bi("select_deployment")}</option>
            {deployments.map((d) => (
              <option key={d.id} value={d.id}>{d.name} ({d.status})</option>
            ))}
          </select>
        </label>
        <label style={{ ...s.label, marginBottom: 0 }}>
          {bi("question_code_label")} <span style={s.optional}>(blank = all)</span>
          <input
            value={questionCode}
            onChange={(e) => setQuestionCode(e.target.value)}
            placeholder="e.g. sweetness"
            style={{ ...s.input, marginTop: 2, width: 160 }}
          />
        </label>
        <button
          onClick={() => qc.invalidateQueries({ queryKey: mKey })}
          disabled={!deploymentId || isFetching}
          style={{ ...s.btnGhost, marginBottom: 0, alignSelf: "flex-end" }}
        >
          {isFetching ? bi("loading") : bi("refresh")}
        </button>
      </div>

      {!deploymentId && (
        <p style={s.muted}>{bi("no_deployment_selected")}</p>
      )}

      {deploymentId && metrics.length === 0 && !isFetching && (
        <p style={s.muted}>{bi("no_metrics_yet")}</p>
      )}

      {Object.entries(byQuestion).map(([qCode, rows]) => (
        <div key={qCode} style={{ marginBottom: "1.5rem" }}>
          <p style={{ fontWeight: 600, fontSize: "0.875rem", marginBottom: "0.5rem", color: "#374151" }}>
            {qCode}
            <span style={{ ...s.muted, fontWeight: 400, marginLeft: 8 }}>
              {rows[0]?.n_samples} {bi("n_samples_label")} · {rows[0]?.n_reps} {bi("n_reps_label")}{(rows[0]?.n_reps ?? 0) > 1 ? "s" : ""}
            </span>
          </p>
          <table style={{ ...cs.table, fontSize: "0.8rem" }}>
            <thead><tr>
              {["Panelist", "n reps", "F-ratio", "p", "Discriminates", "Agreement r", "Retest r", "Updated"].map((h) => (
                <th key={h} style={cs.th}>{h}</th>
              ))}
            </tr></thead>
            <tbody>
              {rows.map((m, i) => (
                <tr key={i} style={{ background: m.can_discriminate === false ? "#fff7f7" : undefined }}>
                  <td style={cs.td}>{m.panelist_label ?? m.panelist_id.slice(0, 8) + "…"}</td>
                  <td style={cs.td}>{m.n_reps ?? "—"}</td>
                  <td style={cs.td}>{m.panelist_f != null ? m.panelist_f.toFixed(2) : "—"}</td>
                  <td style={cs.td}>{m.panelist_p != null ? m.panelist_p.toFixed(4) : "—"}</td>
                  <td style={{ ...cs.td, fontWeight: 700, color: m.can_discriminate ? "#16a34a" : m.can_discriminate === false ? "#dc2626" : "#9ca3af" }}>
                    {m.can_discriminate == null ? "—" : m.can_discriminate ? "✓" : "✗"}
                  </td>
                  <td style={{ ...cs.td, ...rColor(m.agreement_r) }}>{m.agreement_r != null ? m.agreement_r.toFixed(3) : "—"}</td>
                  <td style={{ ...cs.td, ...rColor(m.retest_r) }}>{m.retest_r != null ? m.retest_r.toFixed(3) : "—"}</td>
                  <td style={{ ...cs.td, color: "#9ca3af", fontSize: "0.72rem" }}>{new Date(m.computed_at).toLocaleString()}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ))}
    </SectionCard>
  );
}

// ── Export section ────────────────────────────────────────────────────────────

function ExportSection({ studyId, version }: { studyId: string; version: StudyVersionSummary }) {
  const qc = useQueryClient();

  const { data: deployments = [] } = useQuery<DeploymentPublic[]>({
    queryKey: ["deployments", studyId, version.version_no],
    queryFn: () => deploymentsApi.list(studyId, version.version_no),
    enabled: version.status === "locked",
  });

  const [selectedDepId, setSelectedDepId] = useState<string>("");
  const [rawFmt, setRawFmt] = useState<"csv" | "xlsx">("csv");
  const activeDeployment = deployments.find((d) => d.id === selectedDepId) ?? deployments[0];

  const exKey = ["exports", activeDeployment?.id ?? "none"];

  const { data: exports = [] } = useQuery<ExportPublic[]>({
    queryKey: exKey,
    queryFn: () => exportsApi.list(activeDeployment!.id),
    enabled: !!activeDeployment,
    refetchInterval: (query) => {
      const data = query.state.data as ExportPublic[] | undefined;
      const hasInFlight = data?.some((e) => e.status === "queued" || e.status === "running");
      return hasInFlight ? 2000 : false;
    },
  });

  const submitMutation = useMutation({
    mutationFn: () =>
      exportsApi.submit({
        resource_type: "deployment",
        resource_id: activeDeployment!.id,
        export_type: rawFmt,
      }),
    onSuccess: () => qc.invalidateQueries({ queryKey: exKey }),
  });

  if (version.status !== "locked") {
    return (
      <SectionCard title={bi("exports")}>
        <p style={s.muted}>{bi("lock_first_exports")}</p>
      </SectionCard>
    );
  }

  if (deployments.length === 0) {
    return (
      <SectionCard title={bi("exports")}>
        <p style={s.muted}>{bi("create_deployment_first")}</p>
      </SectionCard>
    );
  }

  return (
    <SectionCard title={bi("exports")}>
      {exports.map((e) => (
        <ExportRow key={e.id} exp={e} />
      ))}
      {exports.length === 0 && <p style={s.muted}>{bi("no_data")}</p>}

      <div style={{ display: "flex", alignItems: "center", gap: 8, marginTop: exports.length > 0 ? "1rem" : "0.5rem", borderTop: exports.length > 0 ? "1px solid #e5e7eb" : "none", paddingTop: exports.length > 0 ? "1rem" : 0 }}>
        {deployments.length > 1 && (
          <select
            value={selectedDepId || deployments[0]?.id || ""}
            onChange={(e) => setSelectedDepId(e.target.value)}
            style={{ ...s.input, minWidth: 160 }}
          >
            {deployments.map((d) => (
              <option key={d.id} value={d.id}>{d.name} ({d.status})</option>
            ))}
          </select>
        )}
        {deployments.length === 1 && (
          <span style={s.muted}>Deployment: <strong>{activeDeployment?.name}</strong></span>
        )}
        <select value={rawFmt} onChange={(e) => setRawFmt(e.target.value as "csv" | "xlsx")}
          style={{ ...s.input, fontSize: "0.8rem", padding: "3px 6px" }}>
          <option value="csv">CSV</option>
          <option value="xlsx">Excel (.xlsx)</option>
        </select>
        <button
          onClick={() => submitMutation.mutate()}
          disabled={submitMutation.isPending}
          style={s.btnPrimary}
        >
          {submitMutation.isPending ? bi("queuing") : bi("export_csv")}
        </button>
      </div>
    </SectionCard>
  );
}

function ExportRow({ exp }: { exp: ExportPublic }) {
  const [downloading, setDownloading] = useState(false);
  const [downloadError, setDownloadError] = useState<string | null>(null);

  const statusColor: Record<string, React.CSSProperties> = {
    queued:    { background: "#f3f4f6", color: "#6b7280" },
    running:   { background: "#dbeafe", color: "#1d4ed8" },
    completed: { background: "#d1fae5", color: "#065f46" },
    failed:    { background: "#fee2e2", color: "#991b1b" },
  };

  async function handleDownload() {
    setDownloading(true);
    setDownloadError(null);
    try {
      await exportsApi.download(exp.id, `export_${exp.id}.${exp.export_type}`);
    } catch (e: unknown) {
      setDownloadError(e instanceof Error ? e.message : bi("export_failed"));
    } finally {
      setDownloading(false);
    }
  }

  return (
    <div style={{ display: "flex", alignItems: "center", gap: 10, padding: "0.5rem 0", borderBottom: "1px solid #f3f4f6" }}>
      <span style={{ ...s.typeTag, ...(statusColor[exp.status] ?? {}) }}>
        {exp.status}
      </span>
      <span style={{ flex: 1, fontSize: "0.875rem" }}>
        {exp.export_type.toUpperCase()} · {exp.resource_type}
      </span>
      <span style={{ ...s.muted, fontSize: "0.75rem" }}>
        {new Date(exp.created_at).toLocaleString()}
      </span>
      {exp.status === "completed" && exp.download_url && (
        <button
          onClick={handleDownload}
          disabled={downloading}
          style={{ ...s.btnGhost, fontSize: "0.8rem", padding: "0.3rem 0.75rem" }}
        >
          {downloading ? bi("queuing") : `${bi("download")} ↓`}
        </button>
      )}
      {downloadError && (
        <span style={{ ...s.error, fontSize: "0.75rem" }}>{downloadError}</span>
      )}
      {exp.status === "failed" && exp.error_detail && (
        <span style={{ ...s.error, fontSize: "0.75rem", maxWidth: 200, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" as const }}>
          {exp.error_detail}
        </span>
      )}
    </div>
  );
}

// ── Shared components ─────────────────────────────────────────────────────────

function SectionCard({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div style={s.card}>
      <h2 style={s.cardTitle}>{title}</h2>
      {children}
    </div>
  );
}

// ── Styles ────────────────────────────────────────────────────────────────────

const s = {
  page: { maxWidth: 900, margin: "0 auto", fontFamily: mac.font.system },
  breadcrumb: { marginBottom: "0.75rem" },
  backLink: { fontSize: "0.8rem", color: mac.color.secondaryLabel, textDecoration: "none" },
  pageHeader: { display: "flex", alignItems: "flex-start", justifyContent: "space-between", marginBottom: "1.5rem", gap: 12 },
  h1: { margin: "0 0 0.4rem", fontSize: "1.3rem", fontWeight: 700, color: mac.color.label },
  codePill: { fontFamily: mac.font.mono, fontSize: "0.78rem", background: mac.color.controlFill, padding: "0.15rem 0.5rem", borderRadius: 4, marginRight: 8, color: mac.color.secondaryLabel },
  methodBadge: { background: mac.color.accentSoft, color: mac.color.accent, padding: "0.15rem 0.5rem", borderRadius: 4, fontSize: "0.75rem", fontWeight: 600 },
  versionPanel: { display: "flex", alignItems: "center", gap: 8, paddingTop: 4 },
  statusBadge: { padding: "0.2rem 0.6rem", borderRadius: mac.radius.pill, fontSize: "0.75rem", fontWeight: 600 },
  statusDraft: { background: mac.color.orangeSoft, color: "#9a5b00" },
  statusLocked: { background: mac.color.greenSoft, color: "#067a3a" },
  card: { background: mac.color.windowBg, border: `1px solid ${mac.color.hairline}`, borderRadius: mac.radius.card, padding: "1.25rem 1.5rem", marginBottom: "1.25rem", boxShadow: mac.shadow.card },
  cardTitle: { margin: "0 0 1rem", fontSize: "0.82rem", fontWeight: 700, textTransform: "uppercase" as const, letterSpacing: "0.05em", color: mac.color.tertiaryLabel },
  listRow: { display: "flex", alignItems: "center", gap: 10, padding: "0.5rem 0", borderBottom: `1px solid ${mac.color.hairline}` },
  rowNum: { color: mac.color.tertiaryLabel, minWidth: 20, fontSize: "0.875rem" },
  inlineForm: { display: "flex", alignItems: "center", gap: 8, marginTop: "0.75rem", flexWrap: "wrap" as const },
  addForm: { display: "flex", flexDirection: "column" as const, gap: "0.75rem", marginTop: "0.75rem", maxWidth: 480 },
  label: { display: "flex", flexDirection: "column" as const, gap: "0.3rem", fontSize: "0.875rem", fontWeight: 500, color: mac.color.label },
  input: { padding: "0.4rem 0.7rem", border: `1px solid ${mac.color.controlBorder}`, borderRadius: mac.radius.control, fontSize: "0.875rem", fontFamily: "inherit" },
  optional: { fontWeight: 400, color: mac.color.tertiaryLabel },
  hint: { fontSize: "0.8rem", color: mac.color.secondaryLabel, margin: "0 0 0.75rem" },
  link: { color: mac.color.accent },
  typeTag: { background: mac.color.controlFill, color: mac.color.secondaryLabel, padding: "0.1rem 0.4rem", borderRadius: 4, fontSize: "0.75rem", whiteSpace: "nowrap" as const },
  pre: { background: mac.color.controlFill, border: `1px solid ${mac.color.hairline}`, borderRadius: mac.radius.control, padding: "0.75rem", fontSize: "0.75rem", overflow: "auto", marginTop: 8 },
  muted: { color: mac.color.tertiaryLabel, fontSize: "0.875rem", margin: "0.25rem 0" },
  error: { color: mac.color.red, fontSize: "0.875rem", margin: 0 },
  tokenBox: { background: mac.color.greenSoft, border: "1px solid rgba(52,199,89,0.35)", borderRadius: mac.radius.control + 1, padding: "0.75rem 1rem", marginTop: 12 },
  tokenLabel: { display: "block", fontSize: "0.75rem", fontWeight: 600, color: "#067a3a", marginBottom: 6 },
  tokenRow: { display: "flex", alignItems: "center", gap: 10 },
  tokenCode: { flex: 1, fontFamily: mac.font.mono, fontSize: "0.85rem", wordBreak: "break-all" as const },
  btnPrimary: { padding: "0.4rem 0.9rem", background: mac.color.accent, color: "#fff", border: "none", borderRadius: mac.radius.control, fontSize: "0.82rem", fontWeight: 600, cursor: "pointer", whiteSpace: "nowrap" as const },
  btnWarning: { padding: "0.4rem 0.9rem", background: mac.color.orange, color: "#fff", border: "none", borderRadius: mac.radius.control, fontSize: "0.82rem", fontWeight: 600, cursor: "pointer" },
  btnGhost: { padding: "0.4rem 0.75rem", background: mac.color.windowBg, color: mac.color.label, border: `1px solid ${mac.color.controlBorder}`, borderRadius: mac.radius.control, fontSize: "0.82rem", cursor: "pointer", whiteSpace: "nowrap" as const },
  btnDanger: { padding: "0.2rem 0.5rem", background: "transparent", color: mac.color.red, border: "1px solid rgba(255,59,48,0.4)", borderRadius: 4, fontSize: "0.875rem", cursor: "pointer" },
} as const;
