import { apiDownload, apiFetch } from "./client";

// ── Types ─────────────────────────────────────────────────────────────────────

export interface StudyVersionSummary {
  id: string;
  study_id: string;
  version_no: number;
  status: "draft" | "locked";
  notes: string | null;
  created_at: string;
  locked_at: string | null;
}

export interface QuestionPublic {
  id: string;
  study_version_id: string;
  order_no: number;
  type: string;
  code: string | null;
  prompt: string;
  prompt_localized: Record<string, string>;
  config: Record<string, unknown>;
  attribute_id: string | null;
  per_sample: boolean;
  is_required: boolean;
  show_when: Record<string, unknown> | null;
}

export interface QuestionCreate {
  order_no: number;
  type: string;
  prompt: string;
  config: Record<string, unknown>;
  per_sample: boolean;
  is_required: boolean;
}

export interface StudySamplePublic {
  id: string;
  sample_id: string;
  internal_code: string;
  default_blind_code: string | null;
  display_order: number;
}

export interface StudySampleCreate {
  sample_id: string;
  internal_code: string;
  default_blind_code?: string;
  display_order?: number;
}

export interface DesignMatrixPublic {
  id: string;
  design_type: string;
  parameters: Record<string, unknown>;
  assignment_table: Record<string, unknown>[];
  generated_at: string;
}

export interface DesignMatrixCreate {
  design_type: string;
  parameters: Record<string, unknown>;
  n_panelists: number;
  random_seed?: number;
}

export interface DeploymentPublic {
  id: string;
  study_version_id: string;
  name: string;
  mode: string;
  status: string;
  opens_at: string;
  closes_at: string;
  target_n: number | null;
  access_token: string | null;
}

export interface DeploymentCreate {
  name: string;
  mode: string;
  opens_at: string;
  closes_at: string;
  target_n?: number;
}

// ── API helpers ───────────────────────────────────────────────────────────────

const vBase = (studyId: string, vNo: number) =>
  `/studies/${studyId}/versions/${vNo}`;

export const versionsApi = {
  list: (studyId: string) =>
    apiFetch<StudyVersionSummary[]>(`/studies/${studyId}/versions`),
  lock: (studyId: string, vNo: number) =>
    apiFetch<StudyVersionSummary>(`${vBase(studyId, vNo)}/lock`, { method: "POST" }),
};

export const questionsApi = {
  list: (studyId: string, vNo: number) =>
    apiFetch<QuestionPublic[]>(`${vBase(studyId, vNo)}/questions`),
  create: (studyId: string, vNo: number, data: QuestionCreate) =>
    apiFetch<QuestionPublic>(`${vBase(studyId, vNo)}/questions`, {
      method: "POST",
      body: JSON.stringify(data),
    }),
  patch: (studyId: string, vNo: number, questionId: string, data: Partial<QuestionCreate & { prompt_localized: Record<string, string> }>) =>
    apiFetch<QuestionPublic>(`${vBase(studyId, vNo)}/questions/${questionId}`, {
      method: "PATCH",
      body: JSON.stringify(data),
    }),
  delete: (studyId: string, vNo: number, questionId: string) =>
    apiFetch<void>(`${vBase(studyId, vNo)}/questions/${questionId}`, { method: "DELETE" }),
};

export const samplesApi = {
  list: (studyId: string, vNo: number) =>
    apiFetch<StudySamplePublic[]>(`${vBase(studyId, vNo)}/samples`),
  add: (studyId: string, vNo: number, data: StudySampleCreate) =>
    apiFetch<StudySamplePublic>(`${vBase(studyId, vNo)}/samples`, {
      method: "POST",
      body: JSON.stringify(data),
    }),
  remove: (studyId: string, vNo: number, sampleId: string) =>
    apiFetch<void>(`${vBase(studyId, vNo)}/samples/${sampleId}`, { method: "DELETE" }),
  bulkAdd: (studyId: string, versionNo: number, samples: StudySampleBulkItem[]) =>
    apiFetch<unknown[]>(`/studies/${studyId}/versions/${versionNo}/samples/bulk`, {
      method: "POST",
      body: JSON.stringify({ samples }),
    }),
  copyFrom: (studyId: string, versionNo: number, sourceVersionId: string) =>
    apiFetch<unknown[]>(`/studies/${studyId}/versions/${versionNo}/samples/copy-from`, {
      method: "POST",
      body: JSON.stringify({ source_version_id: sourceVersionId }),
    }),
};

