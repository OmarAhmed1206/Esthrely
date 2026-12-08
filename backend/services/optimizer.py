"""Pure deterministic Decimal optimizer for ShopWise AI."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from uuid import UUID

from database.repositories import OfferRow

CENT = Decimal("0.01")


def _q(val: Decimal) -> Decimal:
    return val.quantize(CENT, rounding=ROUND_HALF_UP)


@dataclass(frozen=True)
class Totals:
    item_subtotal: Decimal
    delivery_total: Decimal
    grand_total: Decimal


def compute_totals(lines: list[tuple[OfferRow, int]]) -> Totals:
    """Compute subtotal, once-per-store delivery total, and grand total."""
    item_subtotal = Decimal("0.00")
    store_fees: dict[UUID, Decimal] = {}
    for offer, qty in lines:
        item_subtotal += _q(Decimal(offer.price) * qty)
        if offer.store_id not in store_fees:
            store_fees[offer.store_id] = _q(Decimal(offer.delivery_fee))
    delivery_total = _q(sum(store_fees.values(), Decimal("0.00")))
    item_subtotal = _q(item_subtotal)
    grand_total = _q(item_subtotal + delivery_total)
    return Totals(
        item_subtotal=item_subtotal,
        delivery_total=delivery_total,
        grand_total=grand_total,
    )


@dataclass(frozen=True)
class OptimizerResult:
    is_feasible: bool
    selected_offer_id: UUID | None
    valid: list[tuple[OfferRow, Decimal]]
    rejected: list[tuple[UUID, str]]
    totals: Totals | None
    budget_limit: Decimal
    shortfall: Decimal | None


def select_best_offer(
    offers: list[OfferRow],
    required: dict[str, str],
    excluded: dict[str, list[str]],
    budget_limit: Decimal,
    relevance: dict[str, float] | None = None,
) -> OptimizerResult:
    """Filter offers by hard constraints, compute delivery-inclusive totals, and pick cheapest."""
    rel = relevance or {}
    budget_limit = _q(Decimal(budget_limit))
    req_norm = {
        k: str(v).strip().lower()
        for k, v in required.items()
        if v is not None and str(v).strip() != ""
    }
    valid_rows: list[tuple[OfferRow, Decimal]] = []
    rejected: list[tuple[UUID, str]] = []

    for offer in offers:
        if not (offer.offer_active and offer.product_active and offer.store_active):
            rejected.append((offer.offer_id, "inactive"))
            continue
        if offer.currency != "EGP":
            rejected.append((offer.offer_id, "currency"))
            continue
        if offer.stock_status == "out_of_stock":
            rejected.append((offer.offer_id, "out_of_stock"))
            continue
        if offer.stock_status != "in_stock":
            rejected.append((offer.offer_id, "unknown_stock"))
            continue

        merged = {**(offer.variant or {}), "brand": offer.brand}
        if offer.is_simulated:
            variant_ok = True
            for key, expected in req_norm.items():
                if key not in merged or str(merged[key]).strip().lower() != expected:
                    variant_ok = False
                    break
            if not variant_ok:
                rejected.append((offer.offer_id, "variant_mismatch"))
                continue

        is_excluded = False
        for key, bad_vals in excluded.items():
            if key in merged:
                val_norm = str(merged[key]).strip().lower()
                if any(val_norm == str(b).strip().lower() for b in bad_vals):
                    is_excluded = True
                    break
        if is_excluded:
            rejected.append((offer.offer_id, "excluded"))
            continue

        totals = compute_totals([(offer, 1)])
        valid_rows.append((offer, totals.grand_total))

    valid_rows.sort(
        key=lambda item: (
            item[1],
            -(rel.get(str(item[0].offer_id), 0.0)),
            str(item[0].offer_id),
        )
    )

    if not valid_rows:
        return OptimizerResult(
            is_feasible=False,
            selected_offer_id=None,
            valid=[],
            rejected=rejected,
            totals=None,
            budget_limit=budget_limit,
            shortfall=None,
        )

    best_offer, best_total = valid_rows[0]
    best_totals = compute_totals([(best_offer, 1)])
    is_feasible = best_total <= budget_limit
    shortfall = None if is_feasible else _q(best_total - budget_limit)

    return OptimizerResult(
        is_feasible=is_feasible,
        selected_offer_id=best_offer.offer_id,
        valid=valid_rows,
        rejected=rejected,
        totals=best_totals,
        budget_limit=budget_limit,
        shortfall=shortfall,
    )
