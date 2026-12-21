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
