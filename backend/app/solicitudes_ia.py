"""Solicitudes de búsqueda con IA: evita repetir búsquedas, aplica límites de uso y procesa la cola."""

import logging
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, or_, select, update
from sqlalchemy.orm import Session

from app import fuentes, ia, repositorio
from app.config import settings
from app.models import Componente, Plan, TrabajoIA
from app.schemas import ComponenteSchema, PaqueteSchema

log = logging.getLogger("appcar.ia")

MAX_INTENTOS = 3
DIAS_RECORDAR_SIN_RESULTADO = 30  # no volver a buscar enseguida algo que la IA no encontró
MINUTOS_TRABAJO_COLGADO = 15  # un trabajo "procesando" por más tiempo se asume abandonado (trabajador reiniciado)
SEGUNDOS_ENTRE_REINTENTOS = 60  # tras un error (p. ej. límite por minuto del nivel gratuito) se espera antes de reintentar


class IADeshabilitada(Exception):
    pass


class LimiteIA(Exception):
    pass


def clave(marca: str, modelo: str, anio: int) -> str:
    return f"{ia.slug(marca)}|{ia.slug(modelo)}|{anio}"


def _ahora() -> datetime:
    return datetime.now(timezone.utc)


def solicitar(session: Session, marca: str, modelo: str, anio: int, ip: str | None) -> TrabajoIA:
    """Devuelve el trabajo que resuelve esta solicitud: uno existente (misma búsqueda) o uno nuevo en cola."""
    k = clave(marca, modelo, anio)
    recientes = session.scalars(
        select(TrabajoIA).where(TrabajoIA.clave == k).order_by(TrabajoIA.creado_en.desc()).limit(5)
    ).all()
    for t in recientes:
        creado = t.creado_en if t.creado_en.tzinfo else t.creado_en.replace(tzinfo=timezone.utc)
        if t.estado in ("pendiente", "procesando", "completado", "en_revision"):
            return t
        if t.estado == "sin_resultado" and _ahora() - creado < timedelta(days=DIAS_RECORDAR_SIN_RESULTADO):
            return t
        # "error" o "sin_resultado" viejo: se permite intentar de nuevo

    if not ia.ia_habilitada():
        raise IADeshabilitada()
    hoy = _ahora() - timedelta(days=1)
    if session.scalar(select(func.count()).select_from(TrabajoIA).where(TrabajoIA.creado_en >= hoy)) >= settings.ia_max_trabajos_dia:
        raise LimiteIA("Se alcanzó el límite diario de búsquedas con IA. Intenta mañana.")
    hace_una_hora = _ahora() - timedelta(hours=1)
    por_ip = session.scalar(
        select(func.count()).select_from(TrabajoIA).where(TrabajoIA.ip == ip, TrabajoIA.creado_en >= hace_una_hora)
    )
    if ip and por_ip >= settings.ia_max_por_ip_hora:
        raise LimiteIA("Hiciste muchas búsquedas con IA en poco tiempo. Intenta en una hora.")

    trabajo = TrabajoIA(
        id=str(uuid.uuid4()), marca=" ".join(marca.split()), modelo=" ".join(modelo.split()), anio=anio,
        clave=k, estado="pendiente", ip=ip,
    )
    session.add(trabajo)
    session.commit()
    return trabajo


def plan_aprobado(session: Session, codigo: str) -> None:
    """Un administrador aprobó un plan que estaba en revisión: su búsqueda pasa a completada."""
    for t in session.scalars(select(TrabajoIA).where(TrabajoIA.estado == "en_revision")):
        if codigo in (t.planes or []):
            t.estado = "completado"
    session.commit()


def reintentar(session: Session, trabajo: TrabajoIA) -> None:
    """Desde el panel admin: vuelve a poner en cola una búsqueda fallida o sin resultado."""
    trabajo.estado, trabajo.error, trabajo.intentos = "pendiente", None, 0
    session.commit()


