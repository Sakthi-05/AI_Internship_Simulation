"""merge communication context and final vtu migrations

Revision ID: 1475089d8238
Revises: phase8_telemetry_001, communication_context_001
Create Date: 2026-11-29 22:31:16.186127

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '1475089d8238'
down_revision: Union[str, None] = ('phase8_telemetry_001', 'communication_context_001')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
