"""Decide qué recordatorios enviar y los envía. Lo ejecuta periódicamente `app.programador`.

Por cada vehículo, a la hora que eligió el usuario (en su zona horaria):
1. Estima el kilometraje de hoy con el promedio de sus lecturas.
2. Evalúa el plan con el historial y junta los ítems que vencen dentro de la anticipación configurada
   (`km_antes` o `dias_antes`), salvo los silenciados o pospuestos.
3. Envía un solo push por vehículo con esos ítems. Cada ítem se vuelve a avisar cada `repetir_dias`
   hasta que se registre como hecho (al registrarlo cambia su km/fecha objetivo y por lo tanto su clave).
4. Si el usuario no actualiza el km hace más de `DIAS_PEDIR_KM` días, le pide que lo haga.
"""

import logging
from dataclasses import dataclass
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app import repositorio
from app.estado import evaluar_plan, historial_vehiculo
from app.mantenimiento import estimar_km
from app.models import (
    ConfigRecordatorio,
    Dispositivo,
    LecturaKm,
    Notificacion,
    RecordatorioEnviado,
    Usuario,
    VehiculoUsuario,
)
from app.notificador import Notificador
from app.schemas import ResultadoItem

log = logging.getLogger("appcar.recordatorios")

DIAS_PEDIR_KM = 30
MAX_ITEMS_EN_MENSAJE = 3
CLAVE_PEDIR_KM = "pedir_km"


@dataclass
class Preferencias:
    activo: bool = True
    dias_antes: int = 7
    km_antes: int = 500
    hora: int = 8
    repetir_dias: int | None = 3
    silenciados: tuple[str, ...] = ()
    pospuestos: dict[str, str] | None = None

    @classmethod
    def de(cls, config: ConfigRecordatorio | None) -> "Preferencias":
        if config is None or config.eliminado:
            return cls()
        return cls(
            config.activo,
            config.dias_antes,
            config.km_antes,
            config.hora,
            config.repetir_dias,
            tuple(config.silenciados or ()),
            config.pospuestos or {},
        )

    def pospuesto(self, componente: str, hoy: date) -> bool:
        hasta = (self.pospuestos or {}).get(componente)
        return hasta is not None and date.fromisoformat(hasta) > hoy


def _zona(usuario: Usuario) -> ZoneInfo:
    try:
        return ZoneInfo(usuario.zona_horaria)
    except (ZoneInfoNotFoundError, ValueError):
        return ZoneInfo("America/Guayaquil")


def _clave(item: ResultadoItem) -> str:
    return f"{item.componente}:{item.km_objetivo}:{item.fecha_objetivo}"


def _toca_avisar(item: ResultadoItem, pref: Preferencias) -> bool:
    return (item.km_faltantes is not None and item.km_faltantes <= pref.km_antes) or (
        item.dias_faltantes is not None and item.dias_faltantes <= pref.dias_antes
    )


def _describir(item: ResultadoItem) -> str:
    if item.estado == "vencido":
        return f"{item.nombre} (vencido)"
    if item.km_faltantes is not None and item.km_faltantes > 0:
        return f"{item.nombre} (faltan ~{item.km_faltantes:,} km)".replace(",", ".")
    if item.dias_faltantes is not None and item.dias_faltantes > 0:
        return f"{item.nombre} (en {item.dias_faltantes} días)"
    return item.nombre


