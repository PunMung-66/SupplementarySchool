"""attendance foreign keys for enrollment_id and makeup_for_id

SQLite cannot add a FOREIGN KEY to an existing table, so batch mode recreates
`attendance` (copy -> drop -> rename). Data is preserved. env.py turns
PRAGMA foreign_keys OFF during migrations so the copy is not blocked by
rows in attendance_edits / quota_ledger that reference attendance.

Revision ID: 0003
Revises: 0002
"""
from typing import Sequence, Union

from alembic import op

revision: str = "0003"
down_revision: Union[str, None] = "0002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("attendance", recreate="always") as batch_op:
        batch_op.create_foreign_key("fk_attendance_enrollment_id_enrollments", "enrollments", ["enrollment_id"], ["id"])
        batch_op.create_foreign_key("fk_attendance_makeup_for_id_attendance", "attendance", ["makeup_for_id"], ["id"])


def downgrade() -> None:
    with op.batch_alter_table("attendance", recreate="always") as batch_op:
        batch_op.drop_constraint("fk_attendance_makeup_for_id_attendance", type_="foreignkey")
        batch_op.drop_constraint("fk_attendance_enrollment_id_enrollments", type_="foreignkey")
