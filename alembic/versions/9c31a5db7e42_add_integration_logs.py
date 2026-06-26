"""add integration logs

Revision ID: 9c31a5db7e42
Revises: 8b7c2d4e9f10
Create Date: 2026-06-25 14:30:00
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = "9c31a5db7e42"
down_revision: Union[str, Sequence[str], None] = "8b7c2d4e9f10"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "integration_logs",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("clinic_id", sa.BigInteger(), nullable=False),
        sa.Column("api_key_id", sa.BigInteger(), nullable=True),
        sa.Column("request_id", sa.String(length=64), nullable=True),
        sa.Column("method", sa.String(length=10), nullable=False),
        sa.Column("path", sa.String(length=500), nullable=False),
        sa.Column("status_code", sa.Integer(), nullable=False),
        sa.Column("latency_ms", sa.Integer(), nullable=False),
        sa.Column("ip_address", sa.String(length=100), nullable=True),
        sa.Column("error_code", sa.String(length=100), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["api_key_id"], ["clinic_api_keys.id"]),
        sa.ForeignKeyConstraint(["clinic_id"], ["clinics.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    for column in (
        "clinic_id",
        "api_key_id",
        "request_id",
        "status_code",
        "ip_address",
        "error_code",
        "created_at",
    ):
        op.create_index(f"ix_integration_logs_{column}", "integration_logs", [column])


def downgrade() -> None:
    for column in reversed(
        (
            "clinic_id",
            "api_key_id",
            "request_id",
            "status_code",
            "ip_address",
            "error_code",
            "created_at",
        )
    ):
        op.drop_index(f"ix_integration_logs_{column}", table_name="integration_logs")
    op.drop_table("integration_logs")
