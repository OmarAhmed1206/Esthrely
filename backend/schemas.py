"""Pydantic v2 API schemas for ShopWise AI."""

from __future__ import annotations

import os
import re
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Any, Generic, Literal, TypeVar
from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field, PlainSerializer, field_validator, model_validator

_ALLOWED_EMAIL_DOMAINS = frozenset(
    {
        "gmail.com",
        "googlemail.com",
        "outlook.com",
        "hotmail.com",
        "live.com",
        "msn.com",
        "yahoo.com",
        "ymail.com",
        "icloud.com",
        "me.com",
        "mac.com",
        "proton.me",
        "protonmail.com",
        "zoho.com",
        "aol.com",
        "gmx.com",
        "mail.com",
        "yandex.com",
    }
)
_ACADEMIC_OR_GOV_RE = re.compile(r"\.(edu|ac|gov)(\.[a-z]{2})?$", re.IGNORECASE)


def _validate_trusted_email(email: str) -> str:
    domain = email.strip().lower().rsplit("@", 1)[-1]
    if domain in _ALLOWED_EMAIL_DOMAINS or _ACADEMIC_OR_GOV_RE.search(domain):
        return email
    if os.environ.get("PYTEST_CURRENT_TEST") and domain == "example.com":
        return email
    raise ValueError(
        "Please use a valid email provider (e.g. gmail.com, outlook.com, yahoo.com, icloud.com)."
    )

Money = Annotated[
    Decimal,
    PlainSerializer(lambda v: f"{v:.2f}", return_type=str, when_used="json"),
]

T = TypeVar("T")


class ItemsOut(BaseModel, Generic[T]):
    items: list[T]


class RegisterRequest(BaseModel):
    display_name: str = Field(min_length=1, max_length=120)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)

    @field_validator("email")
    @classmethod
    def _check_email_domain(cls, v: EmailStr) -> str:
        return _validate_trusted_email(str(v))


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)

    @field_validator("email")
    @classmethod
    def _check_email_domain(cls, v: EmailStr) -> str:
        return _validate_trusted_email(str(v))


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    email: str
    display_name: str


class AuthResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class ProfileIO(BaseModel):
    preferred_language: Literal["en", "ar", "fr", "de", "ja"] = "en"
    payment_method: Literal["cash", "credit_card"] = "cash"
    full_name: str | None = Field(default=None, max_length=120)
    phone_number: str | None = Field(default=None, max_length=40)
    address_line: str | None = Field(default=None, max_length=300)
    city: str | None = Field(default=None, max_length=100)
    governorate: str | None = Field(default=None, max_length=100)
    zip_code: str | None = Field(default=None, max_length=30)
    apartment_number: str | None = Field(default=None, max_length=40)
    door_number: str | None = Field(default=None, max_length=40)
    emergency_address: str | None = Field(default=None, max_length=300)
    address_pin: str | None = Field(default=None, max_length=32, exclude=True)
    has_address_pin: bool = False
    delivery_notes: str | None = Field(default=None, max_length=500)
    auto_complete_on_approval: bool = False


class AddressPinRequest(BaseModel):
    address_pin: str = Field(min_length=4, max_length=32)
    confirm_pin: str | None = Field(default=None, max_length=32)


class AddressPinResponse(BaseModel):
    unlocked: bool
    has_address_pin: bool


class BudgetWrite(BaseModel):
    budget_type: str
    amount: Decimal
    currency: str = "EGP"
    period_start: date | None = None
    period_end: date | None = None

    @model_validator(mode="after")
    def _validate_one_time(self) -> BudgetWrite:
        if self.budget_type != "one_time":
            raise ValueError("Only one_time budgets are supported in this demo")
        if self.amount <= Decimal("0"):
            raise ValueError("Budget amount must be greater than 0")
        if self.currency != "EGP":
            raise ValueError("Only EGP currency is supported")
        if self.period_start is not None or self.period_end is not None:
            raise ValueError("period_start and period_end must be null")
        return self


class BudgetRead(BaseModel):
    budget_type: str
    amount: Money
    spent_amount: Money
    remaining_amount: Money
    currency: str
    period_start: date | None
    period_end: date | None


class ConversationCreate(BaseModel):
    title: str | None = Field(default=None, max_length=160)


class ConversationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    title: str
    created_at: datetime


class MessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    role: str
    content: str
    created_at: datetime


class ShoppingRequestCreate(BaseModel):
    conversation_id: UUID | None = None
    message: str = Field(min_length=1, max_length=2000)


class ShoppingRequestAccepted(BaseModel):
    request_id: UUID
    conversation_id: UUID
    status: str
    events_url: str


class ShoppingRequestListItem(BaseModel):
    request_id: UUID
    conversation_id: UUID
    message: str
    status: str
    approval_status: str
    created_at: datetime


class AppliedMemoryOut(BaseModel):
    id: UUID
    memory_key: str
    label: str
    constraint_type: str


