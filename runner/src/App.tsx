import { createContext, useContext, useEffect, useRef, useState } from "react";
import {
  getDeploymentInfo,
  getBoothSession,
  createAnonymousPanelist,
  startSession,
  submitResponse,
  completeSession,
  uploadTimeseries,
  type DeploymentInfo,
  type ResponseValue,
  type Serving,
  type RunnerQuestion,
  type QuestionOption,
  type SessionStartResponse,
  type TimeseriesPoint,
} from "./api/runner";
import { detectLocale, t, SUPPORTED_LOCALES, type Locale } from "./i18n";
import { pushOutbox, getAllOutbox, removeOutbox, countOutbox } from "./outbox";
import { saveSessionState, loadSessionState, clearSessionState } from "./session-store";

type BeforeInstallPromptEvent = Event & {
  prompt: () => Promise<void>;
  userChoice: Promise<{ outcome: "accepted" | "dismissed" }>;
};

// ── Types ─────────────────────────────────────────────────────────────────────

interface Step {
  question: RunnerQuestion;
  serving: Serving | null;
}

interface ActiveSession {
  sessionId: string;
  sessionToken: string;
  steps: Step[];
  allServings: Serving[];
}

type Phase = "loading" | "booth_lookup" | "consent" | "start" | "evaluating" | "complete" | "terminated";

// ── Locale context ────────────────────────────────────────────────────────────

interface LocaleCtxValue { locale: Locale; setLocale: (l: Locale) => void }
const LocaleCtx = createContext<LocaleCtxValue>({ locale: "en", setLocale: () => {} });
const useLocale = () => useContext(LocaleCtx);

// ── show_when evaluator ───────────────────────────────────────────────────────
//
// Supported condition format:
//   { "question_code": "q1", "op": "eq|ne|gt|gte|lt|lte|contains|in", "value": ... }
//   { "and": [...conditions] }
//   { "or":  [...conditions] }
//
// Answers keyed by question code; value extracted as text > numeric > integer > bool.

type ShowWhenCondition =
  | { question_code: string; op: string; value: unknown }
  | { and: ShowWhenCondition[] }
  | { or: ShowWhenCondition[] };

function extractScalar(values: ResponseValue[]): unknown {
  if (!values.length) return undefined;
  const v = values[0];
  if (v.text_value    != null) return v.text_value;
  if (v.numeric_value != null) return v.numeric_value;
  if (v.integer_value != null) return v.integer_value;
  if (v.bool_value    != null) return v.bool_value;
  return undefined;
}

function evalCondition(
  cond: ShowWhenCondition,
  answers: Record<string, ResponseValue[]>,
): boolean {
  if ("and" in cond) return cond.and.every((c) => evalCondition(c, answers));
  if ("or"  in cond) return cond.or.some((c)  => evalCondition(c, answers));

  const { question_code, op, value } = cond;
  const actual = extractScalar(answers[question_code] ?? []);
  if (actual === undefined) return false;

  const num = typeof actual === "number" ? actual : parseFloat(String(actual));
  const rhs = typeof value === "number"  ? value  : parseFloat(String(value));

  switch (op) {
    case "eq":       return String(actual) === String(value);
    case "ne":       return String(actual) !== String(value);
    case "gt":       return !isNaN(num) && !isNaN(rhs) && num >  rhs;
    case "gte":      return !isNaN(num) && !isNaN(rhs) && num >= rhs;
    case "lt":       return !isNaN(num) && !isNaN(rhs) && num <  rhs;
    case "lte":      return !isNaN(num) && !isNaN(rhs) && num <= rhs;
    case "contains": return String(actual).includes(String(value));
    case "in":       return Array.isArray(value) && value.map(String).includes(String(actual));
    default:         return true;
  }
}

function stepVisible(step: Step, answers: Record<string, ResponseValue[]>): boolean {
  if (!step.question.show_when) return true;
  return evalCondition(step.question.show_when as ShowWhenCondition, answers);
}

function findNextVisibleIdx(
  fromIdx: number,
  steps: Step[],
  answers: Record<string, ResponseValue[]>,
): number {
  let idx = fromIdx;
  while (idx < steps.length && !stepVisible(steps[idx], answers)) idx++;
  return idx;
}

// ── Step builder ──────────────────────────────────────────────────────────────

function buildSteps(questions: RunnerQuestion[], servings: Serving[]): Step[] {
  const sortedServings = [...servings].sort((a, b) => a.position - b.position);
  const perSampleQs = questions
    .filter((q) => q.per_sample)
    .sort((a, b) => a.order_no - b.order_no);
  const sessionQs = questions
    .filter((q) => !q.per_sample)
    .sort((a, b) => a.order_no - b.order_no);

  const steps: Step[] = [];
  for (const serving of sortedServings) {
    for (const q of perSampleQs) {
      steps.push({ question: q, serving });
    }
  }
  for (const q of sessionQs) {
    steps.push({ question: q, serving: null });
  }
  return steps;
}

// ── App ───────────────────────────────────────────────────────────────────────

