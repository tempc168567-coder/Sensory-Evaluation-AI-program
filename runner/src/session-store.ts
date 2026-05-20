/**
 * Persists active session state to localStorage so the evaluation
 * can resume after a page reload or tablet sleep/wake cycle.
 *
 * TTL: 12 hours.  Sessions expire automatically to avoid a stale
 * slot blocking a new panelist on the same booth.
 */

export interface PersistedSession {
  token: string;
  phase: "evaluating";
  sessionId: string;
  sessionToken: string;
  steps: unknown[];       // Step[] — serialised as JSON
  allServings: unknown[];
  currentStepIdx: number;
  collectedAnswers: unknown;
  locale: string;
  savedAt: number;
}

const KEY = "sensory-session";
const TTL = 12 * 60 * 60 * 1000; // 12 h

export function saveSessionState(data: Omit<PersistedSession, "savedAt">): void {
  try {
    localStorage.setItem(KEY, JSON.stringify({ ...data, savedAt: Date.now() }));
  } catch {
    // Storage full or private-browsing restriction — non-fatal
  }
}

export function loadSessionState(token: string): PersistedSession | null {
  try {
    const raw = localStorage.getItem(KEY);
    if (!raw) return null;
    const data = JSON.parse(raw) as PersistedSession;
    if (data.token !== token) return null;
    if (Date.now() - data.savedAt > TTL) {
      clearSessionState();
      return null;
    }
    return data;
  } catch {
    return null;
  }
}

export function clearSessionState(): void {
  try {
    localStorage.removeItem(KEY);
  } catch {}
}
