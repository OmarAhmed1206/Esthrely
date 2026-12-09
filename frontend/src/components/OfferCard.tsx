import {
  extractHostname,
  formatMoney,
  formatVariantParts,
  isExternalHttpUrl,
} from "../api";
import { formatLocalizedNumber, getSiteText, getUiText, type PreferredLanguage } from "../i18n";
import type { CandidateOffer } from "../types";

interface OfferCardProps {
  offer: CandidateOffer;
  selected: boolean;
  onSelect?: (offerId: string) => void;
  selectBusy?: boolean;
  language?: PreferredLanguage;
}

export default function OfferCard({
  offer,
  selected,
  onSelect,
  selectBusy = false,
  language = "en",
}: OfferCardProps) {
  const t = getUiText(language);
  const st = getSiteText(language);
  const specsMap =
    offer.specifications && Object.keys(offer.specifications).length > 0
      ? offer.specifications
      : offer.variant;
  const variantParts = formatVariantParts(specsMap);
  const liveExternalUrl =
    !offer.is_simulated && isExternalHttpUrl(offer.product_url)
      ? offer.product_url.trim()
      : null;

  return (
    <article
      className={`card card-interactive form-stack${
        selected ? " offer-card-selected" : ""
      }`}
      data-selected={selected ? "true" : "false"}
      dir={language === "ar" ? "rtl" : undefined}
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
          {selected && <span className="badge badge-success">{t.selected}</span>}
          <span
            className={`badge ${
              offer.within_budget ? "badge-success" : "badge-danger"
            }`}
          >
            {offer.within_budget ? t.withinBudget : t.overBudget}
          </span>
        </div>
      </div>

      <div className="row-actions">
        <span style={{ fontWeight: 600, fontSize: "0.92rem" }}>
          {offer.store_name}
        </span>
        {offer.is_simulated ? (
          <span className="badge badge-demo">{t.simulatedStore}</span>
        ) : (
          <span className="badge badge-success">{t.liveStore}</span>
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
          <span className="muted">{t.price}</span>
          <span>{formatMoney(offer.price, language)}</span>
        </div>
        <div style={{ display: "flex", justifyContent: "space-between" }}>
          <span className="muted">{t.delivery}</span>
          <span>{formatMoney(offer.delivery_fee, language)}</span>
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
          <strong>{t.total}</strong>
          <strong>{formatMoney(offer.total, language)}</strong>
        </div>
      </div>

      <div className="muted" style={{ fontSize: "0.84rem" }}>
        {variantParts.length > 0 && (
          <div style={{ marginBottom: "4px" }}>
            <strong style={{ color: "var(--text)" }}>{st.specsLabel}: </strong>
            {variantParts
              .map((part) => formatLocalizedNumber(part, language))
              .join(" · ")}
          </div>
        )}
        <span>
          {t.stock}: {offer.stock_status}
        </span>
      </div>

      <div className="row-actions" style={{ flexWrap: "wrap", gap: "6px" }}>
        <span className="badge">
          {offer.search_pass === 1
            ? t.preferredBrandSearch
            : t.broadenedSearch}
        </span>
        {offer.search_query && (
          <span className="badge" title="Exact search query used">
            {st.searchLabel}: &ldquo;{offer.search_query}&rdquo;
          </span>
        )}
      </div>

      {offer.relevance_reason && (
        <p className="muted" style={{ margin: 0, fontSize: "0.85rem" }}>
          {offer.relevance_reason}
        </p>
      )}

      <div
        style={{
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          gap: "8px",
          flexWrap: "wrap",
          marginTop: "2px",
        }}
      >
        <div
          className="muted"
          style={{ fontSize: "0.78rem", wordBreak: "break-all" }}
        >
          {liveExternalUrl ? (
            <a
              href={liveExternalUrl}
              target="_blank"
              rel="noopener noreferrer"
              style={{ color: "var(--accent)", fontWeight: 600 }}
            >
              {t.officialSite(extractHostname(liveExternalUrl))}
            </a>
          ) : (
            offer.product_url
          )}
        </div>

        {onSelect && (
          <button
            type="button"
            className={`btn btn-pill ${selected ? "btn-primary" : "btn-secondary"}`}
            style={{ padding: "6px 14px", fontSize: "0.82rem" }}
            disabled={selectBusy}
            aria-pressed={selected}
            onClick={() => onSelect(offer.offer_id)}
          >
            {selected ? `${t.chosenCheck} (Uncheck)` : t.chooseOption}
          </button>
        )}
      </div>
    </article>
  );
}
