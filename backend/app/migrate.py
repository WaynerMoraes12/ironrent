"""Migrações do banco (Alembic), aplicadas na subida da API.

Banco criado antes das migrações (só com create_all) é marcado como a revisão inicial e
segue daí, sem perder dados.
"""

from __future__ import annotations

from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import inspect, text
from sqlalchemy.engine import Engine

BASELINE = "0001"
_LOCK = 0x1A0_0001  # trava consultiva das migrações (várias instâncias sobem juntas)


def _config(connection) -> Config:
    cfg = Config()
    cfg.set_main_option("script_location", str(Path(__file__).parent / "migrations"))
    cfg.attributes["connection"] = connection
    return cfg


def upgrade(engine: Engine) -> None:
    with engine.begin() as conn:
        if conn.dialect.name == "postgresql":  # só uma instância migra; as outras esperam e acham tudo pronto
            conn.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": _LOCK})
        tables = set(inspect(conn).get_table_names())
        cfg = _config(conn)
        if "users" in tables and "alembic_version" not in tables:
            command.stamp(cfg, BASELINE)
        command.upgrade(cfg, "head")


def revision(engine: Engine, message: str, rev_id: str) -> None:
    """Gera uma migração comparando o banco com os modelos (uso em desenvolvimento)."""
    with engine.begin() as conn:
        command.revision(_config(conn), message=message, autogenerate=True, rev_id=rev_id)
