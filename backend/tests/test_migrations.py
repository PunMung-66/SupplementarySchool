from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect

BACKEND = Path(__file__).resolve().parent.parent


def test_alembic_upgrade_head_on_fresh_sqlite(tmp_path):
    db = tmp_path / "fresh.db"
    url = f"sqlite:///{db.as_posix()}"
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND / "alembic"))
    cfg.set_main_option("sqlalchemy.url", url)
    cfg.attributes["configure_logger"] = False
    command.upgrade(cfg, "head")
    eng = create_engine(url)
    tables = set(inspect(eng).get_table_names())
    assert {"staff_users", "students", "student_cards", "attendance", "attendance_edits"} <= tables
    idx = {i["name"] for i in inspect(eng).get_indexes("attendance")}
    assert {"ix_attendance_student_date", "ix_attendance_attend_date"} <= idx
    command.downgrade(cfg, "base")
    assert "students" not in inspect(eng).get_table_names()
    eng.dispose()


def test_models_match_migration(tmp_path):
    """Autogenerate against an upgraded DB should find no differences."""
    from alembic.autogenerate import compare_metadata
    from alembic.migration import MigrationContext
    from sqlmodel import SQLModel
    import app.models  # noqa: F401

    url = f"sqlite:///{(tmp_path / 'cmp.db').as_posix()}"
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND / "alembic"))
    cfg.set_main_option("sqlalchemy.url", url)
    cfg.attributes["configure_logger"] = False
    command.upgrade(cfg, "head")
    eng = create_engine(url)
    with eng.connect() as conn:
        diff = compare_metadata(MigrationContext.configure(conn), SQLModel.metadata)
    eng.dispose()
    assert diff == []


def _cfg(url):
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND / "alembic"))
    cfg.set_main_option("sqlalchemy.url", url)
    cfg.attributes["configure_logger"] = False
    return cfg


def test_upgrade_preserves_existing_rows(tmp_path):
    """Upgrade a DB that already has data at 0002 (before the attendance FKs) to head."""
    from sqlalchemy import text

    url = f"sqlite:///{(tmp_path / 'data.db').as_posix()}"
    cfg = _cfg(url)
    command.upgrade(cfg, "0002")
    eng = create_engine(url)
    now = "2026-12-20 09:00:00.000000"
    with eng.begin() as c:
        c.execute(text("INSERT INTO staff_users (id, username, password_hash, display_name, role, is_active, created_at) "
                       "VALUES (1, 'admin', 'x', 'Admin', 'admin', 1, :n)"), {"n": now})
        c.execute(text("INSERT INTO students (id, student_code, nickname, first_name, status, created_at, updated_at) "
                       "VALUES (1, 'KM-0001', 'มิว', 'ก', 'active', :n, :n)"), {"n": now})
        c.execute(text("INSERT INTO courses (id, name, price, quota_unit, quota_amount, absent_deducts, is_active, created_at, updated_at) "
                       "VALUES (1, 'คณิต', 3000, 'session', 10, 0, 1, :n, :n)"), {"n": now})
        c.execute(text("INSERT INTO enrollments (id, student_id, course_id, quota_total, price_paid, purchased_at, created_by, created_at) "
                       "VALUES (1, 1, 1, 10, 3000, :n, 1, :n)"), {"n": now})
        c.execute(text("INSERT INTO attendance (id, student_id, attend_date, status, method, enrollment_id, created_by, created_at) "
                       "VALUES (1, 1, '2026-12-15', 'leave', 'manual', 1, 1, :n)"), {"n": now})
        c.execute(text("INSERT INTO attendance (id, student_id, attend_date, status, method, check_in_at, enrollment_id, makeup_for_id, created_by, created_at) "
                       "VALUES (2, 1, '2026-12-20', 'present', 'manual', :n, 1, 1, 1, :n)"), {"n": now})
        c.execute(text("INSERT INTO attendance_edits (attendance_id, field, reason, edited_by, edited_at) VALUES (2, 'note', 'r', 1, :n)"), {"n": now})
        c.execute(text("INSERT INTO quota_ledger (enrollment_id, delta, reason, attendance_id, created_by, created_at) VALUES (1, -1, 'attend', 2, 1, :n)"), {"n": now})
    eng.dispose()

    command.upgrade(cfg, "head")

    eng = create_engine(url)
    with eng.connect() as c:
        rows = c.execute(text("SELECT id, enrollment_id, makeup_for_id, status FROM attendance ORDER BY id")).all()
        assert [tuple(r) for r in rows] == [(1, 1, None, "leave"), (2, 1, 1, "present")]
        assert c.execute(text("SELECT COUNT(*) FROM attendance_edits")).scalar() == 1
        # 2: the old row + 0009 giving back the use beyond the package (this data has no purchase row, so it was below 0)
        assert c.execute(text("SELECT COUNT(*) FROM quota_ledger")).scalar() == 2
        assert c.execute(text("SELECT SUM(delta) FROM quota_ledger WHERE enrollment_id = 1")).scalar() == 0
        assert c.execute(text("PRAGMA foreign_key_check")).all() == []
        # 0006: price_paid -> price, and the old package becomes one payment of its full price
        assert c.execute(text("SELECT price FROM enrollments WHERE id = 1")).scalar() == 3000
        pay = c.execute(text("SELECT enrollment_id, amount, received_by, voided_at FROM payments")).all()
        assert [tuple(r) for r in pay] == [(1, 3000, 1, None)]
    fks = {(tuple(f["constrained_columns"]), f["referred_table"]) for f in inspect(eng).get_foreign_keys("attendance")}
    assert (("enrollment_id",), "enrollments") in fks and (("makeup_for_id",), "attendance") in fks
    eng.dispose()


def test_course_type_changes_added_to_a_db_already_at_the_first_0011(tmp_path):
    """v1.0.1 / v1.0.2 shipped 0011 without course_type_changes; such a DB must get it from 0012."""
    url = f"sqlite:///{(tmp_path / 'old0011.db').as_posix()}"
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND / "alembic"))
    cfg.set_main_option("sqlalchemy.url", url)
    cfg.attributes["configure_logger"] = False
    command.upgrade(cfg, "0011")
    eng = create_engine(url)
    assert "course_type_changes" not in inspect(eng).get_table_names()   # as the server has it
    command.upgrade(cfg, "head")
    assert "course_type_changes" in inspect(eng).get_table_names()
    eng.dispose()