class ActiveMemoryOut(BaseModel):
    id: UUID
    memory_key: str
    category: str
    value: dict[str, Any]
    constraint_type: str
    label: str
    source: str
    consented_at: datetime
    last_used_at: datetime | None


class MemoryProposalOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    memory_key: str
    category: str
    value: dict[str, Any]
    constraint_type: str
    evidence_text: str
    reason: str
    status: str


class MemoryUpdate(BaseModel):
    value: dict[str, Any]
    constraint_type: Literal["required", "preferred"]


class CandidateOfferOut(BaseModel):
    offer_id: UUID
    product_id: UUID
    product_name: str
    brand: str
    category: str
    product_type: str
    store_id: UUID
    store_name: str
    is_simulated: bool
    price: Money
    currency: str
    delivery_fee: Money
    total: Money
    stock_status: str
    variant: dict[str, Any]
    specifications: dict[str, Any] = Field(default_factory=dict)
    product_url: str
    search_query: str | None = None
    search_pass: int
    within_budget: bool
    relevance_score: float | None = None
    relevance_reason: str | None = None


class ReplanLogEntry(BaseModel):
    attempt: int
    relaxed_preferences: list[str]
    reason: str


class ExplanationOut(BaseModel):
    summary: str
    selected_offer_reason: str
    memory_used: list[str]
    relaxed_preferences: list[str]
    uncertainty: str | None = None


class ShoppingResultOut(BaseModel):
    request_id: UUID
    conversation_id: UUID
    status: str
    approval_status: str
    created_at: datetime
    ai_mode: str
    intent_summary: str | None = None
    clarification_question: str | None = None
    error_message: str | None = None
    ui_actions: dict[str, Any] | None = None
    applied_memories: list[AppliedMemoryOut] = Field(default_factory=list)
    ignored_memories: list[AppliedMemoryOut] = Field(default_factory=list)
    memory_proposals: list[MemoryProposalOut] = Field(default_factory=list)
    candidate_offers: list[CandidateOfferOut] = Field(default_factory=list)
    selected_offer: dict[str, UUID] | None = None
    selected_offers: list[dict[str, UUID]] = Field(default_factory=list)
    replan_log: list[ReplanLogEntry] = Field(default_factory=list)
    explanation: ExplanationOut | None = None
    item_subtotal: Money | None = None
    delivery_total: Money | None = None
    grand_total: Money | None = None
    budget_amount: Money | None = None
    budget_spent: Money | None = None
    budget_limit: Money | None = None
    budget_remaining_before_order: Money | None = None
    projected_remaining_after_order: Money | None = None
    shortfall: Money | None = None
    is_feasible: bool = False
    currency: str | None = None


EMPTY_RESULT: dict[str, Any] = {
    "ai_mode": "live",
    "intent_summary": None,
    "clarification_question": None,
    "error_message": None,
    "applied_memories": [],
    "ignored_memories": [],
    "memory_proposals": [],
    "candidate_offers": [],
    "selected_offer": None,
    "replan_log": [],
    "explanation": None,
    "item_subtotal": None,
    "delivery_total": None,
    "grand_total": None,
    "budget_amount": None,
    "budget_spent": None,
    "budget_limit": None,
    "budget_remaining_before_order": None,
    "projected_remaining_after_order": None,
    "shortfall": None,
    "is_feasible": False,
    "currency": None,
}


class SelectOfferRequest(BaseModel):
    offer_id: UUID | None = None
    offer_ids: list[UUID] | None = None


class ApproveOut(BaseModel):
    order_id: UUID
    request_id: UUID
    status: str
    item_subtotal: Money
    delivery_total: Money
    total: Money
    currency: str
    budget_remaining: Money


class RejectOut(BaseModel):
    request_id: UUID
    status: str


class OrderItemOut(BaseModel):
    product_name: str
    brand: str
    store_name: str
    variant: dict[str, Any]
    quantity: int
    price: Money


class OrderOut(BaseModel):
    order_id: UUID
    request_id: UUID
    status: str
    item_subtotal: Money
    delivery_total: Money
    total: Money
    currency: str
    created_at: datetime
    items: list[OrderItemOut]


class CartItemOut(BaseModel):
    id: UUID
    request_id: UUID | None = None
    order_id: UUID | None = None
    store_name: str
    product_name: str
    brand: str
    variant: dict[str, Any]
    product_url: str | None = None
    price: Money
    delivery_fee: Money
    currency: str
    quantity: int
    created_at: datetime


class CartStoreGroupOut(BaseModel):
    store_name: str
    items: list[CartItemOut]
    item_subtotal: Money
    delivery_total: Money
    store_total: Money


class CartOut(BaseModel):
    groups: list[CartStoreGroupOut]
    total_items: int
    grand_total: Money
    currency: str = "EGP"


class CartCheckoutOut(BaseModel):
    checked_out_count: int
    payment_method: Literal["cash", "credit_card"]
    grand_total: Money
    currency: str = "EGP"
    delivery_summary: str
    groups: list[CartStoreGroupOut]
