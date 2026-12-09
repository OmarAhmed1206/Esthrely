"""address pin and delivery details

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-09 01:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0003"
down_revision: Union[str, Sequence[str], None] = "0002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "user_profiles",
        sa.Column("apartment_number", sa.String(length=40), nullable=True),
    )
    op.add_column(
        "user_profiles",
        sa.Column("door_number", sa.String(length=40), nullable=True),
    )
    op.add_column(
        "user_profiles",
        sa.Column("emergency_address", sa.String(length=300), nullable=True),
    )
    op.add_column(
        "user_profiles",
        sa.Column("address_pin_hash", sa.Text(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("user_profiles", "address_pin_hash")
    op.drop_column("user_profiles", "emergency_address")
    op.drop_column("user_profiles", "door_number")
    op.drop_column("user_profiles", "apartment_number")
