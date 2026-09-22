import json
import uuid

import pytest

from app.config import settings

CLAVE = "clave-admin-test"


@pytest.fixture
def admin(client, monkeypatch):
    monkeypatch.setattr(settings, "admin_clave", CLAVE)
    return ("admin", CLAVE)


@pytest.fixture
def plan_ia(client, admin):
    """Un plan generado_ia propio de cada test, cargado con el importador del panel."""
    modelo = f"Prueba{uuid.uuid4().hex[:6]}"
    codigo = f"kia-{modelo.lower()}-1.4-gasolina-mt-2019-2023"
    paquete = {"formato": 1, "version_datos": 0, "componentes": [], "planes": [{
        "codigo": codigo, "marca": "Kia", "modelo": modelo, "anio_desde": 2019, "anio_hasta": 2023,
        "motor": "1.4 gasolina", "combustible": "gasolina", "transmision": "manual",
        "estado": "generado_ia", "confianza": 0.6, "fuentes": ["https://fuente.example/manual"], "notas": None,
        "items": [
            {"componente": "aceite_motor", "accion": "cambiar", "km": 5000, "meses": 6},
            {"componente": "filtro_aire", "accion": "cambiar", "km": 15000},
        ],
    }]}
    r = client.post("/admin/importar", auth=admin, data={"json": json.dumps(paquete)})
    assert "Importados 1 planes" in r.text
    return codigo, modelo


def formulario(accion="guardar", **cambios):
    datos = {
        "accion": accion, "motor": "1.4 gasolina", "combustible": "gasolina", "transmision": "manual",
        "anio_desde": "2019", "anio_hasta": "2023", "confianza": "0.6", "notas": "", "fuentes": "https://fuente.example/manual",
        "i_componente": ["aceite_motor", "filtro_aire", ""], "i_accion": ["cambiar", "cambiar", "cambiar"],
        "i_km": ["5.000", "15000", ""], "i_meses": ["6", "", ""], "i_severo": ["", "", ""],
        "i_espec": ["5W-30", "", ""], "i_notas": ["", "", ""],
    }
    datos.update(cambios)
    return datos


def test_panel_deshabilitado_sin_clave(client, monkeypatch):
    monkeypatch.setattr(settings, "admin_clave", "")
    assert client.get("/admin", auth=("admin", "x")).status_code == 404


def test_requiere_credenciales(client, admin):
    assert client.get("/admin").status_code == 401
    assert client.get("/admin", auth=("admin", "incorrecta")).status_code == 401
    assert client.get("/admin", auth=("otro", CLAVE)).status_code == 401


def test_paginas(client, admin, plan_ia):
    codigo, modelo = plan_ia
    for url in ["/admin", "/admin/planes", "/admin/planes?estado=generado_ia&q=kia", "/admin/trabajos", "/admin/importar"]:
        assert client.get(url, auth=admin).status_code == 200, url
    detalle = client.get(f"/admin/planes/{codigo}", auth=admin)
    assert detalle.status_code == 200 and modelo in detalle.text
    assert modelo in client.get("/admin", auth=admin).text  # aparece en "por revisar"
    assert client.get("/admin/planes/no-existe", auth=admin).status_code == 404


def test_formulario_desde_otro_sitio_rechazado(client, admin, plan_ia):
    codigo, _ = plan_ia
    r = client.post(f"/admin/planes/{codigo}", auth=admin, data=formulario(), headers={"Origin": "https://malicioso.example"})
    assert r.status_code == 403


def test_editar_y_verificar(client, admin, plan_ia):
    codigo, modelo = plan_ia
    version_antes = client.get(f"/api/planes/{codigo}").json()["version_datos"]
    datos = formulario("verificar", i_componente=["aceite_motor", "", "bujias"], i_km=["7000", "15000", "40000"])
    r = client.post(f"/admin/planes/{codigo}", auth=admin, data=datos, follow_redirects=False)
    assert r.status_code == 303

    plan = client.get(f"/api/planes/{codigo}").json()
    assert (plan["estado"], plan["confianza"]) == ("verificado", 1.0)
    assert [(i["componente"], i["km"]) for i in plan["items"]] == [("aceite_motor", 7000), ("bujias", 40000)]
    assert plan["items"][0]["espec"] == "5W-30"
    assert plan["version_datos"] > version_antes  # las apps lo reciben al sincronizar


