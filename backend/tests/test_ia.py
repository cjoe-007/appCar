"""Búsqueda con IA (fase 5). Se usa un cliente falso con la misma forma que el SDK de Anthropic: no gasta créditos."""

import uuid
from types import SimpleNamespace as NS

import pytest

from app import fuentes, ia, solicitudes_ia
from app.config import settings
from app.db import SessionLocal
from app.ia import ItemIA, ResultadoIA, VersionIA
from app.models import DominioFuente, TrabajoIA
from app.solicitudes_ia import MAX_INTENTOS, procesar_siguiente

CATALOGO = {"aceite_motor", "filtro_aceite", "filtro_aire", "bujias", "liquido_frenos", "frenos", "llantas_rotacion"}
URL_MANUAL = "https://fabricante.example/manual.pdf"
# En las pruebas, fabricante.example es el sitio oficial de la marca.
NIVEL_PRUEBA = fuentes.clasificador({"fabricante.example": "oficial", "foro.example": "no_confiable",
                                     "tecnica.example": "confiable"})


def item(componente, km=None, meses=None, severo=None, accion="cambiar"):
    return ItemIA(componente=componente, accion=accion, km=km, meses=meses, severo_km=severo, espec=None, notas=None)


def items_buenos():
    return [
        item("aceite_motor", 10000, 12, 5000),
        item("filtro_aceite", 10000, 12),
        item("filtro_aire", 20000),
        item("bujias", 100000),
        item("liquido_frenos", 40000, 24),
    ]


def version(motor="1.5 gasolina", desde=2018, hasta=2023, items=None, transmision="manual"):
    return VersionIA(motor=motor, combustible="gasolina", transmision=transmision, anio_desde=desde, anio_hasta=hasta,
                     items=items if items is not None else items_buenos())


def resultado(*versiones, fuentes=(URL_MANUAL,), confianza=0.9, encontrado=True):
    return ResultadoIA(encontrado=encontrado, motivo=None if encontrado else "sin datos", versiones=list(versiones),
                       fuentes=list(fuentes), confianza=confianza)


# --- Cliente falso ---


def texto(t, citas=()):
    return NS(type="text", text=t, citations=[NS(url=u) for u in citas])


def busqueda(*urls):
    return NS(type="web_search_tool_result", content=[NS(url=u) for u in urls])


def respuesta(*bloques, stop="end_turn"):
    return NS(content=list(bloques), stop_reason=stop, stop_details=None)


class ClienteFalso:
    def __init__(self, investigacion=None, extraccion=None, error=None):
        self.investigacion = list(investigacion or [respuesta(busqueda(URL_MANUAL), texto("Notas: aceite cada 10.000 km"))])
        self.extraccion = extraccion or resultado(version())
        self.error = error
        self.llamadas_create: list[dict] = []
        self.llamadas_parse: list[dict] = []
        self.beta = NS(messages=NS(create=self._create, parse=self._parse))

    def _create(self, **kw):
        self.llamadas_create.append({**kw, "messages": list(kw["messages"])})
        if self.error:
            raise self.error
        # La última respuesta se repite: la cola puede tener trabajos de otros tests.
        return self.investigacion.pop(0) if len(self.investigacion) > 1 else self.investigacion[0]

    def _parse(self, **kw):
        self.llamadas_parse.append(kw)
        if isinstance(self.extraccion, NS):
            return self.extraccion
        return NS(parsed_output=self.extraccion, stop_reason="end_turn", stop_details=None)


# --- validar ---


def validar(res, anio=2020, urls=frozenset({URL_MANUAL}), existentes=None, exigir=True):
    return ia.validar(res, "toyota", "Yaris", anio, CATALOGO, set(urls), existentes if existentes is not None else set(),
                      nivel_de=NIVEL_PRUEBA, exigir_fuente_confiable=exigir)


def test_validar_plan_correcto():
    v = validar(resultado(version()))
    plan = v.planes[0]
    assert plan.codigo == "toyota-yaris-1.5-gasolina-mt-2018-2023"
    assert (plan.marca, plan.modelo, plan.estado) == ("Toyota", "Yaris", "generado_ia")
    assert plan.confianza == 0.8  # la IA nunca pasa del tope, aunque diga 0.9
    assert plan.fuentes == [URL_MANUAL]
    assert len(plan.items) == 5 and v.advertencias == []


def test_validar_descarta_items_raros():
    malos = [*items_buenos(), item("turbo_magico", 5000), item("frenos", 900000, accion="inspeccionar"),
             item("llantas_rotacion"), item("aceite_motor", 7000)]
    plan = validar(resultado(version(items=malos))).planes[0]
    assert [i.componente for i in plan.items] == ["aceite_motor", "filtro_aceite", "filtro_aire", "bujias", "liquido_frenos"]
    assert plan.items[0].km == 10000  # el repetido no pisa al primero
    assert plan.confianza == round(0.8 * 5 / 9, 2)


