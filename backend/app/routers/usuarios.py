from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app import repositorio
from app.auth import borrar_cuenta_firebase, usuario_actual
from app.db import get_session
from app.estado import evaluar_plan, historial_vehiculo
from app.models import (
    ConfigRecordatorio,
    Dispositivo,
    LecturaKm,
    MantenimientoRealizado,
    Notificacion,
    RecordatorioEnviado,
    Usuario,
    VehiculoUsuario,
)
from app.schemas import EstadoVehiculoOut, SyncIn, SyncOut, UsuarioOut, UsuarioUpdate
from app.sincronizacion import sincronizar

router = APIRouter(prefix="/api", tags=["usuario"])


@router.get("/yo", response_model=UsuarioOut)
def obtener_perfil(usuario: Usuario = Depends(usuario_actual)):
    return UsuarioOut.model_validate(usuario, from_attributes=True)


@router.patch("/yo", response_model=UsuarioOut)
def actualizar_perfil(
    datos: UsuarioUpdate,
    usuario: Usuario = Depends(usuario_actual),
    session: Session = Depends(get_session),
):
    if datos.zona_horaria is not None:
        try:
            ZoneInfo(datos.zona_horaria)
        except (ZoneInfoNotFoundError, ValueError):
            raise HTTPException(422, "Zona horaria desconocida") from None
        usuario.zona_horaria = datos.zona_horaria
    if datos.nombre is not None:
        usuario.nombre = datos.nombre
    session.add(usuario)
    session.commit()
    return UsuarioOut.model_validate(usuario, from_attributes=True)


@router.delete("/yo", status_code=204)
def borrar_cuenta(usuario: Usuario = Depends(usuario_actual), session: Session = Depends(get_session)):
    """Borra la cuenta y todos sus datos (requisito de Google Play)."""
    vehiculos = select(VehiculoUsuario.id).where(VehiculoUsuario.usuario_id == usuario.id)
    session.execute(delete(RecordatorioEnviado).where(RecordatorioEnviado.vehiculo_id.in_(vehiculos)))
    for modelo in (ConfigRecordatorio, MantenimientoRealizado, LecturaKm, VehiculoUsuario, Dispositivo, Notificacion):
        session.execute(delete(modelo).where(modelo.usuario_id == usuario.id))
    session.delete(usuario)
    session.commit()
    borrar_cuenta_firebase(usuario.firebase_uid)


@router.post("/sync", response_model=SyncOut)
def sync(datos: SyncIn, usuario: Usuario = Depends(usuario_actual), session: Session = Depends(get_session)):
    return sincronizar(session, usuario, datos)


@router.get("/vehiculos/{vehiculo_id}/estado", response_model=EstadoVehiculoOut)
def estado_vehiculo(
    vehiculo_id: str,
    usuario: Usuario = Depends(usuario_actual),
    session: Session = Depends(get_session),
):
    vehiculo = session.get(VehiculoUsuario, vehiculo_id)
    if vehiculo is None or vehiculo.usuario_id != usuario.id or vehiculo.eliminado:
        raise HTTPException(404, "Vehículo no encontrado")
    plan = repositorio.obtener_plan(session, vehiculo.plan_codigo) if vehiculo.plan_codigo else None
    items = (
        evaluar_plan(
            session,
            plan,
            vehiculo.km_actual,
            vehiculo.uso_severo,
            historial=historial_vehiculo(session, vehiculo.id),
        )
        if plan
        else []
    )
    return EstadoVehiculoOut(
        vehiculo_id=vehiculo.id,
        km_actual=vehiculo.km_actual,
        plan_codigo=vehiculo.plan_codigo,
        estado_plan=plan.estado if plan else None,
        items=items,
    )
