from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.db import get_session
from app.models import Marca, Modelo, Version
from app.schemas import MarcaOut, ModeloOut, VersionOut

router = APIRouter(prefix="/api", tags=["catálogo"])


@router.get("/marcas", response_model=list[MarcaOut])
def listar_marcas(session: Session = Depends(get_session)):
    return session.scalars(select(Marca).order_by(Marca.nombre)).all()


@router.get("/marcas/{marca_id}/modelos", response_model=list[ModeloOut])
def listar_modelos(marca_id: int, session: Session = Depends(get_session)):
    if session.get(Marca, marca_id) is None:
        raise HTTPException(404, "Marca no encontrada")
    return session.scalars(select(Modelo).where(Modelo.marca_id == marca_id).order_by(Modelo.nombre)).all()


@router.get("/modelos/{modelo_id}/versiones", response_model=list[VersionOut])
def listar_versiones(modelo_id: int, session: Session = Depends(get_session)):
    if session.get(Modelo, modelo_id) is None:
        raise HTTPException(404, "Modelo no encontrado")
    versiones = session.scalars(
        select(Version)
        .where(Version.modelo_id == modelo_id)
        .options(selectinload(Version.plan))
        .order_by(Version.anio_desde, Version.motor)
    ).all()
    return [
        VersionOut(
            id=v.id,
            anio_desde=v.anio_desde,
            anio_hasta=v.anio_hasta,
            motor=v.motor,
            combustible=v.combustible,
            transmision=v.transmision,
            plan_codigo=v.plan.codigo if v.plan else None,
        )
        for v in versiones
    ]
