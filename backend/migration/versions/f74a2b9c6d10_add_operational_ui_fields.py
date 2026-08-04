"""add operational UI fields

Revision ID: f74a2b9c6d10
Revises: e83c6d1b8f4a
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "f74a2b9c6d10"
down_revision: Union[str, Sequence[str], None] = "e83c6d1b8f4a"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("bookings", sa.Column("hold_amount", sa.Numeric(12, 2), nullable=False, server_default="20000"))
    op.add_column("bookings", sa.Column("refund_amount", sa.Numeric(12, 2), nullable=False, server_default="0"))
    op.add_column("bookings", sa.Column("payment_status", sa.String(), nullable=False, server_default="HELD"))
    op.add_column("bookings", sa.Column("cancellation_reason", sa.String(), nullable=True))
    op.add_column("parking_slots", sa.Column("monitored", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column("parking_sessions", sa.Column("entry_confidence", sa.Numeric(5, 4), nullable=True))
    op.add_column("parking_sessions", sa.Column("exit_confidence", sa.Numeric(5, 4), nullable=True))
    op.add_column("gate_events", sa.Column("camera_id", sa.String(), nullable=True))
    op.add_column("gate_events", sa.Column("image_key", sa.String(), nullable=True))
    op.add_column("gate_events", sa.Column("plate_number", sa.String(), nullable=True))
    op.add_column("gate_events", sa.Column("confidence", sa.Numeric(5, 4), nullable=True))
    op.add_column("gate_events", sa.Column("decision", sa.String(), nullable=True))
    op.add_column("gate_events", sa.Column("failure_reason", sa.String(), nullable=True))


def downgrade() -> None:
    for column in ("failure_reason", "decision", "confidence", "plate_number", "image_key", "camera_id"):
        op.drop_column("gate_events", column)
    op.drop_column("parking_sessions", "exit_confidence")
    op.drop_column("parking_sessions", "entry_confidence")
    op.drop_column("parking_slots", "monitored")
    op.drop_column("bookings", "cancellation_reason")
    op.drop_column("bookings", "payment_status")
    op.drop_column("bookings", "refund_amount")
    op.drop_column("bookings", "hold_amount")
