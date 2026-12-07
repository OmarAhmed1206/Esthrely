import { formatMoney } from "../api";
import type { CandidateOffer } from "../types";

interface OfferCardProps {
  offer: CandidateOffer;
  selected: boolean;
}

export default function OfferCard({ offer, selected }: OfferCardProps) {
  const sizeLabel = offer.variant.size
    ? `${offer.variant.size_system ?? ""} ${offer.variant.size}`.trim()
    : null;
  const colorLabel = offer.variant.color ?? null;

  return (
    <article
      className={`card card-interactive form-stack${
        selected ? " offer-card-selected" : ""
      }`}
      data-selected={selected ? "true" : "false"}
    >
      <div
        style={{
          display: "flex",
          justifyContent: "space-between",
          alignItems: "flex-start",
          gap: "8px",
          flexWrap: "wrap",
        }}
      >
        <div>
          <strong style={{ fontSize: "1.02rem" }}>{offer.product_name}</strong>
          <div className="muted" style={{ fontSize: "0.85rem" }}>
            {offer.brand}
          </div>
        </div>
        <div className="row-actions">
          {selected && <span className="badge badge-success">Selected</span>}
          <span
            className={`badge ${
              offer.within_budget ? "badge-success" : "badge-danger"
            }`}
          >
            {offer.within_budget ? "Within budget" : "Over budget"}
          </span>
        </div>
      </div>

      <div className="row-actions">
        <span style={{ fontWeight: 600, fontSize: "0.92rem" }}>
          {offer.store_name}
        </span>
        {offer.is_simulated && (
          <span className="badge badge-demo">Simulated store</span>
        )}
      </div>

      <div
        className="metric-tile tabular"
        style={{
          display: "flex",
          flexDirection: "column",
          gap: "2px",
          fontSize: "0.9rem",
        }}
      >
        <div style={{ display: "flex", justifyContent: "space-between" }}>
          <span className="muted">Price</span>
          <span>{formatMoney(offer.price)}</span>
        </div>
        <div style={{ display: "flex", justifyContent: "space-between" }}>
          <span className="muted">Delivery</span>
          <span>{formatMoney(offer.delivery_fee)}</span>
        </div>
        <div
          style={{
            display: "flex",
            justifyContent: "space-between",
            paddingTop: "4px",
            marginTop: "2px",
            borderTop: "1px solid var(--glass-border)",
          }}
        >
          <strong>Total</strong>
          <strong>{formatMoney(offer.total)}</strong>
        </div>
      </div>

      <div className="muted" style={{ fontSize: "0.84rem" }}>
        {sizeLabel && <span>Size: {sizeLabel} · </span>}
        {colorLabel && <span>Colour: {colorLabel} · </span>}
        <span>Stock: {offer.stock_status}</span>
      </div>

      <div className="row-actions">
        <span className="badge">
          {offer.search_pass === 1
            ? "Preferred-brand search"
            : "Broadened search"}
        </span>
      </div>

      {offer.relevance_reason && (
        <p className="muted" style={{ margin: 0, fontSize: "0.85rem" }}>
          {offer.relevance_reason}
        </p>
      )}

      <div
        className="muted"
        style={{ fontSize: "0.78rem", wordBreak: "break-all" }}
      >
        {offer.product_url}
      </div>
    </article>
  );
}
