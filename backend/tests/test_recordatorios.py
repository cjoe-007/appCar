import uuid
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select

from app.db import SessionLocal
from app.models import Dispositivo, VehiculoUsuario
from app.notificador import NotificadorLog
from app.recordatorios import Programador

# Guayaquil es UTC-5: 13:00 UTC = 08:00 local (hora por defecto de los recordatorios)
A_LAS_8 = datetime(2026, 6, 15, 13, 0, tzinfo=timezone.utc)
T0 = "2026-06-10T12:00:00+00:00"


def auth(uid):
    return {"Authorization": f"Bearer dev:{uid}"}


class NotificadorPrueba(NotificadorLog):
    def __init__(self, invalidos=()):
        super().__init__()
        self.invalidos = list(invalidos)

    def enviar(self, tokens, titulo, cuerpo, datos):
        super().enviar(tokens, titulo, cuerpo, datos)
        return [t for t in tokens if t in self.invalidos]


@pytest.fixture
def escenario(client):
    """Usuario con un Chevrolet Sail a 44.700 km: el aceite (último a los 40.000) vence a los 45.000."""
    uid = f"rec-{uuid.uuid4().hex[:8]}"
    vid = str(uuid.uuid4())
    client.post("/api/sync", headers=auth(uid), json={
        "vehiculos": [{"id": vid, "actualizado_en": T0, "plan_codigo": "chevrolet-sail-1.5-gasolina-mt-2015-2024",
                       "marca": "Chevrolet", "modelo": "Sail", "anio": 2018, "km_actual": 44700}],
        "lecturas": [{"id": str(uuid.uuid4()), "actualizado_en": T0, "vehiculo_id": vid, "km": 44700, "fecha": "2026-06-10"}],
        "mantenimientos": [{"id": str(uuid.uuid4()), "actualizado_en": T0, "vehiculo_id": vid, "fecha": "2026-03-01",
                            "km": 40000, "componentes": ["aceite_motor"]}],
    }).raise_for_status()
    client.post("/api/dispositivos", headers=auth(uid), json={"token": f"token-{uid}", "plataforma": "android"}).raise_for_status()
    return uid, vid


def procesar(vid, ahora, notificador=None):
    notificador = notificador or NotificadorPrueba()
    with SessionLocal() as session:
        vehiculo = session.get(VehiculoUsuario, vid)
        enviados = Programador(session, notificador).procesar_vehiculo(vehiculo, ahora)
    return enviados, notificador


def configurar(client, uid, vid, **campos):
    client.post("/api/sync", headers=auth(uid), json={"configuraciones": [
        {"id": vid, "vehiculo_id": vid, "actualizado_en": datetime.now(timezone.utc).isoformat(), **campos}
    ]}).raise_for_status()


def test_solo_a_la_hora_elegida(escenario):
    _, vid = escenario
    assert procesar(vid, A_LAS_8 - timedelta(hours=1))[0] == 0
    enviados, n = procesar(vid, A_LAS_8)
    assert enviados == 1
    tokens, titulo, cuerpo, datos = n.enviados[0]
    assert titulo == "Mantenimiento de Chevrolet Sail"
    assert "Aceite de motor (faltan ~300 km)" in cuerpo
    assert datos == {"tipo": "mantenimiento", "vehiculo_id": vid}
    assert len(tokens) == 1


def test_no_repite_el_mismo_dia_y_repite_a_los_3_dias(escenario):
    _, vid = escenario
    assert procesar(vid, A_LAS_8)[0] == 1
    assert procesar(vid, A_LAS_8 + timedelta(minutes=15))[0] == 0
    assert procesar(vid, A_LAS_8 + timedelta(days=2))[0] == 0
    assert procesar(vid, A_LAS_8 + timedelta(days=3))[0] == 1


def test_estima_km_con_el_promedio(client, escenario):
    uid, vid = escenario
    # Sin repetir y con anticipación mínima: no toca nada hoy…
    configurar(client, uid, vid, km_antes=0, dias_antes=0, repetir_dias=None)
    assert procesar(vid, A_LAS_8)[0] == 0
    # …pero con 50 km/día (1.550 km en 31 días) en 10 días más estará a ~45.200 y el aceite estará vencido
    client.post("/api/sync", headers=auth(uid), json={"lecturas": [
        {"id": str(uuid.uuid4()), "actualizado_en": T0, "vehiculo_id": vid, "km": 43150, "fecha": "2026-05-10"}
    ]}).raise_for_status()
    enviados, n = procesar(vid, A_LAS_8 + timedelta(days=10))
    assert enviados == 1
    assert "Aceite de motor" in n.enviados[0][2]