export const designMatrixApi = {
  list: (studyId: string, vNo: number) =>
    apiFetch<DesignMatrixPublic[]>(`${vBase(studyId, vNo)}/design-matrices`),
  generate: (studyId: string, vNo: number, data: DesignMatrixCreate) =>
    apiFetch<DesignMatrixPublic>(`${vBase(studyId, vNo)}/design-matrices`, {
      method: "POST",
      body: JSON.stringify(data),
    }),
};

export interface DeploymentStats {
  session_count: number;
  completed_count: number;
}

export const deploymentsApi = {
  list: (studyId: string, vNo: number) =>
    apiFetch<DeploymentPublic[]>(`${vBase(studyId, vNo)}/deployments`),
  create: (studyId: string, vNo: number, data: DeploymentCreate) =>
    apiFetch<DeploymentPublic>(`${vBase(studyId, vNo)}/deployments`, {
      method: "POST",
      body: JSON.stringify(data),
    }),
  get: (deploymentId: string) =>
    apiFetch<DeploymentPublic>(`/deployments/${deploymentId}`),
  open: (deploymentId: string, closesAt?: string) =>
    apiFetch<DeploymentPublic>(`/deployments/${deploymentId}/open`, {
      method: "POST",
      body: closesAt ? JSON.stringify({ closes_at: closesAt }) : undefined,
    }),
  close: (deploymentId: string) =>
    apiFetch<DeploymentPublic>(`/deployments/${deploymentId}/close`, { method: "POST" }),
  delete: (deploymentId: string) =>
    apiFetch<void>(`/deployments/${deploymentId}`, { method: "DELETE" }),
  stats: (deploymentId: string) =>
    apiFetch<DeploymentStats>(`/deployments/${deploymentId}/stats`),
};

// ── Analytics ─────────────────────────────────────────────────────────────────

export interface AnalysisPublic {
  id: string;
  study_version_id: string;
  deployment_id: string | null;
  method: string;
  parameters: Record<string, unknown>;
  status: "queued" | "running" | "completed" | "failed";
  progress: number;
  result: Record<string, unknown> | null;
  error_detail: string | null;
  created_at: string;
  started_at: string | null;
  completed_at: string | null;
}

export interface AnalysisRequest {
  study_version_id: string;
  deployment_id?: string;
  method: string;
  parameters: Record<string, unknown>;
}

export const analysesApi = {
  list: (studyVersionId: string) =>
    apiFetch<AnalysisPublic[]>(`/analyses?study_version_id=${studyVersionId}`),
  get: (analysisId: string) =>
    apiFetch<AnalysisPublic>(`/analyses/${analysisId}`),
  submit: (data: AnalysisRequest) =>
    apiFetch<AnalysisPublic>(`/analyses`, { method: "POST", body: JSON.stringify(data) }),
};

// ── Panel metrics ─────────────────────────────────────────────────────────────

export interface PanelMetricPublic {
  panelist_id: string;
  panelist_label: string | null;
  question_code: string;
  n_samples: number | null;
  n_reps: number | null;
  panelist_f: number | null;
  panelist_p: number | null;
  can_discriminate: boolean | null;
  agreement_r: number | null;
  retest_r: number | null;
  computed_at: string;
}

export const panelMetricsApi = {
  list: (deploymentId: string, questionCode?: string) => {
    const p = new URLSearchParams({ deployment_id: deploymentId });
    if (questionCode) p.set("question_code", questionCode);
    return apiFetch<PanelMetricPublic[]>(`/panel-metrics?${p}`);
  },
};

// ── Exports ───────────────────────────────────────────────────────────────────

export interface ExportPublic {
  id: string;
  resource_type: string;
  resource_id: string;
  export_type: string;
  status: "queued" | "running" | "completed" | "failed";
  download_url: string | null;
  expires_at: string | null;
  error_detail: string | null;
  created_at: string;
}

export interface ExportRequest {
  resource_type: string;
  resource_id: string;
  export_type?: string;
  options?: Record<string, unknown>;
}

export const exportsApi = {
  list: (resourceId: string) =>
    apiFetch<ExportPublic[]>(`/exports?resource_id=${resourceId}`),
  submit: (data: ExportRequest) =>
    apiFetch<ExportPublic>(`/exports`, { method: "POST", body: JSON.stringify(data) }),
  get: (exportId: string) =>
    apiFetch<ExportPublic>(`/exports/${exportId}`),
  download: (exportId: string, filename: string) =>
    apiDownload(`/exports/${exportId}/download`, filename),
};

