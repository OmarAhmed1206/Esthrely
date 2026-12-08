"""Deterministic, idempotent seed loader and verifier for ShopWise AI."""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import Any
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from database.connection import dispose_engine, get_sessionmaker
from database.models import Offer, Product, Store

SEEDS_DIR = Path(__file__).resolve().parent / "seeds"


def _load_json(filename: str) -> list[dict[str, Any]]:
    return json.loads((SEEDS_DIR / filename).read_text(encoding="utf-8"))


async def seed_all(session: AsyncSession) -> dict[str, int]:
    """Upsert stores, products, and offers from JSON files."""
    stores_data = _load_json("stores.json")
    for row in stores_data:
        stmt = (
            pg_insert(Store)
            .values(
                id=UUID(row["id"]),
                name=row["name"],
                delivery_fee=Decimal(row["delivery_fee"]),
                is_simulated=row["is_simulated"],
                is_active=row["is_active"],
            )
            .on_conflict_do_update(
                index_elements=["id"],
                set_={
                    "name": row["name"],
                    "delivery_fee": Decimal(row["delivery_fee"]),
                    "is_simulated": row["is_simulated"],
                    "is_active": row["is_active"],
                },
            )
        )
        await session.execute(stmt)

    products_data = _load_json("products.json")
    for row in products_data:
        stmt = (
            pg_insert(Product)
            .values(
                id=UUID(row["id"]),
                name=row["name"],
                brand=row["brand"],
                category=row["category"],
                product_type=row["product_type"],
                attributes=row["attributes"],
                is_active=row["is_active"],
            )
            .on_conflict_do_update(
                index_elements=["id"],
                set_={
                    "name": row["name"],
                    "brand": row["brand"],
                    "category": row["category"],
                    "product_type": row["product_type"],
                    "attributes": row["attributes"],
                    "is_active": row["is_active"],
                },
            )
        )
        await session.execute(stmt)

    offers_data = _load_json("offers.json")
    for row in offers_data:
        checked_at = datetime.fromisoformat(row["checked_at"])
        stmt = (
            pg_insert(Offer)
            .values(
                id=UUID(row["id"]),
                product_id=UUID(row["product_id"]),
                store_id=UUID(row["store_id"]),
                price=Decimal(row["price"]),
                currency=row["currency"],
                variant=row["variant"],
                stock_status=row["stock_status"],
                product_url=row["product_url"],
                checked_at=checked_at,
                is_active=row["is_active"],
            )
            .on_conflict_do_update(
                index_elements=["id"],
                set_={
                    "product_id": UUID(row["product_id"]),
                    "store_id": UUID(row["store_id"]),
                    "price": Decimal(row["price"]),
                    "currency": row["currency"],
                    "variant": row["variant"],
                    "stock_status": row["stock_status"],
                    "product_url": row["product_url"],
                    "checked_at": checked_at,
                    "is_active": row["is_active"],
                },
            )
        )
        await session.execute(stmt)

    await session.flush()
    return {
        "stores": len(stores_data),
        "products": len(products_data),
        "offers": len(offers_data),
    }


async def verify(session: AsyncSession) -> list[str]:
    """Verify database contents match P1.13 seed JSONs; return list of mismatches."""
    mismatches: list[str] = []
    stores_data = _load_json("stores.json")
    products_data = _load_json("products.json")
    offers_data = _load_json("offers.json")

    store_count = (await session.execute(select(func.count(Store.id)))).scalar_one()
    if store_count != len(stores_data):
        mismatches.append(f"Expected {len(stores_data)} stores, found {store_count}")

    product_count = (await session.execute(select(func.count(Product.id)))).scalar_one()
    if product_count != len(products_data):
        mismatches.append(f"Expected {len(products_data)} products, found {product_count}")

    offer_count = (await session.execute(select(func.count(Offer.id)))).scalar_one()
    if offer_count != len(offers_data):
        mismatches.append(f"Expected {len(offers_data)} offers, found {offer_count}")

    stores_by_id = {
        s.id: s for s in (await session.execute(select(Store))).scalars().all()
    }
    offers_by_id = {
        o.id: o for o in (await session.execute(select(Offer))).scalars().all()
    }

    for expected in offers_data:
        oid = UUID(expected["id"])
        offer = offers_by_id.get(oid)
        if offer is None:
            mismatches.append(f"Missing offer {oid}")
            continue
        if Decimal(offer.price) != Decimal(expected["price"]):
            mismatches.append(f"Offer {oid}: price {offer.price} != {expected['price']}")
        if offer.variant != expected["variant"]:
            mismatches.append(f"Offer {oid}: variant {offer.variant} != {expected['variant']}")
        if offer.stock_status != expected["stock_status"]:
            mismatches.append(f"Offer {oid}: stock_status {offer.stock_status} != {expected['stock_status']}")
        if offer.is_active != expected["is_active"]:
            mismatches.append(f"Offer {oid}: is_active {offer.is_active} != {expected['is_active']}")
        store = stores_by_id.get(offer.store_id)
        if store is None:
            mismatches.append(f"Offer {oid}: missing store {offer.store_id}")
        else:
            expected_store = next(s for s in stores_data if s["id"] == expected["store_id"])
            expected_total = Decimal(expected["price"]) + Decimal(expected_store["delivery_fee"])
            actual_total = Decimal(offer.price) + Decimal(store.delivery_fee)
            if actual_total != expected_total:
                mismatches.append(f"Offer {oid}: total {actual_total} != {expected_total}")

    return mismatches


async def _main(verify_only: bool) -> int:
    try:
        sessionmaker = get_sessionmaker()
        async with sessionmaker() as session:
            if verify_only:
                mismatches = await verify(session)
                if mismatches:
                    for m in mismatches:
                        print(f"MISMATCH: {m}", file=sys.stderr)
                    return 1
                print("Seed verification passed.")
                return 0
            counts = await seed_all(session)
            await session.commit()
            print(f"Seeded: {counts}")
            return 0
    finally:
        await dispose_engine()


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed or verify ShopWise AI database")
    parser.add_argument("--verify", action="store_true", help="Verify seed data")
    args = parser.parse_args()
    raise SystemExit(asyncio.run(_main(args.verify)))


if __name__ == "__main__":
    main()