export default function App() {
  const params = new URLSearchParams(window.location.search);
  const token = params.get("token") ?? "";
  const booth = params.get("booth") ?? "";

  const [locale, setLocale] = useState<Locale>(detectLocale);
  const [phase, setPhase] = useState<Phase>("loading");
  const [deploymentInfo, setDeploymentInfo] = useState<DeploymentInfo | null>(null);
  const [boothPanelistName, setBoothPanelistName] = useState<string | null>(null);
  const [session, setSession] = useState<ActiveSession | null>(null);
  const [currentStepIdx, setCurrentStepIdx] = useState(0);
  const [stepStartTime, setStepStartTime] = useState(Date.now());
  const [collectedAnswers, setCollectedAnswers] = useState<Record<string, ResponseValue[]>>({});
  const [panelistId, setPanelistId] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [isOnline, setIsOnline] = useState(() => navigator.onLine);
  const [terminationReason, setTerminationReason] = useState<"screened_out" | "quota_full" | null>(null);
  const [outboxCount, setOutboxCount] = useState(0);
  const [installPrompt, setInstallPrompt] = useState<BeforeInstallPromptEvent | null>(null);

  useEffect(() => {
    if (!token) { setPhase("start"); return; }

    // Attempt to resume a saved session (survives page reload / tablet sleep)
    const saved = loadSessionState(token);
    if (saved) {
      setSession({
        sessionId: saved.sessionId,
        sessionToken: saved.sessionToken,
        steps: saved.steps as Step[],
        allServings: saved.allServings as Serving[],
      });
      setCurrentStepIdx(saved.currentStepIdx);
      setCollectedAnswers(saved.collectedAnswers as Record<string, ResponseValue[]>);
      setPhase("evaluating");
      return;
    }

    getDeploymentInfo(token)
      .then((info) => {
        setDeploymentInfo(info);
        if (booth) {
          setPhase("booth_lookup");
        } else {
          setPhase(info.mode === "online" ? "consent" : "start");
        }
      })
      .catch((err: unknown) => {
        setError(err instanceof Error ? err.message : "Could not load study.");
        setPhase("start");
      });
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (phase !== "booth_lookup" || !token || !booth) return;
    let cancelled = false;
    setLoading(true);
    setError(null);
    getBoothSession(token, booth)
      .then(async (slot) => {
        if (cancelled) return;
        setBoothPanelistName(slot.panelist_name);
        const res: SessionStartResponse = await startSession(token, slot.panelist_id, locale);
        if (cancelled) return;
        const steps = buildSteps(res.questionnaire.questions, res.questionnaire.servings);
        if (steps.length === 0) {
          setError("No questions configured for this study.");
          setLoading(false);
          return;
        }
        setSession({
          sessionId: String(res.session_id),
          sessionToken: res.session_token,
          steps,
          allServings: res.questionnaire.servings,
        });
        setCollectedAnswers({});
        setCurrentStepIdx(findNextVisibleIdx(0, steps, {}));
        setStepStartTime(Date.now());
        setPhase("evaluating");
      })
      .catch((err: unknown) => {
        if (cancelled) return;
        setError(err instanceof Error ? err.message : "Could not identify panelist for this booth.");
        setLoading(false);
      });
    return () => { cancelled = true; };
  }, [phase]); // eslint-disable-line react-hooks/exhaustive-deps

  async function drainOutbox() {
    const entries = await getAllOutbox();
    let drained = 0;
    for (const entry of entries) {
      try {
        if (entry.type === "response") {
          await submitResponse(entry.sessionId, entry.sessionToken, entry.payload as unknown as Parameters<typeof submitResponse>[2]);
        } else {
          await uploadTimeseries(entry.sessionId, entry.sessionToken, entry.payload as Parameters<typeof uploadTimeseries>[2]);
        }
        await removeOutbox(entry.id!);
        drained++;
      } catch {
        // leave in outbox for next retry
      }
    }
    if (drained > 0) setOutboxCount(await countOutbox());
  }

  useEffect(() => {
    countOutbox().then(setOutboxCount);
    async function handleOnline() { setIsOnline(true); await drainOutbox(); }
    function handleOffline() { setIsOnline(false); }
    window.addEventListener("online", handleOnline);
    window.addEventListener("offline", handleOffline);
    return () => {
      window.removeEventListener("online", handleOnline);
      window.removeEventListener("offline", handleOffline);
    };
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  // Listen for "outbox-drained" messages posted by the SW background sync handler
  useEffect(() => {
    if (!("serviceWorker" in navigator)) return;
    function handleSwMessage(e: MessageEvent) {
      if (e.data?.type === "outbox-drained") countOutbox().then(setOutboxCount);
    }
    navigator.serviceWorker.addEventListener("message", handleSwMessage);
    return () => navigator.serviceWorker.removeEventListener("message", handleSwMessage);
  }, []);

  // Periodic outbox drain — catches cases where the online event misfires
  useEffect(() => {
    const id = setInterval(() => { if (navigator.onLine) drainOutbox(); }, 30_000);
    return () => clearInterval(id);
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  // Capture the browser's "Add to Home Screen" prompt for a custom install button
  useEffect(() => {
    function handlePrompt(e: Event) {
      e.preventDefault();
      setInstallPrompt(e as BeforeInstallPromptEvent);
    }
    window.addEventListener("beforeinstallprompt", handlePrompt);
    return () => window.removeEventListener("beforeinstallprompt", handlePrompt);
  }, []);

  if (!token) {
    return (
      <LocaleCtx.Provider value={{ locale, setLocale }}>
        <Shell>
          <ErrorCard message={t(locale, "no_token")} />
        </Shell>
      </LocaleCtx.Provider>
    );
  }

  async function handleConsent() {
    if (!deploymentInfo || !token) return;
    setError(null);
    setLoading(true);
    try {
      const { panelist_id } = await createAnonymousPanelist(token, deploymentInfo.consent_version);
      const res: SessionStartResponse = await startSession(token, panelist_id, locale);
      const steps = buildSteps(res.questionnaire.questions, res.questionnaire.servings);
      if (steps.length === 0) {
        setError("No questions configured for this study.");
        return;
      }
      setSession({
        sessionId: String(res.session_id),
        sessionToken: res.session_token,
        steps,
        allServings: res.questionnaire.servings,
      });
      setCollectedAnswers({});
      setCurrentStepIdx(findNextVisibleIdx(0, steps, {}));
      setStepStartTime(Date.now());
      setPhase("evaluating");
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to start. Please try again.");
    } finally {
      setLoading(false);
    }
  }

  async function handleStart(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const res: SessionStartResponse = await startSession(token, panelistId.trim(), locale);
      const steps = buildSteps(res.questionnaire.questions, res.questionnaire.servings);
      if (steps.length === 0) {
        setError("No questions configured for this study.");
        return;
      }
      setSession({
        sessionId: String(res.session_id),
        sessionToken: res.session_token,
        steps,
        allServings: res.questionnaire.servings,
      });
      setCollectedAnswers({});
      setCurrentStepIdx(findNextVisibleIdx(0, steps, {}));
      setStepStartTime(Date.now());
      setPhase("evaluating");
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to start session.");
    } finally {
      setLoading(false);
    }
  }

  async function handleStepSubmit(values: ResponseValue[], overrideServingId?: string) {
    if (!session) return;
    const step = session.steps[currentStepIdx];
    setError(null);
    setLoading(true);
    const data: Parameters<typeof submitResponse>[2] = {
      question_id: step.question.id,
      serving_id: overrideServingId ?? step.serving?.id ?? null,
      duration_ms: Date.now() - stepStartTime,
      values,
    };
    try {
      const result = await submitResponse(session.sessionId, session.sessionToken, data);
      if (result.session_status === "screened_out" || result.session_status === "quota_full") {
        clearSessionState();
        setTerminationReason(result.session_status);
        setPhase("terminated");
        setLoading(false);
        return;
      }
    } catch (err: unknown) {
      if (err instanceof TypeError) {
        await pushOutbox({ type: "response", sessionId: session.sessionId, sessionToken: session.sessionToken, payload: data as unknown as Record<string, unknown>, createdAt: Date.now(), attempts: 0 });
        setOutboxCount((c) => c + 1);
        // Register SW background sync so the entry is retried even if tab closes
        navigator.serviceWorker?.ready.then((r) => (r as ServiceWorkerRegistration & { sync?: { register(tag: string): Promise<void> } }).sync?.register("outbox-sync")).catch(() => {});
      } else {
        setError(err instanceof Error ? err.message : "Failed to submit. Please try again.");
        setLoading(false);
        return;
      }
    }

    // Record answer for show_when evaluation of subsequent steps
    const nextAnswers = { ...collectedAnswers, [step.question.code]: values };
    setCollectedAnswers(nextAnswers);

    const nextIdx = findNextVisibleIdx(currentStepIdx + 1, session.steps, nextAnswers);
    if (nextIdx >= session.steps.length) {
      clearSessionState();
      try { await completeSession(session.sessionId, session.sessionToken); } catch { /* offline — session marked complete when connectivity returns */ }
      setPhase("complete");
    } else {
      setCurrentStepIdx(nextIdx);
      setStepStartTime(Date.now());
      saveSessionState({
        token,
        phase: "evaluating",
        sessionId: session.sessionId,
        sessionToken: session.sessionToken,
        steps: session.steps,
        allServings: session.allServings,
        currentStepIdx: nextIdx,
        collectedAnswers: nextAnswers,
        locale,
      });
    }
    setLoading(false);
  }

  async function handleTimeseriesSubmit(points: TimeseriesPoint[], overrideServingId?: string) {
    if (!session) return;
    const step = session.steps[currentStepIdx];
    setError(null);
    setLoading(true);
    const data: Parameters<typeof uploadTimeseries>[2] = {
      question_id: step.question.id,
      serving_id: overrideServingId ?? step.serving?.id ?? null,
      duration_ms: Date.now() - stepStartTime,
      points,
    };
    try {
      await uploadTimeseries(session.sessionId, session.sessionToken, data);
    } catch (err: unknown) {
      if (err instanceof TypeError) {
        await pushOutbox({ type: "timeseries", sessionId: session.sessionId, sessionToken: session.sessionToken, payload: data as Record<string, unknown>, createdAt: Date.now(), attempts: 0 });
        setOutboxCount((c) => c + 1);
        navigator.serviceWorker?.ready.then((r) => (r as ServiceWorkerRegistration & { sync?: { register(tag: string): Promise<void> } }).sync?.register("outbox-sync")).catch(() => {});
      } else {
        setError(err instanceof Error ? err.message : "Failed to submit. Please try again.");
        setLoading(false);
        return;
      }
    }
    const nextAnswersTd = { ...collectedAnswers, [step.question.code]: [] };
    setCollectedAnswers(nextAnswersTd);
    const nextIdx = findNextVisibleIdx(currentStepIdx + 1, session.steps, nextAnswersTd);
    if (nextIdx >= session.steps.length) {
      clearSessionState();
      try { await completeSession(session.sessionId, session.sessionToken); } catch { /* offline */ }
      setPhase("complete");
    } else {
      setCurrentStepIdx(nextIdx);
      setStepStartTime(Date.now());
      saveSessionState({
        token,
        phase: "evaluating",
        sessionId: session.sessionId,
        sessionToken: session.sessionToken,
        steps: session.steps,
        allServings: session.allServings,
        currentStepIdx: nextIdx,
        collectedAnswers: nextAnswersTd,
        locale,
      });
    }
    setLoading(false);
  }

  async function handleInstall() {
    if (!installPrompt) return;
    await installPrompt.prompt();
    const { outcome } = await installPrompt.userChoice;
    if (outcome === "accepted") setInstallPrompt(null);
  }

  // ── Render ─────────────────────────────────────────────────────────────────

  if (phase === "loading") {
    return (
      <LocaleCtx.Provider value={{ locale, setLocale }}>
        <Shell>
          <div style={s.card}>
            <div style={s.logo}>Sensory Platform</div>
            <div style={s.spinner} />
            <p style={s.subtitle}>{t(locale, "loading")}</p>
          </div>
        </Shell>
      </LocaleCtx.Provider>
    );
  }

  if (phase === "booth_lookup") {
    return (
      <LocaleCtx.Provider value={{ locale, setLocale }}>
        <Shell>
          <div style={s.card}>
            <div style={s.logo}>{deploymentInfo?.organization_name ?? "Sensory Platform"}</div>
            <div style={s.spinner} />
            <p style={s.subtitle}>
              {error
                ? null
                : boothPanelistName
                ? t(locale, "welcome_booth", { name: boothPanelistName })
                : t(locale, "identifying_booth", { booth })}
            </p>
            {error && (
              <>
                <p style={s.error}>{error}</p>
                <p style={s.subtitle}>{t(locale, "booth_error")}</p>
              </>
            )}
          </div>
        </Shell>
      </LocaleCtx.Provider>
    );
  }

  if (phase === "consent" && deploymentInfo) {
    return (
      <LocaleCtx.Provider value={{ locale, setLocale }}>
        <Shell>
          <div style={s.card}>
            <div style={s.logo}>{deploymentInfo.organization_name}</div>
            <h1 style={s.title}>{deploymentInfo.name}</h1>
            <p style={{ ...s.subtitle, marginBottom: "1rem" }}>
              {t(locale, "consent_preamble")}
            </p>
            <div style={s.consentBox}>
              <p style={s.consentText}>{deploymentInfo.consent_text}</p>
            </div>
            {error && <p style={s.error}>{error}</p>}
            <button
              onClick={handleConsent}
              disabled={loading}
              style={{ ...s.btnPrimary, marginTop: "1.25rem" }}
            >
              {loading ? t(locale, "starting") : t(locale, "agree_begin")}
            </button>
            {installPrompt && (
              <button onClick={handleInstall} style={s.btnInstall}>
                Add to Home Screen
              </button>
            )}
          </div>
        </Shell>
      </LocaleCtx.Provider>
    );
  }

  if (phase === "start") {
    return (
      <LocaleCtx.Provider value={{ locale, setLocale }}>
        <Shell>
          <div style={s.card}>
            <div style={s.logo}>Sensory Platform</div>
            <h1 style={s.title}>{t(locale, "welcome")}</h1>
            <p style={s.subtitle}>{t(locale, "enter_panelist_id")}</p>
            <form onSubmit={handleStart} style={s.form}>
              <label style={s.label}>
                {t(locale, "panelist_id")}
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
                {loading ? t(locale, "starting") : t(locale, "start_evaluation")}
              </button>
            </form>
            {installPrompt && (
              <button onClick={handleInstall} style={s.btnInstall}>
                Add to Home Screen
              </button>
            )}
          </div>
        </Shell>
      </LocaleCtx.Provider>
    );
  }

  if (phase === "evaluating" && session) {
    const step = session.steps[currentStepIdx];
    const total = session.steps.length;
    const progress = (currentStepIdx / total) * 100;

    return (
      <LocaleCtx.Provider value={{ locale, setLocale }}>
        <Shell>
          <div style={s.card}>
            {!isOnline && (
              <div style={{ background: "#fef3c7", border: "1px solid #fbbf24", borderRadius: 6, padding: "0.4rem 0.75rem", marginBottom: "0.75rem", fontSize: "0.8rem", color: "#92400e", display: "flex", alignItems: "center", gap: 6 }}>
                <span>⚠</span> Offline — responses saved locally, will sync when reconnected
                {outboxCount > 0 && <strong> ({outboxCount} queued)</strong>}
              </div>
            )}
            {isOnline && outboxCount > 0 && (
              <div style={{ background: "#eff6ff", border: "1px solid #93c5fd", borderRadius: 6, padding: "0.4rem 0.75rem", marginBottom: "0.75rem", fontSize: "0.8rem", color: "#1e40af" }}>
                Syncing {outboxCount} queued response{outboxCount !== 1 ? "s" : ""}…
              </div>
            )}
            <div style={s.progressBar}>
              <div style={{ ...s.progressFill, width: `${progress}%` }} />
            </div>
            <p style={s.stepCounter}>{currentStepIdx + 1} / {total}</p>

            {step.serving && (
              <div style={s.sampleBadge}>
                {t(locale, "sample")} <strong>{step.serving.blind_code}</strong>
              </div>
            )}

            <QuestionRenderer
              step={step}
              allServings={session.allServings}
              loading={loading}
              error={error}
              onSubmit={handleStepSubmit}
              onSubmitTimeseries={handleTimeseriesSubmit}
            />
          </div>
        </Shell>
      </LocaleCtx.Provider>
    );
  }

  if (phase === "terminated") {
    return (
      <LocaleCtx.Provider value={{ locale, setLocale }}>
        <Shell>
          <div style={s.card}>
            <div style={{ fontSize: "2.5rem", margin: "0.5rem 0" }}>🙏</div>
            <h1 style={s.title}>{t(locale, "thank_you")}</h1>
            <p style={s.subtitle}>
              {terminationReason === "quota_full"
                ? t(locale, "quota_full_message")
                : t(locale, "screened_out_message")}
            </p>
          </div>
        </Shell>
      </LocaleCtx.Provider>
    );
  }

  if (phase === "complete") {
    return (
      <LocaleCtx.Provider value={{ locale, setLocale }}>
        <Shell>
          <div style={s.card}>
            <div style={s.checkmark}>✓</div>
            <h1 style={s.title}>{t(locale, "thank_you")}</h1>
            <p style={s.subtitle}>{t(locale, "response_recorded")}</p>
            {installPrompt && (
              <button
                onClick={handleInstall}
                style={{ ...s.btnPrimary, marginTop: "1.5rem", width: "100%" }}
              >
                Add to Home Screen
              </button>
            )}
          </div>
        </Shell>
      </LocaleCtx.Provider>
    );
  }

  return null;
}

// ── Question renderer dispatcher ──────────────────────────────────────────────

function QuestionRenderer({
  step,
  allServings,
  loading,
  error,
  onSubmit,
  onSubmitTimeseries,
}: {
  step: Step;
  allServings: Serving[];
  loading: boolean;
  error: string | null;
  onSubmit: (values: ResponseValue[], overrideServingId?: string) => void;
  onSubmitTimeseries?: (points: TimeseriesPoint[]) => void;
}) {
  const { locale } = useLocale();
  switch (step.question.type) {
    case "hedonic_9pt":
      return (
        <HedoicScale
          question={step.question}
          loading={loading}
          error={error}
          onSubmit={onSubmit}
        />
      );
    case "cata":
      return (
        <CataSelect
          question={step.question}
          loading={loading}
          error={error}
          onSubmit={onSubmit}
        />
      );
    case "jar":
      return (
        <JarScale
          question={step.question}
          loading={loading}
          error={error}
          onSubmit={onSubmit}
        />
      );
    case "category":
      return (
        <CategorySelect
          question={step.question}
          loading={loading}
          error={error}
          onSubmit={onSubmit}
        />
      );
    case "line_scale":
      return (
        <LineScale
          question={step.question}
          loading={loading}
          error={error}
          onSubmit={onSubmit}
        />
      );
    case "triangle":
    case "three_afc":
    case "paired_comparison":
      return (
        <DiscriminationTest
          question={step.question}
          servings={allServings}
          loading={loading}
          error={error}
          onSubmit={onSubmit}
        />
      );
    case "duo_trio":
      return (
        <DuoTrioTest
          question={step.question}
          servings={allServings}
          loading={loading}
          error={error}
          onSubmit={onSubmit}
        />
      );
    case "tetrad":
      return (
        <TetradTest
          question={step.question}
          servings={allServings}
          loading={loading}
          error={error}
          onSubmit={onSubmit}
        />
      );
    case "two_afc":
      return (
        <TwoAfcTest
          question={step.question}
          servings={allServings}
          loading={loading}
          error={error}
          onSubmit={onSubmit}
        />
      );
    case "tds":
      return (
        <TdsCapture
          question={step.question}
          loading={loading}
          error={error}
          onSubmitTimeseries={onSubmitTimeseries ?? (() => {})}
        />
      );
    case "tcata":
      return (
        <TcataCapture
          question={step.question}
          loading={loading}
          error={error}
          onSubmitTimeseries={onSubmitTimeseries ?? (() => {})}
        />
      );
    case "dfc":
      // Difference-from-control rating reuses the line scale renderer
      return (
        <LineScale
          question={step.question}
          loading={loading}
          error={error}
          onSubmit={onSubmit}
        />
      );
    case "ti":
      return (
        <TiCapture
          question={step.question}
          loading={loading}
          error={error}
          onSubmitTimeseries={onSubmitTimeseries ?? (() => {})}
        />
      );
    case "rank":
      return (
        <RankCapture
          question={step.question}
          allServings={allServings}
          loading={loading}
          error={error}
          onSubmit={onSubmit}
        />
      );
    case "rata":
      return (
        <RataCapture
          question={step.question}
          loading={loading}
          error={error}
          onSubmit={onSubmit}
        />
      );
    case "free_text":
      return (
        <FreeTextCapture
          question={step.question}
          loading={loading}
          error={error}
          onSubmit={onSubmit}
        />
      );
    case "demographic":
      return (
        <DemographicCapture
          question={step.question}
          loading={loading}
          error={error}
          onSubmit={onSubmit}
        />
      );
    case "hedonic_face":
      return (
        <HedonicFaceScale
          question={step.question}
          loading={loading}
          error={error}
          onSubmit={onSubmit}
        />
      );
    default:
      return (
        <p style={{ color: "#6b7280", margin: "2rem 0" }}>
          {t(locale, "unsupported_type", { type: step.question.type })}
        </p>
      );
  }
}

// ── Line scale (QDA / descriptive) ───────────────────────────────────────────

interface LineScaleAnchor { at: number; label: string; reference?: string }

function LineScale({
  question,
  loading,
  error,
  onSubmit,
}: {
  question: RunnerQuestion;
  loading: boolean;
  error: string | null;
  onSubmit: (values: ResponseValue[]) => void;
}) {
  const { locale } = useLocale();
  const cfg = question.config as {
    scale_min?: number;
    scale_max?: number;
    step?: number;
    anchors?: LineScaleAnchor[];
    show_reference_anchors_in_ui?: boolean;
  };

  const scaleMin = cfg.scale_min ?? 0;
  const scaleMax = cfg.scale_max ?? 15;
  const step = cfg.step ?? 0.5;
  const anchors: LineScaleAnchor[] = cfg.anchors ?? [];
  const showRefs = cfg.show_reference_anchors_in_ui ?? false;
  const midpoint = (scaleMin + scaleMax) / 2;

  const [value, setValue] = useState<number>(midpoint);
  const [touched, setTouched] = useState(false);

  function handleChange(e: React.ChangeEvent<HTMLInputElement>) {
    setTouched(true);
    setValue(parseFloat(e.target.value));
  }

  function handleSubmit() {
    if (!touched) return;
    onSubmit([{
      value_type: "numeric",
      numeric_value: value,
      attribute_id: question.attribute_id,
    }]);
  }

  const toPercent = (v: number) =>
    Math.round(((v - scaleMin) / (scaleMax - scaleMin)) * 100);

  return (
    <div>
      <h2 style={s.questionPrompt}>{question.prompt}</h2>

      <div style={{ margin: "2.5rem 0 1rem", position: "relative", padding: "0 0.5rem" }}>
        {/* Anchor labels */}
        {anchors.length > 0 && (
          <div style={{ position: "relative", height: 30, marginBottom: 6 }}>
            {anchors.map((a, i) => (
              <div
                key={i}
                style={{
                  position: "absolute",
                  left: `${toPercent(a.at)}%`,
                  transform: "translateX(-50%)",
                  textAlign: "center",
                  fontSize: "0.7rem",
                  color: "#6b7280",
                  whiteSpace: "nowrap",
                  pointerEvents: "none",
                }}
              >
                {a.label}
              </div>
            ))}
          </div>
        )}

        {/* Range slider */}
        <input
          type="range"
          min={scaleMin}
          max={scaleMax}
          step={step}
          value={value}
          onChange={handleChange}
          disabled={loading}
          style={{ width: "100%", accentColor: "#2563eb", cursor: "pointer" }}
        />

        {/* Scale endpoints + current value */}
        <div style={{ display: "flex", justifyContent: "space-between", marginTop: 6, alignItems: "center" }}>
          <span style={{ fontSize: "0.72rem", color: "#9ca3af" }}>{scaleMin}</span>
          <span style={{
            fontSize: "1rem",
            fontWeight: 700,
            color: touched ? "#2563eb" : "#d1d5db",
            minWidth: 40,
            textAlign: "center",
          }}>
            {touched ? value.toFixed(step < 1 ? 1 : 0) : "—"}
          </span>
          <span style={{ fontSize: "0.72rem", color: "#9ca3af" }}>{scaleMax}</span>
        </div>
      </div>

      {/* Reference standards */}
      {showRefs && anchors.some((a) => a.reference) && (
        <div style={{
          background: "#f8fafc",
          border: "1px solid #e2e8f0",
          borderRadius: 8,
          padding: "0.65rem 1rem",
          marginBottom: "1rem",
          fontSize: "0.78rem",
        }}>
          <p style={{ margin: "0 0 0.35rem", fontWeight: 600, color: "#374151", fontSize: "0.72rem", textTransform: "uppercase", letterSpacing: "0.04em" }}>
            Reference standards
          </p>
          {anchors.filter((a) => a.reference).map((a, i) => (
            <div key={i} style={{ display: "flex", gap: "0.5rem", color: "#6b7280", marginTop: 2 }}>
              <span style={{ minWidth: 72, fontWeight: 600, color: "#374151" }}>{a.label}</span>
              <span>{a.reference}</span>
            </div>
          ))}
        </div>
      )}

      {error && <p style={s.error}>{error}</p>}

      <button
        onClick={handleSubmit}
        disabled={loading || !touched}
        style={{ ...s.btnPrimary, marginTop: "0.75rem", opacity: !touched ? 0.45 : 1 }}
      >
        {loading ? t(locale, "submitting") : t(locale, "next")}
      </button>
    </div>
  );
}

// ── Hedonic 9-point scale ─────────────────────────────────────────────────────

const DEFAULT_HEDONIC_LABELS = [
  "Dislike extremely",
  "Dislike very much",
  "Dislike moderately",
  "Dislike slightly",
  "Neither like nor dislike",
  "Like slightly",
  "Like moderately",
  "Like very much",
  "Like extremely",
];

function HedoicScale({
  question,
  loading,
  error,
  onSubmit,
}: {
  question: RunnerQuestion;
  loading: boolean;
  error: string | null;
  onSubmit: (values: ResponseValue[]) => void;
}) {
  const { locale } = useLocale();
  const [selected, setSelected] = useState<number | null>(null);
  const config = question.config as { labels?: string[] };
  const labels = config.labels ?? DEFAULT_HEDONIC_LABELS;

  function handleSubmit() {
    if (selected === null) return;
    onSubmit([{ value_type: "integer", integer_value: selected }]);
  }

  return (
    <div>
      <h2 style={s.questionPrompt}>{question.prompt}</h2>

      <div style={s.hedonicAnchors}>
        <span style={s.anchorLabel}>{labels[0]}</span>
        <span style={s.anchorLabel}>{labels[8]}</span>
      </div>

      <div style={s.hedonicRow}>
        {labels.map((_, i) => {
          const val = i + 1;
          const isSelected = selected === val;
          return (
            <button
              key={val}
              onClick={() => { if (!loading) setSelected(val); }}
              disabled={loading}
              style={{
                ...s.hedonicBtn,
                ...(isSelected ? s.hedonicSelected : s.hedonicIdle),
              }}
            >
              {val}
            </button>
          );
        })}
      </div>

      <p style={s.midAnchor}>{labels[4]}</p>

      {selected !== null && (
        <p style={s.selectionFeedback}>
          {t(locale, "selected_feedback", { val: selected, label: labels[selected - 1] })}
        </p>
      )}

      {error && <p style={s.error}>{error}</p>}

      <button
        onClick={handleSubmit}
        disabled={loading || selected === null}
        style={{
          ...s.btnPrimary,
          marginTop: "1.25rem",
          opacity: selected === null ? 0.45 : 1,
        }}
      >
        {loading ? t(locale, "submitting") : t(locale, "next")}
      </button>
    </div>
  );
}

// ── JAR (Just-About-Right) scale ─────────────────────────────────────────────

const DEFAULT_JAR_LABELS: Record<number, string[]> = {
  3: ["Too little", "Just About Right", "Too much"],
  5: ["Far too little", "Slightly too little", "Just About Right", "Slightly too much", "Far too much"],
  7: [
    "Way too little", "Much too little", "Slightly too little",
    "Just About Right",
    "Slightly too much", "Much too much", "Way too much",
  ],
};

function JarScale({
  question,
  loading,
  error,
  onSubmit,
}: {
  question: RunnerQuestion;
  loading: boolean;
  error: string | null;
  onSubmit: (values: ResponseValue[]) => void;
}) {
  const { locale } = useLocale();
  const config = question.config as { levels?: number; labels?: string[] };
  const levels = config.levels ?? 5;
  const labels = config.labels ?? DEFAULT_JAR_LABELS[levels] ?? Array.from({ length: levels }, (_, i) => String(i + 1));
  const middle = Math.ceil(levels / 2);
  const [selected, setSelected] = useState<number | null>(null);

  function handleSubmit() {
    if (selected === null) return;
    onSubmit([{ value_type: "integer", integer_value: selected }]);
  }

  return (
    <div>
      <h2 style={s.questionPrompt}>{question.prompt}</h2>
      <p style={s.instruction}>{t(locale, "describe_sample")}</p>

      <div style={s.optionList}>
        {labels.map((label, i) => {
          const val = i + 1;
          const isMiddle = val === middle;
          const isSelected = selected === val;
          return (
            <label
              key={val}
              style={{
                ...s.optionRow,
                ...(isSelected ? s.optionRowSelected : {}),
                ...(isMiddle && !isSelected ? s.jarMiddleIdle : {}),
              }}
            >
              <input
                type="radio"
                name="jar"
                checked={isSelected}
                onChange={() => { if (!loading) setSelected(val); }}
                style={{ accentColor: "#2563eb", flexShrink: 0 }}
              />
              <span style={{ flex: 1 }}>{label}</span>
              {isMiddle && (
                <span style={s.jarBadge}>JAR</span>
              )}
            </label>
          );
        })}
      </div>

      {error && <p style={s.error}>{error}</p>}

      <button
        onClick={handleSubmit}
        disabled={loading || selected === null}
        style={{
          ...s.btnPrimary,
          marginTop: "1.25rem",
          opacity: selected === null ? 0.45 : 1,
        }}
      >
        {loading ? t(locale, "submitting") : t(locale, "next")}
      </button>
    </div>
  );
}

// ── CATA (Check-All-That-Apply) ───────────────────────────────────────────────

function CataSelect({
  question,
  loading,
  error,
  onSubmit,
}: {
  question: RunnerQuestion;
  loading: boolean;
  error: string | null;
  onSubmit: (values: ResponseValue[]) => void;
}) {
  const { locale } = useLocale();
  const config = question.config as {
    randomize?: boolean;
    min_select?: number;
    max_select?: number | null;
  };
  const [checked, setChecked] = useState<Set<string>>(new Set());

  const [displayOptions] = useState<QuestionOption[]>(() => {
    const opts = [...question.options];
    if (config.randomize) {
      for (let i = opts.length - 1; i > 0; i--) {
        const j = Math.floor(Math.random() * (i + 1));
        [opts[i], opts[j]] = [opts[j], opts[i]];
      }
    }
    return opts;
  });

  function toggle(optId: string) {
    setChecked((prev) => {
      const next = new Set(prev);
      if (next.has(optId)) next.delete(optId);
      else next.add(optId);
      return next;
    });
  }

  function handleSubmit() {
    const values: ResponseValue[] = displayOptions
      .filter((opt) => checked.has(opt.id))
      .map((opt) => ({
        value_type: "boolean",
        bool_value: true,
        option_id: opt.id,
        attribute_id: opt.attribute_id,
      }));
    onSubmit(values);
  }

  const minSelect = config.min_select ?? 0;
  const maxSelect = config.max_select ?? null;
  const tooFew = checked.size < minSelect;
  const tooMany = maxSelect !== null && checked.size > maxSelect;
  const canSubmit = !tooFew && !tooMany;

  const instruction = maxSelect === 1
    ? t(locale, "select_one")
    : maxSelect
    ? t(locale, "select_up_to", { max: maxSelect })
    : t(locale, "select_all");

  return (
    <div>
      <h2 style={s.questionPrompt}>{question.prompt}</h2>
      <p style={s.instruction}>{instruction}</p>

      <div style={s.optionList}>
        {displayOptions.map((opt) => {
          const isChecked = checked.has(opt.id);
          return (
            <label
              key={opt.id}
              style={{ ...s.optionRow, ...(isChecked ? s.optionRowSelected : {}) }}
            >
              <input
                type="checkbox"
                checked={isChecked}
                onChange={() => { if (!loading) toggle(opt.id); }}
                style={{ accentColor: "#2563eb", flexShrink: 0 }}
              />
              <span>{opt.label}</span>
            </label>
          );
        })}
      </div>

      {tooFew && minSelect > 0 && (
        <p style={s.error}>{t(locale, "min_options", { min: minSelect })}</p>
      )}
      {tooMany && (
        <p style={s.error}>{t(locale, "max_options", { max: maxSelect! })}</p>
      )}
      {error && <p style={s.error}>{error}</p>}

      <button
        onClick={handleSubmit}
        disabled={loading || !canSubmit}
        style={{
          ...s.btnPrimary,
          marginTop: "1.25rem",
          opacity: !canSubmit ? 0.45 : 1,
        }}
      >
        {loading ? t(locale, "submitting") : t(locale, "next")}
      </button>
    </div>
  );
}

// ── Category select (single or multi) ────────────────────────────────────────

function CategorySelect({
  question,
  loading,
  error,
  onSubmit,
}: {
  question: RunnerQuestion;
  loading: boolean;
  error: string | null;
  onSubmit: (values: ResponseValue[]) => void;
}) {
  const { locale } = useLocale();
  const config = question.config as { options: string[]; single_select?: boolean };
  const isSingle = config.single_select !== false;
  const [singleValue, setSingleValue] = useState<string | null>(null);
  const [multiValues, setMultiValues] = useState<Set<string>>(new Set());

  function toggleMulti(opt: string) {
    setMultiValues((prev) => {
      const next = new Set(prev);
      if (next.has(opt)) next.delete(opt);
      else next.add(opt);
      return next;
    });
  }

  function handleSubmit() {
    if (isSingle) {
      if (!singleValue) return;
      onSubmit([{ value_type: "text", text_value: singleValue }]);
    } else {
      if (multiValues.size === 0) return;
      onSubmit([...multiValues].map((v) => ({ value_type: "text", text_value: v })));
    }
  }

  const canSubmit = isSingle ? singleValue !== null : multiValues.size > 0;

  return (
    <div>
      <h2 style={s.questionPrompt}>{question.prompt}</h2>
      {!isSingle && (
        <p style={s.instruction}>{t(locale, "select_all")}</p>
      )}

      <div style={s.optionList}>
        {config.options.map((opt) => {
          const isChecked = isSingle ? singleValue === opt : multiValues.has(opt);
          return (
            <label
              key={opt}
              style={{ ...s.optionRow, ...(isChecked ? s.optionRowSelected : {}) }}
            >
              <input
                type={isSingle ? "radio" : "checkbox"}
                checked={isChecked}
                onChange={() => {
                  if (loading) return;
                  if (isSingle) setSingleValue(opt);
                  else toggleMulti(opt);
                }}
                style={{ accentColor: "#2563eb", flexShrink: 0 }}
              />
              <span>{opt}</span>
            </label>
          );
        })}
      </div>

      {error && <p style={s.error}>{error}</p>}

      <button
        onClick={handleSubmit}
        disabled={loading || !canSubmit}
        style={{
          ...s.btnPrimary,
          marginTop: "1.25rem",
          opacity: !canSubmit ? 0.45 : 1,
        }}
      >
        {loading ? t(locale, "submitting") : t(locale, "next")}
      </button>
    </div>
  );
}

// ── Discrimination test (triangle etc.) ───────────────────────────────────────

const DISC_LABELS: Record<string, string> = {
  triangle: "Triangle Test",
  duo_trio: "Duo-Trio Test",
  tetrad: "Tetrad Test",
  paired_comparison: "Paired Comparison",
  two_afc: "2-AFC",
  three_afc: "3-AFC",
};

// ── Duo-Trio test UI ──────────────────────────────────────────────────────────
// Position 1 = labeled Reference; positions 2-3 = unlabeled test cups.
// Panelist picks the test cup that matches the reference.

function DuoTrioTest({
  question,
  servings,
  loading,
  error,
  onSubmit,
}: {
  question: RunnerQuestion;
  servings: Serving[];
  loading: boolean;
  error: string | null;
  onSubmit: (values: ResponseValue[], overrideServingId?: string) => void;
}) {
  const { locale } = useLocale();
  const sorted = [...servings].sort((a, b) => a.position - b.position);
  const reference = sorted[0] ?? null;
  const testCups = sorted.slice(1);
  const [selected, setSelected] = useState<Serving | null>(null);

  function handleConfirm() {
    if (!selected) return;
    onSubmit([{ value_type: "text", text_value: selected.blind_code }], selected.id);
  }

  return (
    <div>
      <p style={s.stepLabel}>Duo-Trio Test</p>
      <h2 style={s.questionPrompt}>{question.prompt ?? "Which test sample matches the reference?"}</h2>

      {/* Reference cup — clearly labeled, not selectable */}
      {reference && (
        <div style={{ margin: "1rem 0", textAlign: "center" }}>
          <p style={{ fontSize: "0.78rem", color: "#6b7280", marginBottom: 4 }}>Reference</p>
          <div style={{
            display: "inline-block",
            padding: "0.75rem 1.5rem",
            border: "2px solid #9ca3af",
            borderRadius: 10,
            background: "#f3f4f6",
            color: "#374151",
            fontWeight: 600,
            fontSize: "1.1rem",
            letterSpacing: 2,
          }}>
            {reference.blind_code}
          </div>
        </div>
      )}

      <p style={{ ...s.instruction, marginTop: "1.25rem" }}>Select the test sample that matches the reference:</p>

      <div style={s.cupRow}>
        {testCups.map((srv) => {
          const isSelected = selected?.id === srv.id;
          return (
            <button
              key={srv.id}
              onClick={() => { if (!loading) setSelected(srv); }}
              disabled={loading}
              style={{ ...s.cupBtn, ...(isSelected ? s.cupSelected : s.cupIdle) }}
            >
              <span style={s.cupLabel}>{t(locale, "sample")}</span>
              <span style={s.cupCode}>{srv.blind_code}</span>
            </button>
          );
        })}
      </div>

      {selected && (
        <div style={s.confirmRow}>
          <p style={s.confirmText}>{t(locale, "you_selected", { code: selected.blind_code })}</p>
          <button onClick={handleConfirm} disabled={loading} style={s.btnConfirm}>
            {loading ? t(locale, "submitting") : t(locale, "confirm")}
          </button>
        </div>
      )}
      {error && <p style={{ ...s.error, textAlign: "center" }}>{error}</p>}
    </div>
  );
}

// ── Tetrad test UI ────────────────────────────────────────────────────────────
// 4 cups; panelist assigns each to Group 1 or Group 2 by tapping.
// Response: json_value = {group1: [code, code], group2: [code, code]}

function TetradTest({
  question,
  servings,
  loading,
  error,
  onSubmit,
}: {
  question: RunnerQuestion;
  servings: Serving[];
  loading: boolean;
  error: string | null;
  onSubmit: (values: ResponseValue[], overrideServingId?: string) => void;
}) {
  const sorted = [...servings].sort((a, b) => a.position - b.position);
  const [groups, setGroups] = useState<Record<string, 1 | 2 | null>>(
    () => Object.fromEntries(sorted.map((s) => [s.id, null]))
  );

  function toggleGroup(id: string, current: 1 | 2 | null) {
    if (loading) return;
    setGroups((prev) => ({ ...prev, [id]: current === null ? 1 : current === 1 ? 2 : null }));
  }

  const group1 = sorted.filter((s) => groups[s.id] === 1);
  const group2 = sorted.filter((s) => groups[s.id] === 2);
  const ready = group1.length === 2 && group2.length === 2;

  function handleConfirm() {
    if (!ready) return;
    const payload = {
      group1: group1.map((s) => s.blind_code),
      group2: group2.map((s) => s.blind_code),
    };
    onSubmit([{ value_type: "json", json_value: payload }]);
  }

  const groupColor: Record<number, string> = { 1: "#2563eb", 2: "#16a34a" };

  return (
    <div>
      <p style={s.stepLabel}>Tetrad Test</p>
      <h2 style={s.questionPrompt}>{question.prompt ?? "Group the four samples into two pairs of similar samples."}</h2>
      <p style={s.instruction}>Tap each cup to cycle: unassigned → Group A → Group B → unassigned</p>

      <div style={{ ...s.cupRow, gap: "0.75rem", marginTop: "1.25rem" }}>
        {sorted.map((srv) => {
          const g = groups[srv.id];
          const label = g === 1 ? "A" : g === 2 ? "B" : "?";
          const bg = g === 1 ? "#eff6ff" : g === 2 ? "#f0fdf4" : "#f9fafb";
          const border = g ? groupColor[g] : "#d1d5db";
          return (
            <button
              key={srv.id}
              onClick={() => toggleGroup(srv.id, g)}
              disabled={loading}
              style={{
                ...s.cupBtn,
                background: bg,
                border: `2px solid ${border}`,
                color: g ? groupColor[g] : "#6b7280",
              }}
            >
              <span style={{ fontSize: "0.65rem", fontWeight: 700, letterSpacing: 1 }}>
                {g ? `Group ${label}` : "Tap to assign"}
              </span>
              <span style={s.cupCode}>{srv.blind_code}</span>
            </button>
          );
        })}
      </div>

      <div style={{ display: "flex", gap: "1rem", justifyContent: "center", margin: "0.75rem 0", fontSize: "0.82rem" }}>
        <span style={{ color: "#2563eb" }}>Group A: {group1.map((s) => s.blind_code).join(", ") || "—"}</span>
        <span style={{ color: "#16a34a" }}>Group B: {group2.map((s) => s.blind_code).join(", ") || "—"}</span>
      </div>

      {ready && (
        <div style={s.confirmRow}>
          <button onClick={handleConfirm} disabled={loading} style={s.btnConfirm}>
            {loading ? "Submitting…" : "Confirm Grouping"}
          </button>
        </div>
      )}
      {error && <p style={{ ...s.error, textAlign: "center" }}>{error}</p>}
    </div>
  );
}

// ── 2-AFC test UI ─────────────────────────────────────────────────────────────
// 2 cups; criterion (attribute direction) shown prominently above the cups.

function TwoAfcTest({
  question,
  servings,
  loading,
  error,
  onSubmit,
}: {
  question: RunnerQuestion;
  servings: Serving[];
  loading: boolean;
  error: string | null;
  onSubmit: (values: ResponseValue[], overrideServingId?: string) => void;
}) {
  const { locale } = useLocale();
  const sorted = [...servings].sort((a, b) => a.position - b.position);
  const [selected, setSelected] = useState<Serving | null>(null);
  const criterion: string = (question.config as { criterion?: string }).criterion ?? "";

  function handleConfirm() {
    if (!selected) return;
    onSubmit([{ value_type: "text", text_value: selected.blind_code }], selected.id);
  }

  return (
    <div>
      <p style={s.stepLabel}>2-AFC</p>
      {criterion && (
        <p style={{
          textAlign: "center",
          fontWeight: 700,
          color: "#1d4ed8",
          fontSize: "1rem",
          margin: "0.25rem 0 0.5rem",
          padding: "0.4rem 1rem",
          background: "#eff6ff",
          borderRadius: 8,
        }}>
          Which sample is more {criterion}?
        </p>
      )}
      <h2 style={s.questionPrompt}>{question.prompt}</h2>

      <div style={s.cupRow}>
        {sorted.map((srv) => {
          const isSelected = selected?.id === srv.id;
          return (
            <button
              key={srv.id}
              onClick={() => { if (!loading) setSelected(srv); }}
              disabled={loading}
              style={{ ...s.cupBtn, ...(isSelected ? s.cupSelected : s.cupIdle) }}
            >
              <span style={s.cupLabel}>{t(locale, "sample")}</span>
              <span style={s.cupCode}>{srv.blind_code}</span>
            </button>
          );
        })}
      </div>

      {selected && (
        <div style={s.confirmRow}>
          <p style={s.confirmText}>{t(locale, "you_selected", { code: selected.blind_code })}</p>
          <button onClick={handleConfirm} disabled={loading} style={s.btnConfirm}>
            {loading ? t(locale, "submitting") : t(locale, "confirm")}
          </button>
        </div>
      )}
      {error && <p style={{ ...s.error, textAlign: "center" }}>{error}</p>}
    </div>
  );
}

function DiscriminationTest({
  question,
  servings,
  loading,
  error,
  onSubmit,
}: {
  question: RunnerQuestion;
  servings: Serving[];
  loading: boolean;
  error: string | null;
  onSubmit: (values: ResponseValue[], overrideServingId?: string) => void;
}) {
  const { locale } = useLocale();
  const [selected, setSelected] = useState<Serving | null>(null);
  const sorted = [...servings].sort((a, b) => a.position - b.position);

  function handleConfirm() {
    if (!selected) return;
    onSubmit(
      [{ value_type: "text", text_value: selected.blind_code }],
      selected.id,
    );
  }

  return (
    <div>
      <p style={s.stepLabel}>{DISC_LABELS[question.type] ?? "Discrimination Test"}</p>
      <h2 style={s.questionPrompt}>
        {question.prompt ?? t(locale, "taste_samples")}
      </h2>
      <p style={s.instruction}>{t(locale, "taste_samples")}</p>

      <div style={s.cupRow}>
        {sorted.map((srv) => {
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
              <span style={s.cupLabel}>{t(locale, "sample")}</span>
              <span style={s.cupCode}>{srv.blind_code}</span>
            </button>
          );
        })}
      </div>

      {selected && (
        <div style={s.confirmRow}>
          <p style={s.confirmText}>
            {t(locale, "you_selected", { code: selected.blind_code })}
          </p>
          <button
            onClick={handleConfirm}
            disabled={loading}
            style={s.btnConfirm}
          >
            {loading ? t(locale, "submitting") : t(locale, "confirm")}
          </button>
        </div>
      )}

      {error && <p style={{ ...s.error, textAlign: "center" }}>{error}</p>}
    </div>
  );
}

// ── TDS (Time-Dominance of Sensations) capture ────────────────────────────────

interface TdsAttribute { id: string; label: string }

function TdsCapture({
  question,
  loading,
  error,
  onSubmitTimeseries,
}: {
  question: RunnerQuestion;
  loading: boolean;
  error: string | null;
  onSubmitTimeseries: (points: TimeseriesPoint[]) => void;
}) {
  const { locale } = useLocale();
  const cfg = question.config as { attributes?: TdsAttribute[]; duration_seconds?: number };

  const attrs: TdsAttribute[] = cfg.attributes?.length
    ? cfg.attributes
    : question.options.map((o) => ({ id: o.attribute_id ?? o.id, label: o.label }));

  const startTime = useRef<number>(Date.now());
  const points = useRef<TimeseriesPoint[]>([{ t_ms: 0, event: "start" }]);
  const [elapsed, setElapsed] = useState(0);
  const [lastLabel, setLastLabel] = useState<string | null>(null);

  useEffect(() => {
    const iv = setInterval(() => {
      setElapsed(Math.floor((Date.now() - startTime.current) / 1000));
    }, 500);
    return () => clearInterval(iv);
  }, []);

  function pressAttribute(attr: TdsAttribute) {
    if (loading) return;
    points.current.push({ t_ms: Date.now() - startTime.current, attribute_id: attr.id, event: "dominant" });
    setLastLabel(attr.label);
  }

  function handleFinish() {
    points.current.push({ t_ms: Date.now() - startTime.current, event: "stop" });
    onSubmitTimeseries(points.current);
  }

  const mm = String(Math.floor(elapsed / 60)).padStart(2, "0");
  const ss = String(elapsed % 60).padStart(2, "0");

  return (
    <div>
      <p style={s.stepLabel}>TDS Evaluation</p>
      <h2 style={s.questionPrompt}>{question.prompt}</h2>

      <div style={{ fontSize: "2rem", fontWeight: 800, color: "#2563eb", margin: "0.5rem 0 0.25rem", fontVariantNumeric: "tabular-nums" }}>
        {mm}:{ss}
      </div>

      <p style={s.instruction}>Tap the attribute that is dominant right now.</p>

      <div style={{ display: "flex", flexWrap: "wrap", gap: "0.5rem", justifyContent: "center", margin: "0.5rem 0 1.25rem" }}>
        {attrs.map((attr) => {
          const isLast = lastLabel === attr.label;
          return (
            <button
              key={attr.id}
              onClick={() => pressAttribute(attr)}
              disabled={loading}
              style={{
                padding: "0.65rem 1.1rem",
                borderRadius: 24,
                border: "2px solid",
                borderColor: isLast ? "#2563eb" : "#d1d5db",
                background: isLast ? "#eff6ff" : "#f9fafb",
                color: isLast ? "#1d4ed8" : "#374151",
                fontWeight: isLast ? 700 : 500,
                fontSize: "0.9rem",
                cursor: "pointer",
                transition: "all 0.12s",
              }}
            >
              {attr.label}
            </button>
          );
        })}
      </div>

      {lastLabel && (
        <p style={{ color: "#2563eb", fontSize: "0.85rem", margin: "0 0 0.5rem" }}>
          ▶ <strong>{lastLabel}</strong> is dominant — {points.current.length - 1} events recorded
        </p>
      )}

      {error && <p style={s.error}>{error}</p>}

      <button
        onClick={handleFinish}
        disabled={loading}
        style={{ ...s.btnPrimary, background: "#16a34a", marginTop: "0.5rem" }}
      >
        {loading ? t(locale, "submitting") : "Finish Evaluation"}
      </button>
    </div>
  );
}

// ── TCATA (Temporal Check-All-That-Apply) capture ────────────────────────────

function TcataCapture({
  question,
  loading,
  error,
  onSubmitTimeseries,
}: {
  question: RunnerQuestion;
  loading: boolean;
  error: string | null;
  onSubmitTimeseries: (points: TimeseriesPoint[]) => void;
}) {
  const { locale } = useLocale();
  const cfg = question.config as {
    attribute_pool?: { attribute_id: string; label: string }[];
    attributes?: TdsAttribute[];
    duration_ms?: number;
  };

  const attrs: TdsAttribute[] = cfg.attribute_pool?.length
    ? cfg.attribute_pool.map((a) => ({ id: a.attribute_id, label: a.label }))
    : cfg.attributes?.length
    ? cfg.attributes
    : question.options.map((o) => ({ id: o.attribute_id ?? o.id, label: o.label }));

  const startTime = useRef<number>(Date.now());
  const points = useRef<TimeseriesPoint[]>([{ t_ms: 0, event: "start" }]);
  const [elapsed, setElapsed] = useState(0);
  const [checked, setChecked] = useState<Record<string, boolean>>({});

  useEffect(() => {
    const iv = setInterval(() => {
      setElapsed(Math.floor((Date.now() - startTime.current) / 1000));
    }, 500);
    return () => clearInterval(iv);
  }, []);

  function toggleAttribute(attr: TdsAttribute) {
    if (loading) return;
    const next = !checked[attr.id];
    points.current.push({
      t_ms: Date.now() - startTime.current,
      attribute_id: attr.id,
      event: next ? "check" : "uncheck",
    });
    setChecked((c) => ({ ...c, [attr.id]: next }));
  }

  function handleFinish() {
    points.current.push({ t_ms: Date.now() - startTime.current, event: "stop" });
    onSubmitTimeseries(points.current);
  }

  const mm = String(Math.floor(elapsed / 60)).padStart(2, "0");
  const ss = String(elapsed % 60).padStart(2, "0");
  const nOn = Object.values(checked).filter(Boolean).length;

  return (
    <div>
      <p style={s.stepLabel}>TCATA Evaluation</p>
      <h2 style={s.questionPrompt}>{question.prompt}</h2>

      <div style={{ fontSize: "2rem", fontWeight: 800, color: "#2563eb", margin: "0.5rem 0 0.25rem", fontVariantNumeric: "tabular-nums" }}>
        {mm}:{ss}
      </div>

      <p style={s.instruction}>{t(locale, "tcata_instruction")}</p>

      <div style={{ display: "flex", flexWrap: "wrap", gap: "0.5rem", justifyContent: "center", margin: "0.5rem 0 1.25rem" }}>
        {attrs.map((attr) => {
          const on = !!checked[attr.id];
          return (
            <button
              key={attr.id}
              onClick={() => toggleAttribute(attr)}
              disabled={loading}
              style={{
                padding: "0.65rem 1.1rem",
                borderRadius: 24,
                border: "2px solid",
                borderColor: on ? "#2563eb" : "#d1d5db",
                background: on ? "#2563eb" : "#f9fafb",
                color: on ? "#ffffff" : "#374151",
                fontWeight: on ? 700 : 500,
                fontSize: "0.9rem",
                cursor: "pointer",
                transition: "all 0.12s",
              }}
            >
              {on ? "✓ " : ""}{attr.label}
            </button>
          );
        })}
      </div>

      {nOn > 0 && (
        <p style={{ color: "#2563eb", fontSize: "0.85rem", margin: "0 0 0.5rem" }}>
          ▶ {nOn} attribute{nOn !== 1 ? "s" : ""} active — {points.current.length - 1} events recorded
        </p>
      )}

      {error && <p style={s.error}>{error}</p>}

      <button
        onClick={handleFinish}
        disabled={loading}
        style={{ ...s.btnPrimary, background: "#16a34a", marginTop: "0.5rem" }}
      >
        {loading ? t(locale, "submitting") : "Finish Evaluation"}
      </button>
    </div>
  );
}

// ── TI (Time-Intensity) capture ───────────────────────────────────────────────

function TiCapture({
  question,
  loading,
  error,
  onSubmitTimeseries,
}: {
  question: RunnerQuestion;
  loading: boolean;
  error: string | null;
  onSubmitTimeseries: (points: TimeseriesPoint[]) => void;
}) {
  const { locale } = useLocale();
  const cfg = question.config as {
    scale_min?: number;
    scale_max?: number;
    scale_label?: string;
    sample_rate_hz?: number;
  };

  const scaleMin = cfg.scale_min ?? 0;
  const scaleMax = cfg.scale_max ?? 100;
  const scaleLabel = cfg.scale_label ?? "Intensity";
  const intervalMs = Math.round(1000 / (cfg.sample_rate_hz ?? 10));

  const startTime = useRef<number>(Date.now());
  const points = useRef<TimeseriesPoint[]>([]);
  const sliderRef = useRef<number>((scaleMin + scaleMax) / 2);
  const [sliderValue, setSliderValue] = useState<number>((scaleMin + scaleMax) / 2);
  const [elapsed, setElapsed] = useState(0);
  const [active, setActive] = useState(true);

  useEffect(() => {
    const iv = setInterval(() => {
      setElapsed(Math.floor((Date.now() - startTime.current) / 1000));
    }, 500);
    return () => clearInterval(iv);
  }, []);

  useEffect(() => {
    if (!active) return;
    const iv = setInterval(() => {
      points.current.push({ t_ms: Date.now() - startTime.current, intensity: sliderRef.current });
    }, intervalMs);
    return () => clearInterval(iv);
  }, [active, intervalMs]);

  function handleSliderChange(e: React.ChangeEvent<HTMLInputElement>) {
    const v = parseFloat(e.target.value);
    sliderRef.current = v;
    setSliderValue(v);
  }

  function handleFinish() {
    setActive(false);
    onSubmitTimeseries(points.current);
  }

  const mm = String(Math.floor(elapsed / 60)).padStart(2, "0");
  const ss = String(elapsed % 60).padStart(2, "0");

  return (
    <div>
      <p style={s.stepLabel}>TI Evaluation</p>
      <h2 style={s.questionPrompt}>{question.prompt}</h2>

      <div style={{ fontSize: "2rem", fontWeight: 800, color: "#7c3aed", margin: "0.5rem 0 0.25rem", fontVariantNumeric: "tabular-nums" }}>
        {mm}:{ss}
      </div>

      <p style={s.instruction}>Move the slider to rate {scaleLabel.toLowerCase()} continuously.</p>

      <div style={{ margin: "1.25rem 0", padding: "0 0.5rem" }}>
        <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 6, alignItems: "center" }}>
          <span style={{ fontSize: "0.72rem", color: "#9ca3af" }}>{scaleMin}</span>
          <span style={{ fontSize: "1.1rem", fontWeight: 800, color: "#7c3aed", minWidth: 40, textAlign: "center" }}>
            {sliderValue.toFixed(0)}
          </span>
          <span style={{ fontSize: "0.72rem", color: "#9ca3af" }}>{scaleMax}</span>
        </div>
        <input
          type="range"
          min={scaleMin}
          max={scaleMax}
          step={1}
          value={sliderValue}
          onChange={handleSliderChange}
          disabled={loading || !active}
          style={{ width: "100%", accentColor: "#7c3aed", cursor: active ? "pointer" : "default" }}
        />
      </div>

      {active && (
        <p style={{ fontSize: "0.78rem", color: "#7c3aed", margin: "0 0 0.5rem" }}>
          ● Recording · {points.current.length} samples
        </p>
      )}

      {error && <p style={s.error}>{error}</p>}

      <button
        onClick={handleFinish}
        disabled={loading || !active}
        style={{ ...s.btnPrimary, background: "#7c3aed", marginTop: "0.25rem" }}
      >
        {loading ? t(locale, "submitting") : "Finish Evaluation"}
      </button>
    </div>
  );
}