# --- Procesamiento (lo usa app.trabajador_ia) ---


def _tomar_siguiente(session: Session) -> TrabajoIA | None:
    colgados = _ahora() - timedelta(minutes=MINUTOS_TRABAJO_COLGADO)
    session.execute(
        update(TrabajoIA)
        .where(TrabajoIA.estado == "procesando", TrabajoIA.actualizado_en < colgados)
        .values(estado="pendiente")
    )
    reintento_desde = _ahora() - timedelta(seconds=SEGUNDOS_ENTRE_REINTENTOS)
    # skip_locked: si algún día corren varios trabajadores, cada uno toma un trabajo distinto (PostgreSQL).
    trabajo = session.scalar(
        select(TrabajoIA)
        .where(
            TrabajoIA.estado == "pendiente",
            or_(TrabajoIA.intentos == 0, TrabajoIA.actualizado_en < reintento_desde),
        )
        .order_by(TrabajoIA.creado_en)
        .limit(1)
        .with_for_update(skip_locked=True)
    )
    if trabajo is not None:
        trabajo.estado = "procesando"
        trabajo.intentos += 1
    session.commit()
    return trabajo


def procesar(session: Session, trabajo: TrabajoIA, proveedor: ia.ProveedorIA) -> None:
    componentes = [
        ComponenteSchema.model_validate(c, from_attributes=True)
        for c in session.scalars(select(Componente).order_by(Componente.codigo))
    ]
    try:
        investigacion = proveedor.investigar(
            trabajo.marca, trabajo.modelo, trabajo.anio,
            oficiales=fuentes.oficiales_de(session, trabajo.marca), bloqueados=fuentes.no_confiables(session),
        )
        trabajo.investigacion = investigacion.notas
        resultado = proveedor.extraer(trabajo.marca, trabajo.modelo, trabajo.anio, investigacion.notas, componentes)
        codigos = set(session.scalars(select(Plan.codigo)))
        validado = ia.validar(
            resultado, trabajo.marca, trabajo.modelo, trabajo.anio,
            {c.codigo for c in componentes}, investigacion.urls, codigos, generado_por=proveedor.nombre,
            nivel_de=fuentes.clasificador_bd(session), exigir_fuente_confiable=settings.ia_exigir_fuente_confiable,
        )
    except Exception as e:  # noqa: BLE001 - cualquier falla (red, API, IA) se registra y se reintenta
        log.exception("Búsqueda IA %s falló", trabajo.id)
        trabajo.error = f"{type(e).__name__}: {e}"[:2000]
        trabajo.estado = "error" if trabajo.intentos >= MAX_INTENTOS else "pendiente"
        session.commit()
        return

    trabajo.fuentes = validado.fuentes
    trabajo.error = "\n".join(validado.advertencias) or None
    if validado.planes:
        repositorio.importar_paquete(session, PaqueteSchema(version_datos=0, componentes=[], planes=validado.planes))
        trabajo.planes = [p.codigo for p in validado.planes]
        publicados = any(p.estado != "en_revision" for p in validado.planes)
        trabajo.estado = "completado" if publicados else "en_revision"
    else:
        trabajo.estado = "sin_resultado"
    session.commit()
    log.info("Búsqueda IA %s (%s %s %s): %s %s", trabajo.id, trabajo.marca, trabajo.modelo, trabajo.anio,
             trabajo.estado, trabajo.planes)


def procesar_siguiente(session: Session, proveedor: ia.ProveedorIA) -> bool:
    """Procesa un trabajo pendiente. Devuelve False si no había ninguno listo."""
    trabajo = _tomar_siguiente(session)
    if trabajo is None:
        return False
    procesar(session, trabajo, proveedor)
    return True


def resumen(session: Session) -> dict[str, int]:
    filas = session.execute(select(TrabajoIA.estado, func.count()).group_by(TrabajoIA.estado)).all()
    return {estado: n for estado, n in filas}

