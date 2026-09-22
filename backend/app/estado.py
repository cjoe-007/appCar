"""Arma la lista de mantenimientos de un plan, con o sin historial del vehículo."""

from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.mantenimiento import ORDEN_ESTADO, ItemEntrada, evaluar_con_historial
from app.models import Componente, MantenimientoRealizado, Plan
from app.schemas import ResultadoItem

Historial = dict[str, tuple[int, date]]  # componente → (km, fecha) de la última vez que se hizo


def historial_vehiculo(session: Session, vehiculo_id: str) -> Historial:
    historial: Historial = {}
    registros = session.scalars(
        select(MantenimientoRealizado)
        .where(MantenimientoRealizado.vehiculo_id == vehiculo_id, MantenimientoRealizado.eliminado.is_(False))
        .order_by(MantenimientoRealizado.fecha, MantenimientoRealizado.km)
    )
    for m in registros:
        for componente in m.componentes:
            historial[componente] = (m.km, m.fecha)  # ordenado por fecha: queda el más reciente
    return historial


def evaluar_plan(
    session: Session,
    plan: Plan,
    km_actual: int,
    uso_severo: bool,
    hoy: date | None = None,
    historial: Historial | None = None,
) -> list[ResultadoItem]:
    hoy = hoy or date.today()
    historial = historial or {}
    nombres = {c.codigo: c.nombre for c in session.scalars(select(Componente))}

    resultado = []
    for item in plan.items:
        ultimo_km, ultima_fecha = historial.get(item.componente, (None, None))
        ev = evaluar_con_historial(
            ItemEntrada(item.componente, item.accion, item.km, item.meses, item.severo_km),
            km_actual,
            hoy,
            ultimo_km,
            ultima_fecha,
            uso_severo,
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
                fecha_objetivo=ev.fecha_objetivo,
                dias_faltantes=ev.dias_faltantes,
                espec=item.espec,
                notas=item.notas,
            )
        )
    resultado.sort(key=lambda r: (ORDEN_ESTADO[r.estado], r.km_faltantes if r.km_faltantes is not None else 0))
    return resultado
