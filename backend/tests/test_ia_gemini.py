"""Proveedor Gemini con un cliente falso con la forma del SDK google-genai (no consume cuota)."""

from types import SimpleNamespace as NS

import httpx
import pytest
from google.genai import types

from app import ia, ia_gemini
from app.config import settings
from app.ia_gemini import ProveedorGemini
from tests.test_ia import resultado, version

REDIRECCION = "https://vertexaisearch.cloud.google.com/grounding-api-redirect/abc123"
URL_REAL = "https://fabricante.example/manual-suzuki.pdf"


def respuesta(texto="", fuentes=(), parsed=None, fin=types.FinishReason.STOP, bloqueo=None):
    chunks = [NS(web=NS(uri=u, title="fabricante.example")) for u in fuentes]
    candidato = NS(finish_reason=fin, grounding_metadata=NS(grounding_chunks=chunks) if chunks else None)
    return NS(text=texto, candidates=[candidato], parsed=parsed, prompt_feedback=NS(block_reason=bloqueo) if bloqueo else None)


class GeminiFalso:
    def __init__(self, *respuestas):
        self.respuestas = list(respuestas)
        self.llamadas: list[dict] = []
        self.models = NS(generate_content=self._generar)

    def _generar(self, **kw):
        self.llamadas.append(kw)
        return self.respuestas.pop(0)


def proveedor(*respuestas):
    cliente = GeminiFalso(*respuestas)
    return ProveedorGemini(cliente, "gemini-3.8-flash", resolver=lambda u: URL_REAL if u == REDIRECCION else u), cliente


def test_investigar_usa_busqueda_de_google_y_resuelve_fuentes():
    p, cliente = proveedor(respuesta("Aceite cada 10.000 km o 12 meses.", fuentes=[REDIRECCION]))
    inv = p.investigar("Suzuki", "Swift", 2020)

    assert inv.urls == {URL_REAL}
    assert inv.notas.startswith("Aceite cada 10.000 km") and f"- {URL_REAL}" in inv.notas
    llamada = cliente.llamadas[0]
    assert llamada["model"] == "gemini-3.8-flash"
    assert llamada["config"].tools[0].google_search is not None
    assert "Suzuki Swift 2020" in llamada["contents"]


def test_investigar_sin_texto_o_bloqueado():
    with pytest.raises(ia.ErrorIA, match="no produjo notas"):
        proveedor(respuesta(""))[0].investigar("Suzuki", "Swift", 2020)
    with pytest.raises(ia.ErrorIA, match="cortó"):
        proveedor(respuesta("x", fin=types.FinishReason.SAFETY))[0].investigar("Suzuki", "Swift", 2020)
    with pytest.raises(ia.ErrorIA, match="bloqueó"):
        proveedor(respuesta("x", bloqueo="OTHER"))[0].investigar("Suzuki", "Swift", 2020)


def test_extraer_con_salida_estructurada():
    esperado = resultado(version())
    p, cliente = proveedor(respuesta(parsed=esperado))
    assert p.extraer("Suzuki", "Swift", 2020, "notas", []) == esperado
    config = cliente.llamadas[0]["config"]
    assert config.response_mime_type == "application/json" and config.response_schema is ia.ResultadoIA


def test_extraer_desde_texto_si_no_viene_parseado():
    esperado = resultado(version())
    p, _ = proveedor(respuesta(esperado.model_dump_json(), parsed=None))
    assert p.extraer("Suzuki", "Swift", 2020, "notas", []) == esperado
    p, _ = proveedor(respuesta("{no es json", parsed=None))
    with pytest.raises(ia.ErrorIA, match="no devolvió un plan válido"):
        p.extraer("Suzuki", "Swift", 2020, "notas", [])


def test_flujo_completo_con_validacion():
    """Las fuentes resueltas pasan la validación de "fuentes inventadas"."""
    p, _ = proveedor(
        respuesta("Notas del manual.", fuentes=[REDIRECCION]),
        respuesta(parsed=resultado(version(), fuentes=[URL_REAL])),
    )
    inv = p.investigar("suzuki", "Swift", 2020)
    res = p.extraer("suzuki", "Swift", 2020, inv.notas, [])
    plan = ia.validar(res, "suzuki", "Swift", 2020, {"aceite_motor", "filtro_aceite", "filtro_aire", "bujias",
                      "liquido_frenos"}, inv.urls, set(), generado_por=p.nombre,
                      nivel_de=lambda u: "oficial" if "fabricante.example" in u else "desconocida").planes[0]
    assert plan.fuentes == [URL_REAL]
    assert plan.confianza == 0.8
    assert "(gemini-3.8-flash)" in plan.notas


def test_resolver_url(monkeypatch):
    assert ia_gemini.resolver_url(URL_REAL) == URL_REAL  # no es redirección: no hace petición

    def falso_get(url, **kw):
        return httpx.Response(302, headers={"location": URL_REAL}, request=httpx.Request("GET", url))
    monkeypatch.setattr(ia_gemini.httpx, "get", falso_get)
    assert ia_gemini.resolver_url(REDIRECCION) == URL_REAL

    def sin_red(url, **kw):
        raise httpx.ConnectError("sin red")
    monkeypatch.setattr(ia_gemini.httpx, "get", sin_red)
    assert ia_gemini.resolver_url(REDIRECCION) == REDIRECCION


def test_crear_proveedor_segun_configuracion(monkeypatch):
    monkeypatch.setattr(settings, "ia_proveedor", "gemini")
    monkeypatch.setattr(settings, "gemini_api_key", "")
    assert ia.crear_proveedor() is None
    monkeypatch.setattr(settings, "gemini_api_key", "clave-falsa")
    p = ia.crear_proveedor()
    assert isinstance(p, ProveedorGemini) and p.nombre == settings.ia_modelo_gemini

    monkeypatch.setattr(settings, "ia_proveedor", "anthropic")
    monkeypatch.setattr(settings, "anthropic_api_key", "clave-falsa")
    assert isinstance(ia.crear_proveedor(), ia.ProveedorAnthropic)


def test_investigar_menciona_sitios_oficiales():
    p, cliente = proveedor(respuesta("notas"))
    p.investigar("Suzuki", "Swift", 2020, oficiales=["globalsuzuki.com"], bloqueados=["facebook.com"])
    assert "globalsuzuki.com" in cliente.llamadas[0]["contents"]
