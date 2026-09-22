"""Talleres cercanos: OpenStreetMap (vía Overpass) + talleres aliados de nuestra BD.

Overpass es un servicio comunitario con política de uso justo: las consultas se agrupan por zona (celdas de
~5 km) y se guardan en caché `TALLERES_CACHE_HORAS`. Si Overpass no responde se devuelven solo los aliados.
"""

import logging
import math
import threading
import time
from collections.abc import Callable
from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.models import TallerAliado
from app.schemas import TallerOut, TalleresOut

log = logging.getLogger("appcar.talleres")

CELDA_GRADOS = 0.05  # ~5,5 km: consultas de puntos cercanos comparten caché
MAX_RESULTADOS = 150
MAX_CACHE = 2000  # zonas en memoria

TIPOS = {
    ("shop", "car_repair"): "Taller mecánico",
    ("shop", "tyres"): "Llantas",
    ("craft", "car_repair"): "Taller mecánico",
}
# service:vehicle:* de OpenStreetMap → nombre legible
SERVICIOS_OSM = {
    "oil_change": "Cambio de aceite",
    "brakes": "Frenos",
    "tyres": "Llantas",
    "wheel_alignment": "Alineación",
    "suspension": "Suspensión",
    "electrical": "Electricidad",
    "batteries": "Baterías",
    "air_conditioning": "Aire acondicionado",
    "diagnostics": "Diagnóstico",
    "transmission": "Transmisión",
    "engine": "Motor",
    "body_repair": "Latonería",
    "painting": "Pintura",
    "glass": "Vidrios",
    "exhaust": "Escape",
    "car_parts": "Repuestos",
}

Consultor = Callable[[str], dict[str, Any]]  # recibe la consulta Overpass QL, devuelve el JSON


def distancia_m(lat1: float, lon1: float, lat2: float, lon2: float) -> int:
    """Distancia en línea recta (fórmula de haversine)."""
    r = 6_371_000
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return round(2 * r * math.asin(math.sqrt(a)))


def consulta_overpass(lat: float, lon: float, radio_m: int) -> str:
    filtros = "\n".join(
        f'  nwr["{clave}"="{valor}"](around:{radio_m},{lat:.5f},{lon:.5f});' for clave, valor in TIPOS
    )
    return f"[out:json][timeout:25];\n(\n{filtros}\n);\nout center tags {MAX_RESULTADOS * 2};"


def consultar_overpass_http(consulta: str) -> dict[str, Any]:
    r = httpx.post(
        settings.overpass_url,
        data={"data": consulta},
        headers={"User-Agent": settings.overpass_user_agent},
        timeout=30,
    )
    r.raise_for_status()
    return r.json()


def _direccion(tags: dict[str, str]) -> str | None:
    calle = " ".join(x for x in (tags.get("addr:street"), tags.get("addr:housenumber")) if x)
    partes = [p for p in (calle, tags.get("addr:city")) if p]
    return ", ".join(partes) or tags.get("addr:full")


def taller_de_osm(elemento: dict[str, Any]) -> dict[str, Any] | None:
    """Elemento de Overpass → datos del taller (sin distancia). None si no tiene coordenadas."""
    tags = elemento.get("tags") or {}
    lat = elemento.get("lat", (elemento.get("center") or {}).get("lat"))
    lon = elemento.get("lon", (elemento.get("center") or {}).get("lon"))
    if lat is None or lon is None:
        return None
    tipo = next((nombre for (k, v), nombre in TIPOS.items() if tags.get(k) == v), "Taller")
    servicios = [n for clave, n in SERVICIOS_OSM.items() if tags.get(f"service:vehicle:{clave}") == "yes"]
    return {
        "id": f"osm:{elemento.get('type', 'node')}/{elemento.get('id')}",
        "origen": "osm",
        "nombre": tags.get("name") or tags.get("brand") or f"{tipo} (sin nombre)",
        "tipo": tipo,
        "lat": float(lat),
        "lon": float(lon),
        "direccion": _direccion(tags),
        "telefono": tags.get("phone") or tags.get("contact:phone"),
        "horario": tags.get("opening_hours"),
        "sitio_web": tags.get("website") or tags.get("contact:website"),
        "servicios": servicios,
    }


class CacheTalleres:
    """Caché en memoria por celda y radio. Suficiente con un solo proceso de API (como en docker-compose)."""

    def __init__(self, horas: float, maximo: int = MAX_CACHE):
        self.segundos = horas * 3600
        self.maximo = maximo
        self._datos: dict[tuple, tuple[float, list[dict[str, Any]]]] = {}
        self._lock = threading.Lock()

    def obtener(self, clave: tuple) -> list[dict[str, Any]] | None:
        with self._lock:
            valor = self._datos.get(clave)
            if valor is None or time.monotonic() - valor[0] > self.segundos:
                return None
            return valor[1]

    def guardar(self, clave: tuple, talleres: list[dict[str, Any]]) -> None:
        with self._lock:
            if len(self._datos) >= self.maximo:
                self._datos.pop(min(self._datos, key=lambda k: self._datos[k][0]))  # descarta la más vieja
            self._datos[clave] = (time.monotonic(), talleres)


cache = CacheTalleres(settings.talleres_cache_horas)


def _talleres_osm(lat: float, lon: float, radio_m: int, consultor: Consultor) -> list[dict[str, Any]] | None:
    """Consulta por celda (centro de la celda + margen) para que puntos vecinos reutilicen el resultado."""
    celda_lat = round(lat / CELDA_GRADOS) * CELDA_GRADOS
    celda_lon = round(lon / CELDA_GRADOS) * CELDA_GRADOS
    clave = (round(celda_lat, 4), round(celda_lon, 4), radio_m)
    guardado = cache.obtener(clave)
    if guardado is not None:
        return guardado
    margen = distancia_m(lat, lon, celda_lat, celda_lon)
    try:
        datos = consultor(consulta_overpass(celda_lat, celda_lon, radio_m + margen))
    except Exception:  # noqa: BLE001 - Overpass caído, lento o con límite: se sigue con los aliados
        log.warning("Overpass no respondió", exc_info=True)
        return None
    talleres = [t for e in datos.get("elements", []) if (t := taller_de_osm(e))]
    cache.guardar(clave, talleres)
    return talleres


def buscar(
    session: Session, lat: float, lon: float, radio_km: float, consultor: Consultor = consultar_overpass_http
) -> TalleresOut:
    radio_m = int(radio_km * 1000)
    salida: list[TallerOut] = []

    for a in session.scalars(select(TallerAliado).where(TallerAliado.activo.is_(True))):
        d = distancia_m(lat, lon, a.lat, a.lon)
        if d <= radio_m:
            salida.append(TallerOut(
                id=f"aliado:{a.id}", origen="aliado", nombre=a.nombre, tipo="Taller aliado", lat=a.lat, lon=a.lon,
                distancia_m=d, direccion=a.direccion, telefono=a.telefono, horario=a.horario,
                sitio_web=a.sitio_web, servicios=a.servicios or [], notas=a.notas,
            ))

    osm = _talleres_osm(lat, lon, radio_m, consultor)
    for t in osm or []:
        d = distancia_m(lat, lon, t["lat"], t["lon"])
        if d <= radio_m:
            salida.append(TallerOut(**t, distancia_m=d))

    # Aliados primero; después por distancia.
    salida.sort(key=lambda t: (t.origen != "aliado", t.distancia_m))
    return TalleresOut(talleres=salida[:MAX_RESULTADOS], osm_disponible=osm is not None)
