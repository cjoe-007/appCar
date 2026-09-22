import json
from pathlib import Path

from app.semilla import ARCHIVO_SEMILLA

ASSET_APP = Path(__file__).resolve().parents[2] / "mobile" / "assets" / "paquete_base.json"


def test_health(client):
    assert client.get("/health").json() == {"ok": True}


def test_catalogo(client):
    marcas = client.get("/api/marcas").json()
    assert [m["nombre"] for m in marcas] == ["Chevrolet", "Hyundai", "Kia", "Toyota"]

    toyota = next(m for m in marcas if m["nombre"] == "Toyota")
    modelos = client.get(f"/api/marcas/{toyota['id']}/modelos").json()
    assert [m["nombre"] for m in modelos] == ["Corolla", "Hilux"]

    versiones = client.get(f"/api/modelos/{modelos[0]['id']}/versiones").json()
    assert versiones[0]["plan_codigo"] == "toyota-corolla-1.8-gasolina-at-2014-2024"


def test_buscar_plan_ignora_mayusculas(client):
    r = client.get("/api/planes/buscar", params={"marca": "toyota", "modelo": "COROLLA ", "anio": 2018})
    planes = r.json()
    assert len(planes) == 1
    assert planes[0]["codigo"] == "toyota-corolla-1.8-gasolina-at-2014-2024"
    assert planes[0]["items"]


def test_buscar_plan_fuera_de_rango(client):
    r = client.get("/api/planes/buscar", params={"marca": "Toyota", "modelo": "Corolla", "anio": 2005})
    assert r.json() == []


def test_calcular(client):
    r = client.post(
        "/api/mantenimiento/calcular",
        json={"plan_codigo": "chevrolet-sail-1.5-gasolina-mt-2015-2024", "km_actual": 40000},
    )
    datos = r.json()
    ahora = {i["componente"] for i in datos["items"] if i["estado"] == "ahora"}
    assert {"aceite_motor", "filtro_aire", "filtro_combustible", "liquido_frenos"} <= ahora
    estados = [i["estado"] for i in datos["items"]]
    assert estados == sorted(estados, key=["ahora", "proximo", "al_dia", "solo_tiempo"].index)


def test_paquete_incremental(client):
    completo = client.get("/api/paquete").json()
    semilla = {p["codigo"] for p in completo["planes"] if p["version_datos"] == 1}
    assert len(semilla) == 7  # los 7 planes de la semilla (otros tests pueden haber agregado más)
    ultima = completo["version_datos"]
    assert client.get("/api/paquete", params={"desde": ultima}).json()["planes"] == []


def test_admin_requiere_clave(client):
    assert client.post("/api/admin/paquete", json={}).status_code == 401


def test_admin_importa_y_sube_version(client):
    plan = client.get("/api/planes/kia-rio-1.4-gasolina-mt-2012-2023").json()
    plan["estado"] = "verificado"
    paquete = {"formato": 1, "version_datos": 0, "componentes": [], "planes": [plan]}
    antes = client.get("/api/paquete").json()["version_datos"]

    r = client.post("/api/admin/paquete", json=paquete, headers={"X-Admin-Key": "clave-test"})
    assert r.status_code == 200
    assert r.json()["version_datos"] == antes + 1

    delta = client.get("/api/paquete", params={"desde": antes}).json()
    assert [p["codigo"] for p in delta["planes"]] == ["kia-rio-1.4-gasolina-mt-2012-2023"]
    assert delta["planes"][0]["estado"] == "verificado"


def test_asset_de_la_app_igual_a_semilla():
    """La app trae la semilla incluida; ambas copias deben coincidir."""
    assert json.loads(ASSET_APP.read_text(encoding="utf-8")) == json.loads(ARCHIVO_SEMILLA.read_text(encoding="utf-8"))
