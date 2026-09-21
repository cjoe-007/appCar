"""Crea las tablas y carga los planes semilla si la BD está vacía.

Uso: python -m app.semilla
"""

import json
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import models  # noqa: F401  (registra las tablas en Base.metadata)
from app.db import Base, SessionLocal, engine
from app.repositorio import importar_paquete
from app.schemas import PaqueteSchema

ARCHIVO_SEMILLA = Path(__file__).resolve().parent.parent / "data" / "paquete_semilla.json"


def cargar_semilla(session: Session) -> bool:
    if session.scalar(select(models.Plan.id).limit(1)) is not None:
        return False
    paquete = PaqueteSchema.model_validate(json.loads(ARCHIVO_SEMILLA.read_text(encoding="utf-8")))
    importar_paquete(session, paquete, conservar_versiones=True)
    return True


def inicializar(con_semilla: bool = True) -> None:
    Base.metadata.create_all(engine)
    if con_semilla:
        with SessionLocal() as session:
            if cargar_semilla(session):
                print("Semilla cargada.")


if __name__ == "__main__":
    inicializar()
