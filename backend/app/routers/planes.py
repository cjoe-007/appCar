from fastapi import APIRouter, Depends, Header, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import repositorio
from app.config import settings
from app.db import get_session
from app.mantenimiento import ORDEN_ESTADO, ItemEntrada, evaluar_item
from app.models import Componente
from app.schemas import CalculoIn, CalculoOut, PaqueteSchema, PlanSchema, ResultadoItem

router = APIRouter(prefix="/api", tags=["planes"])


@router.get("/planes/buscar", response_model=list[PlanSchema])
def buscar_planes(
    marca: str,
    modelo: str,
    anio: int = Query(ge=1950, le=2100),
    motor: str | None = None,
    session: Session = Depends(get_session),
):
    """Planes que coinciden con el vehículo. Lista vacía = no lo tenemos (fase IA: aquí se encolará la búsqueda)."""
    return [repositorio.plan_a_schema(p) for p in repositorio.buscar_planes(session, marca, modelo, anio, motor)]


@router.get("/planes/{codigo}", response_model=PlanSchema)
def obtener_plan(codigo: str, session: Session = Depends(get_session)):
    plan = repositorio.obtener_plan(session, codigo)
    if plan is None:
        raise HTTPException(404, "Plan no encontrado")
    return repositorio.plan_a_schema(plan)


@router.get("/paquete", response_model=PaqueteSchema)
def descargar_paquete(desde: int = Query(0, ge=0), session: Session = Depends(get_session)):
    """Planes nuevos o modificados después de la versión `desde` (0 = todo)."""
    return repositorio.exportar_paquete(session, desde)


@router.post("/mantenimiento/calcular", response_model=CalculoOut)
def calcular(datos: CalculoIn, session: Session = Depends(get_session)):
    plan = repositorio.obtener_plan(session, datos.plan_codigo)
    if plan is None:
        raise HTTPException(404, "Plan no encontrado")
    nombres = {c.codigo: c.nombre for c in session.scalars(select(Componente))}

    resultado = []
    for item in plan.items:
        ev = evaluar_item(
            ItemEntrada(item.componente, item.accion, item.km, item.meses, item.severo_km),
            datos.km_actual,
            datos.uso_severo,
        )
        resultado.append(
            ResultadoItem(
                componente=item.componente,
                nombre=nombres.get(item.componente, item.componente),
                accion=item.accion,
                estado=ev.estado,
                intervalo_km=ev.intervalo_km,
                meses=item.meses,
                km_objetivo=ev.km_objetivo,
                km_faltantes=ev.km_faltantes,
                ultimo_km_programado=ev.ultimo_km_programado,
                espec=item.espec,
                notas=item.notas,
            )
        )
    resultado.sort(key=lambda r: (ORDEN_ESTADO[r.estado], r.km_faltantes if r.km_faltantes is not None else 0))
    return CalculoOut(
        plan_codigo=plan.codigo,
        km_actual=datos.km_actual,
        uso_severo=datos.uso_severo,
        estado_plan=plan.estado,
        items=resultado,
    )


def _verificar_admin(x_admin_key: str | None = Header(default=None)):
    if not settings.admin_api_key or x_admin_key != settings.admin_api_key:
        raise HTTPException(401, "Clave de administrador inválida")


@router.post("/admin/paquete", dependencies=[Depends(_verificar_admin)], tags=["admin"])
def importar_paquete(paquete: PaqueteSchema, session: Session = Depends(get_session)):
    """Carga o reemplaza planes (mientras no exista el panel admin)."""
    version = repositorio.importar_paquete(session, paquete)
    return {"version_datos": version, "planes": len(paquete.planes)}
