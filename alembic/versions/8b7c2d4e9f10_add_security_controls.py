"""add security controls

Revision ID: 8b7c2d4e9f10
Revises: 5ff7f76c7527
Create Date: 2026-06-25 14:00:00
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = "8b7c2d4e9f10"
down_revision: Union[str, Sequence[str], None] = "5ff7f76c7527"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "login_attempts",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=True),
        sa.Column("username_hash", sa.String(length=64), nullable=False),
        sa.Column("ip_address", sa.String(length=100), nullable=False),
        sa.Column("user_agent_hash", sa.String(length=64), nullable=False),
        sa.Column("succeeded", sa.Boolean(), nullable=False),
        sa.Column("failure_code", sa.String(length=50), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_login_attempts_user_id", "login_attempts", ["user_id"])
    op.create_index(
        "ix_login_attempts_username_hash", "login_attempts", ["username_hash"]
    )
    op.create_index("ix_login_attempts_ip_address", "login_attempts", ["ip_address"])
    op.create_index("ix_login_attempts_succeeded", "login_attempts", ["succeeded"])
    op.create_index("ix_login_attempts_created_at", "login_attempts", ["created_at"])
    op.create_index(
        "ix_login_attempt_ip_created",
        "login_attempts",
        ["ip_address", "created_at"],
    )
    op.create_index(
        "ix_login_attempt_user_created",
        "login_attempts",
        ["user_id", "created_at"],
    )

    op.create_table(
        "security_alerts",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("alert_type", sa.String(length=100), nullable=False),
        sa.Column("severity", sa.String(length=20), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=True),
        sa.Column("clinic_id", sa.BigInteger(), nullable=True),
        sa.Column("ip_address", sa.String(length=100), nullable=True),
        sa.Column("request_id", sa.String(length=64), nullable=True),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("details", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["clinic_id"], ["clinics.id"]),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    for column in (
        "alert_type",
        "severity",
        "status",
        "user_id",
        "clinic_id",
        "ip_address",
        "request_id",
        "created_at",
    ):
        op.create_index(f"ix_security_alerts_{column}", "security_alerts", [column])

    op.create_table(
        "login_devices",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.Column("fingerprint_hash", sa.String(length=64), nullable=False),
        sa.Column("first_ip", sa.String(length=100), nullable=True),
        sa.Column("last_ip", sa.String(length=100), nullable=True),
        sa.Column("user_agent", sa.Text(), nullable=True),
        sa.Column("trusted", sa.Boolean(), nullable=False),
        sa.Column("first_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_login_devices_user_id", "login_devices", ["user_id"])
    op.create_index(
        "uq_login_device_user_fingerprint",
        "login_devices",
        ["user_id", "fingerprint_hash"],
        unique=True,
    )


def downgrade() -> None:
    op.drop_index(
        "uq_login_device_user_fingerprint", table_name="login_devices"
    )
    op.drop_index("ix_login_devices_user_id", table_name="login_devices")
    op.drop_table("login_devices")
    for column in reversed(
        (
            "alert_type",
            "severity",
            "status",
            "user_id",
            "clinic_id",
            "ip_address",
            "request_id",
            "created_at",
        )
    ):
        op.drop_index(f"ix_security_alerts_{column}", table_name="security_alerts")
    op.drop_table("security_alerts")
    op.drop_index("ix_login_attempt_user_created", table_name="login_attempts")
    op.drop_index("ix_login_attempt_ip_created", table_name="login_attempts")
    op.drop_index("ix_login_attempts_created_at", table_name="login_attempts")
    op.drop_index("ix_login_attempts_succeeded", table_name="login_attempts")
    op.drop_index("ix_login_attempts_ip_address", table_name="login_attempts")
    op.drop_index("ix_login_attempts_username_hash", table_name="login_attempts")
    op.drop_index("ix_login_attempts_user_id", table_name="login_attempts")
    op.drop_table("login_attempts")
