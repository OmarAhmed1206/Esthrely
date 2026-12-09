"""Repository functions for ShopWise AI — the only layer that touches PostgreSQL."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from database.models import (
    Budget,
    CartItem,
    Conversation,
    MemoryProposal,
    Message,
    Offer,
    Order,
    OrderItem,
    Product,
    RequestEvent,
    ShoppingRequest,
    Store,
    User,
    UserMemory,
    UserProfile,
)


class RepositoryError(Exception):
    """Base repository exception."""


class NotFoundError(RepositoryError):
    """Raised when a record does not exist or is not owned by the user."""


class ConflictError(RepositoryError):
    """Raised on business-rule or state-transition conflicts."""


class EmailAlreadyExists(ConflictError):
    """Raised when registering with an existing email."""


class ProposalNotPending(ConflictError):
    """Raised when accepting/rejecting a non-pending memory proposal."""


class RequestNotApprovable(ConflictError):
    """Raised when approving/rejecting a request in the wrong state."""


class OfferUnavailable(ConflictError):
    """Raised when the selected offer is inactive or not in stock."""


class PriceChanged(ConflictError):
    """Raised when the live offer/delivery total differs from the quoted total."""


class BudgetExceeded(ConflictError):
    """Raised when spending exceeds the active budget."""


class BudgetBelowSpent(ConflictError):
    """Raised when updating a budget amount below already-spent amount."""


@dataclass(frozen=True)
class OfferRow:
    """Flattened catalogue offer row returned by search_offers and get_offer."""

    offer_id: UUID
    product_id: UUID
    product_name: str
    brand: str
    category: str
    product_type: str
    store_id: UUID
    store_name: str
    is_simulated: bool
    price: Decimal
    currency: str
    delivery_fee: Decimal
    stock_status: str
    variant: dict[str, Any]
    product_url: str
    checked_at: datetime
    offer_active: bool
    product_active: bool
    store_active: bool
    search_query: str | None = None


_ALLOWED_MEMORY_KEYS = {"footwear.size", "footwear.color", "footwear.preferred_brand"}
_ALLOWED_SIZE_SYSTEMS = {"EU", "US", "UK"}
_ALLOWED_COLORS = {"black", "white"}
_ALLOWED_BRANDS = {"Adidas", "Puma", "New Balance"}
_ALLOWED_REQUEST_UPDATE_FIELDS = {
    "status",
    "approval_status",
    "result",
    "applied_memory_ids",
    "replan_count",
}


def _validate_memory_allowlist(
    memory_key: str, category: str, value: dict[str, Any]
) -> None:
    if category != "footwear" or memory_key not in _ALLOWED_MEMORY_KEYS:
        raise ConflictError("Unsupported memory category or key")
    if not isinstance(value, dict):
        raise ConflictError("Memory value must be a JSON object")
    if memory_key == "footwear.size":
        if set(value.keys()) != {"value", "system"}:
            raise ConflictError("Invalid size memory shape")
        val = value.get("value")
        sys_val = value.get("system")
        if not isinstance(val, str) or not re.fullmatch(r"[0-9]{1,3}", val):
            raise ConflictError("Invalid size value")
        if sys_val not in _ALLOWED_SIZE_SYSTEMS:
            raise ConflictError("Invalid size system")
    elif memory_key == "footwear.color":
        if set(value.keys()) != {"value"} or value.get("value") not in _ALLOWED_COLORS:
            raise ConflictError("Invalid color memory value")
    elif memory_key == "footwear.preferred_brand":
        if set(value.keys()) != {"value"} or value.get("value") not in _ALLOWED_BRANDS:
            raise ConflictError("Invalid preferred brand memory value")


def _to_offer_row(
    offer: Offer, product: Product, store: Store, *, merged_variant: dict[str, Any] | None = None
) -> OfferRow:
    return OfferRow(
        offer_id=offer.id,
        product_id=product.id,
        product_name=product.name,
        brand=product.brand,
        category=product.category,
        product_type=product.product_type,
        store_id=store.id,
        store_name=store.name,
        is_simulated=store.is_simulated,
        price=Decimal(offer.price),
        currency=offer.currency,
        delivery_fee=Decimal(store.delivery_fee),
        stock_status=offer.stock_status,
        variant=merged_variant if merged_variant is not None else dict(offer.variant or {}),
        product_url=offer.product_url,
        checked_at=offer.checked_at,
        offer_active=offer.is_active,
        product_active=product.is_active,
        store_active=store.is_active,
    )


# ---------------------------------------------------------------------------
# Users, profile, budget
# ---------------------------------------------------------------------------


async def create_user(
    session: AsyncSession, email: str, password_hash: str, display_name: str
) -> User:
    normalized = email.strip().lower()
    user = User(email=normalized, password_hash=password_hash, display_name=display_name)
    session.add(user)
    try:
        await session.flush()
    except IntegrityError as exc:
        raise EmailAlreadyExists("Email already registered") from exc
    profile = UserProfile(user_id=user.id, preferred_language="en")
    session.add(profile)
    await session.flush()
    return user


async def get_user_by_email(session: AsyncSession, email: str) -> User | None:
    normalized = email.strip().lower()
    res = await session.execute(select(User).where(User.email == normalized))
    return res.scalar_one_or_none()


async def get_user_by_id(session: AsyncSession, user_id: UUID) -> User | None:
    res = await session.execute(select(User).where(User.id == user_id))
    return res.scalar_one_or_none()


async def get_profile(session: AsyncSession, user_id: UUID) -> UserProfile | None:
    res = await session.execute(
        select(UserProfile).where(UserProfile.user_id == user_id)
    )
    return res.scalar_one_or_none()


async def upsert_profile(
    session: AsyncSession,
    user_id: UUID,
    preferred_language: str | None = None,
    *,
    payment_method: str | None = None,
    full_name: str | None = None,
    phone_number: str | None = None,
    address_line: str | None = None,
    city: str | None = None,
    governorate: str | None = None,
    zip_code: str | None = None,
    apartment_number: str | None = None,
    door_number: str | None = None,
    emergency_address: str | None = None,
    address_pin_hash: str | None = None,
    delivery_notes: str | None = None,
    auto_complete_on_approval: bool | None = None,
    fields_to_update: set[str] | None = None,
) -> UserProfile:
    profile = await get_profile(session, user_id)
    if profile is None:
        profile = UserProfile(
            user_id=user_id,
            preferred_language=preferred_language or "en",
            payment_method=payment_method or "cash",
            full_name=full_name,
            phone_number=phone_number,
            address_line=address_line,
            city=city,
            governorate=governorate,
            zip_code=zip_code,
            apartment_number=apartment_number,
            door_number=door_number,
            emergency_address=emergency_address,
            address_pin_hash=address_pin_hash,
            delivery_notes=delivery_notes,
            auto_complete_on_approval=bool(auto_complete_on_approval),
        )
        session.add(profile)
    else:
        allowed = fields_to_update
        if preferred_language is not None and (allowed is None or "preferred_language" in allowed):
            profile.preferred_language = preferred_language
        if payment_method is not None and (allowed is None or "payment_method" in allowed):
            profile.payment_method = payment_method
        if allowed is None or "full_name" in allowed:
            if full_name is not None or (allowed is not None and "full_name" in allowed):
                profile.full_name = full_name
        if allowed is None or "phone_number" in allowed:
            if phone_number is not None or (allowed is not None and "phone_number" in allowed):
                profile.phone_number = phone_number
        if allowed is None or "address_line" in allowed:
            if address_line is not None or (allowed is not None and "address_line" in allowed):
                profile.address_line = address_line
        if allowed is None or "city" in allowed:
            if city is not None or (allowed is not None and "city" in allowed):
                profile.city = city
        if allowed is None or "governorate" in allowed:
            if governorate is not None or (allowed is not None and "governorate" in allowed):
                profile.governorate = governorate
        if allowed is None or "zip_code" in allowed:
            if zip_code is not None or (allowed is not None and "zip_code" in allowed):
                profile.zip_code = zip_code
        if allowed is None or "apartment_number" in allowed:
            if apartment_number is not None or (allowed is not None and "apartment_number" in allowed):
                profile.apartment_number = apartment_number
        if allowed is None or "door_number" in allowed:
            if door_number is not None or (allowed is not None and "door_number" in allowed):
                profile.door_number = door_number
        if allowed is None or "emergency_address" in allowed:
            if emergency_address is not None or (allowed is not None and "emergency_address" in allowed):
                profile.emergency_address = emergency_address
        if address_pin_hash is not None:
            profile.address_pin_hash = address_pin_hash
        if allowed is None or "delivery_notes" in allowed:
            if delivery_notes is not None or (allowed is not None and "delivery_notes" in allowed):
                profile.delivery_notes = delivery_notes
        if auto_complete_on_approval is not None and (
            allowed is None or "auto_complete_on_approval" in allowed
        ):
            profile.auto_complete_on_approval = auto_complete_on_approval
    await session.flush()
    return profile


async def get_active_budget(session: AsyncSession, user_id: UUID) -> Budget | None:
    res = await session.execute(
        select(Budget).where(Budget.user_id == user_id, Budget.is_active.is_(True))
    )
    return res.scalar_one_or_none()


async def upsert_budget(
    session: AsyncSession,
    user_id: UUID,
    budget_type: str,
    amount: Decimal,
    currency: str,
    period_start: date | None,
    period_end: date | None,
    *,
    reset_spent: bool = False,
) -> Budget:
    if budget_type != "one_time":
        raise ConflictError("Only one_time budgets are supported")
    if currency != "EGP":
        raise ConflictError("Only EGP currency is supported")
    if period_start is not None or period_end is not None:
        raise ConflictError("Period dates must be null for one-time budgets")
    if amount <= Decimal("0.00"):
        raise ConflictError("Budget amount must be positive")

    res = await session.execute(
        select(Budget)
        .where(Budget.user_id == user_id, Budget.is_active.is_(True))
        .with_for_update()
    )
    budget = res.scalar_one_or_none()
    if budget is None or reset_spent:
        if budget is not None:
            budget.is_active = False
            await session.flush()
        budget = Budget(
            user_id=user_id,
            budget_type=budget_type,
            amount=amount,
            spent_amount=Decimal("0.00"),
            currency=currency,
            period_start=None,
            period_end=None,
            is_active=True,
        )
        session.add(budget)
    else:
        if amount < Decimal(budget.spent_amount):
            raise BudgetBelowSpent(
                "New budget amount cannot be lower than already-spent amount"
            )
        budget.amount = amount
        budget.budget_type = budget_type
        budget.currency = currency
        budget.period_start = None
        budget.period_end = None
    await session.flush()
    return budget


async def add_budget_spend(
    session: AsyncSession, user_id: UUID, amount: Decimal
) -> Budget:
    res = await session.execute(
        select(Budget)
        .where(Budget.user_id == user_id, Budget.is_active.is_(True))
        .with_for_update()
    )
    budget = res.scalar_one_or_none()
    if budget is None:
        raise NotFoundError("No active budget found")
    new_spent = Decimal(budget.spent_amount) + amount
    if new_spent > Decimal(budget.amount):
        raise BudgetExceeded("Order total exceeds remaining budget")
    budget.spent_amount = new_spent
    await session.flush()
    return budget


# ---------------------------------------------------------------------------
# Catalogue
# ---------------------------------------------------------------------------


async def search_offers(
    session: AsyncSession,
    product_type: str,
    required_attributes: dict[str, str],
    brand: str | None = None,
    excluded_attributes: dict[str, list[str]] | None = None,
) -> list[OfferRow]:
    stmt = (
        select(Offer, Product, Store)
        .join(Product, Offer.product_id == Product.id)
        .join(Store, Offer.store_id == Store.id)
        .where(
            Product.product_type == product_type,
            Offer.is_active.is_(True),
            Product.is_active.is_(True),
            Store.is_active.is_(True),
        )
        .order_by(Offer.price.asc(), Offer.id.asc())
    )
    if brand is not None:
        stmt = stmt.where(func.lower(Product.brand) == brand.strip().lower())

    rows = (await session.execute(stmt)).all()
    excluded = excluded_attributes or {}
    req_norm = {
        k: str(v).strip().lower()
        for k, v in required_attributes.items()
        if v is not None and str(v).strip() != ""
    }

    results: list[OfferRow] = []
    for offer, product, store in rows:
        attrs = dict(product.attributes or {})
        variant = dict(offer.variant or {})
        merged = {**attrs, **variant, "brand": product.brand}

        # Check required attributes
        matched = True
        for key, expected in req_norm.items():
            if key not in merged or str(merged[key]).strip().lower() != expected:
                matched = False
                break
        if not matched:
            continue

        # Check excluded attributes
        is_excluded = False
        for key, bad_vals in excluded.items():
            if key in merged:
                val_norm = str(merged[key]).strip().lower()
                if any(val_norm == str(b).strip().lower() for b in bad_vals):
                    is_excluded = True
                    break
        if is_excluded:
            continue

        results.append(_to_offer_row(offer, product, store))

    return results


async def get_offer(session: AsyncSession, offer_id: UUID) -> OfferRow | None:
    stmt = (
        select(Offer, Product, Store)
        .join(Product, Offer.product_id == Product.id)
        .join(Store, Offer.store_id == Store.id)
        .where(Offer.id == offer_id)
    )
    row = (await session.execute(stmt)).one_or_none()
    if row is None:
        return None
    offer, product, store = row
    return _to_offer_row(offer, product, store)


# ---------------------------------------------------------------------------
# Conversations & messages
# ---------------------------------------------------------------------------


async def create_conversation(
    session: AsyncSession, user_id: UUID, title: str
) -> Conversation:
    conv = Conversation(user_id=user_id, title=title)
    session.add(conv)
    await session.flush()
    return conv


async def list_conversations(
    session: AsyncSession, user_id: UUID, limit: int = 50
) -> list[Conversation]:
    stmt = (
        select(Conversation)
        .where(Conversation.user_id == user_id, Conversation.is_archived.is_(False))
        .order_by(Conversation.updated_at.desc())
        .limit(limit)
    )
    return list((await session.execute(stmt)).scalars().all())


async def get_conversation(
    session: AsyncSession, user_id: UUID, conversation_id: UUID
) -> Conversation | None:
    res = await session.execute(
        select(Conversation).where(
            Conversation.id == conversation_id, Conversation.user_id == user_id
        )
    )
    return res.scalar_one_or_none()


async def add_message(
    session: AsyncSession,
    user_id: UUID,
    conversation_id: UUID,
    role: str,
    content: str,
) -> Message:
    conv = await get_conversation(session, user_id, conversation_id)
    if conv is None:
        raise NotFoundError("Conversation not found")
    msg = Message(conversation_id=conversation_id, role=role, content=content)
    session.add(msg)
    conv.updated_at = datetime.now(UTC)
    await session.flush()
    return msg


async def list_messages(
    session: AsyncSession,
    user_id: UUID,
    conversation_id: UUID,
    limit: int = 10,
) -> list[Message]:
    conv = await get_conversation(session, user_id, conversation_id)
    if conv is None:
        raise NotFoundError("Conversation not found")
    stmt = (
        select(Message)
        .where(Message.conversation_id == conversation_id)
        .order_by(Message.created_at.desc(), Message.id.desc())
        .limit(limit)
    )
    latest = list((await session.execute(stmt)).scalars().all())
    latest.reverse()
    return latest


# ---------------------------------------------------------------------------
# Memories & proposals
# ---------------------------------------------------------------------------


async def list_active_memories(
    session: AsyncSession, user_id: UUID, category: str | None = None
) -> list[UserMemory]:
    stmt = select(UserMemory).where(
        UserMemory.user_id == user_id, UserMemory.is_active.is_(True)
    )
    if category is not None:
        stmt = stmt.where(UserMemory.category == category)
    stmt = stmt.order_by(UserMemory.category.asc(), UserMemory.memory_key.asc())
    return list((await session.execute(stmt)).scalars().all())


async def list_pending_memory_proposals(
    session: AsyncSession, user_id: UUID
) -> list[MemoryProposal]:
    stmt = (
        select(MemoryProposal)
        .where(
            MemoryProposal.user_id == user_id, MemoryProposal.status == "pending"
        )
        .order_by(MemoryProposal.created_at.asc())
    )
    return list((await session.execute(stmt)).scalars().all())


async def create_memory_proposals(
    session: AsyncSession,
    user_id: UUID,
    conversation_id: UUID | None,
    candidates: list[dict[str, Any]],
) -> list[MemoryProposal]:
    now = datetime.now(UTC)
    created: list[MemoryProposal] = []
    for cand in candidates:
        _validate_memory_allowlist(
            cand["memory_key"], cand["category"], cand["value"]
        )
        await session.execute(
            update(MemoryProposal)
            .where(
                MemoryProposal.user_id == user_id,
                MemoryProposal.memory_key == cand["memory_key"],
                MemoryProposal.status == "pending",
            )
            .values(status="rejected", decided_at=now)
        )
        proposal = MemoryProposal(
            user_id=user_id,
            conversation_id=conversation_id,
            memory_key=cand["memory_key"],
            category=cand["category"],
            value=cand["value"],
            constraint_type=cand["constraint_type"],
            evidence_text=cand["evidence_text"],
            reason=cand["reason"],
            status="pending",
        )
        session.add(proposal)
        created.append(proposal)
    await session.flush()
    return created


async def accept_memory_proposal(
    session: AsyncSession, user_id: UUID, proposal_id: UUID
) -> UserMemory:
    res = await session.execute(
        select(MemoryProposal)
        .where(MemoryProposal.id == proposal_id, MemoryProposal.user_id == user_id)
        .with_for_update()
    )
    proposal = res.scalar_one_or_none()
    if proposal is None:
        raise NotFoundError("Memory proposal not found")
    if proposal.status != "pending":
        raise ProposalNotPending("Memory proposal is no longer pending")

    _validate_memory_allowlist(
        proposal.memory_key, proposal.category, proposal.value
    )
    now = datetime.now(UTC)

    mem_res = await session.execute(
        select(UserMemory)
        .where(
            UserMemory.user_id == user_id,
            UserMemory.memory_key == proposal.memory_key,
            UserMemory.is_active.is_(True),
        )
        .with_for_update()
    )
    memory = mem_res.scalar_one_or_none()
    if memory is None:
        memory = UserMemory(
            user_id=user_id,
            memory_key=proposal.memory_key,
            category=proposal.category,
            value=proposal.value,
            constraint_type=proposal.constraint_type,
            source="accepted_ai_proposal",
            consented_at=now,
            is_active=True,
        )
        session.add(memory)
    else:
        memory.value = proposal.value
        memory.constraint_type = proposal.constraint_type
        memory.category = proposal.category
        memory.source = "accepted_ai_proposal"
        memory.consented_at = now

    proposal.status = "accepted"
    proposal.decided_at = now
    await session.flush()
    return memory


async def reject_memory_proposal(
    session: AsyncSession, user_id: UUID, proposal_id: UUID
) -> MemoryProposal:
    res = await session.execute(
        select(MemoryProposal)
        .where(MemoryProposal.id == proposal_id, MemoryProposal.user_id == user_id)
        .with_for_update()
    )
    proposal = res.scalar_one_or_none()
    if proposal is None:
        raise NotFoundError("Memory proposal not found")
    if proposal.status != "pending":
        raise ProposalNotPending("Memory proposal is no longer pending")
    proposal.status = "rejected"
    proposal.decided_at = datetime.now(UTC)
    await session.flush()
    return proposal


async def update_memory(
    session: AsyncSession,
    user_id: UUID,
    memory_id: UUID,
    value: dict[str, Any],
    constraint_type: str,
) -> UserMemory:
    res = await session.execute(
        select(UserMemory).where(
            UserMemory.id == memory_id,
            UserMemory.user_id == user_id,
            UserMemory.is_active.is_(True),
        )
    )
    memory = res.scalar_one_or_none()
    if memory is None:
        raise NotFoundError("Active memory not found")
    _validate_memory_allowlist(memory.memory_key, memory.category, value)
    memory.value = value
    memory.constraint_type = constraint_type
    await session.flush()
    return memory


async def deactivate_memory(
    session: AsyncSession, user_id: UUID, memory_id: UUID
) -> None:
    res = await session.execute(
        select(UserMemory).where(
            UserMemory.id == memory_id,
            UserMemory.user_id == user_id,
            UserMemory.is_active.is_(True),
        )
    )
    memory = res.scalar_one_or_none()
    if memory is None:
        raise NotFoundError("Active memory not found")
    memory.is_active = False
    await session.flush()


async def mark_memories_used(
    session: AsyncSession, user_id: UUID, memory_ids: list[UUID]
) -> int:
    if not memory_ids:
        return 0
    res = await session.execute(
        update(UserMemory)
        .where(
            UserMemory.user_id == user_id,
            UserMemory.id.in_(memory_ids),
            UserMemory.is_active.is_(True),
        )
        .values(last_used_at=datetime.now(UTC))
    )
    await session.flush()
    return int(res.rowcount or 0)


# ---------------------------------------------------------------------------
# Shopping requests, events, orders
# ---------------------------------------------------------------------------


async def create_shopping_request(
    session: AsyncSession, user_id: UUID, conversation_id: UUID, message: str
) -> ShoppingRequest:
    req = ShoppingRequest(
        user_id=user_id,
        conversation_id=conversation_id,
        message=message,
        status="queued",
        approval_status="not_needed",
    )
    session.add(req)
    await session.flush()
    return req


async def get_shopping_request(
    session: AsyncSession, user_id: UUID, request_id: UUID
) -> ShoppingRequest | None:
    res = await session.execute(
        select(ShoppingRequest).where(
            ShoppingRequest.id == request_id, ShoppingRequest.user_id == user_id
        )
    )
    return res.scalar_one_or_none()


async def list_shopping_requests(
    session: AsyncSession, user_id: UUID, limit: int = 10
) -> list[ShoppingRequest]:
    stmt = (
        select(ShoppingRequest)
        .where(ShoppingRequest.user_id == user_id)
        .order_by(ShoppingRequest.created_at.desc())
        .limit(limit)
    )
    return list((await session.execute(stmt)).scalars().all())


async def update_shopping_request(
    session: AsyncSession, user_id: UUID, request_id: UUID, **fields: Any
) -> ShoppingRequest:
    invalid = set(fields.keys()) - _ALLOWED_REQUEST_UPDATE_FIELDS
    if invalid:
        raise ValueError(f"Disallowed update fields: {sorted(invalid)}")
    req = await get_shopping_request(session, user_id, request_id)
    if req is None:
        raise NotFoundError("Shopping request not found")
    for k, v in fields.items():
        setattr(req, k, v)
    await session.flush()
    return req


async def append_request_event(
    session: AsyncSession,
    user_id: UUID,
    request_id: UUID,
    node: str,
    status: str,
    message: str,
    replan_attempt: int | None = None,
) -> RequestEvent:
    res = await session.execute(
        select(ShoppingRequest)
        .where(ShoppingRequest.id == request_id, ShoppingRequest.user_id == user_id)
        .with_for_update()
    )
    req = res.scalar_one_or_none()
    if req is None:
        raise NotFoundError("Shopping request not found")

    max_seq = (
        await session.execute(
            select(func.coalesce(func.max(RequestEvent.sequence_no), 0)).where(
                RequestEvent.request_id == request_id
            )
        )
    ).scalar_one()

    event = RequestEvent(
        request_id=request_id,
        sequence_no=int(max_seq) + 1,
        node=node,
        status=status,
        message=message,
        replan_attempt=replan_attempt,
    )
    session.add(event)
    await session.flush()
    return event


async def list_request_events_after(
    session: AsyncSession,
    user_id: UUID,
    request_id: UUID,
    after_sequence_no: int = 0,
) -> list[RequestEvent]:
    req = await get_shopping_request(session, user_id, request_id)
    if req is None:
        raise NotFoundError("Shopping request not found")
    stmt = (
        select(RequestEvent)
        .where(
            RequestEvent.request_id == request_id,
            RequestEvent.sequence_no > after_sequence_no,
        )
        .order_by(RequestEvent.sequence_no.asc())
    )
    return list((await session.execute(stmt)).scalars().all())


async def mark_stale_requests_failed(session: AsyncSession) -> int:
    res = await session.execute(
        update(ShoppingRequest)
        .where(ShoppingRequest.status.in_(["queued", "running"]))
        .values(
            status="failed",
            approval_status="not_needed",
            result={"error_message": "Server restarted while the request was running"},
        )
    )
    await session.flush()
    return int(res.rowcount or 0)


async def reject_shopping_request(
    session: AsyncSession, user_id: UUID, request_id: UUID
) -> ShoppingRequest:
    res = await session.execute(
        select(ShoppingRequest)
        .where(ShoppingRequest.id == request_id, ShoppingRequest.user_id == user_id)
        .with_for_update()
    )
    req = res.scalar_one_or_none()
    if req is None:
        raise NotFoundError("Shopping request not found")
    if req.status != "awaiting_approval":
        raise RequestNotApprovable("Request is not awaiting approval")
    req.status = "rejected"
    req.approval_status = "rejected"
    await session.flush()
    return req


async def create_order_for_request(
    session: AsyncSession, user_id: UUID, request_id: UUID
) -> Order:
    req_res = await session.execute(
        select(ShoppingRequest)
        .where(ShoppingRequest.id == request_id, ShoppingRequest.user_id == user_id)
        .with_for_update()
    )
    req = req_res.scalar_one_or_none()
    if req is None:
        raise NotFoundError("Shopping request not found")

    if req.status == "approved":
        existing_res = await session.execute(
            select(Order).where(Order.request_id == request_id, Order.user_id == user_id)
        )
        existing = existing_res.scalar_one_or_none()
        if existing is not None:
            return existing

    if req.status != "awaiting_approval" or req.approval_status != "pending":
        raise RequestNotApprovable("Request is not awaiting approval")

    result = req.result or {}
    selected = result.get("selected_offer") or {}
    selected_list = result.get("selected_offers") or (
        [{"offer_id": selected.get("offer_id")}] if selected.get("offer_id") else []
    )
    offer_ids_str = [str(s.get("offer_id")) for s in selected_list if s.get("offer_id")]
    grand_total_str = result.get("grand_total")
    if not offer_ids_str or grand_total_str is None:
        raise RequestNotApprovable("Request has no selected offer")

    offer_id = UUID(offer_ids_str[0])
    quoted_total = Decimal(str(grand_total_str))

    candidates = result.get("candidate_offers") or []
    selected_candidates = [
        c for oid in offer_ids_str
        for c in candidates
        if str(c.get("offer_id")) == oid
    ]

    if selected_candidates and all(c.get("is_simulated") is False for c in selected_candidates):
        item_price = sum((Decimal(str(c["price"])) for c in selected_candidates), Decimal("0.00"))
        delivery_fee = sum(
            (Decimal(str(c.get("delivery_fee", "0.00"))) for c in selected_candidates),
            Decimal("0.00"),
        )
        live_total = item_price + delivery_fee
        if result.get("budget_limit") is not None:
            await add_budget_spend(session, user_id, live_total)

        order = Order(
            user_id=user_id,
            request_id=req.id,
            item_subtotal=item_price,
            delivery_total=delivery_fee,
            total=live_total,
            currency=str(selected_candidates[0].get("currency", "EGP")),
            status="simulated_placed",
        )
        session.add(order)
        await session.flush()

        for cand in selected_candidates:
            c_price = Decimal(str(cand["price"]))
            c_deliv = Decimal(str(cand.get("delivery_fee", "0.00")))
            session.add(
                OrderItem(
                    order_id=order.id,
                    offer_id=None,
                    product_name=str(cand["product_name"]),
                    brand=str(cand.get("brand", "")),
                    store_name=str(cand["store_name"]),
                    variant=dict(cand.get("variant") or {}),
                    product_url=cand.get("product_url"),
                    price=c_price,
                    quantity=1,
                )
            )
            session.add(
                CartItem(
                    user_id=user_id,
                    request_id=req.id,
                    order_id=order.id,
                    store_name=str(cand["store_name"]),
                    product_name=str(cand["product_name"]),
                    brand=str(cand.get("brand", "")),
                    variant=dict(cand.get("variant") or {}),
                    product_url=cand.get("product_url"),
                    price=c_price,
                    delivery_fee=c_deliv,
                    currency=str(cand.get("currency", "EGP")),
                    quantity=1,
                    status="in_cart",
                )
            )
        req.status = "approved"
        req.approval_status = "approved"
        await session.flush()
        await session.refresh(order, attribute_names=["items"])
        return order

    offer_row = await get_offer(session, offer_id)
    if (
        offer_row is None
        or not offer_row.offer_active
        or not offer_row.product_active
        or not offer_row.store_active
        or offer_row.stock_status != "in_stock"
    ):
        raise OfferUnavailable("Selected offer is no longer available")

    live_total = offer_row.price + offer_row.delivery_fee
    if live_total != quoted_total:
        raise PriceChanged("Offer price or delivery fee has changed")

    await add_budget_spend(session, user_id, live_total)

    order = Order(
        user_id=user_id,
        request_id=req.id,
        item_subtotal=offer_row.price,
        delivery_total=offer_row.delivery_fee,
        total=live_total,
        currency=offer_row.currency,
        status="simulated_placed",
    )
    session.add(order)
    await session.flush()

    item = OrderItem(
        order_id=order.id,
        offer_id=offer_row.offer_id,
        product_name=offer_row.product_name,
        brand=offer_row.brand,
        store_name=offer_row.store_name,
        variant=offer_row.variant,
        product_url=offer_row.product_url,
        price=offer_row.price,
        quantity=1,
    )
    session.add(item)
    session.add(
        CartItem(
            user_id=user_id,
            request_id=req.id,
            order_id=order.id,
            store_name=offer_row.store_name,
            product_name=offer_row.product_name,
            brand=offer_row.brand,
            variant=offer_row.variant,
            product_url=offer_row.product_url,
            price=offer_row.price,
            delivery_fee=offer_row.delivery_fee,
            currency=offer_row.currency,
            quantity=1,
            status="in_cart",
        )
    )
    req.status = "approved"
    req.approval_status = "approved"
    await session.flush()
    await session.refresh(order, attribute_names=["items"])
    return order


async def list_orders(
    session: AsyncSession, user_id: UUID, limit: int = 50
) -> list[Order]:
    stmt = (
        select(Order)
        .where(Order.user_id == user_id)
        .order_by(Order.created_at.desc())
        .limit(limit)
    )
    return list((await session.execute(stmt)).scalars().all())


async def list_cart_items(
    session: AsyncSession, user_id: UUID, status: str = "in_cart"
) -> list[CartItem]:
    stmt = (
        select(CartItem)
        .where(CartItem.user_id == user_id, CartItem.status == status)
        .order_by(CartItem.store_name.asc(), CartItem.created_at.asc())
    )
    return list((await session.execute(stmt)).scalars().all())


async def delete_cart_item(
    session: AsyncSession, user_id: UUID, item_id: UUID
) -> bool:
    stmt = select(CartItem).where(
        CartItem.id == item_id,
        CartItem.user_id == user_id,
        CartItem.status == "in_cart",
    )
    item = (await session.execute(stmt)).scalar_one_or_none()
    if item is None:
        raise NotFoundError("Cart item not found")
    await session.delete(item)
    await session.flush()
    return True


async def checkout_cart_items(
    session: AsyncSession, user_id: UUID, item_id: UUID | None = None
) -> list[CartItem]:
    items = await list_cart_items(session, user_id, status="in_cart")
    if item_id is not None:
        items = [it for it in items if it.id == item_id]
    if not items:
        return []
    stmt = update(CartItem).where(
        CartItem.user_id == user_id, CartItem.status == "in_cart"
    )
    if item_id is not None:
        stmt = stmt.where(CartItem.id == item_id)
    await session.execute(stmt.values(status="checked_out"))
    await session.flush()
    return items
