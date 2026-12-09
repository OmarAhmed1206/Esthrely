"""Account, profile, and one-time budget use cases."""

from __future__ import annotations

from decimal import Decimal
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from backend.auth import create_access_token, hash_password, verify_password
from backend.schemas import (
    AddressPinResponse,
    AuthResponse,
    BudgetRead,
    BudgetWrite,
    ProfileIO,
    UserOut,
)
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


def _profile_to_io(profile) -> ProfileIO:
    if profile is None:
        return ProfileIO(preferred_language="en", payment_method="cash", has_address_pin=False)
    return ProfileIO(
        preferred_language=profile.preferred_language,  # type: ignore[arg-type]
        payment_method=getattr(profile, "payment_method", "cash") or "cash",  # type: ignore[arg-type]
        full_name=getattr(profile, "full_name", None),
        phone_number=getattr(profile, "phone_number", None),
        address_line=getattr(profile, "address_line", None),
        city=getattr(profile, "city", None),
        governorate=getattr(profile, "governorate", None),
        zip_code=getattr(profile, "zip_code", None),
        apartment_number=getattr(profile, "apartment_number", None),
        door_number=getattr(profile, "door_number", None),
        emergency_address=getattr(profile, "emergency_address", None),
        has_address_pin=bool(getattr(profile, "address_pin_hash", None)),
        delivery_notes=getattr(profile, "delivery_notes", None),
        auto_complete_on_approval=bool(getattr(profile, "auto_complete_on_approval", False)),
    )


async def get_user_profile(session: AsyncSession, user_id: UUID) -> ProfileIO:
    profile = await repo.get_profile(session, user_id)
    return _profile_to_io(profile)


_ADDRESS_FIELDS = (
    "address_line",
    "city",
    "governorate",
    "zip_code",
    "apartment_number",
    "door_number",
    "emergency_address",
)


def _norm_str(val: str | None) -> str:
    return (val or "").strip()


async def update_user_profile(
    session: AsyncSession, user_id: UUID, body: ProfileIO
) -> ProfileIO:
    existing = await repo.get_profile(session, user_id)
    fields = set(body.model_fields_set)

    address_changed = any(
        field in fields
        and _norm_str(getattr(body, field, None))
        != _norm_str(getattr(existing, field, None) if existing else None)
        for field in _ADDRESS_FIELDS
    )

    new_pin_hash: str | None = None
    entered_pin = (body.address_pin or "").strip()
    existing_pin_hash = getattr(existing, "address_pin_hash", None) if existing else None

    if address_changed:
        if existing_pin_hash:
            if not entered_pin:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Please enter your Address PIN to change your delivery address.",
                )
            if not verify_password(entered_pin, existing_pin_hash):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Incorrect Address PIN. Your delivery address was not changed.",
                )
        else:
            if len(entered_pin) < 4:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Please set an Address PIN (at least 4 digits/characters) to protect your delivery address.",
                )
            new_pin_hash = hash_password(entered_pin)
    elif entered_pin and not existing_pin_hash:
        if len(entered_pin) < 4:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Address PIN must be at least 4 digits/characters.",
            )
        new_pin_hash = hash_password(entered_pin)

    profile = await repo.upsert_profile(
        session,
        user_id,
        body.preferred_language,
        payment_method=body.payment_method,
        full_name=body.full_name,
        phone_number=body.phone_number,
        address_line=body.address_line,
        city=body.city,
        governorate=body.governorate,
        zip_code=body.zip_code,
        apartment_number=body.apartment_number,
        door_number=body.door_number,
        emergency_address=body.emergency_address,
        address_pin_hash=new_pin_hash,
        delivery_notes=body.delivery_notes,
        auto_complete_on_approval=body.auto_complete_on_approval,
        fields_to_update=fields,
    )
    await session.commit()
    return _profile_to_io(profile)


async def setup_or_verify_address_pin(
    session: AsyncSession,
    user_id: UUID,
    address_pin: str,
    confirm_pin: str | None = None,
) -> AddressPinResponse:
    pin = address_pin.strip()
    if len(pin) < 4:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Pass PIN must be at least 4 characters or digits.",
        )

    existing = await repo.get_profile(session, user_id)
    existing_pin_hash = getattr(existing, "address_pin_hash", None) if existing else None

    if existing_pin_hash:
        if not verify_password(pin, existing_pin_hash):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Incorrect Pass PIN. Please try again.",
            )
        return AddressPinResponse(unlocked=True, has_address_pin=True)

    if confirm_pin is not None and confirm_pin.strip() != pin:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Pass PINs do not match. Please re-enter carefully.",
        )

    pin_hash = hash_password(pin)
    await repo.upsert_profile(
        session,
        user_id,
        address_pin_hash=pin_hash,
        fields_to_update=set(),
    )
    await session.commit()
    return AddressPinResponse(unlocked=True, has_address_pin=True)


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
        reset_spent=True,
    )
    await session.commit()
    return _budget_to_read(budget)
