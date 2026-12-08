"""LangGraph agent end-to-end tests in mock AI mode."""

from __future__ import annotations

from backend.tests.conftest import register_user


async def test_remember_only_flow(client):
    headers = await register_user(client)
    await client.put(
        "/api/v1/budget",
        headers=headers,
        json={
            "budget_type": "one_time",
            "amount": "2300.00",
            "currency": "EGP",
            "period_start": None,
            "period_end": None,
        },
    )
    resp = await client.post(
        "/api/v1/shopping-requests",
        headers=headers,
        json={
            "conversation_id": None,
            "message": "Remember my shoe size is EU 43, only black, and I prefer Adidas.",
        },
    )
    assert resp.status_code == 202
    rid = resp.json()["request_id"]

    res = await client.get(f"/api/v1/shopping-requests/{rid}", headers=headers)
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "completed"
    assert data["approval_status"] == "not_needed"
    assert len(data["memory_proposals"]) >= 1
    assert data["candidate_offers"] == []


async def test_clarification_for_non_shoes(client):
    headers = await register_user(client)
    await client.put(
        "/api/v1/budget",
        headers=headers,
        json={
            "budget_type": "one_time",
            "amount": "2300.00",
            "currency": "EGP",
            "period_start": None,
            "period_end": None,
        },
    )
    resp = await client.post(
        "/api/v1/shopping-requests",
        headers=headers,
        json={"conversation_id": None, "message": "find me a laptop"},
    )
    assert resp.status_code == 202
    rid = resp.json()["request_id"]

    res = await client.get(f"/api/v1/shopping-requests/{rid}", headers=headers)
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "completed"
    assert data["clarification_question"] is not None