// ── Panelist import ───────────────────────────────────────────────────────────

export interface ImportRowError {
  row: number;
  field: string | null;
  message: string;
}

export interface ImportJobPublic {
  id: string;
  status: "queued" | "running" | "completed" | "failed";
  total_rows: number;
  imported_rows: number;
  failed_rows: number;
  errors: ImportRowError[];
  created_at: string;
  completed_at: string | null;
}

// ── Panelist management ───────────────────────────────────────────────────────

export interface PanelistPublic {
  id: string;
  external_id: string | null;
  display_name: string | null;
  email: string | null;
  phone: string | null;
  is_active: boolean;
  tags: string[];
  portal_token: string | null;
  created_at: string;
  anonymized_at: string | null;
}

export interface PanelistUpdate {
  display_name?: string;
  is_active?: boolean;
  email?: string;
  phone?: string;
  demographics?: Record<string, string>;
}

export interface PanelPublic {
  id: string;
  name: string;
  type: string;
  description: string | null;
  member_count: number;
  created_at: string;
}

export interface MemberPublic {
  membership_id: string;
  panelist_id: string;
  external_id: string | null;
  display_name: string | null;
  email: string | null;
  status: string;
  joined_at: string;
}

export interface BulkTagRequest {
  panelist_ids: string[];
  add_tags?: string[];
  remove_tags?: string[];
}

export interface BulkTagResult {
  updated: number;
  tags_added: string[];
  tags_removed: string[];
}

export interface AnonymizeResponse {
  panelist_id: string;
  anonymized_at: string;
  notifications_deleted: number;
  invitations_deleted: number;
  slots_cancelled: number;
}

export const panelistsApi = {
  list: (q?: string, activeOnly?: boolean, tag?: string) => {
    const params = new URLSearchParams();
    if (q) params.set("q", q);
    if (activeOnly) params.set("active_only", "true");
    if (tag) params.set("tag", tag);
    const qs = params.toString();
    return apiFetch<PanelistPublic[]>(`/panelists${qs ? `?${qs}` : ""}`);
  },
  get: (id: string) => apiFetch<PanelistPublic>(`/panelists/${id}`),
  update: (id: string, data: PanelistUpdate) =>
    apiFetch<PanelistPublic>(`/panelists/${id}`, { method: "PATCH", body: JSON.stringify(data) }),
  delete: (id: string) => apiFetch<void>(`/panelists/${id}`, { method: "DELETE" }),
  anonymize: (id: string) => apiFetch<AnonymizeResponse>(`/panelists/${id}/anonymize`, { method: "POST" }),
  listImports: () => apiFetch<ImportJobPublic[]>(`/panelists/import`),
  getImport: (jobId: string) => apiFetch<ImportJobPublic>(`/panelists/import/${jobId}`),
  listTags: () => apiFetch<string[]>("/panelists/tags"),
  bulkTag: (data: BulkTagRequest) =>
    apiFetch<BulkTagResult>("/panelists/bulk/tag", { method: "POST", body: JSON.stringify(data) }),

  // FormData upload — cannot use apiFetch because we must NOT set Content-Type manually;
  // the browser must set it with the correct multipart boundary.
  uploadCsv: async (file: File): Promise<ImportJobPublic> => {
    const BASE = (import.meta.env.VITE_API_BASE as string | undefined) ?? "/api/v1";
    const token = localStorage.getItem("access_token");
    const form = new FormData();
    form.append("file", file);
    const res = await fetch(`${BASE}/panelists/import`, {
      method: "POST",
      body: form,
      headers: token ? { Authorization: `Bearer ${token}` } : {},
    });
    if (!res.ok) throw new Error(`${res.status} ${res.statusText}`);
    return res.json() as Promise<ImportJobPublic>;
  },
};

// ── Invitation API ────────────────────────────────────────────────────────────

export interface InvitationPublic {
  id: string;
  deployment_id: string;
  panelist_id: string;
  panelist_name: string | null;
  email: string;
  status: "queued" | "sent" | "failed";
  error_detail: string | null;
  sent_at: string | null;
  created_at: string;
}

