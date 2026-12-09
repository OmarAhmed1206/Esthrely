"""Conversations, shopping requests, SSE events, and approval routes."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, Request, status
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from backend.auth import get_current_user, get_db
from backend.schemas import (
    ApproveOut,
    ConversationCreate,
    ConversationOut,
    ItemsOut,
    MessageOut,
    RejectOut,
    SelectOfferRequest,
    ShoppingRequestAccepted,
    ShoppingRequestCreate,
    ShoppingRequestListItem,
    ShoppingResultOut,
)
from backend.services import shopping as shopping_service
from database import repositories as repo
from database.models import User

router = APIRouter(tags=["shopping"])


@router.get("/conversations", response_model=ItemsOut[ConversationOut])
async def list_conversations(
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> ItemsOut[ConversationOut]:
    convs = await repo.list_conversations(session, current_user.id)
    return ItemsOut(items=[ConversationOut.model_validate(c) for c in convs])


@router.post(
    "/conversations",
    response_model=ConversationOut,
    status_code=status.HTTP_201_CREATED,
)
async def create_conversation(
    body: ConversationCreate,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> ConversationOut:
    title = (body.title or "New conversation").strip() or "New conversation"
    conv = await repo.create_conversation(session, current_user.id, title)
    await session.commit()
    return ConversationOut.model_validate(conv)


@router.get(
    "/conversations/{conversation_id}/messages",
    response_model=ItemsOut[MessageOut],
)
async def list_conversation_messages(
    conversation_id: UUID,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> ItemsOut[MessageOut]:
    msgs = await repo.list_messages(
        session, current_user.id, conversation_id, limit=100
    )
    return ItemsOut(items=[MessageOut.model_validate(m) for m in msgs])


@router.post(
    "/shopping-requests",
    response_model=ShoppingRequestAccepted,
    status_code=status.HTTP_202_ACCEPTED,
)
async def create_shopping_request(
    body: ShoppingRequestCreate,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> ShoppingRequestAccepted:
    accepted = await shopping_service.start_request(session, current_user.id, body)
    background_tasks.add_task(
        shopping_service.run_graph, accepted.request_id, current_user.id
    )
    return accepted


@router.get(
    "/shopping-requests",
    response_model=ItemsOut[ShoppingRequestListItem],
)
async def list_shopping_requests(
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> ItemsOut[ShoppingRequestListItem]:
    reqs = await repo.list_shopping_requests(session, current_user.id, limit=10)
    return ItemsOut(
        items=[
            ShoppingRequestListItem(
                request_id=r.id,
                conversation_id=r.conversation_id,
                message=r.message,
                status=r.status,
                approval_status=r.approval_status,
                created_at=r.created_at,
            )
            for r in reqs
        ]
    )


@router.get(
    "/shopping-requests/{request_id}",
    response_model=ShoppingResultOut,
)
async def get_shopping_request(
    request_id: UUID,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> ShoppingResultOut:
    req = await repo.get_shopping_request(session, current_user.id, request_id)
    if req is None:
        raise repo.NotFoundError("Shopping request not found")
    return shopping_service.build_result_view(req)


@router.get("/shopping-requests/{request_id}/events")
async def stream_shopping_request_events(
    request_id: UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> StreamingResponse:
    return await shopping_service.stream_events(
        request, session, current_user.id, request_id
    )


@router.post(
    "/shopping-requests/{request_id}/select-offer",
    response_model=ShoppingResultOut,
)
async def select_shopping_offer(
    request_id: UUID,
    body: SelectOfferRequest,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> ShoppingResultOut:
    return await shopping_service.select_offer(
        session,
        current_user.id,
        request_id,
        offer_id=body.offer_id,
        offer_ids=body.offer_ids,
    )


@router.post(
    "/shopping-requests/{request_id}/approve",
    response_model=ApproveOut,
)
async def approve_shopping_request(
    request_id: UUID,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> ApproveOut:
    return await shopping_service.approve_request(
        session, current_user.id, request_id
    )


@router.post(
    "/shopping-requests/{request_id}/reject",
    response_model=RejectOut,
)
async def reject_shopping_request(
    request_id: UUID,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> RejectOut:
    return await shopping_service.reject_request(
        session, current_user.id, request_id
    )
