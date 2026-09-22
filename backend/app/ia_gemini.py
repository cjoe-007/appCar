"""Proveedor de IA con Google Gemini (tiene nivel gratuito). Mismos dos pasos que con Claude (ver `app.ia`):

1. Investigación con la herramienta de búsqueda de Google ("grounding").
2. Extracción con salida estructurada (JSON validado contra `ResultadoIA`).

Las fuentes que devuelve la búsqueda suelen ser enlaces de redirección de Google; se resuelven a la URL real
para guardarlas y para que la validación pueda descartar fuentes inventadas.
"""

import logging
from collections.abc import Callable

import httpx
from google.genai import types
from pydantic import ValidationError

from app.ia import (
    SISTEMA_EXTRACCION,
    SISTEMA_INVESTIGACION,
    ErrorIA,
    Investigacion,
    ResultadoIA,
    _prompt_extraccion,
    _prompt_investigacion,
)
from app.schemas import ComponenteSchema

log = logging.getLogger("appcar.ia")

# Motivos de corte que significan que el modelo no respondió de verdad.
_BLOQUEOS = {
    types.FinishReason.SAFETY,
    types.FinishReason.RECITATION,
    types.FinishReason.BLOCKLIST,
    types.FinishReason.PROHIBITED_CONTENT,
    types.FinishReason.SPII,
}


def resolver_url(uri: str) -> str:
    """Enlace de redirección de la búsqueda de Google → URL real. Si no se puede, devuelve el enlace tal cual."""
    if "grounding-api-redirect" not in uri:
        return uri
    try:
        r = httpx.get(uri, follow_redirects=False, timeout=10)
        return r.headers.get("location", uri) if r.is_redirect else uri
    except httpx.HTTPError:
        return uri


def _verificar(respuesta) -> None:
    bloqueo = getattr(getattr(respuesta, "prompt_feedback", None), "block_reason", None)
    if bloqueo:
        raise ErrorIA(f"Gemini bloqueó la solicitud ({bloqueo}).")
    for c in respuesta.candidates or []:
        if c.finish_reason in _BLOQUEOS:
            raise ErrorIA(f"Gemini cortó la respuesta ({c.finish_reason}).")


class ProveedorGemini:
    def __init__(self, cliente, modelo: str, resolver: Callable[[str], str] = resolver_url):
        self.cliente = cliente
        self.nombre = modelo
        self.resolver = resolver

    def investigar(self, marca: str, modelo: str, anio: int, oficiales=(), bloqueados=()) -> Investigacion:
        # La búsqueda de Google en Gemini no permite excluir dominios: los `bloqueados` se descartan al validar.
        r = self.cliente.models.generate_content(
            model=self.nombre,
            contents=_prompt_investigacion(marca, modelo, anio, list(oficiales)),
            config=types.GenerateContentConfig(
                system_instruction=SISTEMA_INVESTIGACION,
                tools=[types.Tool(google_search=types.GoogleSearch())],
            ),
        )
        _verificar(r)
        texto = (r.text or "").strip()
        if not texto:
            raise ErrorIA("La búsqueda no produjo notas.")

        urls: set[str] = set()
        for candidato in r.candidates or []:
            metadatos = candidato.grounding_metadata
            for fragmento in (metadatos.grounding_chunks or []) if metadatos else []:
                if fragmento.web and fragmento.web.uri:
                    urls.add(self.resolver(fragmento.web.uri))
        # Gemini no siempre escribe las URLs en el texto: se agregan para que el paso 2 pueda citarlas.
        if urls:
            texto += "\n\nFuentes consultadas:\n" + "\n".join(f"- {u}" for u in sorted(urls))
        return Investigacion(notas=texto, urls=urls)

    def extraer(
        self, marca: str, modelo: str, anio: int, notas: str, componentes: list[ComponenteSchema]
    ) -> ResultadoIA:
        r = self.cliente.models.generate_content(
            model=self.nombre,
            contents=_prompt_extraccion(marca, modelo, anio, notas, componentes),
            config=types.GenerateContentConfig(
                system_instruction=SISTEMA_EXTRACCION,
                response_mime_type="application/json",
                response_schema=ResultadoIA,
            ),
        )
        _verificar(r)
        if isinstance(r.parsed, ResultadoIA):
            return r.parsed
        try:
            return ResultadoIA.model_validate_json(r.text or "")
        except ValidationError as e:
            raise ErrorIA(f"La extracción no devolvió un plan válido: {e.error_count()} errores.") from e
