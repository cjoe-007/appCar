from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy.orm import Session

from app import repositorio
from app.db import get_session
from app.models import TrabajoIA
from app.schemas import NO_PUBLICADOS, SolicitudIAIn, SolicitudIAOut
from app.solicitudes_ia import IADeshabilitada, LimiteIA, solicitar

router = APIRouter(prefix="/api/ia", tags=["ia"])

MENSAJES = {
    "pendiente": "En cola. La búsqueda empezará en unos segundos.",
    "procesando": "Buscando manuales y fuentes con IA. Puede tardar un par de minutos.",
    "completado": "Plan encontrado.",
    "en_revision": "Encontramos información, pero no de fuentes oficiales. Un técnico la revisará antes de "
    "publicarla; vuelve a consultar en unos días.",
    "sin_resultado": "No encontramos información confiable para este vehículo.",
    "error": "La búsqueda falló. Lo revisaremos.",
}


def _salida(session: Session, trabajo: TrabajoIA) -> SolicitudIAOut:
    planes = []
    if trabajo.estado == "completado":
        planes = [repositorio.plan_a_schema(p) for c in trabajo.planes if (p := repositorio.obtener_plan(session, c))]
        planes = [p for p in planes if p.estado not in NO_PUBLICADOS]
    return SolicitudIAOut(id=trabajo.id, estado=trabajo.estado, mensaje=MENSAJES[trabajo.estado], planes=planes)


@router.post("/solicitudes", response_model=SolicitudIAOut)
def crear_solicitud(datos: SolicitudIAIn, request: Request, response: Response, session: Session = Depends(get_session)):
    """Pide buscar con IA el plan de un vehículo. Si ya existe, lo devuelve de inmediato; si no, queda en cola
    (202) y la app consulta el estado con GET /api/ia/solicitudes/{id}."""
    existentes = repositorio.buscar_planes(session, datos.marca, datos.modelo, datos.anio)
    if existentes:
        return SolicitudIAOut(
            id=None, estado="completado", mensaje=MENSAJES["completado"],
            planes=[repositorio.plan_a_schema(p) for p in existentes],
        )
    try:
        trabajo = solicitar(session, datos.marca, datos.modelo, datos.anio, request.client.host if request.client else None)
    except IADeshabilitada:
        raise HTTPException(503, "La búsqueda con IA no está disponible en este momento.") from None
    except LimiteIA as e:
        raise HTTPException(429, str(e)) from None
    salida = _salida(session, trabajo)
    if salida.estado in ("pendiente", "procesando"):
        response.status_code = 202
    return salida


@router.get("/solicitudes/{trabajo_id}", response_model=SolicitudIAOut)
def estado_solicitud(trabajo_id: str, session: Session = Depends(get_session)):
    trabajo = session.get(TrabajoIA, trabajo_id)
    if trabajo is None:
        raise HTTPException(404, "Solicitud no encontrada")
    return _salida(session, trabajo)
