import { useEffect, useState } from "react";
import {
  formatMoney,
  formatVariantParts,
  isExternalHttpUrl,
  listOrders,
} from "../api";
import { formatLocalizedNumber, getSiteText, type PreferredLanguage } from "../i18n";
import type { Order } from "../types";

export default function OrdersPage({
  language = "en",
}: {
  language?: PreferredLanguage;
}) {
  const [orders, setOrders] = useState<Order[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    window.scrollTo(0, 0);
  }, []);

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError(null);
    listOrders()
      .then((items) => {
        if (active) setOrders(items);
      })
      .catch((err) => {
        if (active) {
          setError(err instanceof Error ? err.message : "Failed to load orders.");
        }
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  if (loading) {
    return <p className="muted">Loading orders...</p>;
  }

  const st = getSiteText(language);

  return (
    <div className="form-stack" style={{ gap: "18px" }}>
      <div>
        <h1 className="page-title">{st.ordersTitle}</h1>
        <p className="muted" style={{ margin: "2px 0 0" }}>
          {st.ordersSubtitle}
        </p>
      </div>

      {error && (
        <div className="alert alert-error" role="alert">
          {error}
        </div>
      )}

      {orders.length === 0 ? (
        <div className="card">
          <p className="muted" style={{ margin: 0 }}>
            {st.noOrdersYet}
          </p>
        </div>
      ) : (
        orders.map((order) => (
          <article key={order.order_id} className="card card-interactive form-stack">
            <div
              style={{
                display: "flex",
                justifyContent: "space-between",
                alignItems: "center",
                flexWrap: "wrap",
                gap: "8px",
              }}
            >
              <strong>Order {order.order_id}</strong>
              {order.items.some((it) => isExternalHttpUrl(it.product_url)) ? (
                <span className="badge badge-success">Live store order</span>
              ) : (
                <span className="badge badge-demo">Simulated order</span>
              )}
            </div>

            <div className="muted" style={{ fontSize: "0.85rem" }}>
              {new Date(order.created_at).toLocaleString()}
            </div>

            <ul className="list-plain">
              {order.items.map((item, idx) => {
                const variantParts = formatVariantParts(item.variant);
                const liveUrl = isExternalHttpUrl(item.product_url)
                  ? item.product_url.trim()
                  : null;
                return (
                  <li key={idx} className="list-item-row">
                    <div>
                      <strong>
                        {item.brand ? `${item.brand} ` : ""}
                        {item.product_name}
                      </strong>{" "}
                      <span className="muted">from {item.store_name}</span>
                      <div className="muted" style={{ fontSize: "0.85rem" }}>
                        Qty {formatLocalizedNumber(item.quantity, language)}
                        {variantParts.length > 0
                          ? ` · ${variantParts.map((p) => formatLocalizedNumber(p, language)).join(" · ")}`
                          : ""}
                      </div>
                      {liveUrl && (
                        <div style={{ marginTop: "4px", fontSize: "0.82rem" }}>
                          <a
                            href={liveUrl}
                            target="_blank"
                            rel="noopener noreferrer"
                            style={{ color: "var(--accent)", fontWeight: 600 }}
                          >
                            Open store link
                          </a>
                        </div>
                      )}
                    </div>
                    <strong className="tabular">
                      {formatMoney(item.price, language)}
                    </strong>
                  </li>
                );
              })}
            </ul>

            <div className="grid-3 tabular">
              <div className="metric-tile">
                <div className="muted">Subtotal</div>
                <strong>{formatMoney(order.item_subtotal, language)}</strong>
              </div>
              <div className="metric-tile">
                <div className="muted">Delivery</div>
                <strong>{formatMoney(order.delivery_total, language)}</strong>
              </div>
              <div className="metric-tile">
                <div className="muted">Total</div>
                <strong style={{ color: "var(--accent)" }}>
                  {formatMoney(order.total, language)}
                </strong>
              </div>
            </div>
          </article>
        ))
      )}
    </div>
  );
}