// ── Rank capture (drag-to-reorder via up/down buttons) ───────────────────────

function RankCapture({
  question,
  allServings,
  loading,
  error,
  onSubmit,
}: {
  question: RunnerQuestion;
  allServings: Serving[];
  loading: boolean;
  error: string | null;
  onSubmit: (values: ResponseValue[]) => void;
}) {
  const { locale } = useLocale();
  const [items, setItems] = useState<Serving[]>(() => {
    const copy = [...allServings];
    for (let i = copy.length - 1; i > 0; i--) {
      const j = Math.floor(Math.random() * (i + 1));
      [copy[i], copy[j]] = [copy[j], copy[i]];
    }
    return copy;
  });

  function move(index: number, dir: -1 | 1) {
    const next = [...items];
    const target = index + dir;
    if (target < 0 || target >= next.length) return;
    [next[index], next[target]] = [next[target], next[index]];
    setItems(next);
  }

  function handleSubmit() {
    const ranks = items.map((srv, i) => ({ blind_code: srv.blind_code, rank: i + 1 }));
    onSubmit([{ value_type: "json", json_value: { ranks } }]);
  }

  return (
    <div>
      <p style={s.stepLabel}>Ranking</p>
      <h2 style={s.questionPrompt}>{question.prompt}</h2>
      <p style={s.instruction}>Use ▲ ▼ to arrange samples from most preferred (rank 1) to least preferred.</p>

      <div style={{ display: "flex", flexDirection: "column", gap: "0.5rem", margin: "1rem 0 1.5rem" }}>
        {items.map((srv, i) => (
          <div
            key={srv.id}
            style={{
              display: "flex",
              alignItems: "center",
              gap: "0.75rem",
              background: "#f9fafb",
              border: "1px solid #e5e7eb",
              borderRadius: 10,
              padding: "0.65rem 0.9rem",
            }}
          >
            <span style={{ fontSize: "1.1rem", fontWeight: 800, color: "#2563eb", minWidth: 22, textAlign: "center" }}>
              {i + 1}
            </span>
            <span style={{ flex: 1, fontWeight: 600, fontFamily: "monospace", fontSize: "1rem", color: "#111827" }}>
              {srv.blind_code}
            </span>
            <button
              onClick={() => move(i, -1)}
              disabled={loading || i === 0}
              aria-label="Move up"
              style={{
                padding: "0.25rem 0.6rem",
                background: "transparent",
                border: "1px solid #d1d5db",
                borderRadius: 6,
                cursor: i === 0 ? "default" : "pointer",
                opacity: i === 0 ? 0.3 : 1,
                fontSize: "0.85rem",
              }}
            >▲</button>
            <button
              onClick={() => move(i, 1)}
              disabled={loading || i === items.length - 1}
              aria-label="Move down"
              style={{
                padding: "0.25rem 0.6rem",
                background: "transparent",
                border: "1px solid #d1d5db",
                borderRadius: 6,
                cursor: i === items.length - 1 ? "default" : "pointer",
                opacity: i === items.length - 1 ? 0.3 : 1,
                fontSize: "0.85rem",
              }}
            >▼</button>
          </div>
        ))}
      </div>

      {error && <p style={s.error}>{error}</p>}

      <button onClick={handleSubmit} disabled={loading} style={s.btnPrimary}>
        {loading ? t(locale, "submitting") : t(locale, "next")}
      </button>
    </div>
  );
}

