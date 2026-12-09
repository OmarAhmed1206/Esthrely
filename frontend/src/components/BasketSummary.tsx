import { Link } from "react-router-dom";
import { formatMoney } from "../api";
import { getSiteText, getUiText, type PreferredLanguage } from "../i18n";
import type { ApproveResult, ShoppingResult } from "../types";

interface BasketSummaryProps {
  result: ShoppingResult;
  onApprove: () => void;
  onReject: () => void;
  onRemoveOffer?: (offerId: string) => void;
  busy: boolean;
  order?: ApproveResult;
  language?: PreferredLanguage;
}

export default function BasketSummary({
  result,
  onApprove,
  onReject,
  onRemoveOffer,
  busy,
  order,
  language = "en",
}: BasketSummaryProps) {
  const t = getUiText(language);
  const selectedIds = new Set(
    result.selected_offers && result.selected_offers.length > 0
      ? result.selected_offers.map((s) => s.offer_id)
      : result.selected_offer
        ? [result.selected_offer.offer_id]
        : []
  );
  const selectedOffers = (result.candidate_offers ?? []).filter((o) =>
    selectedIds.has(o.offer_id)
  );
  const selectedOffer = selectedOffers[0];
  const memoryUsed = result.explanation?.memory_used ?? [];
  const relaxedPrefs = result.explanation?.relaxed_preferences ?? [];

  return (
    <section
      className="card form-stack"
      aria-label="Basket summary"
      dir={language === "ar" ? "rtl" : undefined}
    >
      <div
        style={{
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          flexWrap: "wrap",
          gap: "8px",
        }}
      >
        <h2 className="section-title" style={{ fontSize: "1.15rem" }}>
          {t.basketSummary}
        </h2>
        {selectedOffers.length === 1 && selectedOffer && (
          <span className="badge badge-demo">
            {selectedOffer.brand} {selectedOffer.product_name} ·{" "}
            {selectedOffer.store_name}
          </span>
        )}
        {selectedOffers.length > 1 && (
          <span className="badge badge-demo">
            {selectedOffers.length} offers selected
          </span>
        )}
      </div>

      {selectedOffers.length > 0 && onRemoveOffer && !order && (
        <div className="row-actions" style={{ flexWrap: "wrap", gap: "6px" }}>
          {selectedOffers.map((so) => (
            <span
              key={so.offer_id}
              className="badge"
              style={{ display: "inline-flex", alignItems: "center", gap: "6px" }}
            >
              <span>
                {so.product_name} ({so.store_name})
              </span>
              <button
                type="button"
                aria-label={`Remove ${so.product_name}`}
                disabled={busy}
                onClick={() => onRemoveOffer(so.offer_id)}
                style={{
                  border: "none",
                  background: "transparent",
                  cursor: "pointer",
                  color: "inherit",
                  fontWeight: 700,
                  padding: "0 2px",
                }}
              >
                ×
              </button>
            </span>
          ))}
        </div>
      )}

      {result.status === "infeasible" && (
        <div className="alert alert-error" role="status">
          <strong>{t.noPurchaseApproved}</strong>{" "}
          {result.shortfall && (
            <span className="tabular">
              {t.shortfall}: {formatMoney(result.shortfall, language)}.
            </span>
          )}
        </div>
      )}

      <div className="grid-3 tabular">
        <div className="metric-tile">
          <div className="muted">{t.itemSubtotal}</div>
          <strong>{formatMoney(result.item_subtotal, language)}</strong>
        </div>
        <div className="metric-tile">
          <div className="muted">{t.delivery}</div>
          <strong>{formatMoney(result.delivery_total, language)}</strong>
        </div>
        <div className="metric-tile">
          <div className="muted">{t.grandTotal}</div>
          <strong style={{ color: "var(--accent)" }}>
            {formatMoney(result.grand_total, language)}
          </strong>
        </div>
        <div className="metric-tile">
          <div className="muted">{t.budgetLimit}</div>
          <strong>{formatMoney(result.budget_limit, language)}</strong>
        </div>
        <div className="metric-tile">
          <div className="muted">{t.projectedRemaining}</div>
          <strong>
            {formatMoney(result.projected_remaining_after_order, language)}
          </strong>
        </div>
      </div>

      {result.explanation && (
        <div className="metric-tile form-stack" style={{ gap: "6px" }}>
          <p style={{ margin: 0, fontWeight: 550 }}>
            {result.explanation.summary}
          </p>
          <p className="muted" style={{ margin: 0 }}>
            {result.explanation.selected_offer_reason}
          </p>
          {memoryUsed.length > 0 && (
            <p className="muted" style={{ margin: 0, fontSize: "0.84rem" }}>
              {t.memoryUsed}: {memoryUsed.join(", ")}
            </p>
          )}
          {relaxedPrefs.length > 0 && (
            <p className="muted" style={{ margin: 0, fontSize: "0.84rem" }}>
              {t.relaxed}: {relaxedPrefs.join(", ")}
            </p>
          )}
          {result.explanation.uncertainty && (
            <div className="alert alert-warning" role="note">
              {result.explanation.uncertainty}
            </div>
          )}
        </div>
      )}

      {result.status === "awaiting_approval" && (
        <div className="form-stack">
          <p className="muted" style={{ margin: 0, fontSize: "0.85rem" }}>
            {t.simulatedPurchaseNote}
          </p>
          <div className="row-actions">
            <button
              type="button"
              className="btn btn-primary btn-pill"
              disabled={busy || Boolean(order) || selectedOffers.length === 0}
              onClick={onApprove}
            >
              {busy ? t.processing : t.approve}
            </button>
            <button
              type="button"
              className="btn btn-secondary btn-pill"
              disabled={busy || Boolean(order)}
              onClick={onReject}
            >
              {t.reject}
            </button>
          </div>
        </div>
      )}

      {result.status === "rejected" && (
        <div className="alert alert-warning" role="status">
          {t.basketRejected}
        </div>
      )}

      {order && (
        <div className="alert alert-success form-stack tabular" role="status">
          <strong>{t.simulatedOrderPlaced}</strong>
          <div>
            {t.orderId}: {order.order_id}
          </div>
          <div>
            {t.total}: {formatMoney(order.total, language)}
          </div>
          <div>
            {t.budgetRemaining}: {formatMoney(order.budget_remaining, language)}
          </div>
          <div className="row-actions" style={{ gap: "12px" }}>
            <Link to="/cart">{getSiteText(language).viewCart}</Link>
            <Link to="/orders">{t.viewOrderHistory}</Link>
          </div>
        </div>
      )}
    </section>
  );
}
