"""Clasificación de las fuentes que usa la IA: oficial (fabricante), confiable, no confiable o desconocida.

La lista de dominios vive en la tabla `dominios_fuente` (se administra en /admin/fuentes). Un dominio cubre sus
subdominios: "toyota.com" clasifica también "www.toyota.com" y "owners.toyota.com".
"""

import json
from collections.abc import Callable
from pathlib import Path
from urllib.parse import urlparse

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import DominioFuente

NIVELES = ("oficial", "confiable", "no_confiable")
ARCHIVO_SEMILLA = Path(__file__).resolve().parent.parent / "data" / "fuentes_semilla.json"

NivelDe = Callable[[str], str]  # URL → "oficial" | "confiable" | "no_confiable" | "desconocida"


def dominio_de(url_o_dominio: str) -> str:
    texto = url_o_dominio.strip().lower()
    host = urlparse(texto if "//" in texto else f"//{texto}").hostname or ""
    return host.removeprefix("www.")


def clasificador(dominios: dict[str, str]) -> NivelDe:
    """Clasifica por el sufijo de dominio más largo registrado (p. ej. "owners.toyota.com" → "toyota.com")."""

    def nivel_de(url: str) -> str:
        host = dominio_de(url)
        partes = host.split(".")
        for i in range(len(partes) - 1):
            nivel = dominios.get(".".join(partes[i:]))
            if nivel:
                return nivel
        return "desconocida"

    return nivel_de


def clasificador_bd(session: Session) -> NivelDe:
    return clasificador({d.dominio: d.nivel for d in session.scalars(select(DominioFuente))})


def oficiales_de(session: Session, marca: str) -> list[str]:
    """Sitios oficiales registrados para una marca, para orientar la búsqueda de la IA."""
    filas = session.scalars(select(DominioFuente).where(DominioFuente.nivel == "oficial").order_by(DominioFuente.dominio))
    return [d.dominio for d in filas if d.marca and d.marca.lower() == marca.strip().lower()]


def no_confiables(session: Session) -> list[str]:
    filas = session.scalars(select(DominioFuente).where(DominioFuente.nivel == "no_confiable").order_by(DominioFuente.dominio))
    return [d.dominio for d in filas]


def cargar_semilla(session: Session) -> bool:
    if session.scalar(select(DominioFuente.dominio).limit(1)) is not None:
        return False
    for d in json.loads(ARCHIVO_SEMILLA.read_text(encoding="utf-8"))["dominios"]:
        session.add(DominioFuente(dominio=dominio_de(d["dominio"]), nivel=d["nivel"], marca=d.get("marca"),
                                  notas=d.get("notas")))
    session.commit()
    return True