// ── RATA capture (Rate-All-That-Apply) ────────────────────────────────────────

function RataCapture({
  question,
  loading,
  error,
  onSubmit,
}: {
  question: RunnerQuestion;
  loading: boolean;
  error: string | null;
  onSubmit: (values: ResponseValue[]) => void;
}) {
  const { locale } = useLocale();
  const cfg = question.config as { intensity_levels?: number; randomize?: boolean };
  const levels = cfg.intensity_levels ?? 5;

  const [displayOptions] = useState<QuestionOption[]>(() => {
    const opts = [...question.options];
    if (cfg.randomize) {
      for (let i = opts.length - 1; i > 0; i--) {
        const j = Math.floor(Math.random() * (i + 1));
        [opts[i], opts[j]] = [opts[j], opts[i]];
      }
    }
    return opts;
  });

  // optId → 0 = not selected, 1..levels = intensity
  const [ratings, setRatings] = useState<Record<string, number>>({});

  function toggleOption(optId: string) {
    setRatings((prev) => {
      const cur = prev[optId] ?? 0;
      return { ...prev, [optId]: cur > 0 ? 0 : 1 };
    });
  }

  function setIntensity(optId: string, val: number) {
    setRatings((prev) => ({ ...prev, [optId]: val }));
  }

  function handleSubmit() {
    const values: ResponseValue[] = displayOptions.map((opt) => ({
      value_type: "integer",
      integer_value: ratings[opt.id] ?? 0,
      option_id: opt.id,
      attribute_id: opt.attribute_id ?? null,
    }));
    onSubmit(values);
  }

  return (
    <div>
      <h2 style={s.questionPrompt}>{question.prompt}</h2>
      <p style={s.instruction}>Check attributes that apply, then rate their intensity.</p>

      <div style={{ display: "flex", flexDirection: "column", gap: "0.75rem", margin: "1rem 0 1.5rem" }}>
        {displayOptions.map((opt) => {
          const val = ratings[opt.id] ?? 0;
          const checked = val > 0;
          return (
            <div
              key={opt.id}
              style={{
                background: checked ? "#eff6ff" : "#f9fafb",
                border: `1px solid ${checked ? "#bfdbfe" : "#e5e7eb"}`,
                borderRadius: 10,
                padding: "0.65rem 0.9rem",
                transition: "border-color 0.15s, background 0.15s",
              }}
            >
              <label style={{ display: "flex", alignItems: "center", gap: "0.6rem", cursor: loading ? "default" : "pointer" }}>
                <input
                  type="checkbox"
                  checked={checked}
                  onChange={() => { if (!loading) toggleOption(opt.id); }}
                  style={{ accentColor: "#2563eb", flexShrink: 0 }}
                />
                <span style={{ fontWeight: 600, color: "#111827", flex: 1 }}>{opt.label}</span>
                {checked && (
                  <span style={{ fontSize: "0.78rem", fontWeight: 700, color: "#1d4ed8", minWidth: 20, textAlign: "right" }}>
                    {val}
                  </span>
                )}
              </label>
              {checked && (
                <div style={{ marginTop: "0.5rem", paddingLeft: "1.6rem" }}>
                  <input
                    type="range"
                    min={1}
                    max={levels}
                    step={1}
                    value={val}
                    onChange={(e) => setIntensity(opt.id, parseInt(e.target.value, 10))}
                    disabled={loading}
                    style={{ width: "100%", accentColor: "#2563eb" }}
                  />
                  <div style={{ display: "flex", justifyContent: "space-between", fontSize: "0.7rem", color: "#9ca3af", marginTop: 2 }}>
                    <span>1 — weak</span>
                    <span>{levels} — strong</span>
                  </div>
                </div>
              )}
            </div>
          );
        })}
      </div>

      {error && <p style={s.error}>{error}</p>}

      <button onClick={handleSubmit} disabled={loading} style={s.btnPrimary}>
        {loading ? t(locale, "submitting") : t(locale, "next")}
      </button>
    </div>
  );
}

