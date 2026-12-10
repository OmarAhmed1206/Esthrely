"""Shopping request lifecycle, SSE streaming, and simulated checkout."""

from __future__ import annotations

import asyncio
import json
import logging
import re
from collections.abc import AsyncIterator
from decimal import Decimal
from typing import Any
from uuid import UUID

from fastapi import HTTPException, Request, status
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from backend.config import get_settings
from backend.schemas import (
    EMPTY_RESULT,
    ApproveOut,
    RejectOut,
    ShoppingRequestAccepted,
    ShoppingRequestCreate,
    ShoppingResultOut,
)
from database import repositories as repo
from database.connection import get_sessionmaker
from database.models import ShoppingRequest

logger = logging.getLogger(__name__)

_TERMINAL_STATUSES = {
    "awaiting_approval",
    "infeasible",
    "completed",
    "failed",
    "approved",
    "rejected",
}


_INTRO_TITLE_RE = re.compile(
    r"(?:\b(?:my\s+name\s+is|i\s+am|i'm)\b|اسمي|انا\s+[\u0621-\u064A]+|أنا\s+[\u0621-\u064A]+)",
    re.IGNORECASE,
)
_ADDRESS_TITLE_RE = re.compile(
    r"\b(?:address|pin|zip\s*code|apartment|door)\b|عنوان|العنوان|الرقم\s+السري|البين|شقة|باب",
    re.IGNORECASE,
)
_SETTINGS_TITLE_RE = re.compile(
    r"\b(?:dark\s+mode|light\s+mode|theme|cursor|larger\s+text|text\s+size|font\s+size|language)\b|الوضع\s+الليلي|الوضع\s+النهاري|الخط|الماوس|المؤشر|اللغة|الاعدادات|الإعدادات",
    re.IGNORECASE,
)


def _smart_conversation_title(message: str) -> str:
    cleaned = message.strip()
    low = cleaned.lower().rstrip("!.؟?، ")
    is_ar = any("\u0600" <= ch <= "\u06FF" for ch in cleaned)
    has_shop_verb = any(
        w in low
        for w in (
            "buy",
            "find",
            "search",
            "shop",
            "تشتري",
            "اشتري",
            "هات",
            "دور",
            "ابحث",
            "عايز",
            "عاوز",
            "محتاج",
        )
    )
    if _INTRO_TITLE_RE.search(cleaned) and not has_shop_verb:
        return "تعريف عن النفس" if is_ar else "Introduction"
    if _ADDRESS_TITLE_RE.search(cleaned) and not any(
        w in low for w in ("buy", "find", "search", "اشتري", "دور", "هات")
    ):
        return "تحديث العنوان" if is_ar else "Address Update"
    if _SETTINGS_TITLE_RE.search(cleaned) and not any(
        w in low for w in ("buy", "find", "search", "اشتري", "دور", "هات")
    ):
        return "تحديث الإعدادات" if is_ar else "Settings Update"
    greetings = {
        "hi",
        "hello",
        "hey",
        "yo",
        "hola",
        "salam",
        "good morning",
        "good evening",
        "اهلا",
        "أهلا",
        "أهلاً",
        "سلام",
        "السلام عليكم",
        "ازيك",
        "عامل ايه",
        "صباح الخير",
        "مساء الخير",
    }
    if not low or low in greetings or len(low) <= 3:
        return "محادثة تسوق جديدة" if is_ar else "New Shopping Chat"
    return cleaned[:60]


async def start_request(
    session: AsyncSession, user_id: UUID, body: ShoppingRequestCreate
) -> ShoppingRequestAccepted:
    settings = get_settings()
    allow_any = settings.allow_any_category or settings.catalog_provider in (
        "web",
        "serpapi",
        "rapidapi",
    )
    if not allow_any:
        budget = await repo.get_active_budget(session, user_id)
        if budget is None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Set a budget before shopping",
            )

    if body.conversation_id is None:
        conv = await repo.create_conversation(
            session, user_id, _smart_conversation_title(body.message)
        )
    else:
        conv = await repo.get_conversation(session, user_id, body.conversation_id)
        if conv is None:
            raise repo.NotFoundError("Conversation not found")

    await repo.add_message(session, user_id, conv.id, "user", body.message)
    req = await repo.create_shopping_request(session, user_id, conv.id, body.message)
    await session.commit()

    return ShoppingRequestAccepted(
        request_id=req.id,
        conversation_id=conv.id,
        status=req.status,
        events_url=f"/api/v1/shopping-requests/{req.id}/events",
    )