class Programador:
    def __init__(self, session: Session, notificador: Notificador):
        self.session = session
        self.notificador = notificador

    def _ultimo_envio(self, vehiculo_id: str, clave: str) -> datetime | None:
        return self.session.scalar(
            select(func.max(RecordatorioEnviado.enviado_en)).where(
                RecordatorioEnviado.vehiculo_id == vehiculo_id, RecordatorioEnviado.clave == clave
            )
        )

    def _puede_enviar(self, vehiculo_id: str, clave: str, hoy: date, zona: ZoneInfo, repetir_dias: int | None) -> bool:
        ultimo = self._ultimo_envio(vehiculo_id, clave)
        if ultimo is None:
            return True
        if ultimo.tzinfo is None:
            ultimo = ultimo.replace(tzinfo=timezone.utc)
        dias = (hoy - ultimo.astimezone(zona).date()).days
        return repetir_dias is not None and dias >= repetir_dias

    def _enviar(self, usuario: Usuario, vehiculo: VehiculoUsuario, titulo: str, cuerpo: str, tipo: str,
                claves: list[str], ahora: datetime) -> None:
        datos = {"tipo": tipo, "vehiculo_id": vehiculo.id}
        self.session.add(Notificacion(usuario_id=usuario.id, titulo=titulo, cuerpo=cuerpo, datos=datos, creada_en=ahora))
        for clave in claves:
            self.session.add(RecordatorioEnviado(vehiculo_id=vehiculo.id, clave=clave, enviado_en=ahora))

        tokens = list(self.session.scalars(select(Dispositivo.token_fcm).where(Dispositivo.usuario_id == usuario.id)))
        invalidos = self.notificador.enviar(tokens, titulo, cuerpo, datos)
        if invalidos:
            self.session.execute(delete(Dispositivo).where(Dispositivo.token_fcm.in_(invalidos)))
        self.session.commit()

    def procesar_vehiculo(self, vehiculo: VehiculoUsuario, ahora: datetime) -> int:
        usuario = self.session.get(Usuario, vehiculo.usuario_id)
        pref = Preferencias.de(self.session.get(ConfigRecordatorio, vehiculo.id))
        zona = _zona(usuario)
        local = ahora.astimezone(zona)
        if not pref.activo or local.hour != pref.hora:
            return 0
        hoy = local.date()
        enviados = 0

        lecturas = [(l.fecha, l.km) for l in self.session.scalars(
            select(LecturaKm).where(LecturaKm.vehiculo_id == vehiculo.id, LecturaKm.eliminado.is_(False)))]
        estimacion = estimar_km(lecturas, hoy)
        km_hoy = max(vehiculo.km_actual, estimacion.km if estimacion else 0)

        plan = repositorio.obtener_plan(self.session, vehiculo.plan_codigo) if vehiculo.plan_codigo else None
        if plan is not None:
            items = evaluar_plan(
                self.session, plan, km_hoy, vehiculo.uso_severo, hoy=hoy, historial=historial_vehiculo(self.session, vehiculo.id)
            )
            pendientes = [
                i for i in items
                if i.componente not in pref.silenciados and not pref.pospuesto(i.componente, hoy) and _toca_avisar(i, pref)
            ]
            nuevos = [i for i in pendientes if self._puede_enviar(vehiculo.id, _clave(i), hoy, zona, pref.repetir_dias)]
            if nuevos:
                nombre = vehiculo.alias or f"{vehiculo.marca} {vehiculo.modelo}"
                partes = [_describir(i) for i in nuevos[:MAX_ITEMS_EN_MENSAJE]]
                if len(nuevos) > MAX_ITEMS_EN_MENSAJE:
                    partes.append(f"y {len(nuevos) - MAX_ITEMS_EN_MENSAJE} más")
                self._enviar(usuario, vehiculo, f"Mantenimiento de {nombre}", ", ".join(partes) + ".",
                             "mantenimiento", [_clave(i) for i in nuevos], ahora)
                enviados += 1

        ultima_lectura = max((f for f, _ in lecturas), default=None)
        if (ultima_lectura is None or (hoy - ultima_lectura).days > DIAS_PEDIR_KM) and self._puede_enviar(
            vehiculo.id, CLAVE_PEDIR_KM, hoy, zona, DIAS_PEDIR_KM
        ):
            nombre = vehiculo.alias or f"{vehiculo.marca} {vehiculo.modelo}"
            self._enviar(usuario, vehiculo, f"¿Cuántos km tiene tu {nombre}?",
                         "Actualízalo para que tus recordatorios sean exactos.", "pedir_km", [CLAVE_PEDIR_KM], ahora)
            enviados += 1
        return enviados

    def ejecutar(self, ahora: datetime | None = None) -> int:
        ahora = ahora or datetime.now(timezone.utc)
        vehiculos = self.session.scalars(select(VehiculoUsuario).where(VehiculoUsuario.eliminado.is_(False))).all()
        total = 0
        for v in vehiculos:
            try:
                total += self.procesar_vehiculo(v, ahora)
            except Exception:  # un vehículo con datos raros no debe frenar a los demás
                self.session.rollback()
                log.exception("Error procesando recordatorios del vehículo %s", v.id)
        return total