// ── Free text (open-ended) ────────────────────────────────────────────────────

function FreeTextCapture({
  question,
  loading,
  error,
  onSubmit,
}: {
  question: RunnerQuestion;
  loading: boolean;
  error: string | null;
  onSubmit: (values: ResponseValue[]) => void;
}) {
  const { locale } = useLocale();
  const cfg = question.config as { max_length?: number; multiline?: boolean };
  const maxLen = cfg.max_length ?? 2000;
  const multiline = cfg.multiline !== false;
  const [text, setText] = useState("");

  function handleSubmit() {
    onSubmit([{ value_type: "text", text_value: text.trim() || null }]);
  }

  const canSubmit = !question.is_required || text.trim().length > 0;

  return (
    <div>
      <h2 style={s.questionPrompt}>{question.prompt}</h2>

      {multiline ? (
        <textarea
          value={text}
          onChange={(e) => setText(e.target.value)}
          maxLength={maxLen}
          disabled={loading}
          rows={4}
          placeholder={t(locale, "type_here")}
          style={{
            width: "100%",
            padding: "0.6rem 0.75rem",
            border: "1px solid #d1d5db",
            borderRadius: 8,
            fontSize: "0.95rem",
            fontFamily: "inherit",
            resize: "vertical",
            boxSizing: "border-box",
            marginBottom: "0.5rem",
          }}
        />
      ) : (
        <input
          type="text"
          value={text}
          onChange={(e) => setText(e.target.value)}
          maxLength={maxLen}
          disabled={loading}
          placeholder={t(locale, "type_here")}
          style={{
            width: "100%",
            padding: "0.6rem 0.75rem",
            border: "1px solid #d1d5db",
            borderRadius: 8,
            fontSize: "0.95rem",
            fontFamily: "inherit",
            boxSizing: "border-box",
            marginBottom: "0.5rem",
          }}
        />
      )}

      {maxLen < 2000 && (
        <p style={{ fontSize: "0.72rem", color: "#9ca3af", margin: "0 0 0.75rem", textAlign: "right" }}>
          {text.length} / {maxLen}
        </p>
      )}

      {error && <p style={s.error}>{error}</p>}

      <button
        onClick={handleSubmit}
        disabled={loading || !canSubmit}
        style={{ ...s.btnPrimary, opacity: !canSubmit ? 0.45 : 1 }}
      >
        {loading ? t(locale, "submitting") : t(locale, "next")}
      </button>
    </div>
  );
}