def test_validar_severo_mayor_al_normal_se_ignora():
    items = items_buenos()
    items[0] = item("aceite_motor", 5000, 6, severo=10000)
    assert validar(resultado(version(items=items))).planes[0].items[0].severo_km is None


def test_validar_descarta_versiones_sin_el_anio_o_incompletas():
    v = validar(resultado(
        version(motor="1.3", desde=2010, hasta=2015),  # no incluye 2020
        version(motor="1.5 sin aceite", items=items_buenos()[1:]),  # sin aceite de motor
        version(motor="1.5"),
    ))
    assert [p.motor for p in v.planes] == ["1.5"]
    assert len(v.advertencias) == 2


def test_validar_fuentes_inventadas_no_cuentan():
    v = validar(resultado(version(), fuentes=["https://inventada.example/x"]))
    assert v.fuentes == [] and v.mejor_fuente == "desconocida"
    assert v.planes[0].estado == "en_revision"
    assert v.planes[0].confianza == round(0.4 * 0.6, 2)


# --- Nivel de confianza de las fuentes ---

FORO = "https://foro.example/hilo/123"
TECNICA = "https://tecnica.example/guia"
BLOG = "https://blog-desconocido.example/post"


def test_fuente_oficial_publica_con_confianza_alta():
    v = validar(resultado(version(), fuentes=[URL_MANUAL, BLOG]), urls={URL_MANUAL, BLOG})
    assert v.mejor_fuente == "oficial"
    assert (v.planes[0].estado, v.planes[0].confianza) == ("generado_ia", 0.8)


def test_solo_fuente_confiable_publica_con_menos_confianza():
    v = validar(resultado(version(), fuentes=[TECNICA]), urls={TECNICA})
    assert v.mejor_fuente == "confiable"
    assert (v.planes[0].estado, v.planes[0].confianza) == ("generado_ia", 0.6)


def test_fuentes_no_confiables_se_descartan_y_el_plan_queda_en_revision():
    v = validar(resultado(version(), fuentes=[FORO, BLOG]), urls={FORO, BLOG})
    assert v.fuentes == [BLOG]
    assert any("no confiables" in a for a in v.advertencias)
    assert (v.planes[0].estado, v.planes[0].confianza) == ("en_revision", 0.4)


def test_sin_exigir_fuente_confiable_se_publica_igual():
    v = validar(resultado(version(), fuentes=[BLOG]), urls={BLOG}, exigir=False)
    assert (v.planes[0].estado, v.planes[0].confianza) == ("generado_ia", 0.4)


@pytest.mark.parametrize(("url", "nivel"), [
    ("https://fabricante.example/manual.pdf", "oficial"),
    ("https://www.fabricante.example/x", "oficial"),
    ("https://soporte.fabricante.example/x", "oficial"),
    ("https://fabricante.example.estafa.com/x", "desconocida"),  # no es subdominio del oficial
    ("https://otrofabricante.example/x", "desconocida"),
    ("https://foro.example:8080/x", "no_confiable"),
    ("no es una url", "desconocida"),
])
def test_clasificador(url, nivel):
    assert NIVEL_PRUEBA(url) == nivel


def test_validar_codigo_unico_y_no_encontrado():
    existentes = {"toyota-yaris-1.5-gasolina-mt-2018-2023"}
    assert validar(resultado(version()), existentes=existentes).planes[0].codigo.endswith("-2023-2")
    v = validar(resultado(encontrado=False))
    assert v.planes == [] and "sin datos" in v.advertencias[0]


# --- investigar / extraer ---


def test_investigar_prioriza_oficiales_y_bloquea_no_confiables():
    cliente = ClienteFalso()
    ia.investigar(cliente, "Kia", "Picanto", 2019, oficiales=["kia.com"], bloqueados=["facebook.com", "reddit.com"])
    llamada = cliente.llamadas_create[0]
    assert "kia.com" in llamada["messages"][0]["content"]
    for herramienta in llamada["tools"]:
        assert herramienta["blocked_domains"] == ["facebook.com", "reddit.com"]


def test_investigar_usa_web_y_fallback_y_reanuda_pause_turn():
    cliente = ClienteFalso(investigacion=[
        respuesta(busqueda("https://a.example"), texto("parte 1"), stop="pause_turn"),
        respuesta(texto("parte 2", citas=["https://b.example"])),
    ])
    inv = ia.investigar(cliente, "Kia", "Picanto", 2019)
    assert inv.notas == "parte 1\nparte 2"
    assert inv.urls == {"https://a.example", "https://b.example"}

    primera, segunda = cliente.llamadas_create
    assert primera["fallbacks"] == "default" and primera["betas"] == [ia.BETA_FALLBACK]
    assert primera["model"] == "claude-opus-5"
    assert {t["type"] for t in primera["tools"]} == {"web_search_20260209", "web_fetch_20260209"}
    assert len(segunda["messages"]) == 2 and segunda["messages"][1]["role"] == "assistant"


