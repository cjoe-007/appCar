"""Aplica las migraciones de la BD (Alembic) y carga los planes semilla si la BD está vacía.

Uso: python -m app.semilla
"""

import json
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, inspect, select, text
from sqlalchemy.orm import Session

from app import fuentes, models
from app.db import SessionLocal, engine
from app.repositorio import importar_paquete
from app.schemas import PaqueteSchema

ARCHIVO_SEMILLA = Path(__file__).resolve().parent.parent / "data" / "paquete_semilla.json"
ALEMBIC_INI = Path(__file__).resolve().parent.parent / "alembic.ini"
# Primera migración: equivale a las tablas que creaba create_all() antes de usar Alembic.
REVISION_INICIAL = "0001"
# Número arbitrario para el candado de PostgreSQL que evita que dos servicios migren a la vez.
CANDADO_MIGRACION = 7_202_601


def migrar(motor: Engine = engine) -> None:
    """Lleva la BD a la última migración (alembic upgrade head).

    La API, el programador y el trabajador IA arrancan a la vez: en PostgreSQL un candado hace que solo uno
    migre y los demás esperen. Una BD creada antes de Alembic (tiene tablas pero no `alembic_version`) se
    marca como la revisión inicial sin tocar sus datos y luego recibe las migraciones posteriores.
    """
    config = Config(str(ALEMBIC_INI))
    with motor.connect() as conexion:
        if conexion.dialect.name == "postgresql":
            conexion.execute(text("SELECT pg_advisory_lock(:clave)"), {"clave": CANDADO_MIGRACION})
            conexion.commit()
        try:
            config.attributes["connection"] = conexion
            tablas = set(inspect(conexion).get_table_names())
            if "alembic_version" not in tablas and models.Plan.__tablename__ in tablas:
                command.stamp(config, REVISION_INICIAL)
            command.upgrade(config, "head")
            conexion.commit()
        finally:
            if conexion.dialect.name == "postgresql":
                conexion.execute(text("SELECT pg_advisory_unlock(:clave)"), {"clave": CANDADO_MIGRACION})
                conexion.commit()


def cargar_semilla(session: Session) -> bool:
    if session.scalar(select(models.Plan.id).limit(1)) is not None:
        return False
    paquete = PaqueteSchema.model_validate(json.loads(ARCHIVO_SEMILLA.read_text(encoding="utf-8")))
    importar_paquete(session, paquete, conservar_versiones=True)
    return True


def inicializar(con_semilla: bool = True) -> None:
    migrar()
    with SessionLocal() as session:
        if con_semilla and cargar_semilla(session):
            print("Semilla cargada.")
        if fuentes.cargar_semilla(session):
            print("Lista de fuentes cargada.")


if __name__ == "__main__":
    inicializar()
