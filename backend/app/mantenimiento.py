"""Cálculo de qué mantenimiento toca según el kilometraje.

La misma lógica está en la app (mobile/lib/logic/mantenimiento.dart); si cambias una, cambia la otra.
Los casos de prueba compartidos están en backend/tests/test_mantenimiento.py y mobile/test/mantenimiento_test.dart.
"""

from dataclasses import dataclass

VENTANA_KM = 1000  # margen alrededor de un múltiplo del intervalo para decir "toca ahora"
HORIZONTE_KM = 5000  # hasta dónde se muestran los "próximos"

ORDEN_ESTADO = {"ahora": 0, "proximo": 1, "al_dia": 2, "solo_tiempo": 3}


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


def evaluar_item(item: ItemEntrada, km_actual: int, uso_severo: bool) -> Evaluacion:
    intervalo = item.severo_km if uso_severo and item.severo_km else item.km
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
