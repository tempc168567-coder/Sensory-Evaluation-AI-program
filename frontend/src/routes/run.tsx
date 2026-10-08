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
import { bi } from "../lib/i18n";
import { mac } from "../styles/macos";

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
  const [evaluatorId, setEvaluatorId] = useState("");
  const [selected, setSelected] = useState<Serving | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (!token) {
    return (
      <Shell>
        <ErrorCard message={bi("runner_no_token")} />
      </Shell>
    );
  }

  // ── Start ────────────────────────────────────────────────────────────────

  async function handleStart(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const res: SessionStartResponse = await startSession(token, evaluatorId.trim());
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
          <div style={s.logo}>{bi("app_name")}</div>
          <h1 style={s.title}>{bi("runner_welcome")}</h1>
          <p style={s.subtitle}>{bi("runner_enter_id")}</p>
          <form onSubmit={handleStart} style={s.form}>
            <label style={s.label}>
              {bi("panelist_id")}
              <input
                value={evaluatorId}
                onChange={(e) => setEvaluatorId(e.target.value)}
                placeholder="e.g. F000158"
                required
                autoFocus
                style={{ ...s.input, fontFamily: "monospace", fontSize: "0.85rem" }}
              />
            </label>
            {error && <p style={s.error}>{error}</p>}
            <button type="submit" disabled={loading} style={s.btnPrimary}>
              {loading ? bi("runner_starting") : bi("runner_start_eval")}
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
          <p style={s.stepLabel}>{bi("runner_triangle_test")}</p>
          <h2 style={s.questionPrompt}>
            {question?.prompt ?? bi("runner_instruction")}
          </h2>
          <p style={s.instruction}>
            {bi("runner_instruction")}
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
                  <span style={s.cupLabel}>{bi("runner_sample")}</span>
                  <span style={s.cupCode}>{srv.blind_code}</span>
                </button>
              );
            })}
          </div>

          {selected && (
            <div style={s.confirmRow}>
              <p style={s.confirmText}>
                {bi("runner_you_selected").replace("{code}", selected.blind_code)}
              </p>
              <button
                onClick={handleConfirm}
                disabled={loading}
                style={s.btnConfirm}
              >
                {phase === "submitted" || loading ? bi("runner_submitting") : bi("runner_confirm")}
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
          <h1 style={s.title}>{bi("runner_thank_you")}</h1>
          <p style={s.subtitle}>
            {bi("runner_response_recorded")}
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
      <h2 style={{ color: mac.color.red, marginBottom: "0.5rem" }}>{bi("runner_error")}</h2>
      <p style={{ color: mac.color.secondaryLabel }}>{message}</p>
    </div>
  );
}

// ── Styles ────────────────────────────────────────────────────────────────────

const s = {
  shell: {
    minHeight: "100vh",
    background: `linear-gradient(160deg, #eef0f3 0%, ${mac.color.deskBg} 100%)`,
    display: "flex",
    alignItems: "center",
    justifyContent: "center",
    padding: "1.5rem",
    fontFamily: mac.font.system,
  },
  card: {
    background: mac.color.windowBg,
    borderRadius: mac.radius.window,
    padding: "2.5rem 2rem",
    width: "100%",
    maxWidth: 480,
    boxShadow: mac.shadow.window,
    textAlign: "center" as const,
  },
  logo: {
    fontSize: "0.75rem",
    fontWeight: 700,
    letterSpacing: "0.1em",
    textTransform: "uppercase" as const,
    color: mac.color.tertiaryLabel,
    marginBottom: "1.5rem",
  },
  title: {
    margin: "0 0 0.5rem",
    fontSize: "1.65rem",
    fontWeight: 700,
    color: mac.color.label,
  },
  subtitle: {
    margin: "0 0 1.5rem",
    color: mac.color.secondaryLabel,
    fontSize: "0.95rem",
    lineHeight: 1.5,
  },
  stepLabel: {
    margin: "0 0 0.5rem",
    fontSize: "0.75rem",
    fontWeight: 700,
    letterSpacing: "0.08em",
    textTransform: "uppercase" as const,
    color: mac.color.accent,
  },
  questionPrompt: {
    margin: "0 0 0.5rem",
    fontSize: "1.2rem",
    fontWeight: 700,
    color: mac.color.label,
  },
  instruction: {
    margin: "0 0 2rem",
    color: mac.color.secondaryLabel,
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
    background: mac.color.controlFill,
    borderColor: mac.color.controlBorder,
    color: mac.color.label,
  },
  cupSelected: {
    background: mac.color.accent,
    borderColor: mac.color.accent,
    color: "#fff",
    boxShadow: "0 0 0 4px rgba(0,122,255,0.2)",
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
    fontFamily: mac.font.mono,
    lineHeight: 1,
  },
  confirmRow: {
    background: mac.color.accentSoft,
    borderRadius: mac.radius.control + 3,
    padding: "1rem 1.25rem",
    marginBottom: "1rem",
  },
  confirmText: {
    margin: "0 0 0.75rem",
    color: mac.color.accent,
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
    color: mac.color.label,
  },
  input: {
    padding: "0.6rem 0.75rem",
    border: `1px solid ${mac.color.controlBorder}`,
    borderRadius: mac.radius.control,
    fontSize: "1rem",
    fontFamily: "inherit",
    outline: "none",
  },
  error: {
    color: mac.color.red,
    fontSize: "0.875rem",
    margin: 0,
  },
  btnPrimary: {
    padding: "0.75rem",
    background: mac.color.accent,
    color: "#fff",
    border: "none",
    borderRadius: mac.radius.control,
    fontSize: "1rem",
    fontWeight: 600,
    cursor: "pointer",
    marginTop: "0.5rem",
  },
  btnConfirm: {
    padding: "0.65rem 2rem",
    background: mac.color.green,
    color: "#fff",
    border: "none",
    borderRadius: mac.radius.control,
    fontSize: "0.95rem",
    fontWeight: 600,
    cursor: "pointer",
  },
  checkmark: {
    width: 72,
    height: 72,
    borderRadius: "50%",
    background: mac.color.greenSoft,
    color: mac.color.green,
    fontSize: "2rem",
    fontWeight: 700,
    display: "flex",
    alignItems: "center",
    justifyContent: "center",
    margin: "0 auto 1.5rem",
  },
} as const;
