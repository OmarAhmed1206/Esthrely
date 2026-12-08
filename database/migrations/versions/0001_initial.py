"""initial

Revision ID: 0001
Revises:
Create Date: 2026-12-08 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0001"
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_MEMORY_JSONB_CHECK = (
    "category = 'footwear' AND ("
    "(memory_key = 'footwear.size' AND jsonb_typeof(value) = 'object' "
    "AND value ?& ARRAY['value','system'] AND value - 'value' - 'system' = '{}'::jsonb "
    "AND jsonb_typeof(value->'value') = 'string' AND value->>'value' ~ '^[0-9]{1,3}$' "
    "AND value->>'system' IN ('EU','US','UK')) "
    "OR (memory_key = 'footwear.color' AND jsonb_typeof(value) = 'object' "
    "AND value ? 'value' AND value - 'value' = '{}'::jsonb "
    "AND jsonb_typeof(value->'value') = 'string' AND value->>'value' IN ('black','white')) "
    "OR (memory_key = 'footwear.preferred_brand' AND jsonb_typeof(value) = 'object' "
    "AND value ? 'value' AND value - 'value' = '{}'::jsonb "
    "AND jsonb_typeof(value->'value') = 'string' "
    "AND value->>'value' IN ('Adidas','Puma','New Balance'))"
    ")"
)


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("email", sa.String(length=320), nullable=False),
        sa.Column("password_hash", sa.Text(), nullable=False),
        sa.Column("display_name", sa.String(length=120), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_users")),
        sa.UniqueConstraint("email", name=op.f("uq_users_email")),
    )

    op.create_table(
        "stores",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("delivery_fee", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("is_simulated", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.CheckConstraint("delivery_fee >= 0", name=op.f("ck_stores_delivery_fee_non_negative")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_stores")),
        sa.UniqueConstraint("name", name=op.f("uq_stores_name")),
    )

    op.create_table(
        "products",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("brand", sa.String(length=120), nullable=False),
        sa.Column("category", sa.String(length=80), nullable=False),
        sa.Column("product_type", sa.String(length=80), nullable=False),
        sa.Column("attributes", postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_products")),
    )

    op.create_table(
        "user_profiles",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("preferred_language", sa.String(length=12), server_default=sa.text("'en'"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("preferred_language IN ('en', 'ar', 'franco')", name=op.f("ck_user_profiles_preferred_language")),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name=op.f("fk_user_profiles_user_id_users"), ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("user_id", name=op.f("pk_user_profiles")),
    )

    op.create_table(
        "budgets",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("budget_type", sa.String(length=20), server_default=sa.text("'one_time'"), nullable=False),
        sa.Column("amount", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("spent_amount", sa.Numeric(precision=12, scale=2), server_default=sa.text("0"), nullable=False),
        sa.Column("currency", sa.String(length=3), server_default=sa.text("'EGP'"), nullable=False),
        sa.Column("period_start", sa.Date(), nullable=True),
        sa.Column("period_end", sa.Date(), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("budget_type = 'one_time'", name=op.f("ck_budgets_budget_type_one_time")),
        sa.CheckConstraint("amount > 0", name=op.f("ck_budgets_amount_positive")),
        sa.CheckConstraint("spent_amount >= 0 AND spent_amount <= amount", name=op.f("ck_budgets_spent_within_amount")),
        sa.CheckConstraint("currency = 'EGP'", name=op.f("ck_budgets_currency_egp")),
        sa.CheckConstraint("period_start IS NULL AND period_end IS NULL", name=op.f("ck_budgets_period_dates_null")),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name=op.f("fk_budgets_user_id_users"), ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_budgets")),
    )
    op.create_index("ix_budgets_one_active_per_user", "budgets", ["user_id"], unique=True, postgresql_where=sa.text("is_active"))

    op.create_table(
        "offers",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("product_id", sa.Uuid(), nullable=False),
        sa.Column("store_id", sa.Uuid(), nullable=False),
        sa.Column("price", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("currency", sa.String(length=3), server_default=sa.text("'EGP'"), nullable=False),
        sa.Column("variant", postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.Column("stock_status", sa.String(length=20), nullable=False),
        sa.Column("product_url", sa.Text(), nullable=False),
        sa.Column("checked_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.CheckConstraint("price >= 0", name=op.f("ck_offers_price_non_negative")),
        sa.CheckConstraint("stock_status IN ('in_stock', 'out_of_stock', 'unknown')", name=op.f("ck_offers_stock_status")),
        sa.ForeignKeyConstraint(["product_id"], ["products.id"], name=op.f("fk_offers_product_id_products"), ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["store_id"], ["stores.id"], name=op.f("fk_offers_store_id_stores"), ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_offers")),
    )

    op.create_table(
        "conversations",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("title", sa.String(length=160), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("is_archived", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name=op.f("fk_conversations_user_id_users"), ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_conversations")),
    )
    op.create_index("ix_conversations_user_updated_desc", "conversations", ["user_id", sa.text("updated_at DESC")], unique=False)

    op.create_table(
        "messages",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("conversation_id", sa.Uuid(), nullable=False),
        sa.Column("role", sa.String(length=20), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("role IN ('user', 'assistant')", name=op.f("ck_messages_role")),
        sa.ForeignKeyConstraint(["conversation_id"], ["conversations.id"], name=op.f("fk_messages_conversation_id_conversations"), ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_messages")),
    )
    op.create_index("ix_messages_conversation_created_desc", "messages", ["conversation_id", sa.text("created_at DESC")], unique=False)

    op.create_table(
        "user_memories",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("memory_key", sa.String(length=80), nullable=False),
        sa.Column("category", sa.String(length=40), nullable=False),
        sa.Column("value", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("constraint_type", sa.String(length=20), nullable=False),
        sa.Column("source", sa.String(length=30), nullable=False),
        sa.Column("consented_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.CheckConstraint("category = 'footwear'", name=op.f("ck_user_memories_category_footwear")),
        sa.CheckConstraint("memory_key IN ('footwear.size', 'footwear.color', 'footwear.preferred_brand')", name=op.f("ck_user_memories_memory_key_allowed")),
        sa.CheckConstraint("constraint_type IN ('required', 'preferred')", name=op.f("ck_user_memories_constraint_type")),
        sa.CheckConstraint("source IN ('accepted_ai_proposal', 'user_saved')", name=op.f("ck_user_memories_source")),
        sa.CheckConstraint(_MEMORY_JSONB_CHECK, name=op.f("ck_user_memories_value_shape")),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name=op.f("fk_user_memories_user_id_users"), ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_user_memories")),
    )
    op.create_index("ix_user_memories_one_active_key", "user_memories", ["user_id", "memory_key"], unique=True, postgresql_where=sa.text("is_active"))
    op.create_index("ix_user_memories_user_active_category", "user_memories", ["user_id", "is_active", "category"], unique=False)

    op.create_table(
        "memory_proposals",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("conversation_id", sa.Uuid(), nullable=True),
        sa.Column("memory_key", sa.String(length=80), nullable=False),
        sa.Column("category", sa.String(length=40), nullable=False),
        sa.Column("value", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("constraint_type", sa.String(length=20), nullable=False),
        sa.Column("evidence_text", sa.Text(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=20), server_default=sa.text("'pending'"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("category = 'footwear'", name=op.f("ck_memory_proposals_category_footwear")),
        sa.CheckConstraint("memory_key IN ('footwear.size', 'footwear.color', 'footwear.preferred_brand')", name=op.f("ck_memory_proposals_memory_key_allowed")),
        sa.CheckConstraint("constraint_type IN ('required', 'preferred')", name=op.f("ck_memory_proposals_constraint_type")),
        sa.CheckConstraint("status IN ('pending', 'accepted', 'rejected')", name=op.f("ck_memory_proposals_status")),
        sa.CheckConstraint(_MEMORY_JSONB_CHECK, name=op.f("ck_memory_proposals_value_shape")),
        sa.ForeignKeyConstraint(["conversation_id"], ["conversations.id"], name=op.f("fk_memory_proposals_conversation_id_conversations"), ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name=op.f("fk_memory_proposals_user_id_users"), ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_memory_proposals")),
    )
    op.create_index("ix_memory_proposals_user_status", "memory_proposals", ["user_id", "status"], unique=False)

    op.create_table(
        "shopping_requests",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("conversation_id", sa.Uuid(), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=30), server_default=sa.text("'queued'"), nullable=False),
        sa.Column("approval_status", sa.String(length=20), server_default=sa.text("'not_needed'"), nullable=False),
        sa.Column("result", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("applied_memory_ids", postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'[]'::jsonb"), nullable=False),
        sa.Column("replan_count", sa.SmallInteger(), server_default=sa.text("0"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("status IN ('queued', 'running', 'awaiting_approval', 'approved', 'rejected', 'infeasible', 'completed', 'failed')", name=op.f("ck_shopping_requests_status")),
        sa.CheckConstraint("approval_status IN ('not_needed', 'pending', 'approved', 'rejected')", name=op.f("ck_shopping_requests_approval_status")),
        sa.CheckConstraint("replan_count >= 0 AND replan_count <= 2", name=op.f("ck_shopping_requests_replan_count_range")),
        sa.ForeignKeyConstraint(["conversation_id"], ["conversations.id"], name=op.f("fk_shopping_requests_conversation_id_conversations"), ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name=op.f("fk_shopping_requests_user_id_users"), ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_shopping_requests")),
    )
    op.create_index("ix_shopping_requests_user_created_desc", "shopping_requests", ["user_id", sa.text("created_at DESC")], unique=False)

    op.create_table(
        "request_events",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("request_id", sa.Uuid(), nullable=False),
        sa.Column("sequence_no", sa.Integer(), nullable=False),
        sa.Column("node", sa.String(length=60), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("replan_attempt", sa.SmallInteger(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("status IN ('running', 'completed', 'replanning', 'failed')", name=op.f("ck_request_events_status")),
        sa.ForeignKeyConstraint(["request_id"], ["shopping_requests.id"], name=op.f("fk_request_events_request_id_shopping_requests"), ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_request_events")),
        sa.UniqueConstraint("request_id", "sequence_no", name="request_sequence"),
    )

    op.create_table(
        "orders",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("request_id", sa.Uuid(), nullable=False),
        sa.Column("item_subtotal", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("delivery_total", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("total", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("currency", sa.String(length=3), server_default=sa.text("'EGP'"), nullable=False),
        sa.Column("status", sa.String(length=30), server_default=sa.text("'simulated_placed'"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("total = item_subtotal + delivery_total", name=op.f("ck_orders_total_sum")),
        sa.CheckConstraint("status IN ('simulated_placed')", name=op.f("ck_orders_status")),
        sa.ForeignKeyConstraint(["request_id"], ["shopping_requests.id"], name=op.f("fk_orders_request_id_shopping_requests"), ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name=op.f("fk_orders_user_id_users"), ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_orders")),
        sa.UniqueConstraint("request_id", name=op.f("uq_orders_request_id")),
    )
    op.create_index("ix_orders_user_created_desc", "orders", ["user_id", sa.text("created_at DESC")], unique=False)

    op.create_table(
        "order_items",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("order_id", sa.Uuid(), nullable=False),
        sa.Column("offer_id", sa.Uuid(), nullable=True),
        sa.Column("product_name", sa.String(length=200), nullable=False),
        sa.Column("brand", sa.String(length=120), nullable=False),
        sa.Column("store_name", sa.String(length=120), nullable=False),
        sa.Column("variant", postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.Column("product_url", sa.Text(), nullable=True),
        sa.Column("price", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("quantity", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.CheckConstraint("quantity > 0", name=op.f("ck_order_items_quantity_positive")),
        sa.ForeignKeyConstraint(["offer_id"], ["offers.id"], name=op.f("fk_order_items_offer_id_offers"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["order_id"], ["orders.id"], name=op.f("fk_order_items_order_id_orders"), ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_order_items")),
    )


def downgrade() -> None:
    op.drop_table("order_items")
    op.drop_index("ix_orders_user_created_desc", table_name="orders")
    op.drop_table("orders")
    op.drop_table("request_events")
    op.drop_index("ix_shopping_requests_user_created_desc", table_name="shopping_requests")
    op.drop_table("shopping_requests")
    op.drop_index("ix_memory_proposals_user_status", table_name="memory_proposals")
    op.drop_table("memory_proposals")
    op.drop_index("ix_user_memories_user_active_category", table_name="user_memories")
    op.drop_index("ix_user_memories_one_active_key", table_name="user_memories")
    op.drop_table("user_memories")
    op.drop_index("ix_messages_conversation_created_desc", table_name="messages")
    op.drop_table("messages")
    op.drop_index("ix_conversations_user_updated_desc", table_name="conversations")
    op.drop_table("conversations")
    op.drop_table("offers")
    op.drop_index("ix_budgets_one_active_per_user", table_name="budgets")
    op.drop_table("budgets")
    op.drop_table("user_profiles")
    op.drop_table("products")
    op.drop_table("stores")
    op.drop_table("users")
