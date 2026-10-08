import { createRoute, useNavigate } from "@tanstack/react-router";
import { useState } from "react";
import { rootRoute } from "./__root";
import { useAuth } from "../auth/context";
import { bi, zh } from "../lib/i18n";
import { mac } from "../styles/macos";

export const loginRoute = createRoute({
  getParentRoute: () => rootRoute,
  path: "/login",
  component: LoginPage,
});

function LoginPage() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      await login(email, password);
      await navigate({ to: "/studies" });
    } catch {
      setError(bi("invalid_credentials"));
    } finally {
      setLoading(false);
    }
  }

  return (
    <div style={styles.page}>
      <div style={styles.card}>
        <h1 style={styles.title}>{bi("app_name")}</h1>
        <form onSubmit={handleSubmit} style={styles.form}>
          <label style={styles.label}>
            {bi("email")}
            <input
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              required
              autoFocus
              style={styles.input}
              aria-label={zh("email")}
            />
          </label>
          <label style={styles.label}>
            {bi("password")}
            <input
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
              style={styles.input}
              aria-label={zh("password")}
            />
          </label>
          {error && <p style={styles.error}>{error}</p>}
          <button type="submit" disabled={loading} style={styles.button}>
            {loading ? bi("signing_in") : bi("sign_in")}
          </button>
        </form>
      </div>
    </div>
  );
}

const styles = {
  page: {
    minHeight: "100vh",
    display: "flex",
    alignItems: "center",
    justifyContent: "center",
    background: `linear-gradient(160deg, #eef0f3 0%, ${mac.color.deskBg} 100%)`,
    fontFamily: mac.font.system,
  },
  card: {
    background: mac.color.windowBg,
    borderRadius: mac.radius.window,
    padding: "2.5rem 2rem",
    boxShadow: mac.shadow.window,
    width: "100%",
    maxWidth: 360,
  },
  title: {
    margin: "0 0 1.5rem",
    fontSize: "1.3rem",
    fontWeight: 700,
    textAlign: "center" as const,
    color: mac.color.label,
  },
  form: {
    display: "flex",
    flexDirection: "column" as const,
    gap: "1rem",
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
    padding: "0.5rem 0.75rem",
    border: `1px solid ${mac.color.controlBorder}`,
    borderRadius: mac.radius.control,
    fontSize: "1rem",
    outline: "none",
    fontFamily: "inherit",
  },
  error: {
    color: mac.color.red,
    fontSize: "0.875rem",
    margin: 0,
  },
  button: {
    padding: "0.6rem",
    background: mac.color.accent,
    color: "#fff",
    border: "none",
    borderRadius: mac.radius.control,
    fontSize: "1rem",
    fontWeight: 600,
    cursor: "pointer",
    marginTop: "0.5rem",
  },
} as const;
