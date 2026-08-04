"""add vehicle image path

Revision ID: d2aeb4a7f1c3
Revises: 0af4a3d4a019
Create Date: 2026-07-26 14:30:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "d2aeb4a7f1c3"
down_revision: Union[str, Sequence[str], None] = "0af4a3d4a019"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("vehicles", sa.Column("image_path", sa.String(), nullable=True))


def downgrade() -> None:
    op.drop_column("vehicles", "image_path")
