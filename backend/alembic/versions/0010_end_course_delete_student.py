"""end a student's course; delete (archive) a student

- enrollments.ended_at: the course was ended early ("End course"): what is left is taken off, money for
  the unused part is refunded (a refund ledger row), or what was used but not paid stays owed.
- students.is_archived: a deleted student. Hidden from lists, search and check-in; every record stays
  so revenue and teacher pay do not change.

Revision ID: 0010
Revises: 0009
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0010"
down_revision: Union[str, None] = "0009"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("enrollments") as b:
        b.add_column(sa.Column("ended_at", sa.DateTime(), nullable=True))
    with op.batch_alter_table("students") as b:
        b.add_column(sa.Column("is_archived", sa.Boolean(), nullable=False, server_default=sa.false()))


def downgrade() -> None:
    with op.batch_alter_table("students") as b:
        b.drop_column("is_archived")
    with op.batch_alter_table("enrollments") as b:
        b.drop_column("ended_at")
