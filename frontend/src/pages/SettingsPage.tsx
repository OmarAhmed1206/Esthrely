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
  submitAddressPin,
} from "../api";
import { getSiteText } from "../i18n";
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
  onLanguageChanged?: (lang: Profile["preferred_language"]) => void;
}

export default function SettingsPage({
  onBudgetChanged,
  onLanguageChanged,
}: SettingsPageProps) {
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

  const [paymentMethod, setPaymentMethod] = useState<"cash" | "credit_card">("cash");
  const [fullName, setFullName] = useState("");
  const [phoneNumber, setPhoneNumber] = useState("");
  const [addressLine, setAddressLine] = useState("");
  const [city, setCity] = useState("");
  const [governorate, setGovernorate] = useState("");
  const [zipCode, setZipCode] = useState("");
  const [apartmentNumber, setApartmentNumber] = useState("");
  const [doorNumber, setDoorNumber] = useState("");
  const [emergencyAddress, setEmergencyAddress] = useState("");
  const [addressPin, setAddressPin] = useState("");
  const [confirmAddressPin, setConfirmAddressPin] = useState("");
  const [verifiedAddressPin, setVerifiedAddressPin] = useState<string | null>(
    null
  );
  const [hasAddressPin, setHasAddressPin] = useState(false);
  const [addressUnlocked, setAddressUnlocked] = useState(false);
  const [pinBusy, setPinBusy] = useState(false);
  const [pinError, setPinError] = useState<string | null>(null);
  const [deliveryNotes, setDeliveryNotes] = useState("");
  const [autoCompleteOnApproval, setAutoCompleteOnApproval] = useState(false);
  const [checkoutBusy, setCheckoutBusy] = useState(false);
  const [checkoutSaved, setCheckoutSaved] = useState(false);
  const [checkoutError, setCheckoutError] = useState<string | null>(null);

  const [uiPrefs, setUiPrefs] = useState<UiPreferences>(() =>
    loadUiPreferences()
  );

  useEffect(() => {
    window.scrollTo(0, 0);
  }, []);

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError(null);
    Promise.all([getMe(), getProfile(), getBudget()])
      .then(([u, p, b]) => {
        if (!active) return;
        setUser(u);
        setProfile(p);
        setPaymentMethod(p.payment_method ?? "cash");
        setFullName(p.full_name ?? "");
        setPhoneNumber(p.phone_number ?? "");
        setAddressLine(p.address_line ?? "");
        setCity(p.city ?? "");
        setGovernorate(p.governorate ?? "");
        setZipCode(p.zip_code ?? "");
        setApartmentNumber(p.apartment_number ?? "");
        setDoorNumber(p.door_number ?? "");
        setEmergencyAddress(p.emergency_address ?? "");
        setHasAddressPin(Boolean(p.has_address_pin));
        setAddressUnlocked(false);
        setVerifiedAddressPin(null);
        setAddressPin("");
        setConfirmAddressPin("");
        setDeliveryNotes(p.delivery_notes ?? "");
        setAutoCompleteOnApproval(Boolean(p.auto_complete_on_approval));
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
      onLanguageChanged?.(updated.preferred_language);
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

  const handleUnlockAddress = async () => {
    const trimmed = addressPin.trim();
    if (trimmed.length < 4) {
      setPinError("Pass PIN must be at least 4 characters or digits.");
      return;
    }
    if (!hasAddressPin && trimmed !== confirmAddressPin.trim()) {
      setPinError("Pass PINs do not match. Please re-enter carefully.");
      return;
    }
    setPinBusy(true);
    setPinError(null);
    try {
      const res = await submitAddressPin(
        trimmed,
        hasAddressPin ? undefined : confirmAddressPin.trim()
      );
      if (res.unlocked) {
        setHasAddressPin(res.has_address_pin);
        setVerifiedAddressPin(trimmed);
        setAddressUnlocked(true);
        setAddressPin("");
        setConfirmAddressPin("");
      }
    } catch (err) {
      setPinError(
        err instanceof Error ? err.message : "Could not verify Pass PIN."
      );
    } finally {
      setPinBusy(false);
    }
  };

  const handleSaveCheckoutProfile = async (e: FormEvent) => {
    e.preventDefault();
    setCheckoutBusy(true);
    setCheckoutSaved(false);
    setCheckoutError(null);
    try {
      const payload: Partial<Profile> = {
        preferred_language: profile.preferred_language,
        payment_method: paymentMethod,
        auto_complete_on_approval: autoCompleteOnApproval,
      };
      if (addressUnlocked) {
        payload.full_name = fullName.trim() || null;
        payload.phone_number = phoneNumber.trim() || null;
        payload.address_line = addressLine.trim() || null;
        payload.city = city.trim() || null;
        payload.governorate = governorate.trim() || null;
        payload.zip_code = zipCode.trim() || null;
        payload.apartment_number = apartmentNumber.trim() || null;
        payload.door_number = doorNumber.trim() || null;
        payload.emergency_address = emergencyAddress.trim() || null;
        payload.address_pin = verifiedAddressPin || addressPin.trim() || null;
        payload.delivery_notes = deliveryNotes.trim() || null;
      }
      const updated = await putProfile(payload);
      setProfile(updated);
      setPaymentMethod(updated.payment_method ?? paymentMethod);
      setHasAddressPin(Boolean(updated.has_address_pin));
      setCheckoutSaved(true);
    } catch (err) {
      setCheckoutError(
        err instanceof Error
          ? err.message
          : "Could not save payment and delivery details."
      );
    } finally {
      setCheckoutBusy(false);
    }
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
        <h2 className="section-title">{getSiteText(profile.preferred_language).languageSection}</h2>
        <div className="field" style={{ maxWidth: "300px" }}>
          <label htmlFor="settings-language">
            {getSiteText(profile.preferred_language).preferredLangLabel}
          </label>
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
            <option value="ar">Arabic — مصري (ar)</option>
            <option value="fr">French (fr)</option>
            <option value="de">German (de)</option>
            <option value="ja">Japanese (ja)</option>
          </select>
        </div>
        <p className="muted" style={{ margin: 0, fontSize: "0.84rem" }}>
          {getSiteText(profile.preferred_language).languageHelper}
        </p>
        {profileSaved && (
          <div className="alert alert-success" role="status">
            {getSiteText(profile.preferred_language).languageSaved}
          </div>
        )}
      </section>

      {/* D. Appearance & Cursor Glow Controls */}
      <section className="card form-stack">
        <h2 className="section-title">{getSiteText(profile.preferred_language).themeSection}</h2>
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
              min={0.05}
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

      {/* F. Payment Methods & G. Delivery / Auto-Purchase Details */}
      <form className="form-stack" style={{ gap: "18px" }} onSubmit={handleSaveCheckoutProfile}>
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
            <span className="badge badge-demo">
              {paymentMethod === "cash"
                ? "Cash selected"
                : "Credit card (Future feature)"}
            </span>
          </div>

          <div className="form-stack" style={{ gap: "10px" }}>
            <label
              className="metric-tile"
              style={{
                display: "flex",
                alignItems: "center",
                gap: "12px",
                cursor: "pointer",
              }}
            >
              <input
                type="radio"
                name="payment_method"
                value="cash"
                checked={paymentMethod === "cash"}
                onChange={() => {
                  setPaymentMethod("cash");
                  setCheckoutSaved(false);
                }}
              />
              <div>
                <strong>Cash on Delivery</strong>
                <div className="muted" style={{ fontSize: "0.84rem" }}>
                  Pay in cash when your order arrives at your delivery address.
                </div>
              </div>
            </label>

            <label
              className="metric-tile"
              style={{
                display: "flex",
                alignItems: "center",
                gap: "12px",
                cursor: "pointer",
              }}
            >
              <input
                type="radio"
                name="payment_method"
                value="credit_card"
                checked={paymentMethod === "credit_card"}
                onChange={() => {
                  setPaymentMethod("credit_card");
                  setCheckoutSaved(false);
                }}
              />
              <div style={{ flex: 1 }}>
                <div
                  style={{
                    display: "flex",
                    alignItems: "center",
                    gap: "8px",
                    flexWrap: "wrap",
                  }}
                >
                  <strong>Credit Card</strong>
                  <span className="badge badge-demo">Future feature</span>
                </div>
                <div className="muted" style={{ fontSize: "0.84rem" }}>
                  Online card payments will be enabled in a future release.
                </div>
              </div>
            </label>
          </div>
        </section>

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
            <h2 className="section-title" style={{ margin: 0 }}>
              Delivery &amp; Auto-Purchase Details
            </h2>
            {addressUnlocked ? (
              <button
                type="button"
                className="btn btn-secondary btn-pill"
                onClick={() => {
                  setAddressUnlocked(false);
                  setVerifiedAddressPin(null);
                  setAddressPin("");
                  setConfirmAddressPin("");
                  setPinError(null);
                }}
              >
                Lock address
              </button>
            ) : (
              <span className="badge badge-demo">
                {hasAddressPin ? "PIN protected" : "PIN setup required"}
              </span>
            )}
          </div>
          <p className="muted" style={{ margin: 0, fontSize: "0.85rem" }}>
            Save your delivery location, phone number, and zip code so Eshtrely
            has everything needed to complete a purchase after your approval.
          </p>

          {checkoutError && (
            <div className="alert alert-error" role="alert">
              {checkoutError}
            </div>
          )}

          <div className="address-lock-wrap">
            {!addressUnlocked && (
              <div className="address-lock-overlay">
                <div className="address-lock-card">
                  <div style={{ display: "flex", alignItems: "center", gap: "8px" }}>
                    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                      <rect x="3" y="11" width="18" height="11" rx="2" ry="2" />
                      <path d="M7 11V7a5 5 0 0 1 10 0v4" />
                    </svg>
                    <strong style={{ fontSize: "1rem" }}>
                      {hasAddressPin
                        ? "Enter your Pass PIN to unlock address"
                        : "Set up a Pass PIN please"}
                    </strong>
                  </div>

                  <p className="muted" style={{ margin: 0, fontSize: "0.84rem" }}>
                    {hasAddressPin
                      ? "Your delivery address is hidden until you enter your saved Pass PIN."
                      : "Enter a 4+ digit/character PIN and re-enter it to protect your delivery address."}
                  </p>

                  {pinError && (
                    <div className="alert alert-error" role="alert">
                      {pinError}
                    </div>
                  )}

                  <div className="field">
                    <label htmlFor="unlock-address-pin">
                      {hasAddressPin ? "Pass PIN" : "New Pass PIN"}
                    </label>
                    <input
                      id="unlock-address-pin"
                      type="password"
                      inputMode="numeric"
                      className="input"
                      value={addressPin}
                      onChange={(e) => {
                        setAddressPin(e.target.value);
                        setPinError(null);
                      }}
                      onKeyDown={(e) => {
                        if (e.key === "Enter") {
                          e.preventDefault();
                          void handleUnlockAddress();
                        }
                      }}
                      placeholder="Enter 4+ digit PIN"
                    />
                  </div>

                  {!hasAddressPin && (
                    <div className="field">
                      <label htmlFor="confirm-address-pin">
                        Confirm Pass PIN
                      </label>
                      <input
                        id="confirm-address-pin"
                        type="password"
                        inputMode="numeric"
                        className="input"
                        value={confirmAddressPin}
                        onChange={(e) => {
                          setConfirmAddressPin(e.target.value);
                          setPinError(null);
                        }}
                        onKeyDown={(e) => {
                          if (e.key === "Enter") {
                            e.preventDefault();
                            void handleUnlockAddress();
                          }
                        }}
                        placeholder="Re-enter Pass PIN"
                      />
                    </div>
                  )}

                  <button
                    type="button"
                    className="btn btn-primary btn-pill"
                    disabled={pinBusy}
                    onClick={() => void handleUnlockAddress()}
                  >
                    {pinBusy
                      ? "Checking..."
                      : hasAddressPin
                        ? "Unlock address"
                        : "Set PIN & unlock"}
                  </button>
                </div>
              </div>
            )}

            <div
              className={`form-stack address-blur-content${
                addressUnlocked ? "" : " is-locked"
              }`}
            >
              <div className="grid-3">
                <div className="field">
                  <label htmlFor="delivery-full-name">Full name</label>
                  <input
                    id="delivery-full-name"
                    type="text"
                    className="input"
                    value={fullName}
                    onChange={(e) => {
                      setFullName(e.target.value);
                      setCheckoutSaved(false);
                    }}
                    placeholder="Omar Ahmed"
                  />
                </div>

                <div className="field">
                  <label htmlFor="delivery-phone">Phone number</label>
                  <input
                    id="delivery-phone"
                    type="tel"
                    className="input"
                    value={phoneNumber}
                    onChange={(e) => {
                      setPhoneNumber(e.target.value);
                      setCheckoutSaved(false);
                    }}
                    placeholder="+20 100 000 0000"
                  />
                </div>

                <div className="field">
                  <label htmlFor="delivery-zip">ZIP / Postal code</label>
                  <input
                    id="delivery-zip"
                    type="text"
                    className="input"
                    value={zipCode}
                    onChange={(e) => {
                      setZipCode(e.target.value);
                      setCheckoutSaved(false);
                    }}
                    placeholder="11511"
                  />
                </div>
              </div>

              <div className="field">
                <label htmlFor="delivery-address">Location / Street address</label>
                <input
                  id="delivery-address"
                  type="text"
                  className="input"
                  value={addressLine}
                  onChange={(e) => {
                    setAddressLine(e.target.value);
                    setCheckoutSaved(false);
                  }}
                  placeholder="Street, building number, floor, apartment"
                />
              </div>

              <div className="grid-3">
                <div className="field">
                  <label htmlFor="delivery-city">City / Area</label>
                  <input
                    id="delivery-city"
                    type="text"
                    className="input"
                    value={city}
                    onChange={(e) => {
                      setCity(e.target.value);
                      setCheckoutSaved(false);
                    }}
                    placeholder="Nasr City"
                  />
                </div>

                <div className="field">
                  <label htmlFor="delivery-governorate">Governorate</label>
                  <input
                    id="delivery-governorate"
                    type="text"
                    className="input"
                    value={governorate}
                    onChange={(e) => {
                      setGovernorate(e.target.value);
                      setCheckoutSaved(false);
                    }}
                    placeholder="Cairo"
                  />
                </div>

                <div className="field">
                  <label htmlFor="delivery-apartment">Apartment number</label>
                  <input
                    id="delivery-apartment"
                    type="text"
                    className="input"
                    value={apartmentNumber}
                    onChange={(e) => {
                      setApartmentNumber(e.target.value);
                      setCheckoutSaved(false);
                    }}
                    placeholder="Apt 12"
                  />
                </div>
              </div>

              <div className="grid-3">
                <div className="field">
                  <label htmlFor="delivery-door">Door number</label>
                  <input
                    id="delivery-door"
                    type="text"
                    className="input"
                    value={doorNumber}
                    onChange={(e) => {
                      setDoorNumber(e.target.value);
                      setCheckoutSaved(false);
                    }}
                    placeholder="Door 3"
                  />
                </div>

                <div className="field" style={{ gridColumn: "span 2" }}>
                  <label htmlFor="delivery-emergency-address">
                    Emergency / Neighbor address (if you cannot open the door)
                  </label>
                  <input
                    id="delivery-emergency-address"
                    type="text"
                    className="input"
                    value={emergencyAddress}
                    onChange={(e) => {
                      setEmergencyAddress(e.target.value);
                      setCheckoutSaved(false);
                    }}
                    placeholder="Neighbor's apt/door or alternate drop-off address"
                  />
                </div>
              </div>

              <div className="field">
                <label htmlFor="delivery-notes">Delivery notes (optional)</label>
                <input
                  id="delivery-notes"
                  type="text"
                  className="input"
                  value={deliveryNotes}
                  onChange={(e) => {
                    setDeliveryNotes(e.target.value);
                    setCheckoutSaved(false);
                  }}
                  placeholder="Call upon arrival"
                />
              </div>
            </div>
          </div>

          <label className="checkbox-row">
            <input
              type="checkbox"
              checked={autoCompleteOnApproval}
              onChange={(e) => {
                setAutoCompleteOnApproval(e.target.checked);
                setCheckoutSaved(false);
              }}
            />
            <span>
              Allow Eshtrely to automatically use these details to complete a
              purchase after I explicitly approve it
            </span>
          </label>

          <div className="row-actions">
            <button
              type="submit"
              className="btn btn-primary btn-pill"
              disabled={checkoutBusy}
            >
              {checkoutBusy ? "Saving..." : "Save payment & delivery details"}
            </button>
          </div>

          {checkoutSaved && (
            <div className="alert alert-success" role="status">
              Payment method and delivery details saved.
            </div>
          )}
        </section>
      </form>

      {/* H. Purchase Safety */}
      <section className="card form-stack">
        <h2 className="section-title">Purchase Safety</h2>
        <div className="alert alert-warning" role="note" style={{ margin: 0 }}>
          All purchases require your explicit approval. Eshtrely never
          completes a purchase without your confirmation.
        </div>
      </section>
    </div>
  );
}
