"""Búsqueda con IA del plan de mantenimiento de un vehículo que no está en la BD.

Hay dos proveedores intercambiables (IA_PROVEEDOR): Claude (este módulo) y Gemini (`app.ia_gemini`).
Ambos siguen los mismos dos pasos, cada uno una llamada al modelo:
1. `investigar`: con búsqueda y lectura web, encuentra el manual del propietario o fuentes confiables y escribe
   notas con los intervalos que encontró y de dónde salieron.
2. `extraer`: convierte esas notas en un plan estructurado (salida validada con Pydantic) usando nuestro
   catálogo de componentes.

Después `validar` descarta lo que no tiene sentido (intervalos fuera de rango, componentes desconocidos, fuentes
que no aparecieron en la búsqueda o de sitios no confiables) y arma los `PlanSchema`:
- con alguna fuente oficial o confiable → `generado_ia` (se publica, con aviso en la app);
- sin ninguna → `en_revision` (no se publica hasta que un administrador lo apruebe).
Solo un administrador puede marcar un plan como `verificado`.
"""

import logging
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date
from collections.abc import Callable
from typing import Any, Literal, Protocol

from pydantic import BaseModel

from app.config import settings
from app.schemas import ComponenteSchema, ItemSchema, PlanSchema

log = logging.getLogger("appcar.ia")

BETA_FALLBACK = "server-side-fallback-2026-07-01"
MAX_CONTINUACIONES = 5  # reanudaciones por `pause_turn` (búsquedas largas)
# Tope de confianza de un plan de IA según la mejor fuente que lo respalda (nunca se presenta como verificado).
CONFIANZA_POR_FUENTE = {"oficial": 0.8, "confiable": 0.6, "desconocida": 0.4}

# Rangos razonables de intervalo en km por componente. Fuera de esto se asume un error de la IA.
RANGOS_KM: dict[str, tuple[int, int]] = {
    "aceite_motor": (3000, 25000),
    "filtro_aceite": (3000, 25000),
    "filtro_aire": (5000, 60000),
    "filtro_cabina": (5000, 50000),
    "filtro_combustible": (5000, 120000),
    "bujias": (10000, 200000),
    "liquido_frenos": (10000, 100000),
    "refrigerante": (20000, 250000),
    "aceite_transmision": (15000, 250000),
    "aceite_diferencial": (15000, 200000),
    "correa_distribucion": (40000, 200000),
    "correa_accesorios": (10000, 150000),
    "frenos": (5000, 40000),
    "llantas_rotacion": (5000, 20000),
    "alineacion_balanceo": (5000, 40000),
    "suspension": (5000, 60000),
    "bateria": (5000, 60000),
    "escape": (10000, 100000),
}
MIN_ITEMS = 4


class ErrorIA(Exception):
    """La IA no pudo completar la búsqueda (rechazo, respuesta vacía, etc.)."""


# --- Formato de la respuesta estructurada (paso 2) ---


class ItemIA(BaseModel):
    componente: str
    accion: Literal["cambiar", "inspeccionar", "ajustar"]
    km: int | None
    meses: int | None
    severo_km: int | None
    espec: str | None
    notas: str | None


class VersionIA(BaseModel):
    motor: str
    combustible: Literal["gasolina", "diesel", "hibrido", "electrico", "gas"]
    transmision: Literal["manual", "automatica"] | None
    anio_desde: int
    anio_hasta: int
    items: list[ItemIA]


class ResultadoIA(BaseModel):
    encontrado: bool
    motivo: str | None
    versiones: list[VersionIA]
    fuentes: list[str]
    confianza: float


@dataclass
class Investigacion:
    notas: str
    urls: set[str] = field(default_factory=set)  # URLs que realmente aparecieron en la búsqueda o lectura


@dataclass
class PlanesValidados:
    planes: list[PlanSchema]
    advertencias: list[str]
    fuentes: list[str]
    mejor_fuente: str = "desconocida"  # oficial | confiable | desconocida


# --- Prompts ---

SISTEMA_INVESTIGACION = """Eres un investigador de mantenimiento automotriz para una app usada en Ecuador y Latinoamérica.
Tu tarea: encontrar el plan de mantenimiento preventivo del fabricante para el vehículo indicado.

Busca primero el manual del propietario o la guía de garantía y mantenimiento del fabricante (preferiblemente de
Ecuador o Latinoamérica: los intervalos pueden diferir de EE. UU. o Europa). Si no está disponible, usa sitios de
concesionarios oficiales o fuentes técnicas confiables. No uses foros, redes sociales, videos ni sitios de venta
como fuente: sus datos no son verificables.

Escribe notas en español con:
- Las versiones del modelo para ese año (motor, combustible, transmisión) y el rango de años de esa generación.
- Para cada versión, los ítems de mantenimiento con intervalo en km y/o meses, intervalo para uso severo si existe,
  y especificaciones útiles (tipo y cantidad de aceite, tipo de bujías, etc.).
- La URL de la fuente de cada dato.

Si una fuente da intervalos en millas, conviértelos a km. Si no encuentras datos confiables, dilo claramente;
no completes con suposiciones."""