// ── Demographic (text / select / number / date) ───────────────────────────────

function DemographicCapture({
  question,
  loading,
  error,
  onSubmit,
}: {
  question: RunnerQuestion;
  loading: boolean;
  error: string | null;
  onSubmit: (values: ResponseValue[]) => void;
}) {
  const { locale } = useLocale();
  const cfg = question.config as { field_type?: string; options?: string[] };
  const fieldType = cfg.field_type ?? (question.options.length > 0 ? "select" : "text");

  const [textVal, setTextVal] = useState("");
  const [numVal, setNumVal] = useState("");
  const [selectVal, setSelectVal] = useState("");

  const selectOpts = cfg.options?.length
    ? cfg.options
    : question.options.map((o) => o.label);

  function handleSubmit() {
    let value: ResponseValue;
    if (fieldType === "number") {
      value = { value_type: "numeric", numeric_value: parseFloat(numVal) || null };
    } else if (fieldType === "select") {
      value = { value_type: "text", text_value: selectVal || null };
    } else {
      value = { value_type: "text", text_value: textVal.trim() || null };
    }
    onSubmit([value]);
  }

  const canSubmit = !question.is_required || (
    fieldType === "number" ? numVal !== "" :
    fieldType === "select" ? selectVal !== "" :
    textVal.trim() !== ""
  );

  return (
    <div>
      <h2 style={s.questionPrompt}>{question.prompt}</h2>

      {fieldType === "select" ? (
        <select
          value={selectVal}
          onChange={(e) => setSelectVal(e.target.value)}
          disabled={loading}
          style={{
            width: "100%",
            padding: "0.6rem 0.75rem",
            border: "1px solid #d1d5db",
            borderRadius: 8,
            fontSize: "0.95rem",
            fontFamily: "inherit",
            background: "#fff",
            marginBottom: "1rem",
          }}
        >
          <option value="">{t(locale, "select_one")}</option>
          {selectOpts.map((opt) => (
            <option key={opt} value={opt}>{opt}</option>
          ))}
        </select>
      ) : fieldType === "number" ? (
        <input
          type="number"
          value={numVal}
          onChange={(e) => setNumVal(e.target.value)}
          disabled={loading}
          style={{
            width: "100%",
            padding: "0.6rem 0.75rem",
            border: "1px solid #d1d5db",
            borderRadius: 8,
            fontSize: "0.95rem",
            fontFamily: "inherit",
            boxSizing: "border-box",
            marginBottom: "1rem",
          }}
        />
      ) : fieldType === "date" ? (
        <input
          type="date"
          value={textVal}
          onChange={(e) => setTextVal(e.target.value)}
          disabled={loading}
          style={{
            width: "100%",
            padding: "0.6rem 0.75rem",
            border: "1px solid #d1d5db",
            borderRadius: 8,
            fontSize: "0.95rem",
            fontFamily: "inherit",
            boxSizing: "border-box",
            marginBottom: "1rem",
          }}
        />
      ) : (
        <input
          type="text"
          value={textVal}
          onChange={(e) => setTextVal(e.target.value)}
          disabled={loading}
          placeholder={t(locale, "type_here")}
          style={{
            width: "100%",
            padding: "0.6rem 0.75rem",
            border: "1px solid #d1d5db",
            borderRadius: 8,
            fontSize: "0.95rem",
            fontFamily: "inherit",
            boxSizing: "border-box",
            marginBottom: "1rem",
          }}
        />
      )}

      {error && <p style={s.error}>{error}</p>}

      <button
        onClick={handleSubmit}
        disabled={loading || !canSubmit}
        style={{ ...s.btnPrimary, opacity: !canSubmit ? 0.45 : 1 }}
      >
        {loading ? t(locale, "submitting") : t(locale, "next")}
      </button>
    </div>
  );
}

