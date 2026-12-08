"""Authentication routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from backend.auth import get_db
from backend.schemas import AuthResponse, LoginRequest, RegisterRequest
from backend.services import account as account_service

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
async def register(
    body: RegisterRequest, session: AsyncSession = Depends(get_db)
) -> AuthResponse:
    return await account_service.register_user(
        session, body.display_name, body.email, body.password
    )


@router.post("/login", response_model=AuthResponse)
async def login(
    body: LoginRequest, session: AsyncSession = Depends(get_db)
) -> AuthResponse:
    return await account_service.login_user(session, body.email, body.password)
