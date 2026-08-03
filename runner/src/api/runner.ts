const BASE = (import.meta.env.VITE_API_BASE as string | undefined) ?? "/api/v1";

// ── Types ─────────────────────────────────────────────────────────────────────

export interface Serving {
  id: string;
  position: number;
  blind_code: string;
  study_sample_id: string;
}

export interface QuestionOption {
  id: string;
  order_no: number;
  label: string;
  value: string | null;
  attribute_id: string | null;
}

export interface RunnerQuestion {
  id: string;
  order_no: number;
  type: string;
  code: string;
  prompt: string;
  config: Record<string, unknown>;
  attribute_id: string | null;
  per_sample: boolean;
  is_required: boolean;
  show_when: Record<string, unknown> | null;
  options: QuestionOption[];
}

export interface SessionStartResponse {
  session_id: string;
  session_token: string;
  expires_at: string;
  questionnaire: {
    questions: RunnerQuestion[];
    servings: Serving[];
  };
}

export interface DeploymentInfo {
  name: string;
  mode: string;
  organization_name: string;
  consent_text: string;
  consent_version: string;
}

export interface ResponseValue {
  value_type: string;
  integer_value?: number | null;
  text_value?: string | null;
  numeric_value?: number | null;
  bool_value?: boolean | null;
  json_value?: Record<string, unknown> | null;
  attribute_id?: string | null;
  option_id?: string | null;
}

export interface ResponsePayload {
  question_id: string;
  serving_id?: string | null;
  duration_ms?: number;
  values: ResponseValue[];
}

// ── API functions ─────────────────────────────────────────────────────────────

async function runFetch<T>(
  path: string,
  extraHeaders: Record<string, string>,
  init: RequestInit = {},
): Promise<T> {
  const res = await fetch(`${BASE}${path}`, {
    ...init,
    headers: { "Content-Type": "application/json", ...extraHeaders, ...(init.headers as Record<string, string> | undefined) },
  });
  if (!res.ok) {
    const body = await res.json().catch(() => ({})) as { detail?: string };
    throw new Error(body.detail ?? `${res.status} ${res.statusText}`);
  }
  if (res.status === 204) return undefined as T;
  return res.json() as Promise<T>;
}

export interface BoothSession {
  slot_id: string;
  panelist_id: string;
  panelist_name: string | null;
  external_id: string | null;
  booth_label: string;
  slot_time: string | null;
}

export function getDeploymentInfo(deploymentToken: string): Promise<DeploymentInfo> {
  return runFetch<DeploymentInfo>("/run/deployment-info", {
    "X-Deployment-Token": deploymentToken,
  });
}

export function getBoothSession(deploymentToken: string, booth: string): Promise<BoothSession> {
  return runFetch<BoothSession>(
    `/run/booth-session?booth=${encodeURIComponent(booth)}`,
    { "X-Deployment-Token": deploymentToken },
  );
}

export function createAnonymousPanelist(
  deploymentToken: string,
  consentVersion: string,
): Promise<{ panelist_id: string }> {
  return runFetch(
    "/run/panelists",
    { "X-Deployment-Token": deploymentToken },
    {
      method: "POST",
      body: JSON.stringify({ consent_version: consentVersion }),
    },
  );
}

export function startSession(
  deploymentToken: string,
  panelistId: string,
  locale = "en",
): Promise<SessionStartResponse> {
  return runFetch<SessionStartResponse>(
    "/run/sessions",
    { "X-Deployment-Token": deploymentToken },
    { method: "POST", body: JSON.stringify({ panelist_id: panelistId, locale }) },
  );
}

export type SubmitSessionStatus = "in_progress" | "screened_out" | "quota_full";

export function submitResponse(
  sessionId: string,
  sessionToken: string,
  data: ResponsePayload,
): Promise<{ response_id: string; accepted: boolean; session_status: SubmitSessionStatus }> {
  return runFetch(
    `/run/sessions/${sessionId}/responses`,
    { "X-Session-Token": sessionToken },
    {
      method: "POST",
      body: JSON.stringify({
        question_id: data.question_id,
        serving_id: data.serving_id ?? null,
        duration_ms: data.duration_ms,
        responded_at: new Date().toISOString(),
        values: data.values,
      }),
    },
  );
}

export interface TimeseriesPoint {
  t_ms: number;
  attribute_id?: string | null;
  event?: string | null;    // "start" | "dominant" | "stop" (TDS); "check" | "uncheck" (TCATA)
  intensity?: number | null; // TI
}

export interface TimeseriesUploadResult {
  response_id: string;
  accepted: boolean;
  points_saved: number;
}

export function uploadTimeseries(
  sessionId: string,
  sessionToken: string,
  data: {
    question_id: string;
    serving_id?: string | null;
    duration_ms?: number;
    points: TimeseriesPoint[];
  },
): Promise<TimeseriesUploadResult> {
  return runFetch<TimeseriesUploadResult>(
    `/run/sessions/${sessionId}/timeseries`,
    { "X-Session-Token": sessionToken },
    { method: "POST", body: JSON.stringify(data) },
  );
}

export function completeSession(sessionId: string, sessionToken: string): Promise<void> {
  return runFetch<void>(
    `/run/sessions/${sessionId}/complete`,
    { "X-Session-Token": sessionToken },
    { method: "POST" },
  );
}
