import { createRoute, useSearch } from "@tanstack/react-router";
import { useState } from "react";
import { rootRoute } from "./__root";
import { acceptInvite } from "../api/editor";
import { bi } from "../lib/i18n";

export const inviteRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/invite",
  component: InvitePage,
  validateSearch: (search: Record<string, unknown>) => ({
    token: (search.token as string) ?? "",
  }),
});

function InvitePage() {
  const { token } = useSearch({ from: inviteRoute.id });

  const [fullName, setFullName] = useState("");
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  if (!token) {
    return (
      <div style={s.page}>
        <div style={s.card}>
          <p style={s.error}>Invalid invitation link — token is missing.</p>
        </div>
      </div>
    );
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError("");

    if (password.length < 8) {
      setError("Password must be at least 8 characters.");
      return;
    }
    if (password !== confirm) {
      setError("Passwords do not match.");
      return;
    }

    setLoading(true);
    try {
      const auth = await acceptInvite({ token, full_name: fullName.trim(), password });
      localStorage.setItem("access_token", auth.access_token);
      window.location.href = "/studies";
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to accept invitation.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div style={s.page}>
      <div style={s.card}>
        <div style={s.logo}>
          <span style={s.logoText}>{bi("app_name")}</span>
        </div>
        <h1 style={s.title}>Set up your account</h1>
        <p style={s.subtitle}>
          You've been invited to join the platform. Enter your name and choose a password to continue.
        </p>

        <form onSubmit={handleSubmit} style={s.form}>
          <div style={s.field}>
            <label style={s.label}>{bi("name")}</label>
            <input
              type="text"
              required
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
              placeholder="Your full name"
              style={s.input}
              autoFocus
            />
          </div>
          <div style={s.field}>
            <label style={s.label}>{bi("password")}</label>
            <input
              type="password"
              required
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="At least 8 characters"
              style={s.input}
            />
          </div>
          <div style={s.field}>
            <label style={s.label}>{bi("confirm")} {bi("password")}</label>
            <input
              type="password"
              required
              value={confirm}
              onChange={(e) => setConfirm(e.target.value)}
              placeholder="Repeat password"
              style={s.input}
            />
          </div>

          {error && <p style={s.error}>{error}</p>}

          <button type="submit" disabled={loading} style={s.btnPrimary}>
            {loading ? bi("submitting") : bi("send_invitation")}
          </button>
        </form>
      </div>
    </div>
  );
}

const s: Record<string, React.CSSProperties> = {
  page: {
    minHeight: "100vh", display: "flex", alignItems: "center", justifyContent: "center",
    background: "#f8fafc", fontFamily: "system-ui,sans-serif", padding: "1rem",
  },
  card: {
    background: "#fff", borderRadius: "12px", padding: "2.5rem",
    boxShadow: "0 4px 24px rgba(0,0,0,0.10)", width: "100%", maxWidth: "420px",
  },
  logo: { marginBottom: "1.5rem" },
  logoText: { fontSize: "0.75rem", fontWeight: 700, letterSpacing: "0.08em", textTransform: "uppercase" as const, color: "#2563eb" },
  title: { margin: "0 0 0.5rem", fontSize: "1.375rem", fontWeight: 700, color: "#111827" },
  subtitle: { margin: "0 0 1.75rem", fontSize: "0.875rem", color: "#6b7280", lineHeight: 1.5 },
  form: { display: "flex", flexDirection: "column" as const, gap: "1rem" },
  field: { display: "flex", flexDirection: "column" as const, gap: "0.375rem" },
  label: { fontSize: "0.813rem", fontWeight: 500, color: "#374151" },
  input: {
    border: "1px solid #d1d5db", borderRadius: "6px", padding: "0.625rem 0.75rem",
    fontSize: "0.875rem", outline: "none", width: "100%", boxSizing: "border-box" as const,
  },
  btnPrimary: {
    marginTop: "0.5rem", background: "#2563eb", color: "#fff", border: "none",
    borderRadius: "8px", padding: "0.75rem", fontSize: "0.9375rem", fontWeight: 700,
    cursor: "pointer", width: "100%",
  },
  error: { color: "#ef4444", fontSize: "0.875rem", margin: 0 },
};
