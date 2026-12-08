"""Account, profile, and budget routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from backend.auth import get_current_user, get_db
from backend.schemas import BudgetRead, BudgetWrite, ProfileIO, UserOut
from backend.services import account as account_service
from database.models import User

router = APIRouter(tags=["account"])


@router.get("/me", response_model=UserOut)
async def me(current_user: User = Depends(get_current_user)) -> UserOut:
    return UserOut.model_validate(current_user)


@router.get("/profile", response_model=ProfileIO)
async def get_profile(
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> ProfileIO:
    return await account_service.get_user_profile(session, current_user.id)


@router.put("/profile", response_model=ProfileIO)
async def put_profile(
    body: ProfileIO,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> ProfileIO:
    return await account_service.update_user_profile(
        session, current_user.id, body.preferred_language
    )


@router.get("/budget", response_model=BudgetRead)
async def get_budget(
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> BudgetRead:
    return await account_service.get_budget_view(session, current_user.id)


@router.put("/budget", response_model=BudgetRead)
async def put_budget(
    body: BudgetWrite,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> BudgetRead:
    return await account_service.upsert_budget_view(session, current_user.id, body)
