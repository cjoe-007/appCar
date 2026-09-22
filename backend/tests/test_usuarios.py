import uuid
from datetime import date, datetime, timedelta, timezone

import pytest

T0 = datetime(2026, 6, 1, 12, 0, tzinfo=timezone.utc)
PLAN = "chevrolet-sail-1.5-gasolina-mt-2015-2024"


def auth(uid: str) -> dict:
    return {"Authorization": f"Bearer dev:{uid}"}


def nuevo_id() -> str:
    return str(uuid.uuid4())


def vehiculo(vid: str, km: int = 40000, cuando: datetime = T0, **extra) -> dict:
    return {
        "id": vid, "actualizado_en": cuando.isoformat(), "plan_codigo": PLAN,
        "marca": "Chevrolet", "modelo": "Sail", "anio": 2018, "km_actual": km, **extra,
    }


def sync(client, uid, desde=0, **cambios):
    r = client.post("/api/sync", json={"desde_revision": desde, **cambios}, headers=auth(uid))
    assert r.status_code == 200, r.text
    return r.json()


def test_requiere_sesion(client):
    assert client.get("/api/yo").status_code == 401
    assert client.get("/api/yo", headers={"Authorization": "Bearer otro-formato"}).status_code == 401


def test_perfil(client):
    assert client.get("/api/yo", headers=auth("ana")).json()["email"] == "ana@dev.local"
    r = client.patch("/api/yo", json={"nombre": "Ana", "zona_horaria": "America/Bogota"}, headers=auth("ana"))
    assert r.json() == {"email": "ana@dev.local", "nombre": "Ana", "zona_horaria": "America/Bogota"}
    assert client.patch("/api/yo", json={"zona_horaria": "Marte/Base"}, headers=auth("ana")).status_code == 422


def test_sync_sube_y_baja_cambios(client):
    vid = nuevo_id()
    r = sync(client, "luis", vehiculos=[vehiculo(vid)])
    assert [v["id"] for v in r["vehiculos"]] == [vid]
    rev = r["revision"]
    assert rev >= 1

    # Otro dispositivo del mismo usuario registra un mantenimiento
    mid = nuevo_id()
    r2 = sync(client, "luis", desde=rev, mantenimientos=[{
        "id": mid, "actualizado_en": T0.isoformat(), "vehiculo_id": vid,
        "fecha": "2026-06-01", "km": 40000, "componentes": ["aceite_motor", "filtro_aceite"], "costo": 45.5,
    }])
    assert [m["id"] for m in r2["mantenimientos"]] == [mid]
    assert r2["vehiculos"] == []  # no cambió desde `rev`

    # El primer dispositivo, al sincronizar, recibe el mantenimiento
    r3 = sync(client, "luis", desde=rev)
    assert [m["id"] for m in r3["mantenimientos"]] == [mid]
    assert sync(client, "luis", desde=r3["revision"])["mantenimientos"] == []


def test_gana_el_cambio_mas_reciente(client):
    vid = nuevo_id()
    sync(client, "marta", vehiculos=[vehiculo(vid, km=10000, cuando=T0)])
    sync(client, "marta", vehiculos=[vehiculo(vid, km=12000, cuando=T0 + timedelta(hours=1))])
    sync(client, "marta", vehiculos=[vehiculo(vid, km=11000, cuando=T0 + timedelta(minutes=30))])  # llega tarde
    todos = sync(client, "marta")["vehiculos"]
    assert [v["km_actual"] for v in todos if v["id"] == vid] == [12000]


def test_no_se_pueden_tocar_datos_ajenos(client):
    vid = nuevo_id()
    sync(client, "pedro", vehiculos=[vehiculo(vid, alias="Mío")])

    r = sync(client, "intruso", vehiculos=[vehiculo(vid, alias="Robado", cuando=T0 + timedelta(days=1))],
             lecturas=[{"id": nuevo_id(), "actualizado_en": T0.isoformat(), "vehiculo_id": vid,
                        "km": 1, "fecha": "2026-06-01"}])
    assert len(r["rechazados"]) == 2
    assert r["vehiculos"] == [] and r["lecturas"] == []
    assert [v["alias"] for v in sync(client, "pedro")["vehiculos"]] == ["Mío"]
    assert client.get(f"/api/vehiculos/{vid}/estado", headers=auth("intruso")).status_code == 404


def test_estado_vehiculo_usa_historial(client):
    vid = nuevo_id()
    sync(client, "sofia", vehiculos=[vehiculo(vid, km=44500)], mantenimientos=[{
        "id": nuevo_id(), "actualizado_en": T0.isoformat(), "vehiculo_id": vid,
        "fecha": date.today().isoformat(), "km": 42000, "componentes": ["aceite_motor"],
    }])
    items = {i["componente"]: i for i in client.get(f"/api/vehiculos/{vid}/estado", headers=auth("sofia")).json()["items"]}
    # Con historial: aceite a los 42.000 + 5.000 = 47.000 (sin historial habría dicho 45.000)
    assert items["aceite_motor"]["km_objetivo"] == 47000
    assert items["aceite_motor"]["estado"] == "proximo"
    # Sin historial para el filtro de aceite: cálculo por múltiplos
    assert items["filtro_aceite"]["km_objetivo"] == 45000


def test_eliminado_logico_se_sincroniza(client):
    vid = nuevo_id()
    sync(client, "raul", vehiculos=[vehiculo(vid)])
    r = sync(client, "raul", vehiculos=[vehiculo(vid, cuando=T0 + timedelta(hours=1), eliminado=True)])
    assert r["vehiculos"][-1]["eliminado"] is True
    assert client.get(f"/api/vehiculos/{vid}/estado", headers=auth("raul")).status_code == 404


def test_borrar_cuenta(client):
    vid = nuevo_id()
    rev = sync(client, "temporal", vehiculos=[vehiculo(vid)])["revision"]
    assert rev == 1
    assert client.delete("/api/yo", headers=auth("temporal")).status_code == 204
    # Al volver a entrar es un usuario nuevo, sin datos
    r = sync(client, "temporal")
    assert r["revision"] == 0 and r["vehiculos"] == []


@pytest.mark.parametrize("campo,valor", [("id", "no-es-uuid"), ("anio", 1800), ("km_actual", -5)])
def test_valida_datos(client, campo, valor):
    v = vehiculo(nuevo_id()) | {campo: valor}
    assert client.post("/api/sync", json={"vehiculos": [v]}, headers=auth("val")).status_code == 422


def test_fechas_devueltas_en_utc(client):
    vid = nuevo_id()
    r = sync(client, "zona", vehiculos=[vehiculo(vid, cuando=datetime(2026, 6, 1, 7, 0, tzinfo=timezone(timedelta(hours=-5))))])
    assert r["vehiculos"][0]["actualizado_en"] in ("2026-06-01T12:00:00Z", "2026-06-01T12:00:00+00:00")
