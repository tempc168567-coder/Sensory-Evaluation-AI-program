import { createRoute } from "@tanstack/react-router";
import { useState } from "react";
import { rootRoute } from "./__root";
import {
  startSession,
  submitResponse,
  completeSession,
  type Serving,
  type RunnerQuestion,
  type SessionStartResponse,
} from "../api/runner";

// ── Route ─────────────────────────────────────────────────────────────────────

export const runRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/run",
  validateSearch: (search: Record<string, unknown>): { token: string } => ({
    token: typeof search.token === "string" ? search.token : "",
  }),
  component: RunnerPage,
});

// ── State types ───────────────────────────────────────────────────────────────

interface ActiveSession {
  sessionId: string;
  sessionToken: string;
  questions: RunnerQuestion[];
  servings: Serving[];
  startedAt: number;
}

type Phase = "start" | "question" | "submitted" | "complete";

// ── Page ──────────────────────────────────────────────────────────────────────

function RunnerPage() {
  const { token } = runRoute.useSearch();

  const [phase, setPhase] = useState<Phase>("start");
  const [session, setSession] = useState<ActiveSession | null>(null);
  const [panelistId, setPanelistId] = useState("");
  const [selected, setSelected] = useState<Serving | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (!token) {
    return (
      <Shell>
        <ErrorCard message="No deployment token in URL. Access this page via the link provided by your researcher." />
      </Shell>
    );
  }

  // ── Start ────────────────────────────────────────────────────────────────

  async function handleStart(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const res: SessionStartResponse = await startSession(token, panelistId.trim());
      setSession({
        sessionId: String(res.session_id),
        sessionToken: res.session_token,
        questions: res.questionnaire.questions,
        servings: res.questionnaire.servings,
        startedAt: Date.now(),
      });
      setPhase("question");
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to start session.");
    } finally {
      setLoading(false);
    }
  }

  // ── Submit ───────────────────────────────────────────────────────────────

  async function handleConfirm() {
    if (!session || !selected) return;
    setError(null);
    setLoading(true);
    try {
      const question = session.questions[0];
      await submitResponse(session.sessionId, session.sessionToken, {
        question_id: question.id,
        serving_id: selected.id,
        text_value: selected.blind_code,
        duration_ms: Date.now() - session.startedAt,
      });
      setPhase("submitted");
      await completeSession(session.sessionId, session.sessionToken);
      setPhase("complete");
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to submit. Please try again.");
      setLoading(false);
    }
  }

  // ── Render ───────────────────────────────────────────────────────────────

  if (phase === "start") {
    return (
      <Shell>
        <div style={s.card}>
          <div style={s.logo}>Sensory Platform</div>
          <h1 style={s.title}>Welcome</h1>
          <p style={s.subtitle}>Enter your Panelist ID to begin the evaluation.</p>
          <form onSubmit={handleStart} style={s.form}>
            <label style={s.label}>
              Panelist ID
              <input
                value={panelistId}
                onChange={(e) => setPanelistId(e.target.value)}
                placeholder="xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx"
                required
                autoFocus
                style={{ ...s.input, fontFamily: "monospace", fontSize: "0.85rem" }}
              />
            </label>
            {error && <p style={s.error}>{error}</p>}
            <button type="submit" disabled={loading} style={s.btnPrimary}>
              {loading ? "Starting…" : "Start Evaluation"}
            </button>
          </form>
        </div>
      </Shell>
    );
  }

  if ((phase === "question" || phase === "submitted") && session) {
    const question = session.questions[0];
    const servings = [...session.servings].sort((a, b) => a.position - b.position);

    return (
      <Shell>
        <div style={s.card}>
          <p style={s.stepLabel}>Triangle Test</p>
          <h2 style={s.questionPrompt}>
            {question?.prompt ?? "Please identify the odd sample."}
          </h2>
          <p style={s.instruction}>
            Taste the three samples below. Select the one sample that is <strong>different</strong> from the other two.
          </p>

          <div style={s.cupRow}>
            {servings.map((srv) => {
              const isSelected = selected?.id === srv.id;
              return (
                <button
                  key={srv.id}
                  onClick={() => { if (!loading) setSelected(srv); }}
                  disabled={loading}
                  style={{
                    ...s.cupBtn,
                    ...(isSelected ? s.cupSelected : s.cupIdle),
                  }}
                >
                  <span style={s.cupLabel}>Sample</span>
                  <span style={s.cupCode}>{srv.blind_code}</span>
                </button>
              );
            })}
          </div>

          {selected && (
            <div style={s.confirmRow}>
              <p style={s.confirmText}>
                You selected <strong>{selected.blind_code}</strong> as the odd sample.
              </p>
              <button
                onClick={handleConfirm}
                disabled={loading}
                style={s.btnConfirm}
              >
                {phase === "submitted" ? "Submitting…" : loading ? "Submitting…" : "Confirm"}
              </button>
            </div>
          )}

          {error && <p style={{ ...s.error, textAlign: "center" }}>{error}</p>}
        </div>
      </Shell>
    );
  }

  if (phase === "complete") {
    return (
      <Shell>
        <div style={s.card}>
          <div style={s.checkmark}>✓</div>
          <h1 style={s.title}>Thank You!</h1>
          <p style={s.subtitle}>
            Your response has been recorded. You may close this window.
          </p>
        </div>
      </Shell>
    );
  }

  return null;
}

