"""Cálculo de qué mantenimiento toca.

La misma lógica está en la app (mobile/lib/logic/mantenimiento.dart); si cambias una, cambia la otra.
Los casos de prueba compartidos están en backend/tests/test_mantenimiento.py y mobile/test/mantenimiento_test.dart.

Hay dos modos:
- `evaluar_item`: solo con el kilometraje (consulta rápida, sin historial). Supone que el vehículo sigue el plan
  desde 0 km y busca el múltiplo del intervalo más cercano.
- `evaluar_con_historial`: con la última vez que el usuario registró ese componente. Cuenta el intervalo desde ahí,
  tanto en km como en meses (lo que ocurra primero), y puede decir si está vencido.
"""

import calendar
import math
from dataclasses import dataclass
from datetime import date

VENTANA_KM = 1000  # margen alrededor del km objetivo para decir "toca ahora"
HORIZONTE_KM = 5000  # hasta dónde se muestran los "próximos"
VENTANA_DIAS = 30
HORIZONTE_DIAS = 90

ORDEN_ESTADO = {"vencido": 0, "ahora": 1, "proximo": 2, "al_dia": 3, "solo_tiempo": 4}


@dataclass
class ItemEntrada:
    componente: str
    accion: str
    km: int | None
    meses: int | None
    severo_km: int | None


@dataclass
class Evaluacion:
    estado: str
    intervalo_km: int | None
    km_objetivo: int | None
    km_faltantes: int | None
    ultimo_km_programado: int | None
    fecha_objetivo: date | None = None
    dias_faltantes: int | None = None


def _intervalo(item: ItemEntrada, uso_severo: bool) -> int | None:
    return item.severo_km if uso_severo and item.severo_km else item.km


def sumar_meses(fecha: date, meses: int) -> date:
    total = fecha.month - 1 + meses
    anio, mes = fecha.year + total // 12, total % 12 + 1
    return date(anio, mes, min(fecha.day, calendar.monthrange(anio, mes)[1]))


def evaluar_item(item: ItemEntrada, km_actual: int, uso_severo: bool) -> Evaluacion:
    intervalo = _intervalo(item, uso_severo)
    if not intervalo:
        return Evaluacion("solo_tiempo", None, None, None, None)

    vueltas = km_actual // intervalo
    ultimo = vueltas * intervalo if vueltas >= 1 else None
    proximo = (vueltas + 1) * intervalo

    if ultimo is not None and km_actual - ultimo <= VENTANA_KM:
        return Evaluacion("ahora", intervalo, ultimo, 0, ultimo)
    if proximo - km_actual <= VENTANA_KM:
        return Evaluacion("ahora", intervalo, proximo, proximo - km_actual, ultimo)
    if proximo - km_actual <= HORIZONTE_KM:
        return Evaluacion("proximo", intervalo, proximo, proximo - km_actual, ultimo)
    return Evaluacion("al_dia", intervalo, proximo, proximo - km_actual, ultimo)


def evaluar_con_historial(
    item: ItemEntrada,
    km_actual: int,
    hoy: date,
    ultimo_km: int | None,
    ultima_fecha: date | None,
    uso_severo: bool,
) -> Evaluacion:
    """`ultimo_km`/`ultima_fecha`: última vez que se registró este componente. None = nunca registrado."""
    if ultimo_km is None or ultima_fecha is None:
        return evaluar_item(item, km_actual, uso_severo)

    intervalo = _intervalo(item, uso_severo)
    km_obj = ultimo_km + intervalo if intervalo else None
    fecha_obj = sumar_meses(ultima_fecha, item.meses) if item.meses else None
    faltan_km = km_obj - km_actual if km_obj is not None else None
    faltan_dias = (fecha_obj - hoy).days if fecha_obj is not None else None

    def cumple(limite_km: int, limite_dias: int) -> bool:
        return (faltan_km is not None and faltan_km <= limite_km) or (
            faltan_dias is not None and faltan_dias <= limite_dias
        )

    if (faltan_km is not None and faltan_km < -VENTANA_KM) or (faltan_dias is not None and faltan_dias < 0):
        estado = "vencido"
    elif cumple(VENTANA_KM, VENTANA_DIAS):
        estado = "ahora"
    elif cumple(HORIZONTE_KM, HORIZONTE_DIAS):
        estado = "proximo"
    else:
        estado = "al_dia"
    return Evaluacion(estado, intervalo, km_obj, faltan_km, ultimo_km, fecha_obj, faltan_dias)


# --- Estimación de kilometraje (fase 4) ---
# El usuario no registra el km todos los días: se estima con su promedio reciente de km/día.

VENTANA_PROMEDIO_DIAS = 180  # lecturas que se usan para el promedio
MIN_DIAS_PROMEDIO = 7  # con menos días entre lecturas el promedio no es confiable
MAX_KM_DIA = 1000  # por encima de esto se asume un error de digitación


@dataclass
class EstimacionKm:
    km: int
    km_por_dia: float | None  # None = no hay suficientes datos; `km` es la última lectura


def estimar_km(lecturas: list[tuple[date, int]], hoy: date) -> EstimacionKm | None:
    """`lecturas`: (fecha, km) en cualquier orden. None si no hay ninguna."""
    if not lecturas:
        return None
    ordenadas = sorted(lecturas)
    fecha_ultima, km_ultimo = ordenadas[-1]
    recientes = [(f, k) for f, k in ordenadas if (fecha_ultima - f).days <= VENTANA_PROMEDIO_DIAS]
    fecha_base, km_base = recientes[0]
    dias = (fecha_ultima - fecha_base).days
    if dias < MIN_DIAS_PROMEDIO or km_ultimo <= km_base:
        return EstimacionKm(km_ultimo, None)
    por_dia = (km_ultimo - km_base) / dias
    if por_dia > MAX_KM_DIA:
        return EstimacionKm(km_ultimo, None)
    transcurridos = max(0, (hoy - fecha_ultima).days)
    # floor(x + 0.5) y no round(): Python redondea .5 al par y Dart hacia arriba; así ambos dan lo mismo.
    return EstimacionKm(km_ultimo + math.floor(por_dia * transcurridos + 0.5), por_dia)
