"""Pure unit tests for backend/services/optimizer.py (no database required)."""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID

from backend.services.optimizer import compute_totals, select_best_offer
from database.repositories import OfferRow

_NOW = datetime(2026, 12, 7, 9, 0, tzinfo=UTC)


def _offer(
    suffix: str,
    brand: str,
    store_suffix: str,
    store_name: str,
    price: str,
    delivery: str,
    *,
    size: str = "43",
    size_system: str = "EU",
    color: str = "black",
    stock: str = "in_stock",
    currency: str = "EGP",
    active: bool = True,
) -> OfferRow:
    return OfferRow(
        offer_id=UUID(f"00000000-0000-4000-8000-{suffix}"),
        product_id=UUID("00000000-0000-4000-8000-0000000000b1"),
        product_name="Shoe",
        brand=brand,
        category="footwear",
        product_type="running_shoe",
        store_id=UUID(f"00000000-0000-4000-8000-{store_suffix}"),
        store_name=store_name,
        is_simulated=True,
        price=Decimal(price),
        currency=currency,
        delivery_fee=Decimal(delivery),
        stock_status=stock,
        variant={"size": size, "size_system": size_system, "color": color},
        product_url="demo://store/shoe",
        checked_at=_NOW,
        offer_active=active,
        product_active=True,
        store_active=True,
    )


def test_pass1_adidas_infeasible():
    o101 = _offer("000000000101", "Adidas", "0000000000a1", "DemoMart", "2490.00", "60.00")
    o102 = _offer("000000000102", "Adidas", "0000000000a2", "SportZone", "2440.00", "80.00")
    res = select_best_offer(
        [o101, o102],
        {"size": "43", "size_system": "EU", "color": "black"},
        {},
        Decimal("2300.00"),
    )
    assert not res.is_feasible
    assert res.selected_offer_id == o102.offer_id
    assert res.totals.grand_total == Decimal("2520.00")
    assert res.shortfall == Decimal("220.00")


def test_all_brands_winner_and_rejections():
    o103 = _offer("000000000103", "Puma", "0000000000a2", "SportZone", "1990.00", "80.00")
    o106 = _offer("000000000106", "Puma", "0000000000a1", "DemoMart", "1850.00", "60.00", stock="out_of_stock")
    o107 = _offer("000000000107", "New Balance", "0000000000a1", "DemoMart", "1900.00", "60.00", stock="unknown")
    o108 = _offer("000000000108", "Puma", "0000000000a2", "SportZone", "1700.00", "80.00", size="42")
    o109 = _offer("000000000109", "Adidas", "0000000000a3", "RunnerHub", "1800.00", "50.00", color="white")
    o110 = _offer("000000000110", "Puma", "0000000000a3", "RunnerHub", "1990.00", "50.00", size="9", size_system="US")
    o111 = _offer("000000000111", "Puma", "0000000000a2", "SportZone", "1500.00", "80.00", active=False)
    usd = _offer("000000000112", "Puma", "0000000000a2", "SportZone", "50.00", "5.00", currency="USD")

    res = select_best_offer(
        [o103, o106, o107, o108, o109, o110, o111, usd],
        {"size": "43", "size_system": "EU", "color": "black"},
        {"brand": ["Nike"]},
        Decimal("2300.00"),
    )
    assert res.is_feasible
    assert res.selected_offer_id == o103.offer_id
    assert res.totals.grand_total == Decimal("2070.00")
    reasons = dict(res.rejected)
    assert reasons[o106.offer_id] == "out_of_stock"
    assert reasons[o107.offer_id] == "unknown_stock"
    assert reasons[o108.offer_id] == "variant_mismatch"
    assert reasons[o109.offer_id] == "variant_mismatch"
    assert reasons[o110.offer_id] == "variant_mismatch"
    assert reasons[o111.offer_id] == "inactive"
    assert reasons[usd.offer_id] == "currency"


def test_budget_boundary_and_compute_totals():
    o103 = _offer("000000000103", "Puma", "0000000000a2", "SportZone", "1990.00", "80.00")
    o102 = _offer("000000000102", "Adidas", "0000000000a2", "SportZone", "2440.00", "80.00")
    o105 = _offer("000000000105", "New Balance", "0000000000a3", "RunnerHub", "2025.00", "50.00")

    exact = select_best_offer([o103], {}, {}, Decimal("2070.00"))
    assert exact.is_feasible

    short = select_best_offer([o103], {}, {}, Decimal("2069.99"))
    assert not short.is_feasible
    assert short.shortfall == Decimal("0.01")

    t1 = compute_totals([(o103, 1), (o102, 1)])
    assert (t1.item_subtotal, t1.delivery_total, t1.grand_total) == (
        Decimal("4430.00"),
        Decimal("80.00"),
        Decimal("4510.00"),
    )

    t2 = compute_totals([(o103, 1), (o105, 1)])
    assert (t2.item_subtotal, t2.delivery_total, t2.grand_total) == (
        Decimal("4015.00"),
        Decimal("130.00"),
        Decimal("4145.00"),
    )

    t3 = compute_totals([(o103, 2)])
    assert (t3.item_subtotal, t3.delivery_total, t3.grand_total) == (
        Decimal("3980.00"),
        Decimal("80.00"),
        Decimal("4060.00"),
    )

    a = _offer("000000000191", "Puma", "0000000000a2", "S", "0.10", "0.00")
    b = _offer("000000000192", "Puma", "0000000000a2", "S", "0.20", "0.00")
    t4 = compute_totals([(a, 1), (b, 1)])
    assert t4.grand_total == Decimal("0.30")


def test_tie_break_and_no_valid_offers():
    a = _offer("000000000101", "Puma", "0000000000a2", "S", "1000.00", "50.00")
    b = _offer("000000000102", "Puma", "0000000000a2", "S", "1000.00", "50.00")
    res = select_best_offer(
        [a, b],
        {},
        {},
        Decimal("2000.00"),
        relevance={str(b.offer_id): 0.9, str(a.offer_id): 0.5},
    )
    assert res.selected_offer_id == b.offer_id

    empty = select_best_offer([], {}, {}, Decimal("2000.00"))
    assert empty.selected_offer_id is None
    assert empty.totals is None
    assert not empty.is_feasible