SISTEMA_EXTRACCION = """Conviertes notas de investigación sobre mantenimiento vehicular en un plan estructurado.

Reglas:
- Usa solo datos que estén en las notas. No agregues ítems ni intervalos que no aparezcan.
- `componente` debe ser uno de los códigos del catálogo. Si un ítem no encaja en ninguno, omítelo.
- `accion`: "cambiar" (reemplazo), "inspeccionar" (revisión) o "ajustar" (rotación, alineación, balanceo).
- `km` y `meses`: intervalo normal. `severo_km`: intervalo para uso severo, solo si las notas lo indican.
- Una entrada en `versiones` por cada combinación de motor/combustible/transmisión con plan distinto. Si el plan
  es el mismo para manual y automática, usa `transmision` null.
- `anio_desde`/`anio_hasta`: rango de años de la generación a la que aplica el plan.
- `fuentes`: las URLs de las notas que respaldan el plan.
- `confianza` (0 a 1): 0.8+ si viene del manual del fabricante, 0.5 si de fuentes secundarias coherentes,
  menos si hay contradicciones.
- Si las notas no tienen datos suficientes, `encontrado` = false y explica en `motivo`."""


def _prompt_investigacion(marca: str, modelo: str, anio: int, oficiales: list[str] = ()) -> str:
    texto = f"Vehículo: {marca} {modelo} {anio}. Encuentra su plan de mantenimiento preventivo."
    if oficiales:
        texto += f"\nSitios oficiales de {marca} (búscalos primero): {', '.join(oficiales)}."
    return texto


def _prompt_extraccion(marca: str, modelo: str, anio: int, notas: str, componentes: list[ComponenteSchema]) -> str:
    catalogo = "\n".join(f"- {c.codigo}: {c.nombre}" for c in componentes)
    return (
        f"Vehículo solicitado: {marca} {modelo} {anio}\n\n"
        f"Catálogo de componentes (usa exactamente estos códigos):\n{catalogo}\n\n"
        f"<notas>\n{notas}\n</notas>"
    )


# --- Proveedores ---


class ProveedorIA(Protocol):
    nombre: str  # se guarda en las notas del plan, p. ej. "gemini-3.8-flash"

    def investigar(
        self, marca: str, modelo: str, anio: int, oficiales: list[str] = (), bloqueados: list[str] = ()
    ) -> Investigacion:
        """`oficiales`: sitios del fabricante a buscar primero. `bloqueados`: dominios a no usar (si el proveedor
        permite filtrarlos en la búsqueda; si no, la validación los descarta igual)."""
        ...

    def extraer(
        self, marca: str, modelo: str, anio: int, notas: str, componentes: list[ComponenteSchema]
    ) -> ResultadoIA: ...


class ProveedorAnthropic:
    def __init__(self, cliente, modelo: str | None = None):
        self.cliente = cliente
        self.nombre = modelo or settings.ia_modelo

    def investigar(self, marca, modelo, anio, oficiales=(), bloqueados=()) -> Investigacion:
        return investigar(self.cliente, marca, modelo, anio, oficiales, bloqueados)

    def extraer(self, marca, modelo, anio, notas, componentes) -> ResultadoIA:
        return extraer(self.cliente, marca, modelo, anio, notas, componentes)


def ia_habilitada() -> bool:
    if settings.ia_proveedor == "gemini":
        return bool(settings.gemini_api_key)
    return bool(settings.anthropic_api_key)


def crear_proveedor() -> ProveedorIA | None:
    """El proveedor configurado en IA_PROVEEDOR, o None si falta su clave (IA deshabilitada)."""
    if not ia_habilitada():
        return None
    if settings.ia_proveedor == "gemini":
        from google import genai

        from app.ia_gemini import ProveedorGemini

        return ProveedorGemini(genai.Client(api_key=settings.gemini_api_key), settings.ia_modelo_gemini)
    import anthropic

    return ProveedorAnthropic(anthropic.Anthropic(api_key=settings.anthropic_api_key, timeout=600.0))


# --- Llamadas a Claude ---


