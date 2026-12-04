"""habit priority + partitions; record half_done status + parts_done

Revision ID: 9f3c1d2a4b7e
Revises: 2dc4741c2349
Create Date: 2026-12-04 00:00:00.000000

"""
from __future__ import annotations

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '9f3c1d2a4b7e'
down_revision: str | None = '2dc4741c2349'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    # Habits: priority (mirrors goals/milestones) and optional partitions
    # (a JSON array of part names, e.g. Prayer -> Fajr, Dohr, ...).
    op.add_column(
        'habits',
        sa.Column('priority', sa.String(length=10), nullable=False,
                  server_default='medium'),
    )
    op.create_check_constraint(
        'ck_habit_priority',
        'habits',
        "priority in ('low','medium','high','urgent')",
    )
    op.add_column(
        'habits',
        sa.Column('parts', sa.Text(), nullable=False, server_default=''),
    )

    # Records: which partitions were completed that day (JSON array of names).
    op.add_column(
        'habit_records',
        sa.Column('parts_done', sa.Text(), nullable=False, server_default=''),
    )

    # Records: new "half_done" status (partial progress, e.g. 60 of 100 reps).
    with op.batch_alter_table('habit_records') as batch_op:
        batch_op.drop_constraint('ck_record_status', type_='check')
        batch_op.create_check_constraint(
            'ck_record_status',
            "status in ('completed','half_done','not_completed','skipped')",
        )


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table('habit_records') as batch_op:
        batch_op.drop_constraint('ck_record_status', type_='check')
        batch_op.create_check_constraint(
            'ck_record_status',
            "status in ('completed','not_completed','skipped')",
        )
    op.drop_column('habit_records', 'parts_done')
    op.drop_constraint('ck_habit_priority', table_name='habits', type_='check')
    op.drop_column('habits', 'parts')
    op.drop_column('habits', 'priority')
