import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  checkoutCart,
  checkoutCartItem,
  formatMoney,
  formatVariantParts,
  getCart,
  getProfile,
  isExternalHttpUrl,
  removeCartItem,
} from "../api";
import { formatLocalizedNumber, getSiteText, type PreferredLanguage } from "../i18n";
import type { Cart, CartCheckoutResult, Profile } from "../types";

interface CartPageProps {
  language?: PreferredLanguage;
  onCartChanged?: (count: number) => void;
}

export default function CartPage({
  language = "en",
  onCartChanged,
}: CartPageProps) {
  const [cart, setCart] = useState<Cart | null>(null);
  const [profile, setProfile] = useState<Profile | null>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [checkoutDone, setCheckoutDone] = useState<CartCheckoutResult | null>(
    null
  );

  useEffect(() => {
    window.scrollTo(0, 0);
  }, []);

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError(null);
    Promise.all([getCart(), getProfile().catch(() => null)])
      .then(([cartData, profileData]) => {
        if (!active) return;
        setCart(cartData);
        setProfile(profileData);
        onCartChanged?.(cartData.total_items);
      })
      .catch((err) => {
        if (!active) return;
        setError(err instanceof Error ? err.message : "Failed to load cart.");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [onCartChanged]);

  const handleRemove = async (itemId: string) => {
    setBusy(true);
    setError(null);
    try {
      const updated = await removeCartItem(itemId);
      setCart(updated);
      onCartChanged?.(updated.total_items);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Could not remove item from cart."
      );
    } finally {
      setBusy(false);
    }
  };

  const handleCheckout = async () => {
    setBusy(true);
    setError(null);
    try {
      const res = await checkoutCart();
      setCheckoutDone(res);
      const emptyCart: Cart = {
        groups: [],
        total_items: 0,
        grand_total: "0.00",
        currency: "EGP",
      };
      setCart(emptyCart);
      onCartChanged?.(0);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Checkout failed.");
    } finally {
      setBusy(false);
    }
  };

  const handleCheckoutItemFirst = async (itemId: string) => {
    setBusy(true);
    setError(null);
    try {
      const res = await checkoutCartItem(itemId);
      setCheckoutDone(res);
      const remaining = await getCart();
      setCart(remaining);
      onCartChanged?.(remaining.total_items);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Could not check out this item."
      );
    } finally {
      setBusy(false);
    }
  };

  if (loading) {
    return <p className="muted">Loading cart...</p>;
  }

  const st = getSiteText(language);
  const paymentMethod = profile?.payment_method ?? "cash";
  const hasDeliveryDetails = Boolean(
    profile?.address_line?.trim() &&
      profile?.phone_number?.trim() &&
      profile?.zip_code?.trim()
  );

  return (
    <div className="form-stack" style={{ gap: "18px" }}>
      <div
        style={{
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          flexWrap: "wrap",
          gap: "8px",
        }}
      >
        <div>
          <h1 className="page-title">{st.cartTitle}</h1>
          <p className="muted" style={{ margin: "2px 0 0" }}>
            {st.cartSubtitle}
          </p>
        </div>
        {cart && cart.total_items > 0 && (
          <span className="badge badge-demo tabular">
            {formatLocalizedNumber(cart.total_items, language)}{" "}
            {cart.total_items === 1 ? "item" : "items"} ·{" "}
            {formatLocalizedNumber(cart.groups.length, language)}{" "}
            {cart.groups.length === 1 ? "shop" : "shops"}
          </span>
        )}
      </div>

      {error && (
        <div className="alert alert-error" role="alert">
          {error}
        </div>
      )}

      {checkoutDone && (
        <section className="card alert alert-success form-stack" role="status">
          <strong>{st.purchaseCompleted}</strong>
          <div>
            {st.paymentMethod}:{" "}
            {checkoutDone.payment_method === "cash"
              ? st.cashOnDelivery
              : st.creditCardFuture}
          </div>
          <div>
            {st.deliveringTo}: {checkoutDone.delivery_summary}
          </div>
          <div className="tabular">
            Total: <strong>{formatMoney(checkoutDone.grand_total, language)}</strong>{" "}
            ({formatLocalizedNumber(checkoutDone.checked_out_count, language)} items)
          </div>
        </section>
      )}

      {!cart || cart.groups.length === 0 ? (
        <div className="card form-stack">
          <p className="muted" style={{ margin: 0 }}>
            {st.cartEmpty}
          </p>
          <div className="row-actions">
            <Link to="/" className="btn btn-primary btn-pill">
              {st.backToShopping}
            </Link>
          </div>
        </div>
      ) : (
        <>
          {cart.groups.map((group) => (
            <section
              key={group.store_name}
              className="card card-interactive form-stack"
              aria-label={`Store ${group.store_name}`}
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
                <div style={{ display: "flex", alignItems: "center", gap: "8px" }}>
                  <h2 className="section-title" style={{ margin: 0 }}>
                    {group.store_name}
                  </h2>
                  <span className="badge badge-demo tabular">
                    {formatLocalizedNumber(group.items.length, language)}{" "}
                    {group.items.length === 1 ? "item" : "items"}
                  </span>
                </div>
                <strong className="tabular" style={{ color: "var(--accent)" }}>
                  {formatMoney(group.store_total, language)}
                </strong>
              </div>

              <ul className="list-plain">
                {group.items.map((item) => {
                  const variantParts = formatVariantParts(item.variant);
                  const liveUrl = isExternalHttpUrl(item.product_url)
                    ? item.product_url.trim()
                    : null;
                  return (
                    <li key={item.id} className="list-item-row">
                      <div>
                        <strong>
                          {item.brand ? `${item.brand} ` : ""}
                          {item.product_name}
                        </strong>
                        <div className="muted" style={{ fontSize: "0.85rem" }}>
                          Qty {formatLocalizedNumber(item.quantity, language)}
                          {variantParts.length > 0
                            ? ` · ${variantParts
                                .map((p) => formatLocalizedNumber(p, language))
                                .join(" · ")}`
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
                      <div
                        style={{
                          display: "flex",
                          alignItems: "center",
                          gap: "8px",
                          flexWrap: "wrap",
                        }}
                      >
                        <strong className="tabular">
                          {formatMoney(item.price, language)}
                        </strong>
                        <button
                          type="button"
                          className="btn btn-primary btn-pill"
                          disabled={
                            busy ||
                            paymentMethod === "credit_card" ||
                            !hasDeliveryDetails
                          }
                          onClick={() => void handleCheckoutItemFirst(item.id)}
                          style={{ padding: "4px 10px", fontSize: "0.78rem" }}
                        >
                          {st.checkOutFirst}
                        </button>
                        <button
                          type="button"
                          className="btn btn-secondary btn-pill"
                          disabled={busy}
                          onClick={() => void handleRemove(item.id)}
                          style={{ padding: "4px 10px", fontSize: "0.8rem" }}
                        >
                          {st.remove}
                        </button>
                      </div>
                    </li>
                  );
                })}
              </ul>

              <div className="grid-3 tabular">
                <div className="metric-tile">
                  <div className="muted">Subtotal</div>
                  <strong>{formatMoney(group.item_subtotal, language)}</strong>
                </div>
                <div className="metric-tile">
                  <div className="muted">Delivery</div>
                  <strong>{formatMoney(group.delivery_total, language)}</strong>
                </div>
                <div className="metric-tile">
                  <div className="muted">{group.store_name} total</div>
                  <strong style={{ color: "var(--accent)" }}>
                    {formatMoney(group.store_total, language)}
                  </strong>
                </div>
              </div>
            </section>
          ))}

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
                Checkout Summary
              </h2>
              <Link to="/settings" className="btn btn-secondary btn-pill">
                Edit payment &amp; delivery in Settings
              </Link>
            </div>

            <div className="grid-3">
              <div className="metric-tile">
                <div className="muted">Payment method</div>
                <strong>
                  {paymentMethod === "cash"
                    ? "Cash on Delivery"
                    : "Credit Card (Future feature)"}
                </strong>
              </div>
              <div className="metric-tile">
                <div className="muted">Delivery details</div>
                {hasDeliveryDetails ? (
                  <span style={{ fontSize: "0.86rem" }}>
                    {[
                      profile?.full_name,
                      profile?.address_line,
                      profile?.apartment_number
                        ? `Apt ${profile.apartment_number}`
                        : null,
                      profile?.door_number ? `Door ${profile.door_number}` : null,
                      profile?.city,
                      profile?.governorate,
                      profile?.zip_code,
                    ]
                      .filter(Boolean)
                      .join(", ")}{" "}
                    · {profile?.phone_number}
                    {profile?.emergency_address
                      ? ` (Emergency/Neighbor: ${profile.emergency_address})`
                      : ""}
                  </span>
                ) : (
                  <span className="muted" style={{ fontSize: "0.85rem" }}>
                    Missing address, phone, or zip code
                  </span>
                )}
              </div>
              <div className="metric-tile tabular">
                <div className="muted">Cart grand total</div>
                <strong style={{ color: "var(--accent)", fontSize: "1.1rem" }}>
                  {formatMoney(cart.grand_total, language)}
                </strong>
              </div>
            </div>

            {paymentMethod === "credit_card" && (
              <div className="alert alert-warning" role="note">
                Credit Card checkout is a future feature. Switch to Cash on
                Delivery in Settings to complete your purchase.
              </div>
            )}

            {!hasDeliveryDetails && (
              <div className="alert alert-warning" role="note">
                Please add your location, phone number, and zip code in{" "}
                <Link to="/settings">Settings</Link> so Eshtrely can
                complete your purchase.
              </div>
            )}

            <div className="row-actions">
              <button
                type="button"
                className="btn btn-primary btn-pill"
                disabled={
                  busy || paymentMethod === "credit_card" || !hasDeliveryDetails
                }
                onClick={() => void handleCheckout()}
              >
                {busy ? st.completingPurchase : st.completePurchase}
              </button>
            </div>
          </section>
        </>
      )}
    </div>
  );
}
