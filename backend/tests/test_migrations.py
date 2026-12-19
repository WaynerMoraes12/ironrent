"""Migrações: o banco migrado bate com os modelos, e banco antigo (create_all) é adotado sem perder dados."""

from __future__ import annotations

from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import create_engine, inspect, text

from app import migrate, models


def _engine(tmp_path, name="t.db"):
    return create_engine(f"sqlite:///{tmp_path / name}")


def _diffs(engine):
    with engine.connect() as conn:
        ctx = MigrationContext.configure(conn, opts={"compare_type": True})
        return compare_metadata(ctx, models.Base.metadata)


def test_migrated_database_matches_the_models(tmp_path):
    engine = _engine(tmp_path)
    migrate.upgrade(engine)
    assert _diffs(engine) == []


def test_database_created_before_migrations_is_adopted_keeping_data(tmp_path):
    engine = _engine(tmp_path)
    with engine.begin() as conn:  # banco "antigo": esquema da revisão inicial, sem alembic_version
        command.upgrade(migrate._config(conn), migrate.BASELINE)
        conn.execute(text("DROP TABLE alembic_version"))
        conn.execute(text(
            "INSERT INTO users (email, name, password_hash, is_admin, created_at) "
            "VALUES ('a@b.dev', 'A', 'x', 0, '2027-01-01 00:00:00')"
        ))
    migrate.upgrade(engine)
    assert _diffs(engine) == []
    with engine.connect() as conn:
        assert conn.execute(text("SELECT email FROM users")).scalar_one() == "a@b.dev"
    assert "alembic_version" in inspect(engine).get_table_names()


def test_upgrade_twice_is_harmless(tmp_path):
    engine = _engine(tmp_path)
    migrate.upgrade(engine)
    migrate.upgrade(engine)
    assert _diffs(engine) == []
