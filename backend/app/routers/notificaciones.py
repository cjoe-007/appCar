from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from app.auth import usuario_actual
from app.db import get_session
from app.models import Dispositivo, Notificacion, Usuario
from app.schemas import DispositivoIn, NotificacionOut

router = APIRouter(prefix="/api", tags=["notificaciones"])


@router.post("/dispositivos", status_code=204)
def registrar_dispositivo(
    datos: DispositivoIn,
    usuario: Usuario = Depends(usuario_actual),
    session: Session = Depends(get_session),
):
    """Registra el token FCM del teléfono. Si el token era de otra cuenta (cambio de sesión), pasa a esta."""
    dispositivo = session.scalar(select(Dispositivo).where(Dispositivo.token_fcm == datos.token))
    if dispositivo is None:
        dispositivo = Dispositivo(token_fcm=datos.token)
        session.add(dispositivo)
    dispositivo.usuario_id = usuario.id
    dispositivo.plataforma = datos.plataforma
    session.commit()


@router.delete("/dispositivos/{token}", status_code=204)
def quitar_dispositivo(token: str, usuario: Usuario = Depends(usuario_actual), session: Session = Depends(get_session)):
    """Al cerrar sesión: el teléfono deja de recibir avisos de esta cuenta."""
    session.execute(delete(Dispositivo).where(Dispositivo.token_fcm == token, Dispositivo.usuario_id == usuario.id))
    session.commit()


@router.get("/notificaciones", response_model=list[NotificacionOut])
def listar_notificaciones(
    limite: int = Query(50, ge=1, le=200),
    usuario: Usuario = Depends(usuario_actual),
    session: Session = Depends(get_session),
):
    return session.scalars(
        select(Notificacion)
        .where(Notificacion.usuario_id == usuario.id)
        .order_by(Notificacion.creada_en.desc(), Notificacion.id.desc())
        .limit(limite)
    ).all()


@router.post("/notificaciones/{notificacion_id}/leida", status_code=204)
def marcar_leida(notificacion_id: int, usuario: Usuario = Depends(usuario_actual), session: Session = Depends(get_session)):
    n = session.get(Notificacion, notificacion_id)
    if n is None or n.usuario_id != usuario.id:
        raise HTTPException(404, "Notificación no encontrada")
    n.leida = True
    session.commit()


@router.post("/notificaciones/leidas", status_code=204)
def marcar_todas_leidas(usuario: Usuario = Depends(usuario_actual), session: Session = Depends(get_session)):
    session.execute(update(Notificacion).where(Notificacion.usuario_id == usuario.id).values(leida=True))
    session.commit()
