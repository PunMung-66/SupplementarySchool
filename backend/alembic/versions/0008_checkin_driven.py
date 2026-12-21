"""check-in drives money: course default teacher, archive flags

- courses.teacher_id: the course's usual teacher, pre-filled at check-in. Back-filled from the
  teacher who teaches most of the course's weekly classes.
- is_archived on teachers, courses, rooms, classes: "deleted" rows that history still points at.
- attendance.teacher_id back-filled from the old linked session, so past check-ins keep their teacher
  (teacher pay is now counted per check-in).
- attendance.pay_per_visit: a visit paid by fee. Existing rows without a package were exactly that,
  so they get True; from now on "no package and not pay-per-visit" means the course is not chosen yet.
- enrollments.teacher_id (this student's teacher for the course) and enrollments.is_archived.

Revision ID: 0008
Revises: 0007
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0008"
down_revision: Union[str, None] = "0007"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

ARCHIVABLE = ("teachers", "courses", "rooms", "classes")


def upgrade() -> None:
    with op.batch_alter_table("courses") as b:
        b.add_column(sa.Column("teacher_id", sa.Integer(), nullable=True))
        b.create_foreign_key("fk_courses_teacher_id_teachers", "teachers", ["teacher_id"], ["id"])
    for t in ARCHIVABLE:
        with op.batch_alter_table(t) as b:
            b.add_column(sa.Column("is_archived", sa.Boolean(), nullable=False, server_default=sa.false()))
    with op.batch_alter_table("attendance") as b:
        b.add_column(sa.Column("pay_per_visit", sa.Boolean(), nullable=False, server_default=sa.false()))
    with op.batch_alter_table("enrollments") as b:
        b.add_column(sa.Column("teacher_id", sa.Integer(), nullable=True))
        b.add_column(sa.Column("is_archived", sa.Boolean(), nullable=False, server_default=sa.false()))
        b.create_foreign_key("fk_enrollments_teacher_id_teachers", "teachers", ["teacher_id"], ["id"])

    conn = op.get_bind()
    rows = conn.execute(sa.text(
        "SELECT course_id, teacher_id, COUNT(*) AS n FROM classes GROUP BY course_id, teacher_id "
        "ORDER BY course_id, n DESC, teacher_id")).fetchall()
    done: set[int] = set()
    for course_id, teacher_id, _ in rows:
        if course_id not in done:
            done.add(course_id)
            conn.execute(sa.text("UPDATE courses SET teacher_id = :t WHERE id = :c"), {"t": teacher_id, "c": course_id})
    conn.execute(sa.text(
        "UPDATE attendance SET teacher_id = (SELECT s.teacher_id FROM class_sessions s WHERE s.id = attendance.session_id) "
        "WHERE teacher_id IS NULL AND session_id IS NOT NULL"))
    conn.execute(sa.text("UPDATE attendance SET pay_per_visit = 1 WHERE enrollment_id IS NULL"))


def downgrade() -> None:
    with op.batch_alter_table("enrollments") as b:
        b.drop_constraint("fk_enrollments_teacher_id_teachers", type_="foreignkey")
        b.drop_column("is_archived")
        b.drop_column("teacher_id")
    with op.batch_alter_table("attendance") as b:
        b.drop_column("pay_per_visit")
    for t in ARCHIVABLE:
        with op.batch_alter_table(t) as b:
            b.drop_column("is_archived")
    with op.batch_alter_table("courses") as b:
        b.drop_constraint("fk_courses_teacher_id_teachers", type_="foreignkey")
        b.drop_column("teacher_id")