def test_silenciados_y_pospuestos(client, escenario):
    uid, vid = escenario
    configurar(client, uid, vid, silenciados=["aceite_motor"], pospuestos={"filtro_aceite": "2026-06-20"})
    enviados, n = procesar(vid, A_LAS_8)
    cuerpo = n.enviados[0][2] if enviados else ""
    assert "Aceite de motor" not in cuerpo and "Filtro de aceite" not in cuerpo


def test_desactivado(client, escenario):
    uid, vid = escenario
    configurar(client, uid, vid, activo=False)
    assert procesar(vid, A_LAS_8)[0] == 0


def test_hora_y_zona_del_usuario(client, escenario):
    uid, vid = escenario
    client.patch("/api/yo", headers=auth(uid), json={"zona_horaria": "Europe/Madrid"}).raise_for_status()
    configurar(client, uid, vid, hora=20)
    assert procesar(vid, A_LAS_8)[0] == 0
    assert procesar(vid, datetime(2026, 6, 15, 18, 0, tzinfo=timezone.utc))[0] == 1  # 20:00 en Madrid (UTC+2)


def test_registrar_el_mantenimiento_detiene_el_aviso(client, escenario):
    uid, vid = escenario
    client.post("/api/sync", headers=auth(uid), json={
        "mantenimientos": [{"id": str(uuid.uuid4()), "actualizado_en": T0, "vehiculo_id": vid, "fecha": "2026-06-14",
                            "km": 44700, "componentes": ["aceite_motor", "filtro_aceite"]}],
    }).raise_for_status()
    enviados, n = procesar(vid, A_LAS_8)
    assert enviados == 0 or "aceite" not in n.enviados[0][2].lower()


def test_pide_km_si_no_se_actualiza_hace_un_mes(escenario):
    _, vid = escenario
    enviados, n = procesar(vid, A_LAS_8 + timedelta(days=31))
    tipos = [d["tipo"] for _, _, _, d in n.enviados]
    assert "pedir_km" in tipos
    # No lo vuelve a pedir al día siguiente
    _, n2 = procesar(vid, A_LAS_8 + timedelta(days=32))
    assert "pedir_km" not in [d["tipo"] for _, _, _, d in n2.enviados]


def test_borra_tokens_invalidos(escenario):
    uid, vid = escenario
    procesar(vid, A_LAS_8, NotificadorPrueba(invalidos=[f"token-{uid}"]))
    with SessionLocal() as session:
        assert session.scalar(select(Dispositivo).where(Dispositivo.token_fcm == f"token-{uid}")) is None


def test_bandeja(client, escenario):
    uid, vid = escenario
    procesar(vid, A_LAS_8)
    bandeja = client.get("/api/notificaciones", headers=auth(uid)).json()
    assert len(bandeja) == 1 and bandeja[0]["leida"] is False
    assert client.post(f"/api/notificaciones/{bandeja[0]['id']}/leida", headers=auth(uid)).status_code == 204
    assert client.get("/api/notificaciones", headers=auth(uid)).json()[0]["leida"] is True
    # Otro usuario no puede tocarla
    assert client.post(f"/api/notificaciones/{bandeja[0]['id']}/leida", headers=auth("otro")).status_code == 404


def test_token_cambia_de_cuenta(client):
    token = f"compartido-{uuid.uuid4().hex}"
    client.post("/api/dispositivos", headers=auth("cuenta-a"), json={"token": token, "plataforma": "android"})
    client.post("/api/dispositivos", headers=auth("cuenta-b"), json={"token": token, "plataforma": "android"})
    with SessionLocal() as session:
        assert len(session.scalars(select(Dispositivo).where(Dispositivo.token_fcm == token)).all()) == 1
    # cuenta-a ya no es dueña: no puede quitarlo
    client.delete(f"/api/dispositivos/{token}", headers=auth("cuenta-a"))
    with SessionLocal() as session:
        assert session.scalar(select(Dispositivo).where(Dispositivo.token_fcm == token)) is not None


def test_config_debe_tener_id_del_vehiculo(client, escenario):
    uid, vid = escenario
    otro_id = str(uuid.uuid4())
    r = client.post("/api/sync", headers=auth(uid), json={"configuraciones": [
        {"id": otro_id, "vehiculo_id": vid, "actualizado_en": T0}
    ]}).json()
    assert r["rechazados"] == [otro_id]


def test_ejecutar_procesa_todos(escenario):
    with SessionLocal() as session:
        assert Programador(session, NotificadorPrueba()).ejecutar(A_LAS_8) >= 1
