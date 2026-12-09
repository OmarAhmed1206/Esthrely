"""cart and checkout profile

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-09 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0002"
down_revision: Union[str, Sequence[str], None] = "0001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "user_profiles",
        sa.Column(
            "payment_method",
            sa.String(length=20),
            nullable=False,
            server_default=sa.text("'cash'"),
        ),
    )
    op.add_column(
        "user_profiles",
        sa.Column("full_name", sa.String(length=120), nullable=True),
    )
    op.add_column(
        "user_profiles",
        sa.Column("phone_number", sa.String(length=40), nullable=True),
    )
    op.add_column(
        "user_profiles",
        sa.Column("address_line", sa.String(length=300), nullable=True),
    )
    op.add_column(
        "user_profiles",
        sa.Column("city", sa.String(length=100), nullable=True),
    )
    op.add_column(
        "user_profiles",
        sa.Column("governorate", sa.String(length=100), nullable=True),
    )
    op.add_column(
        "user_profiles",
        sa.Column("zip_code", sa.String(length=30), nullable=True),
    )
    op.add_column(
        "user_profiles",
        sa.Column("delivery_notes", sa.Text(), nullable=True),
    )
    op.add_column(
        "user_profiles",
        sa.Column(
            "auto_complete_on_approval",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
    )
    op.create_check_constraint(
        "ck_user_profiles_payment_method",
        "user_profiles",
        "payment_method IN ('cash', 'credit_card')",
    )

    op.create_table(
        "cart_items",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("request_id", sa.Uuid(), nullable=True),
        sa.Column("order_id", sa.Uuid(), nullable=True),
        sa.Column("store_name", sa.String(length=120), nullable=False),
        sa.Column("product_name", sa.String(length=200), nullable=False),
        sa.Column(
            "brand",
            sa.String(length=120),
            nullable=False,
            server_default=sa.text("''"),
        ),
        sa.Column(
            "variant",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column("product_url", sa.Text(), nullable=True),
        sa.Column("price", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column(
            "delivery_fee",
            sa.Numeric(precision=12, scale=2),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column(
            "currency",
            sa.String(length=3),
            nullable=False,
            server_default=sa.text("'EGP'"),
        ),
        sa.Column(
            "quantity",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("1"),
        ),
        sa.Column(
            "status",
            sa.String(length=20),
            nullable=False,
            server_default=sa.text("'in_cart'"),
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint("quantity > 0", name="ck_cart_items_quantity_positive"),
        sa.CheckConstraint("price >= 0", name="ck_cart_items_price_non_negative"),
        sa.CheckConstraint(
            "delivery_fee >= 0", name="ck_cart_items_delivery_fee_non_negative"
        ),
        sa.CheckConstraint(
            "status IN ('in_cart', 'checked_out')",
            name="ck_cart_items_status",
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["request_id"], ["shopping_requests.id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(["order_id"], ["orders.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id", name="pk_cart_items"),
    )
    op.create_index(
        "ix_cart_items_user_status_created",
        "cart_items",
        ["user_id", "status", sa.text("created_at DESC")],
    )


def downgrade() -> None:
    op.drop_index("ix_cart_items_user_status_created", table_name="cart_items")
    op.drop_table("cart_items")
    op.drop_constraint("ck_user_profiles_payment_method", "user_profiles", type_="check")
    op.drop_column("user_profiles", "auto_complete_on_approval")
    op.drop_column("user_profiles", "delivery_notes")
    op.drop_column("user_profiles", "zip_code")
    op.drop_column("user_profiles", "governorate")
    op.drop_column("user_profiles", "city")
    op.drop_column("user_profiles", "address_line")
    op.drop_column("user_profiles", "phone_number")
    op.drop_column("user_profiles", "full_name")
    op.drop_column("user_profiles", "payment_method")
