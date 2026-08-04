"""add workshop state tables

Revision ID: e83c6d1b8f4a
Revises: d2aeb4a7f1c3
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "e83c6d1b8f4a"
down_revision: Union[str, Sequence[str], None] = "d2aeb4a7f1c3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("users", sa.Column("cognito_sub", sa.String(), nullable=True))
    op.add_column("users", sa.Column("booking_blocked_until", sa.DateTime(timezone=True), nullable=True))
    op.create_unique_constraint("uq_users_cognito_sub", "users", ["cognito_sub"])

    op.add_column("bookings", sa.Column("expired_at", sa.DateTime(timezone=True), nullable=True))

    op.add_column("qr_codes", sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("qr_codes", sa.Column("version", sa.Integer(), nullable=False, server_default="1"))
    op.alter_column("qr_codes", "version", server_default=None)

    op.create_table(
        "parking_sessions",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("booking_id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("slot_id", sa.Integer(), nullable=False),
        sa.Column("entry_plate_number", sa.String(), nullable=False),
        sa.Column("exit_plate_number", sa.String(), nullable=True),
        sa.Column("entry_image_key", sa.String(), nullable=True),
        sa.Column("exit_image_key", sa.String(), nullable=True),
        sa.Column("status", sa.String(), nullable=False, server_default="ACTIVE"),
        sa.Column("match_result", sa.String(), nullable=True),
        sa.Column("override_reason", sa.String(), nullable=True),
        sa.Column("entry_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("exit_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.ForeignKeyConstraint(["booking_id"], ["bookings.id"]),
        sa.ForeignKeyConstraint(["slot_id"], ["parking_slots.id"]),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("booking_id"),
    )
    op.create_index(op.f("ix_parking_sessions_id"), "parking_sessions", ["id"], unique=False)

    op.create_table(
        "fee_summaries",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("parking_session_id", sa.Integer(), nullable=False),
        sa.Column("hold_amount", sa.Numeric(12, 2), nullable=False, server_default="0"),
        sa.Column("final_fee", sa.Numeric(12, 2), nullable=False, server_default="0"),
        sa.Column("refund_amount", sa.Numeric(12, 2), nullable=False, server_default="0"),
        sa.Column("additional_amount", sa.Numeric(12, 2), nullable=False, server_default="0"),
        sa.Column("currency", sa.String(), nullable=False, server_default="VND"),
        sa.Column("status", sa.String(), nullable=False, server_default="SIMULATED"),
        sa.ForeignKeyConstraint(["parking_session_id"], ["parking_sessions.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("parking_session_id"),
    )
    op.create_index(op.f("ix_fee_summaries_id"), "fee_summaries", ["id"], unique=False)

    op.create_table(
        "gate_events",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("event_id", sa.String(), nullable=False),
        sa.Column("event_type", sa.String(), nullable=False),
        sa.Column("booking_id", sa.Integer(), nullable=True),
        sa.Column("parking_session_id", sa.Integer(), nullable=True),
        sa.Column("status", sa.String(), nullable=False, server_default="PROCESSED"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.ForeignKeyConstraint(["booking_id"], ["bookings.id"]),
        sa.ForeignKeyConstraint(["parking_session_id"], ["parking_sessions.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("event_id"),
    )
    op.create_index(op.f("ix_gate_events_id"), "gate_events", ["id"], unique=False)
    op.create_index(op.f("ix_gate_events_event_id"), "gate_events", ["event_id"], unique=True)

    op.create_table(
        "slot_observations",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("slot_id", sa.Integer(), nullable=False),
        sa.Column("image_key", sa.String(), nullable=True),
        sa.Column("occupied", sa.Boolean(), nullable=False),
        sa.Column("confidence", sa.Numeric(5, 4), nullable=True),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.ForeignKeyConstraint(["slot_id"], ["parking_slots.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_slot_observations_id"), "slot_observations", ["id"], unique=False)

    op.create_table(
        "audit_logs",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("actor_user_id", sa.Integer(), nullable=True),
        sa.Column("entity_type", sa.String(), nullable=False),
        sa.Column("entity_id", sa.Integer(), nullable=False),
        sa.Column("action", sa.String(), nullable=False),
        sa.Column("previous_status", sa.String(), nullable=True),
        sa.Column("next_status", sa.String(), nullable=True),
        sa.Column("reason", sa.String(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.ForeignKeyConstraint(["actor_user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_audit_logs_id"), "audit_logs", ["id"], unique=False)

    op.create_unique_constraint("uq_slot_number_in_lot", "parking_slots", ["lot_id", "slot_number"])
    op.execute("UPDATE bookings SET status = 'PENDING' WHERE status = 'BOOKED'")
    op.execute("UPDATE bookings SET status = 'ACTIVE' WHERE status = 'CHECKED_IN'")
    op.execute("UPDATE qr_codes SET status = 'PENDING' WHERE status = 'ACTIVE'")
    op.execute("UPDATE qr_codes SET status = 'ACTIVE' WHERE status = 'USED'")
    op.execute("UPDATE parking_slots SET status = 'RESERVED' WHERE status = 'BOOKED'")
    op.execute("CREATE EXTENSION IF NOT EXISTS btree_gist")
    op.execute(
        """
        ALTER TABLE bookings
        ADD CONSTRAINT bookings_no_overlapping_active_reservations
        EXCLUDE USING gist (
            slot_id WITH =,
            tstzrange(start_time, end_time, '[)') WITH &&
        ) WHERE (status IN ('PENDING', 'ACTIVE'))
        """
    )


def downgrade() -> None:
    op.execute("ALTER TABLE bookings DROP CONSTRAINT bookings_no_overlapping_active_reservations")
    op.drop_constraint("uq_slot_number_in_lot", "parking_slots", type_="unique")
    op.drop_index(op.f("ix_audit_logs_id"), table_name="audit_logs")
    op.drop_table("audit_logs")
    op.drop_index(op.f("ix_slot_observations_id"), table_name="slot_observations")
    op.drop_table("slot_observations")
    op.drop_index(op.f("ix_gate_events_event_id"), table_name="gate_events")
    op.drop_index(op.f("ix_gate_events_id"), table_name="gate_events")
    op.drop_table("gate_events")
    op.drop_index(op.f("ix_fee_summaries_id"), table_name="fee_summaries")
    op.drop_table("fee_summaries")
    op.drop_index(op.f("ix_parking_sessions_id"), table_name="parking_sessions")
    op.drop_table("parking_sessions")
    op.drop_column("qr_codes", "version")
    op.drop_column("qr_codes", "expires_at")
    op.drop_constraint("uq_users_cognito_sub", "users", type_="unique")
    op.drop_column("bookings", "expired_at")
    op.drop_column("users", "booking_blocked_until")
    op.drop_column("users", "cognito_sub")
