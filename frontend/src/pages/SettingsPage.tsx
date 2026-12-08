import { useEffect, useState, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import {
  ApiError,
  clearToken,
  formatMoney,
  getBudget,
  getMe,
  getProfile,
  putBudget,
  putProfile,
} from "../api";
import type { Budget, Profile, User } from "../types";

export interface UiPreferences {
  theme: "light" | "dark" | "system";
  reducedEffects: boolean;
  reducedMotion: boolean;
  textSize: "normal" | "large";
  highContrast: boolean;
  cursorGlowEnabled: boolean;
  cursorGlowSize: number;
  cursorGlowOpacity: number;
}

const PREFS_KEY = "shopwise_ui_prefs";

const DEFAULT_PREFS: UiPreferences = {
  theme: "light",
  reducedEffects: false,
  reducedMotion: false,
  textSize: "normal",
  highContrast: false,
  cursorGlowEnabled: true,
  cursorGlowSize: 300,
  cursorGlowOpacity: 0.78,
};

export function loadUiPreferences(): UiPreferences {
  try {
    const raw = sessionStorage.getItem(PREFS_KEY);
    if (raw) {
      return { ...DEFAULT_PREFS, ...(JSON.parse(raw) as Partial<UiPreferences>) };
    }
  } catch {
    // Ignore storage errors
  }
  return DEFAULT_PREFS;
}

export function applyUiPreferences(prefs: UiPreferences): void {
  const root = document.documentElement;
  let resolvedTheme = prefs.theme;
  if (prefs.theme === "system" && typeof window.matchMedia === "function") {
    resolvedTheme = window.matchMedia("(prefers-color-scheme: dark)").matches
      ? "dark"
      : "light";
  }
  root.dataset.theme = resolvedTheme;
  root.dataset.reducedEffects = String(prefs.reducedEffects);
  root.dataset.reducedMotion = String(prefs.reducedMotion);
  root.dataset.textSize = prefs.textSize;
  root.dataset.highContrast = String(prefs.highContrast);
  root.dataset.cursorGlow = String(prefs.cursorGlowEnabled);
  root.dataset.cursorGlowOpacity = String(prefs.cursorGlowOpacity);
  root.style.setProperty("--cursor-glow-size", `${prefs.cursorGlowSize}px`);
}

interface SettingsPageProps {
  onBudgetChanged?: (budget: Budget) => void;
}

export default function SettingsPage({ onBudgetChanged }: SettingsPageProps) {
  const navigate = useNavigate();
  const [user, setUser] = useState<User | null>(null);
  const [profile, setProfile] = useState<Profile>({ preferred_language: "en" });
  const [budget, setBudget] = useState<Budget | null>(null);
  const [amountInput, setAmountInput] = useState("");
  const [editingBudget, setEditingBudget] = useState(false);
  const [pendingBudgetAmount, setPendingBudgetAmount] = useState<string | null>(
    null
  );

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [profileBusy, setProfileBusy] = useState(false);
  const [profileSaved, setProfileSaved] = useState(false);
  const [budgetBusy, setBudgetBusy] = useState(false);
  const [budgetError, setBudgetError] = useState<string | null>(null);
  const [budgetSaved, setBudgetSaved] = useState(false);
  const [confirmLogout, setConfirmLogout] = useState(false);

  const [uiPrefs, setUiPrefs] = useState<UiPreferences>(() =>
    loadUiPreferences()
  );

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError(null);
    Promise.all([getMe(), getProfile(), getBudget()])
      .then(([u, p, b]) => {
        if (!active) return;
        setUser(u);
        setProfile(p);
        setBudget(b);
        if (b) setAmountInput(b.amount);
      })
      .catch((err) => {
        if (!active) return;
        setError(
          err instanceof Error ? err.message : "Failed to load settings."
        );
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  const updateUiPref = <K extends keyof UiPreferences>(
    key: K,
    value: UiPreferences[K]
  ) => {
    setUiPrefs((prev) => {
      const next = { ...prev, [key]: value };
      try {
        sessionStorage.setItem(PREFS_KEY, JSON.stringify(next));
      } catch {
        // Ignore storage errors
      }
      applyUiPreferences(next);
      return next;
    });
  };

  const handleLanguageChange = async (
    nextLang: Profile["preferred_language"]
  ) => {
    setProfileBusy(true);
    setProfileSaved(false);
    setError(null);
    try {
      const updated = await putProfile(nextLang);
      setProfile(updated);
      setProfileSaved(true);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Could not update language."
      );
    } finally {
      setProfileBusy(false);
    }
  };

  const handleBudgetSubmit = (e: FormEvent) => {
    e.preventDefault();
    setBudgetError(null);
    setBudgetSaved(false);
    const trimmed = amountInput.trim();
    if (
      !/^\d+(\.\d{1,2})?$/.test(trimmed) ||
      trimmed === "0" ||
      trimmed === "0.00"
    ) {
      setBudgetError("Enter a valid positive EGP amount (e.g. 2300.00).");
      return;
    }
    setPendingBudgetAmount(trimmed);
  };

  const handleConfirmBudget = async () => {
    if (!pendingBudgetAmount) return;
    setBudgetBusy(true);
    setBudgetError(null);
    try {
      const updated = await putBudget({
        budget_type: "one_time",
        amount: pendingBudgetAmount,
        currency: "EGP",
        period_start: null,
        period_end: null,
      });
      setBudget(updated);
      setAmountInput(updated.amount);
      setEditingBudget(false);
      setPendingBudgetAmount(null);
      setBudgetSaved(true);
      onBudgetChanged?.(updated);
    } catch (err) {
      setPendingBudgetAmount(null);
      if (err instanceof ApiError) {
        setBudgetError(err.message);
      } else if (err instanceof Error) {
        setBudgetError(err.message);
      } else {
        setBudgetError("Could not save budget.");
      }
    } finally {
      setBudgetBusy(false);
    }
  };

  const handleLogout = () => {
    clearToken();
    navigate("/login", { replace: true });
  };

  if (loading) {
    return <p className="muted">Loading settings...</p>;
  }

  return (
    <div className="form-stack" style={{ gap: "18px", maxWidth: "780px" }}>
      <div>
        <h1 className="page-title">Settings</h1>
        <p className="muted" style={{ margin: "2px 0 0" }}>
          Account, shopping budget, personal preferences, appearance, and accessibility
        </p>
      </div>

      {error && (
        <div className="alert alert-error" role="alert">
          {error}
        </div>
      )}

      {/* A. Account (First section) */}
      <section className="card form-stack">
        <h2 className="section-title">Account</h2>
        <div className="grid-3">
          <div className="metric-tile">
            <div className="muted">Display name</div>
            <strong>{user?.display_name ?? "—"}</strong>
          </div>
          <div className="metric-tile">
            <div className="muted">Email</div>
            <strong>{user?.email ?? "—"}</strong>
          </div>
          <div className="metric-tile">
            <div className="muted">Password</div>
            <span className="muted" style={{ fontSize: "0.84rem" }}>
              Password changes are not supported in this demo backend.
            </span>
          </div>
        </div>
        <div className="row-actions">
          {confirmLogout ? (
            <>
              <button
                type="button"
                className="btn btn-danger btn-pill"
                onClick={handleLogout}
              >
                Confirm logout
              </button>
              <button
                type="button"
                className="btn btn-secondary btn-pill"
                onClick={() => setConfirmLogout(false)}
              >
                Cancel
              </button>
            </>
          ) : (
            <button
              type="button"
              className="btn btn-secondary btn-pill"
              onClick={() => setConfirmLogout(true)}
            >
              Logout
            </button>
          )}
        </div>
      </section>

      {/* B. Shopping Budget */}
      <section className="card form-stack">
        <div
          style={{
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            flexWrap: "wrap",
            gap: "8px",
          }}
        >
          <h2 className="section-title">Shopping Budget (EGP)</h2>
          {budget && !editingBudget && (
            <button
              type="button"
              className="btn btn-secondary btn-pill"
              onClick={() => {
                setAmountInput(budget.amount);
                setBudgetError(null);
                setBudgetSaved(false);
                setPendingBudgetAmount(null);
                setEditingBudget(true);
              }}
            >
              Edit budget
            </button>
          )}
        </div>

        {!budget && (
          <div className="alert alert-warning" role="status">
            Set a budget before shopping
          </div>
        )}

        {budget && !editingBudget ? (
          <div className="form-stack">
            <div className="grid-3 tabular">
              <div className="metric-tile">
                <div className="muted">One-time limit</div>
                <strong>{formatMoney(budget.amount)}</strong>
              </div>
              <div className="metric-tile">
                <div className="muted">Spent</div>
                <strong>{formatMoney(budget.spent_amount)}</strong>
              </div>
              <div className="metric-tile">
                <div className="muted">Remaining</div>
                <strong style={{ color: "var(--accent)" }}>
                  {formatMoney(budget.remaining_amount)}
                </strong>
              </div>
            </div>
            <div className="progress-bar-track" aria-hidden="true">
              <div
                className="progress-bar-fill"
                style={{
                  width:
                    budget.spent_amount === "0.00"
                      ? "0%"
                      : budget.remaining_amount === "0.00"
                        ? "100%"
                        : "50%",
                }}
              />
            </div>
          </div>
        ) : (
          <form className="form-stack" onSubmit={handleBudgetSubmit}>
            {budget && (
              <p className="muted tabular" style={{ margin: 0 }}>
                Already spent: <strong>{formatMoney(budget.spent_amount)}</strong>
              </p>
            )}
            {budgetError && (
              <div className="alert alert-error" role="alert">
                {budgetError}
              </div>
            )}
            <div className="field" style={{ maxWidth: "280px" }}>
              <label htmlFor="settings-budget-amount">Amount (EGP)</label>
              <input
                id="settings-budget-amount"
                type="text"
                inputMode="decimal"
                className="input"
                value={amountInput}
                onChange={(e) => {
                  setAmountInput(e.target.value);
                  setPendingBudgetAmount(null);
                }}
                placeholder="2300.00"
                required
              />
            </div>

            {pendingBudgetAmount ? (
              <div className="alert alert-warning form-stack" role="status">
                <span>
                  Are you sure you want to set your one-time budget to{" "}
                  <strong>{formatMoney(pendingBudgetAmount)}</strong>?
                </span>
                <div className="row-actions">
                  <button
                    type="button"
                    className="btn btn-primary btn-pill"
                    disabled={budgetBusy}
                    onClick={() => void handleConfirmBudget()}
                  >
                    {budgetBusy ? "Saving..." : "Confirm budget"}
                  </button>
                  <button
                    type="button"
                    className="btn btn-secondary btn-pill"
                    disabled={budgetBusy}
                    onClick={() => setPendingBudgetAmount(null)}
                  >
                    Cancel
                  </button>
                </div>
              </div>
            ) : (
              <div className="row-actions">
                <button
                  type="submit"
                  className="btn btn-primary btn-pill"
                  disabled={budgetBusy}
                >
                  Save budget
                </button>
                {budget && (
                  <button
                    type="button"
                    className="btn btn-secondary btn-pill"
                    onClick={() => {
                      setEditingBudget(false);
                      setBudgetError(null);
                    }}
                  >
                    Cancel
                  </button>
                )}
              </div>
            )}
          </form>
        )}

        <p className="muted" style={{ margin: 0, fontSize: "0.84rem" }}>
          One-time EGP budget only. Changing the limit does not reset previously
          spent money.
        </p>

        {budgetSaved && (
          <div className="alert alert-success" role="status">
            Budget updated.
          </div>
        )}
      </section>

      {/* C. Personal Preferences */}
      <section className="card form-stack">
        <h2 className="section-title">Personal Preferences</h2>
        <div className="field" style={{ maxWidth: "300px" }}>
          <label htmlFor="settings-language">Preferred AI language</label>
          <select
            id="settings-language"
            className="select"
            value={profile.preferred_language}
            disabled={profileBusy}
            onChange={(e) =>
              handleLanguageChange(
                e.target.value as Profile["preferred_language"]
              )
            }
          >
            <option value="en">English (en)</option>
            <option value="ar">Arabic (ar)</option>
            <option value="fr">French (fr)</option>
            <option value="de">German (de)</option>
            <option value="ja">Japanese (ja)</option>
          </select>
        </div>
        <p className="muted" style={{ margin: 0, fontSize: "0.84rem" }}>
          Sets the language used by the AI assistant for shopping explanations.
          Interface labels remain in English.
        </p>
        {profileSaved && (
          <div className="alert alert-success" role="status">
            Preferred language saved.
          </div>
        )}
      </section>

      {/* D. Appearance & Cursor Glow Controls */}
      <section className="card form-stack">
        <h2 className="section-title">Appearance</h2>
        <div className="field" style={{ maxWidth: "280px" }}>
          <label htmlFor="settings-theme">Theme</label>
          <select
            id="settings-theme"
            className="select"
            value={uiPrefs.theme}
            onChange={(e) =>
              updateUiPref(
                "theme",
                e.target.value as UiPreferences["theme"]
              )
            }
          >
            <option value="light">Light (Aurora Glass)</option>
            <option value="dark">Dark (Midnight Aurora)</option>
            <option value="system">System preference</option>
          </select>
        </div>

        <label className="checkbox-row">
          <input
            type="checkbox"
            checked={uiPrefs.cursorGlowEnabled}
            onChange={(e) => updateUiPref("cursorGlowEnabled", e.target.checked)}
          />
          <span>Show cursor ambient light</span>
        </label>

        <div className="grid-3">
          <div className="field">
            <label htmlFor="cursor-glow-size">
              Cursor glow size ({uiPrefs.cursorGlowSize}px)
            </label>
            <input
              id="cursor-glow-size"
              type="range"
              min={160}
              max={520}
              step={20}
              value={uiPrefs.cursorGlowSize}
              disabled={!uiPrefs.cursorGlowEnabled || uiPrefs.reducedEffects}
              onChange={(e) =>
                updateUiPref("cursorGlowSize", Number(e.target.value))
              }
            />
          </div>

          <div className="field">
            <label htmlFor="cursor-glow-opacity">
              Cursor glow visibility ({Math.round(uiPrefs.cursorGlowOpacity * 100)}%)
            </label>
            <input
              id="cursor-glow-opacity"
              type="range"
              min={0.2}
              max={1}
              step={0.05}
              value={uiPrefs.cursorGlowOpacity}
              disabled={!uiPrefs.cursorGlowEnabled || uiPrefs.reducedEffects}
              onChange={(e) =>
                updateUiPref("cursorGlowOpacity", Number(e.target.value))
              }
            />
          </div>
        </div>

        <label className="checkbox-row">
          <input
            type="checkbox"
            checked={uiPrefs.reducedEffects}
            onChange={(e) => updateUiPref("reducedEffects", e.target.checked)}
          />
          <span>Reduced visual effects (disable ambient cursor glow &amp; drift)</span>
        </label>
      </section>

      {/* E. Accessibility */}
      <section className="card form-stack">
        <h2 className="section-title">Accessibility</h2>
        <div className="field" style={{ maxWidth: "280px" }}>
          <label htmlFor="settings-text-size">Text size</label>
          <select
            id="settings-text-size"
            className="select"
            value={uiPrefs.textSize}
            onChange={(e) =>
              updateUiPref(
                "textSize",
                e.target.value as UiPreferences["textSize"]
              )
            }
          >
            <option value="normal">Comfortable (Default)</option>
            <option value="large">Large</option>
          </select>
        </div>

        <label className="checkbox-row">
          <input
            type="checkbox"
            checked={uiPrefs.reducedMotion}
            onChange={(e) => updateUiPref("reducedMotion", e.target.checked)}
          />
          <span>Reduced motion</span>
        </label>

        <label className="checkbox-row">
          <input
            type="checkbox"
            checked={uiPrefs.highContrast}
            onChange={(e) => updateUiPref("highContrast", e.target.checked)}
          />
          <span>High contrast text &amp; borders</span>
        </label>
      </section>

      {/* F. Payment Methods (Demo Placeholder Only) */}
      <section className="card form-stack">
        <div
          style={{
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            flexWrap: "wrap",
            gap: "8px",
          }}
        >
          <h2 className="section-title">Payment Methods</h2>
          <span className="badge badge-demo">Future feature</span>
        </div>
        <p className="muted" style={{ margin: 0 }}>
          Payment methods are not enabled in this demo.
        </p>
      </section>

      {/* G. Purchase Safety */}
      <section className="card form-stack">
        <h2 className="section-title">Purchase Safety</h2>
        <div className="alert alert-warning" role="note" style={{ margin: 0 }}>
          All purchases require your explicit approval. ShopWise AI never
          completes a purchase without your confirmation.
        </div>
      </section>
    </div>
  );
}