async def run_graph(request_id: UUID, user_id: UUID) -> None:
    from backend.agent import build_graph

    sessionmaker = get_sessionmaker()
    async with sessionmaker() as session:
        req = await repo.get_shopping_request(session, user_id, request_id)
        if req is None:
            return
        await repo.update_shopping_request(session, user_id, request_id, status="running")
        await session.commit()
        conversation_id = req.conversation_id
        message = req.message

    try:
        graph = build_graph()
        initial_state: dict[str, Any] = {
            "user_id": str(user_id),
            "request_id": str(request_id),
            "conversation_id": str(conversation_id),
            "message": message,
            "replan_count": 0,
            "replan_log": [],
            "relaxed_keys": [],
            "candidate_offers": [],
        }
        await graph.ainvoke(initial_state, config={"recursion_limit": 40})
    except Exception:
        logger.exception("Graph execution failed for request_id=%s", request_id)
        async with sessionmaker() as session:
            fail_result = dict(EMPTY_RESULT)
            fail_result["ai_mode"] = "mock" if get_settings().ai_mock_mode else "live"
            fail_result["error_message"] = (
                "The request could not be completed. Please try again."
            )
            await repo.update_shopping_request(
                session,
                user_id,
                request_id,
                status="failed",
                approval_status="not_needed",
                result=fail_result,
            )
            await session.commit()


def build_result_view(req: ShoppingRequest) -> ShoppingResultOut:
    merged = dict(EMPTY_RESULT)
    merged["ai_mode"] = "mock" if get_settings().ai_mock_mode else "live"
    if req.result:
        merged.update(req.result)
    merged["request_id"] = req.id
    merged["conversation_id"] = req.conversation_id
    merged["status"] = req.status
    merged["approval_status"] = req.approval_status
    merged["created_at"] = req.created_at
    return ShoppingResultOut.model_validate(merged)


async def select_offer(
    session: AsyncSession,
    user_id: UUID,
    request_id: UUID,
    offer_id: UUID | None = None,
    offer_ids: list[UUID] | None = None,
) -> ShoppingResultOut:
    req = await repo.get_shopping_request(session, user_id, request_id)
    if req is None:
        raise repo.NotFoundError("Shopping request not found")

    res = dict(EMPTY_RESULT)
    if req.result:
        res.update(req.result)

    offers = list(res.get("candidate_offers") or [])
    requested_ids = (
        [str(oid) for oid in offer_ids]
        if offer_ids is not None
        else ([str(offer_id)] if offer_id is not None else [])
    )
    # Preserve order and deduplicate
    seen: set[str] = set()
    unique_ids: list[str] = []
    for oid in requested_ids:
        if oid not in seen:
            seen.add(oid)
            unique_ids.append(oid)

    chosen_offers: list[dict[str, Any]] = []
    for oid in unique_ids:
        match = next((o for o in offers if str(o.get("offer_id")) == oid), None)
        if match is None:
            raise repo.NotFoundError("Offer not found in this request")
        chosen_offers.append(match)

    price = sum((Decimal(str(o.get("price", "0.00"))) for o in chosen_offers), Decimal("0.00"))
    delivery = sum(
        (Decimal(str(o.get("delivery_fee", "0.00"))) for o in chosen_offers),
        Decimal("0.00"),
    )
    total = price + delivery
    budget_limit_raw = res.get("budget_limit") or res.get("budget_remaining_before_order") or "0.00"
    budget_limit = Decimal(str(budget_limit_raw))
    rem_before = Decimal(str(res.get("budget_remaining_before_order") or budget_limit_raw))
    feasible = bool(chosen_offers) and total <= budget_limit

    res["selected_offers"] = [{"offer_id": oid} for oid in unique_ids]
    res["selected_offer"] = {"offer_id": unique_ids[0]} if unique_ids else None
    res["item_subtotal"] = f"{price:.2f}"
    res["delivery_total"] = f"{delivery:.2f}"
    res["grand_total"] = f"{total:.2f}"
    res["is_feasible"] = feasible
    if feasible:
        res["projected_remaining_after_order"] = f"{(rem_before - total):.2f}"
        res["shortfall"] = None
        new_status = "awaiting_approval"
        new_approval = "pending"
    elif not chosen_offers:
        res["projected_remaining_after_order"] = f"{rem_before:.2f}"
        res["shortfall"] = None
        new_status = "awaiting_approval"
        new_approval = "pending"
    else:
        res["projected_remaining_after_order"] = None
        res["shortfall"] = f"{(total - budget_limit):.2f}"
        new_status = "infeasible"
        new_approval = "not_needed"

    await repo.update_shopping_request(
        session,
        user_id,
        request_id,
        status=new_status,
        approval_status=new_approval,
        result=res,
    )
    await session.commit()
    refreshed = await repo.get_shopping_request(session, user_id, request_id)
    assert refreshed is not None
    return build_result_view(refreshed)


