import { useEffect, useState } from "react";
import { formatMoney, listOrders } from "../api";
import type { Order } from "../types";

export default function OrdersPage() {
  const [orders, setOrders] = useState<Order[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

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

  return (
    <div className="form-stack" style={{ gap: "18px" }}>
      <div>
        <h1 className="page-title">Order History</h1>
        <p className="muted" style={{ margin: "2px 0 0" }}>
          All orders below are simulated demo purchases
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
            No simulated orders yet.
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
              <span className="badge badge-demo">Simulated order</span>
            </div>

            <div className="muted" style={{ fontSize: "0.85rem" }}>
              {new Date(order.created_at).toLocaleString()}
            </div>

            <ul className="list-plain">
              {order.items.map((item, idx) => (
                <li key={idx} className="list-item-row">
                  <div>
                    <strong>
                      {item.brand} {item.product_name}
                    </strong>{" "}
                    <span className="muted">from {item.store_name}</span>
                    <div className="muted" style={{ fontSize: "0.85rem" }}>
                      Qty {item.quantity}
                      {item.variant.size
                        ? ` · ${item.variant.size_system ?? ""} ${item.variant.size}`
                        : ""}
                      {item.variant.color ? ` · ${item.variant.color}` : ""}
                    </div>
                  </div>
                  <strong className="tabular">{formatMoney(item.price)}</strong>
                </li>
              ))}
            </ul>

            <div className="grid-3 tabular">
              <div className="metric-tile">
                <div className="muted">Subtotal</div>
                <strong>{formatMoney(order.item_subtotal)}</strong>
              </div>
              <div className="metric-tile">
                <div className="muted">Delivery</div>
                <strong>{formatMoney(order.delivery_total)}</strong>
              </div>
              <div className="metric-tile">
                <div className="muted">Total</div>
                <strong style={{ color: "var(--accent)" }}>
                  {formatMoney(order.total)}
                </strong>
              </div>
            </div>
          </article>
        ))
      )}
    </div>
  );
}
