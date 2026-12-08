"""Simulated orders routes."""

from __future__ import annotations

from decimal import Decimal

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from backend.auth import get_current_user, get_db
from backend.schemas import ItemsOut, OrderItemOut, OrderOut
from database import repositories as repo
from database.models import User

router = APIRouter(prefix="/orders", tags=["orders"])


@router.get("", response_model=ItemsOut[OrderOut])
async def list_orders(
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> ItemsOut[OrderOut]:
    orders = await repo.list_orders(session, current_user.id)
    items = [
        OrderOut(
            order_id=o.id,
            request_id=o.request_id,
            status=o.status,
            item_subtotal=Decimal(o.item_subtotal),
            delivery_total=Decimal(o.delivery_total),
            total=Decimal(o.total),
            currency=o.currency,
            created_at=o.created_at,
            items=[
                OrderItemOut(
                    product_name=it.product_name,
                    brand=it.brand,
                    store_name=it.store_name,
                    variant=it.variant,
                    quantity=it.quantity,
                    price=Decimal(it.price),
                )
                for it in o.items
            ],
        )
        for o in orders
    ]
    return ItemsOut(items=items)
