"""Account, profile, and one-time budget use cases."""

from __future__ import annotations

from decimal import Decimal
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from backend.auth import create_access_token, hash_password, verify_password
from backend.schemas import AuthResponse, BudgetRead, BudgetWrite, ProfileIO, UserOut
from database import repositories as repo


async def register_user(
    session: AsyncSession, display_name: str, email: str, password: str
) -> AuthResponse:
    pw_hash = hash_password(password)
    user = await repo.create_user(session, email, pw_hash, display_name)
    await session.commit()
    token = create_access_token(user.id)
    return AuthResponse(access_token=token, user=UserOut.model_validate(user))


async def login_user(
    session: AsyncSession, email: str, password: str
) -> AuthResponse:
    user = await repo.get_user_by_email(session, email)
    if user is None or not user.is_active or not verify_password(password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )
    token = create_access_token(user.id)
    return AuthResponse(access_token=token, user=UserOut.model_validate(user))


async def get_user_profile(session: AsyncSession, user_id: UUID) -> ProfileIO:
    profile = await repo.get_profile(session, user_id)
    if profile is None:
        return ProfileIO(preferred_language="en")
    return ProfileIO(preferred_language=profile.preferred_language)  # type: ignore[arg-type]


async def update_user_profile(
    session: AsyncSession, user_id: UUID, preferred_language: str
) -> ProfileIO:
    profile = await repo.upsert_profile(session, user_id, preferred_language)
    await session.commit()
    return ProfileIO(preferred_language=profile.preferred_language)  # type: ignore[arg-type]


def _budget_to_read(budget) -> BudgetRead:
    amount = Decimal(budget.amount)
    spent = Decimal(budget.spent_amount)
    return BudgetRead(
        budget_type=budget.budget_type,
        amount=amount,
        spent_amount=spent,
        remaining_amount=amount - spent,
        currency=budget.currency,
        period_start=budget.period_start,
        period_end=budget.period_end,
    )


async def get_budget_view(session: AsyncSession, user_id: UUID) -> BudgetRead:
    budget = await repo.get_active_budget(session, user_id)
    if budget is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No active budget",
        )
    return _budget_to_read(budget)


async def upsert_budget_view(
    session: AsyncSession, user_id: UUID, body: BudgetWrite
) -> BudgetRead:
    budget = await repo.upsert_budget(
        session,
        user_id,
        body.budget_type,
        body.amount,
        body.currency,
        body.period_start,
        body.period_end,
    )
    await session.commit()
    return _budget_to_read(budget)
