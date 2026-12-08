"""Database schema, constraints, seed, and repository tests."""

from __future__ import annotations

import asyncio
from datetime import UTC, date, datetime
from decimal import Decimal
from uuid import UUID, uuid4

import pytest
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError

from database.connection import get_sessionmaker
from database.models import Budget, Offer, Order, ShoppingRequest, Store
from database.repositories import (
    BudgetBelowSpent,
    BudgetExceeded,
    EmailAlreadyExists,
    NotFoundError,
    OfferUnavailable,
    PriceChanged,
    RequestNotApprovable,
    add_budget_spend,
    add_message,
    append_request_event,
    create_conversation,
    create_order_for_request,
    create_shopping_request,
    create_user,
    get_active_budget,
    list_messages,
    list_orders,
    list_request_events_after,
    mark_stale_requests_failed,
    reject_shopping_request,
    search_offers,
    update_shopping_request,
    upsert_budget,
)
from database.seed import seed_all, verify


async def test_migration_creates_all_tables_and_money_columns(session):
    def _inspect(sync_conn):
        insp = inspect(sync_conn)
        tables = set(insp.get_table_names())
        expected = {
            "users",
            "user_profiles",
            "budgets",
            "stores",
            "products",
            "offers",
            "conversations",
            "messages",
            "user_memories",
            "memory_proposals",
            "shopping_requests",
            "request_events",
            "orders",
            "order_items",
        }
        assert expected.issubset(tables)
        for tbl, col_name in [
            ("budgets", "amount"),
            ("budgets", "spent_amount"),
            ("stores", "delivery_fee"),
            ("offers", "price"),
            ("orders", "item_subtotal"),
            ("orders", "delivery_total"),
            ("orders", "total"),
            ("order_items", "price"),
        ]:
            cols = {c["name"]: c for c in insp.get_columns(tbl)}
            col_type = cols[col_name]["type"]
            assert getattr(col_type, "precision", None) == 12
            assert getattr(col_type, "scale", None) == 2

    conn = await session.connection()
    await conn.run_sync(_inspect)


async def test_seed_idempotent_and_verify_clean(session):
    counts1 = await seed_all(session)
    counts2 = await seed_all(session)
    assert counts1 == {"stores": 3, "products": 3, "offers": 11}
    assert counts2 == counts1
    assert await verify(session) == []


async def test_constraint_rejections(session, make_user, make_conversation):
    user = await make_user()
    conv = await make_conversation(user)

    with pytest.raises(IntegrityError):
        session.add(Store(id=uuid4(), name="NegStore", delivery_fee=Decimal("-1.00")))
        await session.flush()
    await session.rollback()

    with pytest.raises(IntegrityError):
        session.add(
            ShoppingRequest(
                user_id=user.id,
                conversation_id=conv.id,
                message="x",
                replan_count=3,
            )
        )
        await session.flush()
    await session.rollback()

    b1 = Budget(user_id=user.id, amount=Decimal("100.00"))
    session.add(b1)
    await session.flush()
    with pytest.raises(IntegrityError):
        session.add(Budget(user_id=user.id, amount=Decimal("200.00")))
        await session.flush()
    await session.rollback()

    with pytest.raises(IntegrityError):
        session.add(
            Budget(
                user_id=user.id,
                amount=Decimal("100.00"),
                spent_amount=Decimal("150.00"),
            )
        )
        await session.flush()
    await session.rollback()

    with pytest.raises(IntegrityError):
        session.add(
            Budget(user_id=user.id, budget_type="monthly", amount=Decimal("100.00"))
        )
        await session.flush()
    await session.rollback()

    with pytest.raises(IntegrityError):
        session.add(
            Budget(
                user_id=user.id,
                amount=Decimal("100.00"),
                period_start=date(2026, 12, 1),
            )
        )
        await session.flush()
    await session.rollback()


async def test_search_offers_filters(session):
    adidas = await search_offers(
        session,
        "running_shoe",
        {"size": "43", "size_system": "EU", "color": "BLACK"},
        brand="Adidas",
    )
    assert [str(o.offer_id) for o in adidas] == [
        "00000000-0000-4000-8000-000000000102",
        "00000000-0000-4000-8000-000000000101",
    ]
    assert all(isinstance(o.price, Decimal) for o in adidas)

    all_brands = await search_offers(
        session,
        "running_shoe",
        {"size": "43", "size_system": "EU", "color": "black"},
    )
    assert len(all_brands) == 7
    assert "00000000-0000-4000-8000-000000000111" not in [
        str(o.offer_id) for o in all_brands
    ]

    size_42 = await search_offers(
        session,
        "running_shoe",
        {"size": "42", "size_system": "EU", "color": "black"},
    )
    assert [str(o.offer_id) for o in size_42] == [
        "00000000-0000-4000-8000-000000000108"
    ]

    no_puma = await search_offers(
        session,
        "running_shoe",
        {"size": "43", "size_system": "EU", "color": "black"},
        excluded_attributes={"brand": ["Puma"]},
    )
    assert all(o.brand != "Puma" for o in no_puma)


