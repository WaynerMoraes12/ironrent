"""Ambiente do Alembic: roda sobre a conexão que app.migrate entrega."""

from alembic import context

from app import models

config = context.config
target_metadata = models.Base.metadata


def run() -> None:
    connection = config.attributes["connection"]
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        render_as_batch=True,  # SQLite não altera coluna no lugar; o batch recria a tabela
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


run()