def test_errores_de_validacion_no_guardan(client, admin, plan_ia):
    codigo, _ = plan_ia
    r = client.post(f"/admin/planes/{codigo}", auth=admin, data=formulario(i_km=["-5", "15000", ""]))
    assert r.status_code == 200 and "Fila 1" in r.text
    r = client.post(f"/admin/planes/{codigo}", auth=admin, data=formulario(anio_desde="2025"))
    assert "año desde" in r.text
    assert client.get(f"/api/planes/{codigo}").json()["items"][0]["km"] == 5000


def test_rechazar_saca_el_plan_de_las_busquedas_y_avisa_a_las_apps(client, admin, plan_ia):
    codigo, modelo = plan_ia
    version_antes = client.get(f"/api/planes/{codigo}").json()["version_datos"]
    client.post(f"/admin/planes/{codigo}", auth=admin, data=formulario("rechazar"))

    assert client.get("/api/planes/buscar", params={"marca": "Kia", "modelo": modelo, "anio": 2020}).json() == []
    delta = client.get("/api/paquete", params={"desde": version_antes}).json()["planes"]
    assert [p["estado"] for p in delta if p["codigo"] == codigo] == ["rechazado"]
    assert codigo not in [p["codigo"] for p in client.get("/api/paquete").json()["planes"]]


def test_importar_json_invalido(client, admin):
    r = client.post("/admin/importar", auth=admin, data={"json": "{no es json"})
    assert "Paquete inválido" in r.text


# --- Fuentes y planes en revisión ---


def test_administrar_fuentes(client, admin):
    r = client.post("/admin/fuentes", auth=admin, data={"dominio": "https://www.KIA.com.ec/servicio", "nivel": "oficial",
                                                        "marca": "Kia"}, follow_redirects=False)
    assert r.status_code == 303
    pagina = client.get("/admin/fuentes", auth=admin).text
    assert "<td>kia.com.ec</td>" in pagina  # se guarda normalizado: sin www, sin ruta, en minúsculas

    assert "dominio válido" in client.post("/admin/fuentes", auth=admin, data={"dominio": "nada", "nivel": "oficial"}).text
    client.post("/admin/fuentes/kia.com.ec/eliminar", auth=admin)
    assert "<td>kia.com.ec</td>" not in client.get("/admin/fuentes", auth=admin).text


def test_aprobar_plan_en_revision_lo_publica(client, admin, plan_ia):
    from app.db import SessionLocal
    from app.models import Plan, TrabajoIA

    codigo, modelo = plan_ia
    with SessionLocal() as session:  # simula lo que deja el trabajador IA cuando no hay fuentes confiables
        session.query(Plan).filter(Plan.codigo == codigo).one().estado = "en_revision"
        session.add(TrabajoIA(id=str(uuid.uuid4()), marca="Kia", modelo=modelo, anio=2020, clave=f"k|{modelo}|2020",
                              estado="en_revision", planes=[codigo]))
        session.commit()
    assert client.get("/api/planes/buscar", params={"marca": "Kia", "modelo": modelo, "anio": 2020}).json() == []
    pagina = client.get(f"/admin/planes/{codigo}", auth=admin).text
    assert "no se muestra en la app" in pagina and 'class="chip desconocida"' in pagina
    assert modelo in client.get("/admin/planes?estado=por_revisar", auth=admin).text

    client.post(f"/admin/planes/{codigo}", auth=admin, data=formulario("verificar"))

    assert client.get("/api/planes/buscar", params={"marca": "Kia", "modelo": modelo, "anio": 2020}).json()
    with SessionLocal() as session:
        assert session.query(TrabajoIA).filter(TrabajoIA.modelo == modelo).one().estado == "completado"