async def approve_request(
    session: AsyncSession, user_id: UUID, request_id: UUID
) -> ApproveOut:
    order = await repo.create_order_for_request(session, user_id, request_id)
    budget = await repo.get_active_budget(session, user_id)
    await session.commit()
    remaining = (
        Decimal(budget.amount) - Decimal(budget.spent_amount)
        if budget is not None
        else Decimal("0.00")
    )
    return ApproveOut(
        order_id=order.id,
        request_id=order.request_id,
        status=order.status,
        item_subtotal=Decimal(order.item_subtotal),
        delivery_total=Decimal(order.delivery_total),
        total=Decimal(order.total),
        currency=order.currency,
        budget_remaining=remaining,
    )


async def reject_request(
    session: AsyncSession, user_id: UUID, request_id: UUID
) -> RejectOut:
    req = await repo.reject_shopping_request(session, user_id, request_id)
    await session.commit()
    return RejectOut(request_id=req.id, status=req.status)


def _parse_last_event_id(raw: str | None) -> int:
    if raw is None or raw == "":
        return 0
    try:
        val = int(raw)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid Last-Event-ID header",
        ) from exc
    if val < 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Last-Event-ID must be a non-negative integer",
        )
    return val


async def stream_events(
    request: Request,
    session: AsyncSession,
    user_id: UUID,
    request_id: UUID,
) -> StreamingResponse:
    req = await repo.get_shopping_request(session, user_id, request_id)
    if req is None:
        raise repo.NotFoundError("Shopping request not found")

    cursor = _parse_last_event_id(request.headers.get("Last-Event-ID"))
    sessionmaker = get_sessionmaker()

    async def _event_generator() -> AsyncIterator[str]:
        nonlocal cursor
        elapsed_since_keepalive = 0.0
        while True:
            if await request.is_disconnected():
                break

            async with sessionmaker() as poll_session:
                events = await repo.list_request_events_after(
                    poll_session, user_id, request_id, cursor
                )
                current_req = await repo.get_shopping_request(
                    poll_session, user_id, request_id
                )

            for ev in events:
                cursor = ev.sequence_no
                payload = {
                    "request_id": str(ev.request_id),
                    "sequence_no": ev.sequence_no,
                    "node": ev.node,
                    "status": ev.status,
                    "message": ev.message,
                    "replan_attempt": ev.replan_attempt,
                    "created_at": ev.created_at.isoformat(),
                }
                yield (
                    f"id: {ev.sequence_no}\n"
                    f"event: progress\n"
                    f"data: {json.dumps(payload)}\n\n"
                )
                elapsed_since_keepalive = 0.0

            if current_req is not None and current_req.status in _TERMINAL_STATUSES:
                done_payload = {
                    "request_id": str(request_id),
                    "status": current_req.status,
                }
                yield f"event: done\ndata: {json.dumps(done_payload)}\n\n"
                break

            await asyncio.sleep(0.5)
            elapsed_since_keepalive += 0.5
            if elapsed_since_keepalive >= 15.0:
                yield ": keep-alive\n\n"
                elapsed_since_keepalive = 0.0

    return StreamingResponse(
        _event_generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
