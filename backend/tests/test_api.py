"""API integration tests for auth, budget, memories, approvals, orders, and SSE."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

import jwt
import pytest

from backend.config import get_settings
from backend.tests.conftest import register_user
from database import repositories as repo
from database.connection import get_sessionmaker


async def test_health_and_auth_flow(client):
    h = await client.get("/health")
    assert h.status_code == 200
    assert h.json() == {"status": "ok", "ai_mode": "mock"}

    headers = await register_user(client, "omar@example.com")
    me = await client.get("/api/v1/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["email"] == "omar@example.com"

    dup = await client.post(
        "/api/v1/auth/register",
        json={"display_name": "Omar", "email": "OMAR@example.com", "password": "secret1234"},
    )
    assert dup.status_code == 409

    bad_login = await client.post(
        "/api/v1/auth/login",
        json={"email": "omar@example.com", "password": "wrong"},
    )
    assert bad_login.status_code == 401

    assert (await client.get("/api/v1/me")).status_code == 401
    assert (
        await client.get("/api/v1/me", headers={"Authorization": "Bearer bad"})
    ).status_code == 401

    settings = get_settings()
    expired = jwt.encode(
        {"sub": str(uuid4()), "exp": datetime.now(UTC) - timedelta(minutes=5)},
        settings.jwt_secret_key,
        algorithm=settings.jwt_algorithm,
    )
    assert (
        await client.get("/api/v1/me", headers={"Authorization": f"Bearer {expired}"})
    ).status_code == 401


async def test_budget_validation_and_conflicts(client):
    headers = await register_user(client)
    assert (await client.get("/api/v1/budget", headers=headers)).status_code == 404

    r_no_budget = await client.post(
        "/api/v1/shopping-requests",
        headers=headers,
        json={"conversation_id": None, "message": "Find running shoes"},
    )
    assert r_no_budget.status_code == 409

    r_monthly = await client.put(
        "/api/v1/budget",
        headers=headers,
        json={"budget_type": "monthly", "amount": "2300.00", "currency": "EGP", "period_start": None, "period_end": None},
    )
    assert r_monthly.status_code == 422

    r_dates = await client.put(
        "/api/v1/budget",
        headers=headers,
        json={"budget_type": "one_time", "amount": "2300.00", "currency": "EGP", "period_start": "2026-12-01", "period_end": None},
    )
    assert r_dates.status_code == 422

    ok = await client.put(
        "/api/v1/budget",
        headers=headers,
        json={"budget_type": "one_time", "amount": "2300.00", "currency": "EGP", "period_start": None, "period_end": None},
    )
    assert ok.status_code == 200
    assert ok.json()["remaining_amount"] == "2300.00"


async def test_memories_ownership_and_patch(client):
    h1 = await register_user(client, "u1@example.com")
    h2 = await register_user(client, "u2@example.com")

    me1 = (await client.get("/api/v1/me", headers=h1)).json()
    from uuid import UUID

    async with get_sessionmaker()() as s:
        props = await repo.create_memory_proposals(
            s,
            UUID(me1["id"]),
            None,
            [
                {
                    "memory_key": "footwear.size",
                    "category": "footwear",
                    "value": {"value": "43", "system": "EU"},
                    "constraint_type": "required",
                    "evidence_text": "size EU 43",
                    "reason": "Keep size",
                }
            ],
        )
        await s.commit()
        pid = str(props[0].id)

    assert (await client.post(f"/api/v1/memories/proposals/{pid}/accept", headers=h2)).status_code == 404

    acc = await client.post(f"/api/v1/memories/proposals/{pid}/accept", headers=h1)
    assert acc.status_code == 200
    mid = acc.json()["memory_id"]

    mems = (await client.get("/api/v1/memories", headers=h1)).json()["items"]
    assert len(mems) == 1
    assert mems[0]["label"] == "EU 43"

    patched = await client.patch(
        f"/api/v1/memories/{mid}",
        headers=h1,
        json={"value": {"value": "44", "system": "EU"}, "constraint_type": "required"},
    )
    assert patched.status_code == 200
    assert patched.json()["label"] == "EU 44"

    bad_patch = await client.patch(
        f"/api/v1/memories/{mid}",
        headers=h1,
        json={"value": {"value": "44", "system": "XX"}, "constraint_type": "required"},
    )
    assert bad_patch.status_code == 422

    assert (await client.delete(f"/api/v1/memories/{mid}", headers=h1)).status_code == 200


async def test_sse_last_event_id_validation(client):
    headers = await register_user(client)
    await client.put(
        "/api/v1/budget",
        headers=headers,
        json={"budget_type": "one_time", "amount": "2300.00", "currency": "EGP", "period_start": None, "period_end": None},
    )
    me = (await client.get("/api/v1/me", headers=headers)).json()
    from uuid import UUID

    async with get_sessionmaker()() as s:
        conv = await repo.create_conversation(s, UUID(me["id"]), "Shoes")
        req = await repo.create_shopping_request(s, UUID(me["id"]), conv.id, "Shoes")
        for i in range(1, 7):
            await repo.append_request_event(s, UUID(me["id"]), req.id, "n", "completed", f"m{i}")
        await repo.update_shopping_request(s, UUID(me["id"]), req.id, status="completed")
        await s.commit()
        rid = str(req.id)

    bad = await client.get(
        f"/api/v1/shopping-requests/{rid}/events",
        headers={**headers, "Last-Event-ID": "abc"},
    )
    assert bad.status_code == 400

    neg = await client.get(
        f"/api/v1/shopping-requests/{rid}/events",
        headers={**headers, "Last-Event-ID": "-1"},
    )
    assert neg.status_code == 400

    res = await client.get(
        f"/api/v1/shopping-requests/{rid}/events",
        headers={**headers, "Last-Event-ID": "4"},
    )
    assert res.status_code == 200
    body = res.text
    assert "id: 4\n" not in body
    assert "id: 5\n" in body
    assert "id: 6\n" in body
    assert "event: done\n" in body
