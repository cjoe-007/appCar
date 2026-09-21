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
