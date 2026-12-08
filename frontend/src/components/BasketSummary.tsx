import { Link } from "react-router-dom";
import { formatMoney } from "../api";
import type { ApproveResult, ShoppingResult } from "../types";

interface BasketSummaryProps {
  result: ShoppingResult;
  onApprove: () => void;
  onReject: () => void;
  busy: boolean;
  order?: ApproveResult;
}

export default function BasketSummary({
  result,
  onApprove,
  onReject,
  busy,
  order,
}: BasketSummaryProps) {
  const selectedOffer = result.selected_offer
    ? (result.candidate_offers ?? []).find(
        (o) => o.offer_id === result.selected_offer?.offer_id
      )
    : undefined;
  const memoryUsed = result.explanation?.memory_used ?? [];
  const relaxedPrefs = result.explanation?.relaxed_preferences ?? [];

  return (
    <section className="card form-stack" aria-label="Basket summary">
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
          Basket Summary
        </h2>
        {selectedOffer && (
          <span className="badge badge-demo">
            {selectedOffer.brand} {selectedOffer.product_name} ·{" "}
            {selectedOffer.store_name}
          </span>
        )}
      </div>

      {result.status === "infeasible" && (
        <div className="alert alert-error" role="status">
          <strong>No purchase can be approved within this budget.</strong>{" "}
          {result.shortfall && (
            <span className="tabular">
              Shortfall: {formatMoney(result.shortfall)}.
            </span>
          )}
        </div>
      )}

      <div className="grid-3 tabular">
        <div className="metric-tile">
          <div className="muted">Item subtotal</div>
          <strong>{formatMoney(result.item_subtotal)}</strong>
        </div>
        <div className="metric-tile">
          <div className="muted">Delivery</div>
          <strong>{formatMoney(result.delivery_total)}</strong>
        </div>
        <div className="metric-tile">
          <div className="muted">Grand total</div>
          <strong style={{ color: "var(--accent)" }}>
            {formatMoney(result.grand_total)}
          </strong>
        </div>
        <div className="metric-tile">
          <div className="muted">Budget limit</div>
          <strong>{formatMoney(result.budget_limit)}</strong>
        </div>
        <div className="metric-tile">
          <div className="muted">Projected remaining</div>
          <strong>{formatMoney(result.projected_remaining_after_order)}</strong>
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
              Memory used: {memoryUsed.join(", ")}
            </p>
          )}
          {relaxedPrefs.length > 0 && (
            <p className="muted" style={{ margin: 0, fontSize: "0.84rem" }}>
              Relaxed: {relaxedPrefs.join(", ")}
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
            Simulated purchase — no real payment
          </p>
          <div className="row-actions">
            <button
              type="button"
              className="btn btn-primary btn-pill"
              disabled={busy || Boolean(order)}
              onClick={onApprove}
            >
              {busy ? "Processing..." : "Approve"}
            </button>
            <button
              type="button"
              className="btn btn-secondary btn-pill"
              disabled={busy || Boolean(order)}
              onClick={onReject}
            >
              Reject
            </button>
          </div>
        </div>
      )}

      {result.status === "rejected" && (
        <div className="alert alert-warning" role="status">
          Basket rejected. No order was placed and no budget was spent.
        </div>
      )}

      {order && (
        <div className="alert alert-success form-stack tabular" role="status">
          <strong>Simulated order placed</strong>
          <div>Order ID: {order.order_id}</div>
          <div>Total: {formatMoney(order.total)}</div>
          <div>Budget remaining: {formatMoney(order.budget_remaining)}</div>
          <div>
            <Link to="/orders">View order history</Link>
          </div>
        </div>
      )}
    </section>
  );
}