def test_investigar_rechazo():
    cliente = ClienteFalso(investigacion=[NS(content=[], stop_reason="refusal", stop_details=NS(category="cyber"))])
    with pytest.raises(ia.ErrorIA, match="declinó"):
        ia.investigar(cliente, "Kia", "Picanto", 2019)


def test_extraer_sin_resultado_parseado():
    cliente = ClienteFalso(extraccion=NS(parsed_output=None, stop_reason="max_tokens", stop_details=None))
    with pytest.raises(ia.ErrorIA):
        ia.extraer(cliente, "Kia", "Picanto", 2019, "notas", [])


# --- API y trabajador ---


@pytest.fixture
def ia_activa(monkeypatch):
    monkeypatch.setattr(settings, "ia_proveedor", "anthropic")
    monkeypatch.setattr(settings, "anthropic_api_key", "clave-de-prueba")
    monkeypatch.setattr(settings, "ia_max_por_ip_hora", 1000)
    monkeypatch.setattr(solicitudes_ia, "SEGUNDOS_ENTRE_REINTENTOS", 0)
    with SessionLocal() as session:
        session.merge(DominioFuente(dominio="fabricante.example", nivel="oficial", marca="Kia"))
        session.commit()


def modelo_unico():
    return f"Modelo{uuid.uuid4().hex[:6]}"


def test_si_el_plan_existe_no_busca(client):
    r = client.post("/api/ia/solicitudes", json={"marca": "Toyota", "modelo": "Corolla", "anio": 2018})
    assert r.status_code == 200
    assert r.json()["id"] is None and r.json()["planes"][0]["codigo"].startswith("toyota-corolla")


@pytest.mark.parametrize("proveedor", ["gemini", "anthropic"])
def test_ia_deshabilitada_sin_clave(client, monkeypatch, proveedor):
    monkeypatch.setattr(settings, "ia_proveedor", proveedor)
    monkeypatch.setattr(settings, "gemini_api_key", "")
    monkeypatch.setattr(settings, "anthropic_api_key", "")
    r = client.post("/api/ia/solicitudes", json={"marca": "Kia", "modelo": modelo_unico(), "anio": 2020})
    assert r.status_code == 503


def test_solicitud_se_reutiliza_y_limite_por_ip(client, ia_activa, monkeypatch):
    modelo = modelo_unico()
    r1 = client.post("/api/ia/solicitudes", json={"marca": "Kia", "modelo": modelo, "anio": 2020})
    assert r1.status_code == 202 and r1.json()["estado"] == "pendiente"
    r2 = client.post("/api/ia/solicitudes", json={"marca": " kia ", "modelo": modelo.upper(), "anio": 2020})
    assert r2.json()["id"] == r1.json()["id"]

    monkeypatch.setattr(settings, "ia_max_por_ip_hora", 0)
    r3 = client.post("/api/ia/solicitudes", json={"marca": "Kia", "modelo": modelo_unico(), "anio": 2020})
    assert r3.status_code == 429


def _procesar_hasta(modelo, cliente):
    """Procesa la cola hasta que se procese el trabajo de este modelo (otros tests pueden dejar trabajos en cola)."""
    for _ in range(50):
        with SessionLocal() as session:
            if not procesar_siguiente(session, ia.ProveedorAnthropic(cliente)):
                return
            t = session.query(TrabajoIA).filter(TrabajoIA.modelo == modelo).one()
            if t.estado != "pendiente":
                return


def test_trabajo_completo_crea_plan_y_la_app_lo_recibe(client, ia_activa):
    modelo = modelo_unico()
    version_antes = client.get("/api/paquete", params={"desde": 10**6}).json()["version_datos"]
    trabajo_id = client.post("/api/ia/solicitudes", json={"marca": "Kia", "modelo": modelo, "anio": 2020}).json()["id"]

    _procesar_hasta(modelo, ClienteFalso())

    r = client.get(f"/api/ia/solicitudes/{trabajo_id}").json()
    assert r["estado"] == "completado"
    plan = r["planes"][0]
    assert plan["estado"] == "generado_ia" and plan["modelo"] == modelo and plan["fuentes"] == [URL_MANUAL]
    assert client.get("/api/planes/buscar", params={"marca": "kia", "modelo": modelo, "anio": 2020}).json()
    delta = client.get("/api/paquete", params={"desde": version_antes}).json()
    assert plan["codigo"] in [p["codigo"] for p in delta["planes"]]


