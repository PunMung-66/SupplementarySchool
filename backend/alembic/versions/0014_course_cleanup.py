"""clean up: course_purges (deleted finished courses) and purged_totals (their money per day for the reports)

Revision ID: 0014
Revises: 0013
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0014"
down_revision: Union[str, None] = "0013"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "course_purges",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("course_id", sa.Integer(), nullable=False),
        sa.Column("course_name", sa.String(), nullable=False),
        sa.Column("students", sa.Integer(), nullable=False),
        sa.Column("enrollments", sa.Integer(), nullable=False),
        sa.Column("checkins", sa.Integer(), nullable=False),
        sa.Column("payments", sa.Integer(), nullable=False),
        sa.Column("cash", sa.Numeric(12, 2), nullable=False),
        sa.Column("earned", sa.Numeric(12, 2), nullable=False),
        sa.Column("first_date", sa.Date(), nullable=True),
        sa.Column("last_date", sa.Date(), nullable=True),
        sa.Column("backup_file", sa.String(), nullable=True),
        sa.Column("excel_file", sa.String(), nullable=True),
        sa.Column("purged_by", sa.Integer(), sa.ForeignKey("staff_users.id"), nullable=False),
        sa.Column("purged_at", sa.DateTime(), nullable=False),
    )
    op.create_table(
        "purged_totals",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("purge_id", sa.Integer(), sa.ForeignKey("course_purges.id"), nullable=False, index=True),
        sa.Column("day", sa.Date(), nullable=False, index=True),
        sa.Column("course_name", sa.String(), nullable=True),
        sa.Column("teacher_id", sa.Integer(), nullable=True),
        sa.Column("teacher_name", sa.String(), nullable=True),
        sa.Column("field", sa.String(length=16), nullable=False),
        sa.Column("amount", sa.Numeric(14, 4), nullable=False),
        sa.Column("count", sa.Integer(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("purged_totals")
    op.drop_table("course_purges")
