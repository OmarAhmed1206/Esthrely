"""End-to-end demo story tests through the HTTP API with AI_MOCK_MODE=true.

Depends on Backend's `conftest.py` (`client`, `register_user`) and Database's
`dispose_engine` / seeded catalogue (P1.13).
"""

from __future__ import annotations

import asyncio
import json
from typing import Any

import pytest

from database.connection import dispose_engine

DEMO_REMEMBER_MSG = (
    "Remember that my shoe size is EU 43, I only want black shoes, "
    "and Adidas is my first choice if the price allows."
)
DEMO_SHOPPING_MSG = "Find running shoes for me under my budget."
WINNER_OFFER_ID = "00000000-0000-4000-8000-000000000103"
WHITE_OFFER_ID = "00000000-0000-4000-8000-000000000109"
TERMINAL_STATUSES = {
    "awaiting_approval",
    "infeasible",
    "completed",
    "failed",
    "approved",
    "rejected",
}


@pytest.fixture(autouse=True)
def enable_mock_ai(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AI_MOCK_MODE", "true")


def _auth_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def _wait_for_terminal(
    client: Any,
    token: str,
    request_id: str,
    timeout_s: float = 10.0,
) -> dict[str, Any]:
    deadline = asyncio.get_event_loop().time() + timeout_s
    while asyncio.get_event_loop().time() < deadline:
        resp = await client.get(
            f"/api/v1/shopping-requests/{request_id}",
            headers=_auth_headers(token),
        )
        assert resp.status_code == 200
        data = resp.json()
        if data["status"] in TERMINAL_STATUSES:
            return data
        await asyncio.sleep(0.1)
    raise TimeoutError(f"Request {request_id} did not reach terminal status within {timeout_s}s")


def _parse_sse(raw_text: str) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = []
    for block in raw_text.strip().split("\n\n"):
        if not block.strip() or block.startswith(":"):
            continue
        event_type = "message"
        data_line = ""
        for line in block.splitlines():
            if line.startswith("event:"):
                event_type = line.split(":", 1)[1].strip()
            elif line.startswith("data:"):
                data_line = line.split(":", 1)[1].strip()
        if data_line:
            events.append({"event": event_type, "data": json.loads(data_line)})
    return events


async def _setup_user_with_three_memories(
    client: Any,
    register_user: Any,
    email: str = "omar@example.com",
) -> str:
    reg = await register_user(email=email, display_name="Omar")
    token = reg["access_token"]

    budget_resp = await client.put(
        "/api/v1/budget",
        json={
            "budget_type": "one_time",
            "amount": "2300.00",
            "currency": "EGP",
            "period_start": None,
            "period_end": None,
        },
        headers=_auth_headers(token),
    )
    assert budget_resp.status_code == 200

    conv_a = await client.post(
        "/api/v1/conversations",
        json={"title": "Conversation A"},
        headers=_auth_headers(token),
    )
    assert conv_a.status_code == 201
    conv_a_id = conv_a.json()["id"]

    req_resp = await client.post(
        "/api/v1/shopping-requests",
        json={"conversation_id": conv_a_id, "message": DEMO_REMEMBER_MSG},
        headers=_auth_headers(token),
    )
    assert req_resp.status_code == 202
    result = await _wait_for_terminal(client, token, req_resp.json()["request_id"])
    assert result["status"] == "completed"
    assert len(result["memory_proposals"]) == 3

    for prop in result["memory_proposals"]:
        acc = await client.post(
            f"/api/v1/memories/proposals/{prop['id']}/accept",
            headers=_auth_headers(token),
        )
        assert acc.status_code == 200

    return token


@pytest.mark.asyncio
async def test_full_story(client: Any, register_user: Any) -> None:
    reg = await register_user(email="demo@example.com", display_name="Omar")
    token = reg["access_token"]

    # 1. Set budget 2300.00 EGP one-time
    budget_resp = await client.put(
        "/api/v1/budget",
        json={
            "budget_type": "one_time",
            "amount": "2300.00",
            "currency": "EGP",
            "period_start": None,
            "period_end": None,
        },
        headers=_auth_headers(token),
    )
    assert budget_resp.status_code == 200

    # 2. Conversation A: remember sentence -> 3 pending proposals, active memories still empty
    conv_a = await client.post(
        "/api/v1/conversations",
        json={"title": "Conversation A"},
        headers=_auth_headers(token),
    )
    assert conv_a.status_code == 201
    req_a = await client.post(
        "/api/v1/shopping-requests",
        json={"conversation_id": conv_a.json()["id"], "message": DEMO_REMEMBER_MSG},
        headers=_auth_headers(token),
    )
    assert req_a.status_code == 202
    res_a = await _wait_for_terminal(client, token, req_a.json()["request_id"])
    assert res_a["status"] == "completed"
    assert len(res_a["memory_proposals"]) == 3

    mem_before = await client.get("/api/v1/memories", headers=_auth_headers(token))
    assert mem_before.status_code == 200
    assert mem_before.json()["items"] == []

    # 3. Accept all 3 proposals -> 3 active memories with exact labels
    for prop in res_a["memory_proposals"]:
        acc = await client.post(
            f"/api/v1/memories/proposals/{prop['id']}/accept",
            headers=_auth_headers(token),
        )
        assert acc.status_code == 200

    mem_after = await client.get("/api/v1/memories", headers=_auth_headers(token))
    assert mem_after.status_code == 200
    labels = {m["label"] for m in mem_after.json()["items"]}
    assert labels == {"EU 43", "Black", "Adidas preferred"}

    # 4. New Conversation B: shopping request triggers replan and selects offer 0103
    conv_b = await client.post(
        "/api/v1/conversations",
        json={"title": "Conversation B"},
        headers=_auth_headers(token),
    )
    assert conv_b.status_code == 201
    req_b = await client.post(
        "/api/v1/shopping-requests",
        json={"conversation_id": conv_b.json()["id"], "message": DEMO_SHOPPING_MSG},
        headers=_auth_headers(token),
    )
    assert req_b.status_code == 202
    req_b_id = req_b.json()["request_id"]

    res_b = await _wait_for_terminal(client, token, req_b_id)
    assert res_b["status"] == "awaiting_approval"
    assert len(res_b["applied_memories"]) == 3
    assert len(res_b["replan_log"]) == 1
    assert "brand: Adidas" in res_b["replan_log"][0]["relaxed_preferences"]
    assert res_b["selected_offer"]["offer_id"] == WINNER_OFFER_ID
    assert res_b["grand_total"] == "2070.00"
    assert res_b["budget_remaining_before_order"] == "2300.00"
    assert res_b["projected_remaining_after_order"] == "230.00"
    assert res_b["ai_mode"] == "mock"

    # 5. SSE stream contains replanning attempt 1, search_alternatives, and ends with done
    sse_resp = await client.get(
        f"/api/v1/shopping-requests/{req_b_id}/events",
        headers=_auth_headers(token),
    )
    assert sse_resp.status_code == 200
    sse_events = _parse_sse(sse_resp.text)
    assert any(
        e["event"] == "progress"
        and e["data"]["status"] == "replanning"
        and e["data"]["replan_attempt"] == 1
        for e in sse_events
    )
    assert any(
        e["event"] == "progress" and e["data"]["node"] == "search_alternatives"
        for e in sse_events
    )
    assert sse_events[-1]["event"] == "done"

    # 6. Approve twice -> idempotent single order, budget remaining 230.00
    app1 = await client.post(
        f"/api/v1/shopping-requests/{req_b_id}/approve",
        headers=_auth_headers(token),
    )
    assert app1.status_code == 200
    assert app1.json()["total"] == "2070.00"
    assert app1.json()["budget_remaining"] == "230.00"

    app2 = await client.post(
        f"/api/v1/shopping-requests/{req_b_id}/approve",
        headers=_auth_headers(token),
    )
    assert app2.status_code == 200
    assert app2.json()["order_id"] == app1.json()["order_id"]

    orders = await client.get("/api/v1/orders", headers=_auth_headers(token))
    assert orders.status_code == 200
    assert len(orders.json()["items"]) == 1

    # 7. Persistence across engine disposal
    await dispose_engine()
    mem_persisted = await client.get("/api/v1/memories", headers=_auth_headers(token))
    assert mem_persisted.status_code == 200
    assert len(mem_persisted.json()["items"]) == 3


@pytest.mark.asyncio
async def test_override_current_message(client: Any, register_user: Any) -> None:
    token = await _setup_user_with_three_memories(client, register_user, email="override@example.com")

    req = await client.post(
        "/api/v1/shopping-requests",
        json={"conversation_id": None, "message": "Show me white running shoes"},
        headers=_auth_headers(token),
    )
    assert req.status_code == 202
    res = await _wait_for_terminal(client, token, req.json()["request_id"])
    assert res["status"] == "awaiting_approval"
    assert res["selected_offer"]["offer_id"] == WHITE_OFFER_ID
    assert res["grand_total"] == "1850.00"
    assert any(m["memory_key"] == "footwear.color" for m in res["ignored_memories"])


@pytest.mark.asyncio
async def test_rejected_memory_not_used(client: Any, register_user: Any) -> None:
    reg = await register_user(email="reject@example.com", display_name="User")
    token = reg["access_token"]

    await client.put(
        "/api/v1/budget",
        json={
            "budget_type": "one_time",
            "amount": "2300.00",
            "currency": "EGP",
            "period_start": None,
            "period_end": None,
        },
        headers=_auth_headers(token),
    )

    req_rem = await client.post(
        "/api/v1/shopping-requests",
        json={"conversation_id": None, "message": DEMO_REMEMBER_MSG},
        headers=_auth_headers(token),
    )
    res_rem = await _wait_for_terminal(client, token, req_rem.json()["request_id"])
    for prop in res_rem["memory_proposals"]:
        rej = await client.post(
            f"/api/v1/memories/proposals/{prop['id']}/reject",
            headers=_auth_headers(token),
        )
        assert rej.status_code == 200

    req_shop = await client.post(
        "/api/v1/shopping-requests",
        json={"conversation_id": None, "message": DEMO_SHOPPING_MSG},
        headers=_auth_headers(token),
    )
    res_shop = await _wait_for_terminal(client, token, req_shop.json()["request_id"])
    assert res_shop["applied_memories"] == []


@pytest.mark.asyncio
async def test_deleted_memory_not_used(client: Any, register_user: Any) -> None:
    token = await _setup_user_with_three_memories(client, register_user, email="delete@example.com")
    mems = (await client.get("/api/v1/memories", headers=_auth_headers(token))).json()["items"]
    color_mem = next(m for m in mems if m["memory_key"] == "footwear.color")

    del_resp = await client.delete(
        f"/api/v1/memories/{color_mem['id']}",
        headers=_auth_headers(token),
    )
    assert del_resp.status_code == 200

    req_shop = await client.post(
        "/api/v1/shopping-requests",
        json={"conversation_id": None, "message": DEMO_SHOPPING_MSG},
        headers=_auth_headers(token),
    )
    res_shop = await _wait_for_terminal(client, token, req_shop.json()["request_id"])
    assert all(m["memory_key"] != "footwear.color" for m in res_shop["applied_memories"])


@pytest.mark.asyncio
async def test_two_users_isolated(client: Any, register_user: Any) -> None:
    await _setup_user_with_three_memories(client, register_user, email="usera@example.com")

    reg_b = await register_user(email="userb@example.com", display_name="User B")
    token_b = reg_b["access_token"]
    await client.put(
        "/api/v1/budget",
        json={
            "budget_type": "one_time",
            "amount": "2300.00",
            "currency": "EGP",
            "period_start": None,
            "period_end": None,
        },
        headers=_auth_headers(token_b),
    )

    mems_b = await client.get("/api/v1/memories", headers=_auth_headers(token_b))
    assert mems_b.status_code == 200
    assert mems_b.json()["items"] == []

    req_b = await client.post(
        "/api/v1/shopping-requests",
        json={"conversation_id": None, "message": DEMO_SHOPPING_MSG},
        headers=_auth_headers(token_b),
    )
    res_b = await _wait_for_terminal(client, token, req_b.json()["request_id"])
    assert res_b["applied_memories"] == []
