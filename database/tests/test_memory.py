"""Memory lifecycle, consent, ownership, and schema safety tests."""

from __future__ import annotations

import pytest
from sqlalchemy import inspect

from database.connection import dispose_engine, get_sessionmaker
from database.repositories import (
    NotFoundError,
    ProposalNotPending,
    accept_memory_proposal,
    create_memory_proposals,
    deactivate_memory,
    list_active_memories,
    list_pending_memory_proposals,
    mark_memories_used,
    reject_memory_proposal,
    update_memory,
)


async def test_memory_lifecycle_and_consent(session, make_user, make_conversation):
    u1 = await make_user()
    u2 = await make_user()
    conv = await make_conversation(u1)

    proposals = await create_memory_proposals(
        session,
        u1.id,
        conv.id,
        [
            {
                "memory_key": "footwear.size",
                "category": "footwear",
                "value": {"value": "43", "system": "EU"},
                "constraint_type": "required",
                "evidence_text": "my size is EU 43",
                "reason": "Keep size",
            },
            {
                "memory_key": "footwear.color",
                "category": "footwear",
                "value": {"value": "black"},
                "constraint_type": "required",
                "evidence_text": "only black",
                "reason": "Keep color",
            },
        ],
    )
    await session.commit()
    assert len(await list_pending_memory_proposals(session, u1.id)) == 2
    assert await list_active_memories(session, u1.id) == []

    # Accept first, reject second
    mem = await accept_memory_proposal(session, u1.id, proposals[0].id)
    await reject_memory_proposal(session, u1.id, proposals[1].id)
    await session.commit()

    assert mem.consented_at is not None
    active = await list_active_memories(session, u1.id)
    assert len(active) == 1
    assert active[0].memory_key == "footwear.size"

    with pytest.raises(ProposalNotPending):
        await accept_memory_proposal(session, u1.id, proposals[0].id)

    # Ownership
    with pytest.raises(NotFoundError):
        await update_memory(
            session, u2.id, mem.id, {"value": "44", "system": "EU"}, "required"
        )
    with pytest.raises(NotFoundError):
        await deactivate_memory(session, u2.id, mem.id)
    assert await list_active_memories(session, u2.id) == []

    # Update & mark used
    updated = await update_memory(
        session, u1.id, mem.id, {"value": "44", "system": "EU"}, "required"
    )
    assert updated.value == {"value": "44", "system": "EU"}
    assert await mark_memories_used(session, u1.id, [mem.id]) == 1
    await session.commit()

    # Persists across dispose_engine()
    await dispose_engine()
    async with get_sessionmaker()() as fresh:
        persisted = await list_active_memories(fresh, u1.id)
        assert len(persisted) == 1
        assert persisted[0].last_used_at is not None

    # Deactivate and re-propose same key
    await deactivate_memory(session, u1.id, mem.id)
    await session.commit()
    assert await list_active_memories(session, u1.id) == []

    p_new = await create_memory_proposals(
        session,
        u1.id,
        conv.id,
        [
            {
                "memory_key": "footwear.size",
                "category": "footwear",
                "value": {"value": "42", "system": "EU"},
                "constraint_type": "required",
                "evidence_text": "size 42",
                "reason": "New size",
            }
        ],
    )
    mem2 = await accept_memory_proposal(session, u1.id, p_new[0].id)
    assert mem2.value == {"value": "42", "system": "EU"}


async def test_no_sensitive_columns_in_schema(session):
    def _check(sync_conn):
        insp = inspect(sync_conn)
        for tbl in insp.get_table_names():
            for col in insp.get_columns(tbl):
                name = col["name"].lower()
                assert "card" not in name
                assert "cvv" not in name
                assert "payment" not in name
                if "password" in name:
                    assert tbl == "users" and name == "password_hash"

    conn = await session.connection()
    await conn.run_sync(_check)