def _urls_de(bloques: list[Any]) -> set[str]:
    """URLs de los resultados de búsqueda/lectura y de las citas. Se usan para descartar fuentes inventadas."""
    urls: set[str] = set()
    for b in bloques:
        tipo = getattr(b, "type", None)
        contenido = getattr(b, "content", None)
        if tipo == "web_search_tool_result" and isinstance(contenido, list):  # si es error, content es un objeto
            urls.update(r.url for r in contenido if getattr(r, "url", None))
        elif tipo == "web_fetch_tool_result" and getattr(contenido, "url", None):
            urls.add(contenido.url)
        for cita in getattr(b, "citations", None) or []:
            if getattr(cita, "url", None):
                urls.add(cita.url)
    return urls


def _verificar_rechazo(respuesta) -> None:
    if respuesta.stop_reason == "refusal":
        detalle = getattr(respuesta, "stop_details", None)
        raise ErrorIA(f"La IA declinó la solicitud ({getattr(detalle, 'category', None) or 'sin categoría'}).")


MAX_BLOQUEADOS = 64  # la búsqueda web acepta hasta 64 dominios por lista


def investigar(cliente, marca: str, modelo: str, anio: int, oficiales=(), bloqueados=()) -> Investigacion:
    mensajes: list[dict[str, Any]] = [
        {"role": "user", "content": _prompt_investigacion(marca, modelo, anio, list(oficiales))}
    ]
    busqueda: dict[str, Any] = {"type": "web_search_20260209", "name": "web_search", "max_uses": 8}
    lectura: dict[str, Any] = {"type": "web_fetch_20260209", "name": "web_fetch", "max_uses": 6}
    if bloqueados:
        busqueda["blocked_domains"] = lectura["blocked_domains"] = list(bloqueados)[:MAX_BLOQUEADOS]
    textos: list[str] = []
    urls: set[str] = set()
    for _ in range(MAX_CONTINUACIONES + 1):
        r = cliente.beta.messages.create(
            model=settings.ia_modelo,
            max_tokens=16000,
            betas=[BETA_FALLBACK],
            fallbacks="default",  # si el modelo declina, la API reintenta con otro modelo
            thinking={"type": "adaptive"},
            system=SISTEMA_INVESTIGACION,
            tools=[busqueda, lectura],
            messages=mensajes,
        )
        _verificar_rechazo(r)
        urls |= _urls_de(r.content)
        textos.extend(b.text for b in r.content if b.type == "text")
        if r.stop_reason != "pause_turn":
            break
        # Búsqueda larga: se reenvía el turno pausado y el servidor continúa donde quedó.
        mensajes.append({"role": "assistant", "content": r.content})
    else:
        raise ErrorIA("La búsqueda no terminó después de varias continuaciones.")

    notas = "\n".join(t for t in textos if t.strip()).strip()
    if not notas:
        raise ErrorIA("La búsqueda no produjo notas.")
    return Investigacion(notas=notas, urls=urls)


def extraer(cliente, marca: str, modelo: str, anio: int, notas: str, componentes: list[ComponenteSchema]) -> ResultadoIA:
    r = cliente.beta.messages.parse(
        model=settings.ia_modelo,
        max_tokens=16000,
        betas=[BETA_FALLBACK],
        fallbacks="default",
        system=SISTEMA_EXTRACCION,
        messages=[{"role": "user", "content": _prompt_extraccion(marca, modelo, anio, notas, componentes)}],
        output_format=ResultadoIA,
    )
    _verificar_rechazo(r)
    if r.parsed_output is None:
        raise ErrorIA(f"La extracción no devolvió un plan (stop_reason={r.stop_reason}).")
    return r.parsed_output


# --- Validación ---


def slug(texto: str) -> str:
    sin_tildes = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9.]+", "-", sin_tildes.lower()).strip("-")


def nombre_propio(texto: str) -> str:
    """"toyota" → "Toyota"; respeta lo que el usuario escribió con mayúsculas ("BMW", "CR-V")."""
    texto = " ".join(texto.split())
    return texto.title() if texto == texto.lower() else texto


