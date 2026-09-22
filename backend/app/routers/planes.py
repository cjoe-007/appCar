from fastapi import APIRouter, Depends, Header, HTTPException, Query
from sqlalchemy.orm import Session

from app import repositorio
from app.config import settings
from app.db import get_session
from app.estado import evaluar_plan
from app.schemas import CalculoIn, CalculoOut, PaqueteSchema, PlanSchema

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
    if plan is None or plan.estado == "en_revision":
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
    return CalculoOut(
        plan_codigo=plan.codigo,
        km_actual=datos.km_actual,
        uso_severo=datos.uso_severo,
        estado_plan=plan.estado,
        items=evaluar_plan(session, plan, datos.km_actual, datos.uso_severo),
    )


def _verificar_admin(x_admin_key: str | None = Header(default=None)):
    if not settings.admin_api_key or x_admin_key != settings.admin_api_key:
        raise HTTPException(401, "Clave de administrador inválida")


@router.post("/admin/paquete", dependencies=[Depends(_verificar_admin)], tags=["admin"])
def importar_paquete(paquete: PaqueteSchema, session: Session = Depends(get_session)):
    """Carga o reemplaza planes (mientras no exista el panel admin)."""
    version = repositorio.importar_paquete(session, paquete)
    return {"version_datos": version, "planes": len(paquete.planes)}