// ── Hedonic face scale (emoji / children's panel) ─────────────────────────────

const FACE_SETS: Record<number, string[]> = {
  5: ["😢", "😞", "😐", "🙂", "😊"],
  7: ["😢", "😞", "😕", "😐", "🙂", "😊", "😄"],
  9: ["😢", "😞", "😕", "😟", "😐", "🙂", "😊", "😄", "😁"],
};

function HedonicFaceScale({
  question,
  loading,
  error,
  onSubmit,
}: {
  question: RunnerQuestion;
  loading: boolean;
  error: string | null;
  onSubmit: (values: ResponseValue[]) => void;
}) {
  const { locale } = useLocale();
  const cfg = question.config as { levels?: number };
  const levels = cfg.levels && [5, 7, 9].includes(cfg.levels) ? cfg.levels : 5;
  const faces = FACE_SETS[levels];
  const [selected, setSelected] = useState<number | null>(null);

  function handleConfirm() {
    if (selected === null) return;
    onSubmit([{ value_type: "integer", integer_value: selected }]);
  }

  return (
    <div>
      <p style={s.stepLabel}>How do you like it?</p>
      <h2 style={s.questionPrompt}>{question.prompt}</h2>

      <div style={{ display: "flex", justifyContent: "center", gap: "0.5rem", flexWrap: "wrap" as const, margin: "1.5rem 0 1rem" }}>
        {faces.map((face, i) => {
          const val = i + 1;
          const isSelected = selected === val;
          return (
            <button
              key={val}
              onClick={() => { if (!loading) setSelected(val); }}
              disabled={loading}
              aria-label={`${val}`}
              style={{
                fontSize: levels <= 5 ? "2.8rem" : "2.2rem",
                background: isSelected ? "#eff6ff" : "transparent",
                border: `2px solid ${isSelected ? "#2563eb" : "transparent"}`,
                borderRadius: 14,
                padding: "0.4rem 0.5rem",
                cursor: loading ? "default" : "pointer",
                transition: "border-color 0.15s, background 0.15s",
                transform: isSelected ? "scale(1.15)" : "scale(1)",
                lineHeight: 1,
              }}
            >
              {face}
            </button>
          );
        })}
      </div>

      <div style={{ display: "flex", justifyContent: "space-between", fontSize: "0.72rem", color: "#9ca3af", margin: "0 0.25rem 1.5rem" }}>
        <span>1 — dislike</span>
        <span>{levels} — like</span>
      </div>

      {error && <p style={s.error}>{error}</p>}

      <button
        onClick={handleConfirm}
        disabled={loading || selected === null}
        style={{ ...s.btnPrimary, opacity: selected === null ? 0.45 : 1 }}
      >
        {loading ? t(locale, "submitting") : t(locale, "next")}
      </button>
    </div>
  );
}