export const invitationsApi = {
  list: (deploymentId: string) =>
    apiFetch<InvitationPublic[]>(`/deployments/${deploymentId}/invitations`),
  send: (deploymentId: string, panelistIds: string[]) =>
    apiFetch<InvitationPublic[]>(`/deployments/${deploymentId}/invitations`, {
      method: "POST",
      body: JSON.stringify({ panelist_ids: panelistIds }),
    }),
};

// ── Dashboard API ─────────────────────────────────────────────────────────────

export interface DashboardStats {
  total_studies: number;
  active_deployments: number;
  total_panelists: number;
  total_analyses: number;
}

export interface ActiveDeploymentSummary {
  id: string;
  name: string;
  study_id: string;
  study_title: string;
  study_code: string;
  mode: string;
  status: string;
  session_count: number;
  target_n: number | null;
  opens_at: string;
  closes_at: string;
}

export interface RecentStudySummary {
  id: string;
  code: string;
  title: string;
  method: string;
  version_status: string | null;
  has_active_deployment: boolean;
  created_at: string;
}

export interface RecentAnalysisSummary {
  id: string;
  study_id: string;
  study_title: string;
  study_code: string;
  method: string;
  created_at: string;
}

export interface DashboardData {
  stats: DashboardStats;
  active_deployments: ActiveDeploymentSummary[];
  recent_studies: RecentStudySummary[];
  recent_analyses: RecentAnalysisSummary[];
}

export const dashboardApi = {
  get: () => apiFetch<DashboardData>("/dashboard"),
};

// ── Schedule API ──────────────────────────────────────────────────────────────

export interface ScheduleSlotPublic {
  id: string;
  deployment_id: string;
  panelist_id: string | null;
  panelist_name: string | null;
  panelist_external_id: string | null;
  booth_label: string;
  slot_time: string;
  status: "open" | "assigned" | "completed" | "no_show";
  created_at: string;
}

export interface SlotsBulkCreate {
  booths: string[];
  slot_times: string[];
}

export interface SlotUpdate {
  panelist_id?: string | null;
  status?: string;
}

export interface AutoAssignRequest {
  panelist_ids?: string[] | null;
}

export interface AutoAssignResult {
  assigned: number;
  skipped: number;
  slots: ScheduleSlotPublic[];
}

export interface SlotGenerateRequest {
  start_date: string;
  end_date: string;
  days_of_week?: number[];
  times: string[];
  booths: string[];
  timezone?: string;
}

export interface SlotGenerateResult {
  generated: number;
  skipped: number;
  slots: ScheduleSlotPublic[];
}

export const scheduleApi = {
  list: (deploymentId: string) =>
    apiFetch<ScheduleSlotPublic[]>(`/deployments/${deploymentId}/schedule`),
  bulkCreate: (deploymentId: string, data: SlotsBulkCreate) =>
    apiFetch<ScheduleSlotPublic[]>(`/deployments/${deploymentId}/schedule`, {
      method: "POST",
      body: JSON.stringify(data),
    }),
  generate: (deploymentId: string, data: SlotGenerateRequest) =>
    apiFetch<SlotGenerateResult>(`/deployments/${deploymentId}/schedule/generate`, {
      method: "POST",
      body: JSON.stringify(data),
    }),
  update: (deploymentId: string, slotId: string, data: SlotUpdate) =>
    apiFetch<ScheduleSlotPublic>(`/deployments/${deploymentId}/schedule/${slotId}`, {
      method: "PATCH",
      body: JSON.stringify(data),
    }),
  delete: (deploymentId: string, slotId: string) =>
    apiFetch<void>(`/deployments/${deploymentId}/schedule/${slotId}`, { method: "DELETE" }),
  autoAssign: (deploymentId: string, data: AutoAssignRequest) =>
    apiFetch<AutoAssignResult>(`/deployments/${deploymentId}/schedule/auto-assign`, {
      method: "POST",
      body: JSON.stringify(data),
    }),
  clearAssignments: (deploymentId: string) =>
    apiFetch<void>(`/deployments/${deploymentId}/schedule`, { method: "DELETE" }),
};

// ── Samples bulk ops ──────────────────────────────────────────────────────────

export interface StudySampleBulkItem {
  sample_id: string;
  internal_code: string;
  default_blind_code?: string | null;
  display_order?: number;
}

// ── Panels API ────────────────────────────────────────────────────────────────

