const BASE = (import.meta.env.VITE_API_BASE as string | undefined) ?? "/api/v1";

// ── Types ─────────────────────────────────────────────────────────────────────

export interface Serving {
  id: string;
  position: number;
  blind_code: string;
  study_sample_id: string;
}

export interface RunnerQuestion {
  id: string;
  order_no: number;
  type: string;
  prompt: string;
  config: Record<string, unknown>;
  per_sample: boolean;
  is_required: boolean;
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

export function startSession(
  deploymentToken: string,
  externalId: string,
): Promise<SessionStartResponse> {
  return runFetch<SessionStartResponse>(
    "/run/sessions",
    { "X-Deployment-Token": deploymentToken },
    { method: "POST", body: JSON.stringify({ external_id: externalId }) },
  );
}

export function submitResponse(
  sessionId: string,
  sessionToken: string,
  data: { question_id: string; serving_id: string; text_value: string; duration_ms: number },
): Promise<{ response_id: string; accepted: boolean }> {
  return runFetch(
    `/run/sessions/${sessionId}/responses`,
    { "X-Session-Token": sessionToken },
    {
      method: "POST",
      body: JSON.stringify({
        question_id: data.question_id,
        serving_id: data.serving_id,
        duration_ms: data.duration_ms,
        responded_at: new Date().toISOString(),
        values: [{ value_type: "text", text_value: data.text_value }],
      }),
    },
  );
}

export function completeSession(sessionId: string, sessionToken: string): Promise<void> {
  return runFetch<void>(
    `/run/sessions/${sessionId}/complete`,
    { "X-Session-Token": sessionToken },
    { method: "POST" },
  );
}
