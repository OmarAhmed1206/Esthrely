"""Shopping cart routes grouped by store."""

from __future__ import annotations

from collections import defaultdict
from decimal import Decimal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from backend.auth import get_current_user, get_db
from backend.schemas import (
    CartCheckoutOut,
    CartItemOut,
    CartOut,
    CartStoreGroupOut,
)
from database import repositories as repo
from database.models import CartItem, User

router = APIRouter(prefix="/cart", tags=["cart"])


def _build_cart_out(rows: list[CartItem]) -> CartOut:
    by_store: dict[str, list[CartItem]] = defaultdict(list)
    for row in rows:
        by_store[row.store_name].append(row)

    groups: list[CartStoreGroupOut] = []
    grand_total = Decimal("0.00")
    total_items = 0

    for store_name in sorted(by_store.keys(), key=lambda s: s.lower()):
        store_rows = by_store[store_name]
        item_subtotal = sum(
            (Decimal(r.price) * r.quantity for r in store_rows),
            Decimal("0.00"),
        )
        delivery_total = sum(
            (Decimal(r.delivery_fee) for r in store_rows),
            Decimal("0.00"),
        )
        store_total = item_subtotal + delivery_total
        grand_total += store_total
        total_items += sum(r.quantity for r in store_rows)

        groups.append(
            CartStoreGroupOut(
                store_name=store_name,
                items=[
                    CartItemOut(
                        id=r.id,
                        request_id=r.request_id,
                        order_id=r.order_id,
                        store_name=r.store_name,
                        product_name=r.product_name,
                        brand=r.brand,
                        variant=r.variant,
                        product_url=r.product_url,
                        price=Decimal(r.price),
                        delivery_fee=Decimal(r.delivery_fee),
                        currency=r.currency,
                        quantity=r.quantity,
                        created_at=r.created_at,
                    )
                    for r in store_rows
                ],
                item_subtotal=item_subtotal,
                delivery_total=delivery_total,
                store_total=store_total,
            )
        )

    return CartOut(
        groups=groups,
        total_items=total_items,
        grand_total=grand_total,
        currency="EGP",
    )


@router.get("", response_model=CartOut)
async def get_cart(
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> CartOut:
    rows = await repo.list_cart_items(session, current_user.id)
    return _build_cart_out(rows)


@router.delete("/items/{item_id}", response_model=CartOut)
async def remove_cart_item(
    item_id: UUID,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> CartOut:
    await repo.delete_cart_item(session, current_user.id, item_id)
    await session.commit()
    rows = await repo.list_cart_items(session, current_user.id)
    return _build_cart_out(rows)


async def _execute_cart_checkout(
    session: AsyncSession, current_user: User, item_id: UUID | None = None
) -> CartCheckoutOut:
    profile = await repo.get_profile(session, current_user.id)
    payment_method = getattr(profile, "payment_method", "cash") or "cash"
    if payment_method == "credit_card":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Credit card payment is a future feature. Please select Cash on Delivery in Settings to complete checkout.",
        )

    address = (getattr(profile, "address_line", None) or "").strip()
    phone = (getattr(profile, "phone_number", None) or "").strip()
    zip_code = (getattr(profile, "zip_code", None) or "").strip()
    if not address or not phone or not zip_code:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Please add your delivery address, phone number, and zip code in Settings before checking out.",
        )

    rows = await repo.checkout_cart_items(session, current_user.id, item_id=item_id)
    if not rows:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Your cart is empty." if item_id is None else "Cart item not found.",
        )
    await session.commit()

    cart_view = _build_cart_out(rows)
    apt = (getattr(profile, "apartment_number", None) or "").strip()
    door = (getattr(profile, "door_number", None) or "").strip()
    city = (getattr(profile, "city", None) or "").strip()
    gov = (getattr(profile, "governorate", None) or "").strip()
    emergency = (getattr(profile, "emergency_address", None) or "").strip()
    location_parts = [
        p
        for p in (
            address,
            f"Apt {apt}" if apt else "",
            f"Door {door}" if door else "",
            city,
            gov,
            zip_code,
        )
        if p
    ]
    delivery_summary = f"{', '.join(location_parts)} · {phone}"
    if emergency:
        delivery_summary += f" (Emergency/Neighbor: {emergency})"

    return CartCheckoutOut(
        checked_out_count=cart_view.total_items,
        payment_method="cash",
        grand_total=cart_view.grand_total,
        currency=cart_view.currency,
        delivery_summary=delivery_summary,
        groups=cart_view.groups,
    )


@router.post("/checkout", response_model=CartCheckoutOut)
async def checkout_cart(
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> CartCheckoutOut:
    return await _execute_cart_checkout(session, current_user)


@router.post("/items/{item_id}/checkout", response_model=CartCheckoutOut)
async def checkout_single_cart_item(
    item_id: UUID,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> CartCheckoutOut:
    return await _execute_cart_checkout(session, current_user, item_id=item_id)
