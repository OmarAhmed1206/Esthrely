"""Memory and proposal routes."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from backend.auth import get_current_user, get_db
from backend.schemas import (
    ActiveMemoryOut,
    ItemsOut,
    MemoryProposalOut,
    MemoryUpdate,
)
from backend.services import memory as memory_service
from database.models import User

router = APIRouter(prefix="/memories", tags=["memories"])


@router.get("", response_model=ItemsOut[ActiveMemoryOut])
async def list_memories(
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> ItemsOut[ActiveMemoryOut]:
    items = await memory_service.list_active(session, current_user.id)
    return ItemsOut(items=items)


@router.get("/proposals", response_model=ItemsOut[MemoryProposalOut])
async def list_proposals(
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> ItemsOut[MemoryProposalOut]:
    items = await memory_service.list_proposals(session, current_user.id)
    return ItemsOut(items=items)


@router.post("/proposals/{proposal_id}/accept")
async def accept_proposal(
    proposal_id: UUID,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    return await memory_service.accept(session, current_user.id, proposal_id)


@router.post("/proposals/{proposal_id}/reject")
async def reject_proposal(
    proposal_id: UUID,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    return await memory_service.reject(session, current_user.id, proposal_id)


@router.patch("/{memory_id}", response_model=ActiveMemoryOut)
async def patch_memory(
    memory_id: UUID,
    body: MemoryUpdate,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> ActiveMemoryOut:
    try:
        return await memory_service.edit(session, current_user.id, memory_id, body)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc


@router.delete("/{memory_id}")
async def delete_memory(
    memory_id: UUID,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    return await memory_service.delete(session, current_user.id, memory_id)
