import { useEffect, useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";
import {
  ApiError,
  formatMoney,
  getBudget,
  getProfile,
  listShoppingRequests,
  putBudget,
  putProfile,
} from "../api";
import type { Budget, Profile, ShoppingRequestListItem } from "../types";

export default function DashboardPage() {
  const navigate = useNavigate();
  const [budget, setBudget] = useState<Budget | null>(null);
  const [profile, setProfile] = useState<Profile>({ preferred_language: "en" });
  const [requests, setRequests] = useState<ShoppingRequestListItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [editingBudget, setEditingBudget] = useState(false);
  const [amountInput, setAmountInput] = useState("");
  const [budgetBusy, setBudgetBusy] = useState(false);
  const [budgetError, setBudgetError] = useState<string | null>(null);
  const [profileBusy, setProfileBusy] = useState(false);

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError(null);
    Promise.all([getBudget(), getProfile(), listShoppingRequests()])
      .then(([b, p, reqs]) => {
        if (!active) return;
        setBudget(b);
        if (b) setAmountInput(b.amount);
        setProfile(p);
        setRequests(reqs);
      })
      .catch((err) => {
        if (!active) return;
        setError(err instanceof Error ? err.message : "Failed to load dashboard.");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  const handleBudgetSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setBudgetError(null);
    const trimmed = amountInput.trim();
    if (!/^\d+(\.\d{1,2})?$/.test(trimmed) || trimmed === "0" || trimmed === "0.00") {
      setBudgetError("Enter a valid positive EGP amount (e.g. 2300.00).");
      return;
    }

    setBudgetBusy(true);
    try {
      const updated = await putBudget({
        budget_type: "one_time",
        amount: trimmed,
        currency: "EGP",
        period_start: null,
        period_end: null,
      });
      setBudget(updated);
      setAmountInput(updated.amount);
      setEditingBudget(false);
    } catch (err) {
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

  const handleLanguageChange = async (
    nextLang: Profile["preferred_language"]
  ) => {
    setProfileBusy(true);
    setError(null);
    try {
      const updated = await putProfile(nextLang);
      setProfile(updated);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not update language.");
    } finally {
      setProfileBusy(false);
    }
  };

  if (loading) {
    return <p className="muted">Loading dashboard...</p>;
  }

  return (
    <div className="form-stack" style={{ gap: "18px" }}>
      <div
        style={{
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          flexWrap: "wrap",
          gap: "12px",
        }}
      >
        <div>
          <h1 className="page-title">Dashboard</h1>
          <p className="muted" style={{ margin: "2px 0 0" }}>
            Manage your EGP budget, language, and recent AI shopping runs
          </p>
        </div>
        <button
          type="button"
          className="btn btn-primary btn-pill"
          onClick={() => navigate("/shopping")}
        >
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
            <path d="M12 3l1.9 4.6L18.5 9.5l-4.6 1.9L12 16l-1.9-4.6L5.5 9.5l4.6-1.9L12 3z" />
          </svg>
          Start shopping
        </button>
      </div>

      {error && (
        <div className="alert alert-error" role="alert">
          {error}
        </div>
      )}

      {/* Budget Section */}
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
          <h2 className="section-title">One-time EGP Budget</h2>
          {budget && !editingBudget && (
            <button
              type="button"
              className="btn btn-secondary btn-pill"
              onClick={() => {
                setAmountInput(budget.amount);
                setBudgetError(null);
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
                <div className="muted">Budget</div>
                <strong style={{ fontSize: "1.1rem" }}>
                  {formatMoney(budget.amount)}
                </strong>
              </div>
              <div className="metric-tile">
                <div className="muted">Spent</div>
                <strong style={{ fontSize: "1.1rem" }}>
                  {formatMoney(budget.spent_amount)}
                </strong>
              </div>
              <div className="metric-tile">
                <div className="muted">Remaining</div>
                <strong style={{ fontSize: "1.1rem", color: "var(--accent)" }}>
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
            <div className="field">
              <label htmlFor="budget-amount">Amount (EGP)</label>
              <input
                id="budget-amount"
                type="text"
                inputMode="decimal"
                className="input"
                value={amountInput}
                onChange={(e) => setAmountInput(e.target.value)}
                placeholder="2300.00"
                required
              />
            </div>
            <div className="row-actions">
              <button
                type="submit"
                className="btn btn-primary btn-pill"
                disabled={budgetBusy}
              >
                {budgetBusy ? "Saving..." : "Save budget"}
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
          </form>
        )}
      </section>

      {/* Language Section */}
      <section className="card form-stack">
        <h2 className="section-title">Preferred Language</h2>
        <div className="field" style={{ maxWidth: "280px" }}>
          <label htmlFor="preferred-language">Language</label>
          <select
            id="preferred-language"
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
      </section>

      {/* Recent Requests */}
      <section className="card form-stack">
        <h2 className="section-title">Recent Requests</h2>
        {requests.length === 0 ? (
          <p className="muted" style={{ margin: 0 }}>
            No shopping requests yet. Click "Start shopping" to begin.
          </p>
        ) : (
          <ul className="list-plain">
            {requests.map((req) => (
              <li key={req.request_id} className="list-item-row">
                <div style={{ minWidth: 0 }}>
                  <Link to={`/shopping/${req.conversation_id}`}>
                    <strong>{req.message}</strong>
                  </Link>
                  <div className="muted" style={{ fontSize: "0.82rem" }}>
                    {new Date(req.created_at).toLocaleString()}
                  </div>
                </div>
                <span className="badge badge-demo">{req.status}</span>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
