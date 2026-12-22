"""log of switching a course between make-up allowed / no make-up

course_type_changes: who switched a course's type, when, and what it changed.

It first shipped inside 0011, so a database that ran that earlier 0011 is marked "at 0011" without
this table, and saving a course-type change failed there (HTTP 500). Created here only when missing.

Revision ID: 0012
Revises: 0011
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0012"
down_revision: Union[str, None] = "0011"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    if sa.inspect(op.get_bind()).has_table("course_type_changes"):
        return
    op.create_table(
        "course_type_changes",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("course_id", sa.Integer(), sa.ForeignKey("courses.id"), nullable=False, index=True),
        sa.Column("no_makeup", sa.Boolean(), nullable=False),
        sa.Column("students", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("records", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("earned_change", sa.Numeric(12, 2), nullable=False, server_default="0"),
        sa.Column("changed_by", sa.Integer(), sa.ForeignKey("staff_users.id"), nullable=False),
        sa.Column("changed_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("course_type_changes")