// ── Sub-components ────────────────────────────────────────────────────────────

function Shell({ children }: { children: React.ReactNode }) {
  return (
    <div style={s.shell}>
      {children}
    </div>
  );
}

function ErrorCard({ message }: { message: string }) {
  return (
    <div style={s.card}>
      <h2 style={{ color: "#dc2626", marginBottom: "0.5rem" }}>Error</h2>
      <p style={{ color: "#6b7280" }}>{message}</p>
    </div>
  );
}

// ── Styles ────────────────────────────────────────────────────────────────────

const s = {
  shell: {
    minHeight: "100vh",
    background: "#f8fafc",
    display: "flex",
    alignItems: "center",
    justifyContent: "center",
    padding: "1.5rem",
  },
  card: {
    background: "#fff",
    borderRadius: 16,
    padding: "2.5rem 2rem",
    width: "100%",
    maxWidth: 480,
    boxShadow: "0 4px 24px rgba(0,0,0,0.09)",
    textAlign: "center" as const,
  },
  logo: {
    fontSize: "0.75rem",
    fontWeight: 700,
    letterSpacing: "0.1em",
    textTransform: "uppercase" as const,
    color: "#9ca3af",
    marginBottom: "1.5rem",
  },
  title: {
    margin: "0 0 0.5rem",
    fontSize: "1.75rem",
    fontWeight: 700,
    color: "#111827",
  },
  subtitle: {
    margin: "0 0 1.5rem",
    color: "#6b7280",
    fontSize: "0.95rem",
    lineHeight: 1.5,
  },
  stepLabel: {
    margin: "0 0 0.5rem",
    fontSize: "0.75rem",
    fontWeight: 700,
    letterSpacing: "0.08em",
    textTransform: "uppercase" as const,
    color: "#2563eb",
  },
  questionPrompt: {
    margin: "0 0 0.5rem",
    fontSize: "1.25rem",
    fontWeight: 700,
    color: "#111827",
  },
  instruction: {
    margin: "0 0 2rem",
    color: "#6b7280",
    fontSize: "0.9rem",
    lineHeight: 1.6,
  },
  cupRow: {
    display: "flex",
    justifyContent: "center",
    gap: "1.5rem",
    marginBottom: "2rem",
    flexWrap: "wrap" as const,
  },
  cupBtn: {
    width: 110,
    height: 110,
    borderRadius: "50%",
    display: "flex",
    flexDirection: "column" as const,
    alignItems: "center",
    justifyContent: "center",
    cursor: "pointer",
    border: "3px solid",
    transition: "all 0.15s ease",
    gap: 4,
  },
  cupIdle: {
    background: "#f3f4f6",
    borderColor: "#d1d5db",
    color: "#374151",
  },
  cupSelected: {
    background: "#2563eb",
    borderColor: "#1d4ed8",
    color: "#fff",
    boxShadow: "0 0 0 4px rgba(37,99,235,0.2)",
  },
  cupLabel: {
    fontSize: "0.65rem",
    fontWeight: 600,
    letterSpacing: "0.06em",
    textTransform: "uppercase" as const,
    opacity: 0.7,
  },
  cupCode: {
    fontSize: "1.6rem",
    fontWeight: 800,
    fontFamily: "monospace",
    lineHeight: 1,
  },
  confirmRow: {
    background: "#eff6ff",
    borderRadius: 10,
    padding: "1rem 1.25rem",
    marginBottom: "1rem",
  },
  confirmText: {
    margin: "0 0 0.75rem",
    color: "#1e40af",
    fontSize: "0.9rem",
  },
  form: {
    display: "flex",
    flexDirection: "column" as const,
    gap: "1rem",
    textAlign: "left" as const,
  },
  label: {
    display: "flex",
    flexDirection: "column" as const,
    gap: "0.3rem",
    fontSize: "0.875rem",
    fontWeight: 500,
    color: "#374151",
  },
  input: {
    padding: "0.6rem 0.75rem",
    border: "1px solid #d1d5db",
    borderRadius: 8,
    fontSize: "1rem",
    fontFamily: "inherit",
    outline: "none",
  },
  error: {
    color: "#dc2626",
    fontSize: "0.875rem",
    margin: 0,
  },
  btnPrimary: {
    padding: "0.75rem",
    background: "#2563eb",
    color: "#fff",
    border: "none",
    borderRadius: 8,
    fontSize: "1rem",
    fontWeight: 600,
    cursor: "pointer",
    marginTop: "0.5rem",
  },
  btnConfirm: {
    padding: "0.65rem 2rem",
    background: "#16a34a",
    color: "#fff",
    border: "none",
    borderRadius: 8,
    fontSize: "0.95rem",
    fontWeight: 600,
    cursor: "pointer",
  },
  checkmark: {
    width: 72,
    height: 72,
    borderRadius: "50%",
    background: "#dcfce7",
    color: "#16a34a",
    fontSize: "2rem",
    fontWeight: 700,
    display: "flex",
    alignItems: "center",
    justifyContent: "center",
    margin: "0 auto 1.5rem",
  },
} as const;