async def test_users_and_budgets(session, make_user):
    await make_user(email="Omar@Example.com")
    with pytest.raises(EmailAlreadyExists):
        await create_user(session, "omar@example.com", "pw", "Omar2")
    await session.rollback()

    user = await make_user(email="budget@example.com")
    b = await upsert_budget(
        session, user.id, "one_time", Decimal("2300.00"), "EGP", None, None
    )
    await add_budget_spend(session, user.id, Decimal("500.00"))
    await session.commit()

    with pytest.raises(BudgetBelowSpent):
        await upsert_budget(
            session, user.id, "one_time", Decimal("400.00"), "EGP", None, None
        )
    with pytest.raises(BudgetExceeded):
        await add_budget_spend(session, user.id, Decimal("1900.00"))

    b2 = await upsert_budget(
        session, user.id, "one_time", Decimal("2500.00"), "EGP", None, None
    )
    assert b2.spent_amount == Decimal("500.00")
    assert (await get_active_budget(session, user.id)).amount == Decimal("2500.00")


async def test_conversations_and_messages(session, make_user):
    u1 = await make_user()
    u2 = await make_user()
    conv = await create_conversation(session, u1.id, "Shoes")
    for i in range(15):
        await add_message(session, u1.id, conv.id, "user", f"msg-{i}")
    await session.commit()

    msgs = await list_messages(session, u1.id, conv.id, limit=10)
    assert [m.content for m in msgs] == [f"msg-{i}" for i in range(5, 15)]

    with pytest.raises(NotFoundError):
        await list_messages(session, u2.id, conv.id)


async def test_concurrent_append_request_event(session, make_user, make_conversation):
    user = await make_user()
    conv = await make_conversation(user)
    req = await create_shopping_request(session, user.id, conv.id, "Shoes")
    await session.commit()

    sessionmaker = get_sessionmaker()

    async def _append(i: int) -> None:
        async with sessionmaker() as s:
            await append_request_event(s, user.id, req.id, "node", "running", f"m{i}")
            await s.commit()

    await asyncio.gather(*[_append(i) for i in range(20)])
    events = await list_request_events_after(session, user.id, req.id, 0)
    assert [e.sequence_no for e in events] == list(range(1, 21))


async def test_mark_stale_requests_failed(session, make_user, make_conversation):
    user = await make_user()
    conv = await make_conversation(user)
    req = await create_shopping_request(session, user.id, conv.id, "Shoes")
    await update_shopping_request(session, user.id, req.id, status="running")
    await session.commit()

    count = await mark_stale_requests_failed(session)
    await session.commit()
    assert count == 1


async def test_orders_approval_and_conflicts(
    session, make_user, make_awaiting_request
):
    u1 = await make_user()
    u2 = await make_user()
    await upsert_budget(
        session, u1.id, "one_time", Decimal("2300.00"), "EGP", None, None
    )
    req = await make_awaiting_request(u1)
    await session.commit()

    order1 = await create_order_for_request(session, u1.id, req.id)
    await session.commit()
    order2 = await create_order_for_request(session, u1.id, req.id)
    assert order1.id == order2.id
    assert order1.total == Decimal("2070.00")
    assert len(order1.items) == 1
    assert (await get_active_budget(session, u1.id)).spent_amount == Decimal("2070.00")
    assert len(await list_orders(session, u1.id)) == 1

    with pytest.raises(NotFoundError):
        await create_order_for_request(session, u2.id, req.id)
    with pytest.raises(RequestNotApprovable):
        await reject_shopping_request(session, u1.id, req.id)

    # Price changed
    req_price = await make_awaiting_request(u1, grand_total=Decimal("1999.00"))
    with pytest.raises(PriceChanged):
        await create_order_for_request(session, u1.id, req_price.id)

    # Out of stock
    req_oos = await make_awaiting_request(
        u1,
        offer_id=UUID("00000000-0000-4000-8000-000000000106"),
        grand_total=Decimal("1910.00"),
    )
    with pytest.raises(OfferUnavailable):
        await create_order_for_request(session, u1.id, req_oos.id)

    # Budget exceeded
    req_over = await make_awaiting_request(u1)
    with pytest.raises(BudgetExceeded):
        await create_order_for_request(session, u1.id, req_over.id)