def test_trabajo_sin_resultado(client, ia_activa):
    modelo = modelo_unico()
    trabajo_id = client.post("/api/ia/solicitudes", json={"marca": "Kia", "modelo": modelo, "anio": 2020}).json()["id"]
    _procesar_hasta(modelo, ClienteFalso(extraccion=resultado(encontrado=False)))
    assert client.get(f"/api/ia/solicitudes/{trabajo_id}").json()["estado"] == "sin_resultado"
    # No se vuelve a buscar enseguida
    r = client.post("/api/ia/solicitudes", json={"marca": "Kia", "modelo": modelo, "anio": 2020})
    assert r.json()["id"] == trabajo_id and r.status_code == 200


def test_trabajo_con_errores_reintenta_y_luego_falla(client, ia_activa):
    modelo = modelo_unico()
    trabajo_id = client.post("/api/ia/solicitudes", json={"marca": "Kia", "modelo": modelo, "anio": 2020}).json()["id"]
    cliente = ClienteFalso(error=RuntimeError("sin red"))
    for _ in range(MAX_INTENTOS):
        _procesar_hasta(modelo, cliente)
    with SessionLocal() as session:
        t = session.get(TrabajoIA, trabajo_id)
        assert (t.estado, t.intentos) == ("error", MAX_INTENTOS)
        assert "sin red" in t.error


def test_espera_antes_de_reintentar(client, ia_activa, monkeypatch):
    """Tras un error (p. ej. límite por minuto del nivel gratuito) no se reintenta enseguida."""
    monkeypatch.setattr(solicitudes_ia, "SEGUNDOS_ENTRE_REINTENTOS", 3600)
    modelo = modelo_unico()
    trabajo_id = client.post("/api/ia/solicitudes", json={"marca": "Kia", "modelo": modelo, "anio": 2020}).json()["id"]
    _procesar_hasta(modelo, ClienteFalso(error=RuntimeError("429 límite por minuto")))
    with SessionLocal() as session:
        assert session.get(TrabajoIA, trabajo_id).intentos == 1
        procesar_siguiente(session, ia.ProveedorAnthropic(ClienteFalso()))  # no debe tomar este trabajo todavía
        t = session.get(TrabajoIA, trabajo_id)
        session.refresh(t)
        assert (t.estado, t.intentos) == ("pendiente", 1)


def test_el_plan_dice_que_modelo_lo_genero(client, ia_activa):
    modelo = modelo_unico()
    trabajo_id = client.post("/api/ia/solicitudes", json={"marca": "Kia", "modelo": modelo, "anio": 2020}).json()["id"]
    _procesar_hasta(modelo, ClienteFalso())
    plan = client.get(f"/api/ia/solicitudes/{trabajo_id}").json()["planes"][0]
    assert "(claude-opus-5)" in plan["notas"]


def test_sin_fuentes_confiables_la_busqueda_queda_en_revision(client, ia_activa):
    modelo = modelo_unico()
    blog = "https://blog-desconocido.example/post"
    cliente = ClienteFalso(
        investigacion=[respuesta(busqueda(blog), texto("Notas de un blog"))],
        extraccion=resultado(version(), fuentes=[blog]),
    )
    trabajo_id = client.post("/api/ia/solicitudes", json={"marca": "Kia", "modelo": modelo, "anio": 2020}).json()["id"]
    _procesar_hasta(modelo, cliente)

    r = client.get(f"/api/ia/solicitudes/{trabajo_id}").json()
    assert r["estado"] == "en_revision" and r["planes"] == [] and "técnico" in r["mensaje"]
    # No se publica: ni búsqueda, ni paquete, ni consulta directa
    assert client.get("/api/planes/buscar", params={"marca": "Kia", "modelo": modelo, "anio": 2020}).json() == []
    with SessionLocal() as session:
        codigo = session.get(TrabajoIA, trabajo_id).planes[0]
    assert client.get(f"/api/planes/{codigo}").status_code == 404
    assert codigo not in [p["codigo"] for p in client.get("/api/paquete").json()["planes"]]
    # Repetir la solicitud no vuelve a gastar una búsqueda
    assert client.post("/api/ia/solicitudes", json={"marca": "Kia", "modelo": modelo, "anio": 2020}).json()["id"] == trabajo_id


def test_la_semilla_de_fuentes_se_carga(client):
    with SessionLocal() as session:
        nivel_de = fuentes.clasificador_bd(session)
        assert nivel_de("https://www.toyota.com.ec/mantenimiento") == "oficial"
        assert nivel_de("https://m.facebook.com/grupo") == "no_confiable"
        assert "toyota.com.ec" in fuentes.oficiales_de(session, "toyota")