// ── Sub-components ────────────────────────────────────────────────────────────

function LanguagePicker() {
  const { locale, setLocale } = useLocale();
  return (
    <div style={s.langPicker}>
      <select
        value={locale}
        onChange={(e) => setLocale(e.target.value as Locale)}
        style={s.langSelect}
        aria-label="Language"
      >
        {SUPPORTED_LOCALES.map((l) => (
          <option key={l.code} value={l.code}>{l.label}</option>
        ))}
      </select>
    </div>
  );
}

function Shell({ children }: { children: React.ReactNode }) {
  return (
    <div style={s.shell}>
      <LanguagePicker />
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
    position: "relative" as const,
  },
  langPicker: {
    position: "absolute" as const,
    top: 12,
    right: 12,
  },
  langSelect: {
    padding: "0.3rem 0.5rem",
    border: "1px solid #e5e7eb",
    borderRadius: 6,
    fontSize: "0.75rem",
    background: "white",
    color: "#374151",
    cursor: "pointer",
  },
  card: {
    background: "#fff",
    borderRadius: 16,
    padding: "2rem 1.75rem 2.5rem",
    width: "100%",
    maxWidth: 520,
    boxShadow: "0 4px 24px rgba(0,0,0,0.09)",
    textAlign: "center" as const,
    overflow: "hidden",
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
  progressBar: {
    height: 4,
    background: "#e5e7eb",
    borderRadius: 2,
    marginBottom: "0.5rem",
    overflow: "hidden",
  },
  progressFill: {
    height: "100%",
    background: "#2563eb",
    borderRadius: 2,
    transition: "width 0.3s ease",
  },
  stepCounter: {
    margin: "0 0 1rem",
    fontSize: "0.75rem",
    color: "#9ca3af",
    fontWeight: 500,
  },
  sampleBadge: {
    display: "inline-block",
    background: "#eff6ff",
    color: "#1d4ed8",
    border: "1px solid #bfdbfe",
    borderRadius: 20,
    padding: "0.25rem 0.9rem",
    fontSize: "0.875rem",
    marginBottom: "1.25rem",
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
    margin: "0 0 0.75rem",
    fontSize: "1.15rem",
    fontWeight: 700,
    color: "#111827",
    lineHeight: 1.4,
  },
  instruction: {
    margin: "0 0 1.5rem",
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
  hedonicAnchors: {
    display: "flex",
    justifyContent: "space-between",
    marginBottom: "0.4rem",
    padding: "0 0.25rem",
  },
  anchorLabel: {
    fontSize: "0.72rem",
    color: "#6b7280",
    fontWeight: 500,
    maxWidth: "30%",
    textAlign: "left" as const,
    lineHeight: 1.3,
  },
  hedonicRow: {
    display: "flex",
    justifyContent: "center",
    gap: "0.35rem",
    marginBottom: "0.4rem",
  },
  hedonicBtn: {
    width: 44,
    height: 44,
    borderRadius: 8,
    border: "2px solid",
    cursor: "pointer",
    fontSize: "1rem",
    fontWeight: 700,
    transition: "all 0.12s ease",
    flexShrink: 0,
  },
  hedonicIdle: {
    background: "#f3f4f6",
    borderColor: "#d1d5db",
    color: "#374151",
  },
  hedonicSelected: {
    background: "#2563eb",
    borderColor: "#1d4ed8",
    color: "#fff",
    boxShadow: "0 0 0 3px rgba(37,99,235,0.22)",
  },
  midAnchor: {
    margin: "0.3rem 0 0.75rem",
    fontSize: "0.72rem",
    color: "#9ca3af",
    fontStyle: "italic",
  },
  selectionFeedback: {
    margin: "0 0 0.25rem",
    fontSize: "0.875rem",
    color: "#1e40af",
    background: "#eff6ff",
    borderRadius: 8,
    padding: "0.4rem 0.75rem",
    display: "inline-block",
  },
  optionList: {
    display: "flex",
    flexDirection: "column" as const,
    gap: "0.5rem",
    marginBottom: "0.5rem",
    textAlign: "left" as const,
  },
  optionRow: {
    display: "flex",
    alignItems: "center",
    gap: "0.65rem",
    padding: "0.6rem 0.9rem",
    borderRadius: 8,
    border: "1px solid #e5e7eb",
    cursor: "pointer",
    fontSize: "0.9rem",
    color: "#374151",
    transition: "background 0.1s",
  },
  optionRowSelected: {
    background: "#eff6ff",
    borderColor: "#93c5fd",
    color: "#1e3a8a",
    fontWeight: 500,
  },
  jarMiddleIdle: {
    background: "#f0fdf4",
    borderColor: "#86efac",
    color: "#166534",
  },
  jarBadge: {
    fontSize: "0.7rem",
    fontWeight: 700,
    background: "#16a34a",
    color: "#fff",
    borderRadius: 4,
    padding: "0.1rem 0.4rem",
    letterSpacing: "0.05em",
    flexShrink: 0,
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
    margin: "0.5rem 0 0",
  },
  btnPrimary: {
    display: "block",
    width: "100%",
    padding: "0.75rem",
    background: "#2563eb",
    color: "#fff",
    border: "none",
    borderRadius: 8,
    fontSize: "1rem",
    fontWeight: 600,
    cursor: "pointer",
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
  btnInstall: {
    display: "block",
    width: "100%",
    marginTop: "0.75rem",
    padding: "0.6rem",
    background: "transparent",
    color: "#6b7280",
    border: "1px solid #e5e7eb",
    borderRadius: 8,
    fontSize: "0.875rem",
    fontWeight: 500,
    cursor: "pointer",
  },
  consentBox: {
    background: "#f9fafb",
    border: "1px solid #e5e7eb",
    borderRadius: 8,
    padding: "1rem 1.125rem",
    maxHeight: 200,
    overflowY: "auto" as const,
    textAlign: "left" as const,
  },
  consentText: {
    margin: 0,
    fontSize: "0.875rem",
    color: "#374151",
    lineHeight: 1.65,
    whiteSpace: "pre-wrap" as const,
  },
  spinner: {
    width: 40,
    height: 40,
    border: "4px solid #e5e7eb",
    borderTopColor: "#2563eb",
    borderRadius: "50%",
    margin: "0 auto 1.25rem",
    animation: "spin 0.8s linear infinite",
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