export const panelsApi = {
  list: () => apiFetch<PanelPublic[]>(`/panels`),
  create: (data: { name: string; type: string; description?: string }) =>
    apiFetch<PanelPublic>(`/panels`, { method: "POST", body: JSON.stringify(data) }),
  getMembers: (panelId: string) => apiFetch<MemberPublic[]>(`/panels/${panelId}/members`),
  addMember: (panelId: string, panelistId: string, status = "active") =>
    apiFetch<MemberPublic>(`/panels/${panelId}/members`, {
      method: "POST",
      body: JSON.stringify({ panelist_id: panelistId, status }),
    }),
  removeMember: (panelId: string, membershipId: string) =>
    apiFetch<void>(`/panels/${panelId}/members/${membershipId}`, { method: "DELETE" }),
};

// ── Notifications API ─────────────────────────────────────────────────────────

export interface NotificationPublic {
  id: string;
  channel: string;
  subject: string | null;
  body: string;
  related_type: string | null;
  related_id: string | null;
  scheduled_for: string;
  sent_at: string | null;
  read_at: string | null;
}

export const notificationsApi = {
  list: (unreadOnly = false, limit = 50) =>
    apiFetch<NotificationPublic[]>(
      `/notifications?unread_only=${unreadOnly}&limit=${limit}`,
    ),
  markRead: (id: string) =>
    apiFetch<NotificationPublic>(`/notifications/${id}/read`, { method: "PATCH" }),
};

// ── Report Templates ──────────────────────────────────────────────────────────

export interface ReportTemplatePublic {
  id: string;
  organization_id: string;
  name: string;
  css_override: string | null;
  header_html: string | null;
  is_default: boolean;
  created_by: string;
  created_at: string;
}

export interface ReportTemplateCreate {
  name: string;
  css_override?: string | null;
  header_html?: string | null;
  is_default?: boolean;
}

export interface ReportTemplatePatch {
  name?: string;
  css_override?: string | null;
  header_html?: string | null;
  is_default?: boolean;
}

export const reportTemplatesApi = {
  list: () => apiFetch<ReportTemplatePublic[]>("/report-templates"),
  create: (data: ReportTemplateCreate) =>
    apiFetch<ReportTemplatePublic>("/report-templates", {
      method: "POST",
      body: JSON.stringify(data),
    }),
  update: (id: string, data: ReportTemplatePatch) =>
    apiFetch<ReportTemplatePublic>(`/report-templates/${id}`, {
      method: "PATCH",
      body: JSON.stringify(data),
    }),
  delete: (id: string) =>
    apiFetch<void>(`/report-templates/${id}`, { method: "DELETE" }),
};

// ── Scheduled Reports ─────────────────────────────────────────────────────────

export interface ScheduledReportPublic {
  id: string;
  study_version_id: string;
  name: string;
  format: "pdf" | "docx" | "csv";
  frequency: "daily" | "weekly" | "monthly";
  recipients: string[];
  next_run_at: string;
  last_run_at: string | null;
  is_active: boolean;
  created_at: string;
}

export interface ScheduledReportCreate {
  study_version_id: string;
  name: string;
  format: "pdf" | "docx" | "csv";
  frequency: "daily" | "weekly" | "monthly";
  recipients: string[];
  first_run_at: string;
}

export interface ScheduledReportPatch {
  name?: string;
  format?: string;
  frequency?: string;
  recipients?: string[];
  next_run_at?: string;
  is_active?: boolean;
}

export const scheduledReportsApi = {
  list: (studyVersionId?: string) =>
    apiFetch<ScheduledReportPublic[]>(
      `/scheduled-reports${studyVersionId ? `?study_version_id=${studyVersionId}` : ""}`
    ),
  create: (data: ScheduledReportCreate) =>
    apiFetch<ScheduledReportPublic>("/scheduled-reports", {
      method: "POST",
      body: JSON.stringify(data),
    }),
  update: (id: string, data: ScheduledReportPatch) =>
    apiFetch<ScheduledReportPublic>(`/scheduled-reports/${id}`, {
      method: "PATCH",
      body: JSON.stringify(data),
    }),
  delete: (id: string) =>
    apiFetch<void>(`/scheduled-reports/${id}`, { method: "DELETE" }),
};

// ── Cross-study Comparison ────────────────────────────────────────────────────

export interface CompareRequest {
  study_ids: string[];
  metric: "anova_means" | "anova_mixed_means" | "descriptive_stats" | "completion_rate";
  question_code?: string;
}