def _validar_item(item: ItemIA, catalogo: set[str]) -> tuple[ItemSchema | None, str | None]:
    if item.componente not in catalogo:
        return None, f"componente desconocido '{item.componente}'"
    if item.km is None and item.meses is None:
        return None, f"{item.componente}: sin intervalo"
    minimo, maximo = RANGOS_KM.get(item.componente, (1000, 300000))
    if item.km is not None and not minimo <= item.km <= maximo:
        return None, f"{item.componente}: {item.km} km fuera de rango ({minimo}-{maximo})"
    if item.meses is not None and not 1 <= item.meses <= 120:
        return None, f"{item.componente}: {item.meses} meses fuera de rango"
    severo = item.severo_km
    if severo is not None and (item.km is None or not minimo // 2 <= severo <= item.km):
        severo = None  # un intervalo severo mayor al normal no tiene sentido: se descarta solo ese dato
    return ItemSchema(
        componente=item.componente,
        accion=item.accion,
        km=item.km,
        meses=item.meses,
        severo_km=severo,
        espec=item.espec[:200] if item.espec else None,
        notas=item.notas or None,
    ), None


def validar(
    resultado: ResultadoIA,
    marca: str,
    modelo: str,
    anio: int,
    catalogo: set[str],
    urls_vistas: set[str],
    codigos_existentes: set[str],
    generado_por: str = "IA",
    nivel_de: Callable[[str], str] = lambda url: "desconocida",
    exigir_fuente_confiable: bool = True,
) -> PlanesValidados:
    advertencias: list[str] = []
    fuentes = [u for u in dict.fromkeys(resultado.fuentes) if u in urls_vistas]
    if len(fuentes) < len(set(resultado.fuentes)):
        advertencias.append("Se descartaron fuentes que no aparecieron en la búsqueda.")
    descartadas = [u for u in fuentes if nivel_de(u) == "no_confiable"]
    if descartadas:
        advertencias.append(f"Se descartaron fuentes no confiables: {', '.join(descartadas)}")
        fuentes = [u for u in fuentes if u not in descartadas]
    niveles = {nivel_de(u) for u in fuentes}
    mejor = next((n for n in ("oficial", "confiable") if n in niveles), "desconocida")
    if not resultado.encontrado:
        advertencias.append(f"La IA no encontró datos suficientes: {resultado.motivo or 'sin detalle'}")
        return PlanesValidados([], advertencias, fuentes, mejor)

    confianza_base = max(0.0, min(resultado.confianza, CONFIANZA_POR_FUENTE[mejor]))
    estado = "generado_ia"
    if mejor == "desconocida":
        advertencias.append("Ninguna fuente es oficial ni está en la lista de confiables.")
        if exigir_fuente_confiable:
            estado = "en_revision"
    if not fuentes:
        confianza_base *= 0.6
    marca, modelo = nombre_propio(marca), nombre_propio(modelo)
    anio_max = date.today().year + 1

    planes: list[PlanSchema] = []
    for v in resultado.versiones:
        nombre = f"{v.motor} {v.transmision or ''}".strip()
        if not (1950 <= v.anio_desde <= v.anio_hasta <= anio_max) or not v.anio_desde <= anio <= v.anio_hasta:
            advertencias.append(f"Versión {nombre}: años {v.anio_desde}-{v.anio_hasta} no incluyen {anio}; descartada.")
            continue
        items: list[ItemSchema] = []
        vistos: set[str] = set()
        for i in v.items:
            item, problema = _validar_item(i, catalogo)
            if problema:
                advertencias.append(f"Versión {nombre}: {problema}")
            elif item.componente in vistos:
                advertencias.append(f"Versión {nombre}: {item.componente} repetido; se deja el primero")
            else:
                vistos.add(item.componente)
                items.append(item)
        if len(items) < MIN_ITEMS or "aceite_motor" not in vistos:
            advertencias.append(f"Versión {nombre}: plan incompleto (sin aceite de motor o muy pocos ítems); descartada.")
            continue

        transmision = {"manual": "mt", "automatica": "at"}.get(v.transmision or "", "")
        # Mismo formato que la semilla (p. ej. "toyota-corolla-1.8-gasolina-at-2014-2024"); el combustible no se
        # repite si ya viene en el nombre del motor.
        combustible = "" if v.combustible in slug(v.motor) else v.combustible
        base = slug(f"{marca}-{modelo}-{v.motor}-{combustible}-{transmision}-{v.anio_desde}-{v.anio_hasta}")
        base = re.sub(r"-+", "-", base)
        codigo, n = base, 2
        while codigo in codigos_existentes:
            codigo, n = f"{base}-{n}", n + 1
        codigos_existentes.add(codigo)

        planes.append(PlanSchema(
            codigo=codigo,
            marca=marca,
            modelo=modelo,
            anio_desde=v.anio_desde,
            anio_hasta=v.anio_hasta,
            motor=v.motor[:80],
            combustible=v.combustible,
            transmision=v.transmision,
            estado=estado,
            confianza=round(confianza_base * len(items) / max(len(v.items), 1), 2),
            fuentes=fuentes,
            notas=f"Plan generado por IA ({generado_por}) a partir de fuentes públicas. "
            "Revisar antes de marcarlo como verificado.",
            items=items,
        ))
    return PlanesValidados(planes, advertencias, fuentes, mejor)
