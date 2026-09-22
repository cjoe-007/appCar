"""Mismos casos que mobile/test/mantenimiento_test.dart: si cambias uno, cambia el otro."""

import pytest

from app.mantenimiento import ItemEntrada, evaluar_item

ACEITE = ItemEntrada("aceite_motor", "cambiar", km=5000, meses=6, severo_km=None)
AIRE = ItemEntrada("filtro_aire", "cambiar", km=20000, meses=24, severo_km=10000)
SOLO_TIEMPO = ItemEntrada("liquido_frenos", "cambiar", km=None, meses=24, severo_km=None)


@pytest.mark.parametrize(
    ("item", "km", "severo", "estado", "objetivo", "faltan", "ultimo"),
    [
        (ACEITE, 45000, False, "ahora", 45000, 0, 45000),  # justo en el múltiplo
        (ACEITE, 45800, False, "ahora", 45000, 0, 45000),  # pasó hace poco
        (ACEITE, 44200, False, "ahora", 45000, 800, 40000),  # está por llegar
        (ACEITE, 42000, False, "proximo", 45000, 3000, 40000),
        (ACEITE, 500, False, "proximo", 5000, 4500, None),  # auto casi nuevo
        (AIRE, 30500, False, "al_dia", 40000, 9500, 20000),
        (AIRE, 30500, True, "ahora", 30000, 0, 30000),  # uso severo acorta el intervalo
        (AIRE, 0, False, "al_dia", 20000, 20000, None),
    ],
)
def test_evaluar_item(item, km, severo, estado, objetivo, faltan, ultimo):
    ev = evaluar_item(item, km, severo)
    assert (ev.estado, ev.km_objetivo, ev.km_faltantes, ev.ultimo_km_programado) == (estado, objetivo, faltan, ultimo)


def test_item_solo_por_tiempo():
    ev = evaluar_item(SOLO_TIEMPO, 30000, False)
    assert ev.estado == "solo_tiempo"
    assert ev.km_objetivo is None


# --- Con historial ---

from datetime import date  # noqa: E402

from app.mantenimiento import evaluar_con_historial, sumar_meses  # noqa: E402

HOY = date(2026, 6, 15)


@pytest.mark.parametrize(
    ("item", "km", "ultimo_km", "ultima_fecha", "estado", "objetivo", "faltan_km", "fecha_obj", "faltan_dias"),
    [
        # aceite cada 5.000 km o 6 meses
        (AIRE, 22000, 20000, date(2026, 5, 1), "al_dia", 40000, 18000, date(2028, 5, 1), 686),
        (ACEITE, 44300, 40000, date(2026, 5, 1), "ahora", 45000, 700, date(2026, 11, 1), 139),  # por km
        (ACEITE, 41000, 40000, date(2026, 1, 1), "ahora", 45000, 4000, date(2026, 7, 1), 16),  # por tiempo
        (ACEITE, 46500, 40000, date(2026, 5, 1), "vencido", 45000, -1500, date(2026, 11, 1), 139),
        (ACEITE, 41000, 40000, date(2025, 11, 1), "vencido", 45000, 4000, date(2026, 5, 1), -45),
        (ACEITE, 41000, 40000, date(2026, 2, 1), "proximo", 45000, 4000, date(2026, 8, 1), 47),
        # solo por tiempo: líquido de frenos cada 24 meses
        (SOLO_TIEMPO, 30000, 10000, date(2024, 7, 1), "ahora", None, None, date(2026, 7, 1), 16),
    ],
)
def test_evaluar_con_historial(item, km, ultimo_km, ultima_fecha, estado, objetivo, faltan_km, fecha_obj, faltan_dias):
    ev = evaluar_con_historial(item, km, HOY, ultimo_km, ultima_fecha, uso_severo=False)
    assert (ev.estado, ev.km_objetivo, ev.km_faltantes, ev.fecha_objetivo, ev.dias_faltantes) == (
        estado, objetivo, faltan_km, fecha_obj, faltan_dias,
    )


def test_sin_historial_usa_calculo_por_km():
    ev = evaluar_con_historial(ACEITE, 45000, HOY, None, None, uso_severo=False)
    assert (ev.estado, ev.km_objetivo) == ("ahora", 45000)


def test_sumar_meses_ajusta_fin_de_mes():
    assert sumar_meses(date(2026, 1, 31), 1) == date(2026, 2, 28)
    assert sumar_meses(date(2026, 11, 15), 3) == date(2027, 2, 15)


# --- Estimación de km (mismos casos en mobile/test/mantenimiento_test.dart) ---

from app.mantenimiento import estimar_km  # noqa: E402


@pytest.mark.parametrize(
    ("lecturas", "hoy", "km", "por_dia"),
    [
        ([], date(2026, 6, 15), None, None),
        ([(date(2026, 6, 1), 40000)], date(2026, 6, 15), 40000, None),  # una sola lectura
        ([(date(2026, 5, 1), 40000), (date(2026, 6, 1), 41550)], date(2026, 6, 15), 42250, 50.0),
        ([(date(2026, 6, 1), 41550), (date(2026, 5, 1), 40000)], date(2026, 6, 15), 42250, 50.0),  # desordenadas
        ([(date(2026, 5, 28), 40000), (date(2026, 6, 1), 40300)], date(2026, 6, 15), 40300, None),  # < 7 días
        ([(date(2026, 5, 1), 40000), (date(2026, 6, 1), 39000)], date(2026, 6, 15), 39000, None),  # corrección hacia abajo
        ([(date(2025, 1, 1), 10000), (date(2026, 5, 1), 40000), (date(2026, 6, 1), 41550)], date(2026, 6, 15), 42250, 50.0),
        ([(date(2026, 5, 1), 40000), (date(2026, 5, 11), 90000)], date(2026, 6, 15), 90000, None),  # error de digitación
    ],
)
def test_estimar_km(lecturas, hoy, km, por_dia):
    est = estimar_km(lecturas, hoy)
    if km is None:
        assert est is None
    else:
        assert (est.km, est.km_por_dia) == (km, por_dia)
