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


# ---------- Postgres (job do CI com IRONRENT_TEST_DATABASE_URL) ----------

import subprocess  # noqa: E402
import sys  # noqa: E402

import pytest  # noqa: E402

from .conftest import PG_URL  # noqa: E402

pg_only = pytest.mark.skipif(not PG_URL, reason="só com IRONRENT_TEST_DATABASE_URL (Postgres)")


def _pg_schema(name: str):
    from app.config import database_url

    admin = create_engine(database_url(PG_URL))
    with admin.begin() as conn:
        conn.execute(text(f"DROP SCHEMA IF EXISTS {name} CASCADE; CREATE SCHEMA {name}"))
    admin.dispose()
    return create_engine(database_url(PG_URL), connect_args={"options": f"-csearch_path={name}"})


@pg_only
def test_postgres_migrations_match_the_models():
    engine = _pg_schema("migr_a")
    migrate.upgrade(engine)
    assert _diffs(engine) == []
    engine.dispose()


@pg_only
def test_two_instances_starting_together_migrate_once():
    engine = _pg_schema("migr_b")
    code = (
        "import sys; from sqlalchemy import create_engine; from app import migrate; from app.config import database_url; "
        "migrate.upgrade(create_engine(database_url(sys.argv[1]), connect_args={'options': '-csearch_path=migr_b'}))"
    )
    procs = [subprocess.Popen([sys.executable, "-c", code, PG_URL], stderr=subprocess.PIPE) for _ in range(3)]
    results = [(p.wait(timeout=120), p.stderr.read().decode()[-500:]) for p in procs]
    assert [rc for rc, _ in results] == [0, 0, 0], results
    assert _diffs(engine) == []
    engine.dispose()
