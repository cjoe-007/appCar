"""Entorno de Alembic: conecta las migraciones con los modelos y la configuración de la app."""

from logging.config import fileConfig

from alembic import context

from app import models  # noqa: F401  (registra las tablas en Base.metadata)
from app.db import Base, crear_engine
from app.config import settings

target_metadata = Base.metadata

# Desde la terminal se usa el log de alembic.ini; desde la app (conexión propia) se respeta el log de la app.
if context.config.config_file_name and "connection" not in context.config.attributes:
    fileConfig(context.config.config_file_name)


def _configurar(connection) -> None:
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        # SQLite no sabe modificar columnas: Alembic recrea la tabla ("batch").
        render_as_batch=connection.dialect.name == "sqlite",
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def correr_offline() -> None:
    """Genera el SQL sin conectarse (alembic upgrade head --sql)."""
    context.configure(url=settings.database_url, target_metadata=target_metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()


def correr_online() -> None:
    # app.semilla.migrar() pasa su propia conexión (con el candado tomado); desde la terminal se crea una.
    connection = context.config.attributes.get("connection")
    if connection is not None:
        _configurar(connection)
        return
    engine = crear_engine(settings.database_url)
    with engine.connect() as connection:
        _configurar(connection)
    engine.dispose()


if context.is_offline_mode():
    correr_offline()
else:
    correr_online()
