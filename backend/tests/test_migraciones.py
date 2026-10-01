"""Migraciones de la BD (Alembic): coinciden con models.py y actualizan bases antiguas sin perder datos."""

from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import inspect, text

from app import models
from app.db import Base, crear_engine
from app.semilla import ALEMBIC_INI, migrar


def _motor(tmp_path, nombre="prueba.db"):
    return crear_engine(f"sqlite:///{(tmp_path / nombre).as_posix()}")


def _revision_actual(motor) -> str | None:
    with motor.connect() as conexion:
        return MigrationContext.configure(conexion).get_current_revision()


def _revision_head() -> str:
    return ScriptDirectory.from_config(Config(str(ALEMBIC_INI))).get_current_head()


def test_las_migraciones_coinciden_con_los_modelos(tmp_path):
    """Si falla: cambiaste app/models.py sin crear la migración.
    Ejecuta en backend/: alembic revision --autogenerate -m "descripción del cambio"
    """
    motor = _motor(tmp_path)
    migrar(motor)
    with motor.connect() as conexion:
        diferencias = compare_metadata(MigrationContext.configure(conexion), Base.metadata)
    assert diferencias == []


def test_bd_nueva_queda_en_la_ultima_revision(tmp_path):
    motor = _motor(tmp_path)
    migrar(motor)
    assert _revision_actual(motor) == _revision_head()
    assert models.Plan.__tablename__ in inspect(motor).get_table_names()


def test_migrar_dos_veces_no_falla(tmp_path):
    motor = _motor(tmp_path)
    migrar(motor)
    migrar(motor)
    assert _revision_actual(motor) == _revision_head()


def test_bd_creada_antes_de_alembic_conserva_sus_datos(tmp_path):
    """Una BD hecha con create_all() (versiones anteriores) se marca como inicial y se actualiza."""
    motor = _motor(tmp_path)
    Base.metadata.create_all(motor)
    with motor.begin() as conexion:
        conexion.execute(text("INSERT INTO marcas (nombre) VALUES ('Marca antigua')"))

    migrar(motor)

    assert _revision_actual(motor) == _revision_head()
    with motor.connect() as conexion:
        assert conexion.scalar(text("SELECT nombre FROM marcas")) == "Marca antigua"


def test_downgrade_y_upgrade_completos(tmp_path):
    motor = _motor(tmp_path)
    config = Config(str(ALEMBIC_INI))
    with motor.connect() as conexion:
        config.attributes["connection"] = conexion
        command.upgrade(config, "head")
        command.downgrade(config, "base")
        conexion.commit()
    assert set(inspect(motor).get_table_names()) <= {"alembic_version"}
    migrar(motor)
    assert _revision_actual(motor) == _revision_head()
