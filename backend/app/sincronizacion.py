"""Sincronización de los datos del usuario entre la app (SQLite, funciona sin conexión) y el servidor.

Protocolo (POST /api/sync):
1. La app envía los registros que cambió localmente y la última `revision` que recibió.
2. El servidor aplica cada registro si es más reciente que el que tiene (`actualizado_en`, gana el último)
   y le asigna una revisión nueva del contador del usuario.
3. Responde con todo lo que cambió después de `desde_revision` (incluidos otros dispositivos) y la revisión actual.
"""

from datetime import datetime, timezone

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import ConfigRecordatorio, LecturaKm, MantenimientoRealizado, Usuario, VehiculoUsuario
from app.schemas import ConfigRecordatorioSync, LecturaSync, MantenimientoSync, SyncIn, SyncOut, VehiculoSync

_CAMPOS_SERVIDOR = {"revision"}


def _utc(dt: datetime) -> datetime:
    # SQLite devuelve fechas sin zona horaria; todo se guarda en UTC.
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)


def _aplicar(session: Session, usuario: Usuario, modelo, entrada: BaseModel) -> bool:
    existente = session.get(modelo, entrada.id)
    if existente is not None and existente.usuario_id != usuario.id:
        return False
    if existente is not None and _utc(existente.actualizado_en) >= _utc(entrada.actualizado_en):
        return True  # el servidor ya tiene una versión igual o más nueva: no es un error

    datos = entrada.model_dump(mode="json", exclude=_CAMPOS_SERVIDOR)
    for campo in ("actualizado_en", "fecha"):  # columnas Date/DateTime: se pasan como objetos, no texto
        if hasattr(entrada, campo):
            datos[campo] = getattr(entrada, campo)
    datos["actualizado_en"] = _utc(entrada.actualizado_en)
    registro = existente or modelo(id=entrada.id, usuario_id=usuario.id)
    for campo, valor in datos.items():
        setattr(registro, campo, valor)
    usuario.revision += 1
    registro.revision = usuario.revision
    session.add(registro)
    session.flush()
    return True


def _vehiculo_propio(session: Session, usuario: Usuario, vehiculo_id: str) -> bool:
    v = session.get(VehiculoUsuario, vehiculo_id)
    return v is not None and v.usuario_id == usuario.id


def sincronizar(session: Session, usuario: Usuario, datos: SyncIn) -> SyncOut:
    # Bloquea la fila del usuario para que dos dispositivos no generen la misma revisión (PostgreSQL).
    usuario = session.scalar(select(Usuario).where(Usuario.id == usuario.id).with_for_update())
    rechazados: list[str] = []

    for v in datos.vehiculos:
        if not _aplicar(session, usuario, VehiculoUsuario, v):
            rechazados.append(v.id)
    dependientes = (
        (LecturaKm, datos.lecturas),
        (MantenimientoRealizado, datos.mantenimientos),
        (ConfigRecordatorio, datos.configuraciones),
    )
    for modelo, lista in dependientes:
        for r in lista:
            valido = _vehiculo_propio(session, usuario, r.vehiculo_id)
            if modelo is ConfigRecordatorio:
                valido = valido and r.id == r.vehiculo_id
            if not valido or not _aplicar(session, usuario, modelo, r):
                rechazados.append(r.id)
    session.commit()

    def cambios(modelo, schema):
        filas = session.scalars(
            select(modelo)
            .where(modelo.usuario_id == usuario.id, modelo.revision > datos.desde_revision)
            .order_by(modelo.revision)
        )
        return [schema.model_validate(f, from_attributes=True) for f in filas]

    return SyncOut(
        revision=usuario.revision,
        vehiculos=cambios(VehiculoUsuario, VehiculoSync),
        lecturas=cambios(LecturaKm, LecturaSync),
        mantenimientos=cambios(MantenimientoRealizado, MantenimientoSync),
        configuraciones=cambios(ConfigRecordatorio, ConfigRecordatorioSync),
        rechazados=rechazados,
    )
