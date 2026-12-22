"""courses with no make-up classes (ไม่ชดเชย)

- courses.no_makeup: a leave (ลา / cancel by the student) or absence costs quota as if the student came
  (the teacher was booked). Can be changed later: every student still taking the course follows,
  and their leaves / absences are booked again (course_type_changes keeps who changed it and when).
- enrollments.no_makeup: copied from the course when it is sold.
- attendance.deduct_hours: hours a leave / absence took from an hour-based no-make-up course, from the
  leave's start and end time (check_in_at / check_out_at of a leave record = the class time missed).

Every existing course and student course stays "make-up allowed": nothing already recorded changes.

Revision ID: 0011
Revises: 0010
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0011"
down_revision: Union[str, None] = "0010"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("courses") as b:
        b.add_column(sa.Column("no_makeup", sa.Boolean(), nullable=False, server_default=sa.false()))
    with op.batch_alter_table("enrollments") as b:
        b.add_column(sa.Column("no_makeup", sa.Boolean(), nullable=False, server_default=sa.false()))
    with op.batch_alter_table("attendance") as b:
        b.add_column(sa.Column("deduct_hours", sa.Numeric(5, 2), nullable=True))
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
    with op.batch_alter_table("attendance") as b:
        b.drop_column("deduct_hours")
    with op.batch_alter_table("enrollments") as b:
        b.drop_column("no_makeup")
    with op.batch_alter_table("courses") as b:
        b.drop_column("no_makeup")
