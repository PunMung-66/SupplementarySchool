"""per-visit charges can be paid later; a course never goes below 0

- payments.attendance_id: money for a per-visit charge (a pay-per-visit check-in, or the hours of a
  check-in beyond what was left on its course). payments.enrollment_id becomes nullable: a payment
  belongs to a course OR to a check-in.
- attendance.overflow_hours: hours of a course check-in beyond the course's remaining quota; they are
  charged per visit (attendance.fee) instead of taking the course below 0.
- Old pay-per-visit fees were always counted as paid: each gets a payment row (dated at the visit).
- Courses already below 0: the extra use is given back on the latest check-ins (attend rows, so
  "used" = quota), marked as overflow_hours. Old overflow is not charged retroactively.

Revision ID: 0009
Revises: 0008
"""
from decimal import Decimal
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0009"
down_revision: Union[str, None] = "0008"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("payments") as b:
        b.alter_column("enrollment_id", existing_type=sa.Integer(), nullable=True)
        b.add_column(sa.Column("attendance_id", sa.Integer(), nullable=True))
        b.create_foreign_key("fk_payments_attendance_id_attendance", "attendance", ["attendance_id"], ["id"])
        b.create_index("ix_payments_attendance_id", ["attendance_id"])
    with op.batch_alter_table("attendance") as b:
        b.add_column(sa.Column("overflow_hours", sa.Numeric(5, 2), nullable=True))

    conn = op.get_bind()
    # legacy pay-per-visit fees: they were counted as received, so record them as paid
    for aid, fee, at, created_at, by in conn.execute(sa.text(
        "SELECT id, fee, check_in_at, created_at, created_by FROM attendance "
        "WHERE pay_per_visit = 1 AND enrollment_id IS NULL AND fee IS NOT NULL AND fee > 0"
    )).fetchall():
        conn.execute(sa.text(
            "INSERT INTO payments (enrollment_id, attendance_id, amount, paid_at, method, note, received_by, created_at) "
            "VALUES (NULL, :a, :f, :p, NULL, :n, :b, :c)"
        ), {"a": aid, "f": fee, "p": at or created_at, "n": "ข้อมูลเดิม (ถือว่าจ่ายแล้ว)", "b": by, "c": created_at})

    # courses below 0: give the extra back on the latest check-ins
    for eid, rem, by in conn.execute(sa.text(
        "SELECT e.id, SUM(l.delta), e.created_by FROM enrollments e JOIN quota_ledger l ON l.enrollment_id = e.id "
        "GROUP BY e.id HAVING SUM(l.delta) < 0"
    )).fetchall():
        extra = -Decimal(str(rem))
        rows = conn.execute(sa.text(
            "SELECT l.attendance_id, -SUM(l.delta), c.quota_unit, a.billable_hours FROM quota_ledger l "
            "JOIN attendance a ON a.id = l.attendance_id JOIN enrollments e ON e.id = l.enrollment_id "
            "JOIN courses c ON c.id = e.course_id "
            "WHERE l.enrollment_id = :e AND l.reason = 'attend' GROUP BY l.attendance_id "
            "ORDER BY a.attend_date DESC, a.id DESC"
        ), {"e": eid}).fetchall()
        for aid, used, unit, hours in rows:
            if extra <= 0:
                break
            give = min(extra, Decimal(str(used)))
            if give <= 0:
                continue
            conn.execute(sa.text(
                "INSERT INTO quota_ledger (enrollment_id, delta, reason, attendance_id, note, created_by, created_at) "
                "VALUES (:e, :d, 'attend', :a, :n, :b, CURRENT_TIMESTAMP)"
            ), {"e": eid, "d": str(give), "a": aid, "n": "ปรับไม่ให้เกินคอร์ส (ยอดคงเหลือไม่ติดลบ)", "b": by})
            over = give if unit == "hour" else Decimal(str(hours or 0))
            conn.execute(sa.text("UPDATE attendance SET overflow_hours = :o WHERE id = :a"), {"o": str(over), "a": aid})
            extra -= give


def downgrade() -> None:
    op.execute("DELETE FROM payments WHERE attendance_id IS NOT NULL")
    with op.batch_alter_table("attendance") as b:
        b.drop_column("overflow_hours")
    with op.batch_alter_table("payments") as b:
        b.drop_index("ix_payments_attendance_id")
        b.drop_constraint("fk_payments_attendance_id_attendance", type_="foreignkey")
        b.drop_column("attendance_id")
        b.alter_column("enrollment_id", existing_type=sa.Integer(), nullable=False)