export interface StudyMetaCompare {
  study_id: string;
  study_code: string;
  study_title: string;
  version_no: number;
}

export interface CompareResult {
  metric: string;
  question_code: string | null;
  studies: StudyMetaCompare[];
  samples: string[];
  data: Record<string, Record<string, number | null>>;
}

export const comparisonApi = {
  compare: (data: CompareRequest) =>
    apiFetch<CompareResult>("/compare", { method: "POST", body: JSON.stringify(data) }),
};

// ── Admin API ─────────────────────────────────────────────────────────────────

export interface OrgPublic {
  id: string;
  name: string;
  slug: string;
  created_at: string;
}

export interface OrgMemberPublic {
  user_id: string;
  email: string;
  full_name: string;
  role: string;
  is_active: boolean;
  joined_at: string;
  last_login_at: string | null;
}

export interface UserInvitationPublic {
  id: string;
  email: string;
  role: string;
  invited_by: string | null;
  created_at: string;
  expires_at: string;
  accepted_at: string | null;
}

export interface UserInvitationCreate {
  email: string;
  role: string;
}

export interface UsageStatDay {
  date: string;
  sessions: number;
}

export interface UsageStats {
  total_studies: number;
  total_panelists: number;
  total_sessions: number;
  sessions_last_30d: number;
  total_analyses: number;
  total_exports: number;
  total_members: number;
  daily_sessions: UsageStatDay[];
}

export interface AuditLogEntry {
  id: number;
  actor_id: string | null;
  action: string;
  entity_type: string;
  entity_id: string;
  before: Record<string, unknown> | null;
  after: Record<string, unknown> | null;
  ip_hash: string | null;
  at: string;
}

export const auditApi = {
  list: (params?: {
    entity_type?: string;
    actor_id?: string;
    limit?: number;
    offset?: number;
  }): Promise<AuditLogEntry[]> => {
    const qs = new URLSearchParams();
    if (params?.entity_type) qs.set("entity_type", params.entity_type);
    if (params?.actor_id) qs.set("actor_id", params.actor_id);
    if (params?.limit != null) qs.set("limit", String(params.limit));
    if (params?.offset != null) qs.set("offset", String(params.offset));
    const q = qs.toString();
    return apiFetch<AuditLogEntry[]>(`/admin/audit-log${q ? `?${q}` : ""}`);
  },
};

export const adminApi = {
  getOrg: () => apiFetch<OrgPublic>("/admin/org"),
  patchOrg: (name: string) =>
    apiFetch<OrgPublic>("/admin/org", { method: "PATCH", body: JSON.stringify({ name }) }),

  listMembers: () => apiFetch<OrgMemberPublic[]>("/admin/members"),
  patchMember: (userId: string, role: string) =>
    apiFetch<OrgMemberPublic>(`/admin/members/${userId}`, {
      method: "PATCH",
      body: JSON.stringify({ role }),
    }),
  deactivateMember: (userId: string) =>
    apiFetch<void>(`/admin/members/${userId}`, { method: "DELETE" }),

  listInvitations: () => apiFetch<UserInvitationPublic[]>("/admin/invitations"),
  createInvitation: (data: UserInvitationCreate) =>
    apiFetch<UserInvitationPublic>("/admin/invitations", {
      method: "POST",
      body: JSON.stringify(data),
    }),
  revokeInvitation: (id: string) =>
    apiFetch<void>(`/admin/invitations/${id}`, { method: "DELETE" }),

  getStats: () => apiFetch<UsageStats>("/admin/stats"),
};

// ── Accept Invite (public, no auth) ──────────────────────────────────────────

export interface AcceptInviteRequest {
  token: string;
  full_name: string;
  password: string;
}

export interface AuthResponse {
  access_token: string;
  token_type: string;
  expires_in: number;
  expires_at: string;
  user: {
    id: string;
    email: string;
    full_name: string;
    role: string;
    locale: string;
    organizations: { id: string; name: string; slug: string; role: string }[];
  };
}

export async function acceptInvite(data: AcceptInviteRequest): Promise<AuthResponse> {
  const BASE = (import.meta.env.VITE_API_BASE as string | undefined) ?? "/api/v1";
  const res = await fetch(`${BASE}/auth/accept-invite`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error((err as { detail?: string }).detail ?? `${res.status} ${res.statusText}`);
  }
  return res.json() as Promise<AuthResponse>;
}
