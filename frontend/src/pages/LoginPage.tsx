import { useState, type FormEvent } from "react";
import { Navigate, useNavigate } from "react-router-dom";
import { ApiError, getToken, login, register, setToken } from "../api";
import BrandIcon from "../components/BrandIcon";

const ALLOWED_EMAIL_DOMAINS = new Set([
  "gmail.com",
  "googlemail.com",
  "outlook.com",
  "hotmail.com",
  "live.com",
  "msn.com",
  "yahoo.com",
  "ymail.com",
  "icloud.com",
  "me.com",
  "mac.com",
  "proton.me",
  "protonmail.com",
  "zoho.com",
  "aol.com",
  "gmx.com",
  "mail.com",
  "yandex.com",
]);

function isTrustedEmail(email: string): boolean {
  const trimmed = email.trim().toLowerCase();
  if (!/^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/.test(trimmed)) return false;
  const domain = trimmed.split("@")[1] ?? "";
  if (ALLOWED_EMAIL_DOMAINS.has(domain)) return true;
  return /\.(edu|ac|gov)(\.[a-z]{2})?$/.test(domain);
}

export default function LoginPage() {
  const navigate = useNavigate();
  const [mode, setMode] = useState<"login" | "register">("login");
  const [displayName, setDisplayName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  if (getToken()) {
    return <Navigate to="/" replace />;
  }

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);

    if (mode === "register" && !displayName.trim()) {
      setError("Display name is required.");
      return;
    }
    if (!email.trim()) {
      setError("Email is required.");
      return;
    }
    if (!isTrustedEmail(email)) {
      setError(
        "Please use a valid email provider (e.g. gmail.com, outlook.com, yahoo.com, icloud.com)."
      );
      return;
    }
    if (password.length < 8) {
      setError("Password must be at least 8 characters.");
      return;
    }

    setBusy(true);
    try {
      const auth =
        mode === "login"
          ? await login(email.trim(), password)
          : await register(displayName.trim(), email.trim(), password);
      setToken(auth.access_token);
      navigate("/", { replace: true });
    } catch (err) {
      if (err instanceof ApiError) {
        setError(err.message);
      } else if (err instanceof Error) {
        setError(err.message);
      } else {
        setError("Authentication failed.");
      }
    } finally {
      setBusy(false);
    }
  };

  const switchMode = (next: "login" | "register") => {
    setMode(next);
    setError(null);
  };

  return (
    <main className="auth-page">
      <div className="auth-wrapper card">
        <div
          style={{
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            marginBottom: "6px",
            gap: "8px",
            flexWrap: "wrap",
          }}
        >
          <div className="navbar-brand">
            <span className="brand-mark" aria-hidden="true">
              <BrandIcon size={17} />
            </span>
            <h1 style={{ margin: 0, fontSize: "1.35rem" }}>Eshtrely · اشتريلي</h1>
          </div>
          <span className="badge badge-demo">Demo — simulated stores</span>
        </div>

        <p className="muted" style={{ margin: "0 0 18px" }}>
          Your budget-aware, memory-consented shopping assistant.
        </p>

        <div className="tabs" role="tablist">
          <button
            type="button"
            role="tab"
            aria-selected={mode === "login"}
            className={`btn ${mode === "login" ? "btn-primary" : ""}`}
            style={mode === "login" ? undefined : { background: "transparent" }}
            onClick={() => switchMode("login")}
          >
            Login
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={mode === "register"}
            className={`btn ${mode === "register" ? "btn-primary" : ""}`}
            style={mode === "register" ? undefined : { background: "transparent" }}
            onClick={() => switchMode("register")}
          >
            Register
          </button>
        </div>

        {error && (
          <div className="alert alert-error" role="alert" style={{ marginBottom: "14px" }}>
            {error}
          </div>
        )}

        <form className="form-stack" onSubmit={handleSubmit} noValidate>
          {mode === "register" && (
            <div className="field">
              <label htmlFor="display-name">Display name</label>
              <input
                id="display-name"
                type="text"
                className="input"
                value={displayName}
                onChange={(e) => setDisplayName(e.target.value)}
                placeholder="Omar"
                required
              />
            </div>
          )}

          <div className="field">
            <label htmlFor="email">Email</label>
            <input
              id="email"
              type="email"
              className="input"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="user@example.com"
              required
            />
          </div>

          <div className="field">
            <label htmlFor="password">Password</label>
            <input
              id="password"
              type="password"
              className="input"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              minLength={8}
              placeholder="At least 8 characters"
              required
            />
          </div>

          <button
            type="submit"
            className="btn btn-primary btn-pill"
            style={{ marginTop: "4px", padding: "11px 18px" }}
            disabled={busy}
          >
            {busy
              ? "Please wait..."
              : mode === "login"
                ? "Login"
                : "Create account"}
          </button>
        </form>
      </div>
    </main>
  );
}
