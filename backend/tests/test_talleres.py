import pytest

from app import talleres
from app.config import settings
from app.main import app
from app.routers.talleres import consultor_overpass

# Parque La Carolina, Quito
LAT, LON = -0.1807, -78.4822


def nodo(id_, lat, lon, **tags):
    return {"type": "node", "id": id_, "lat": lat, "lon": lon, "tags": tags}


def via(id_, lat, lon, **tags):
    return {"type": "way", "id": id_, "center": {"lat": lat, "lon": lon}, "tags": tags}


RESPUESTA_OSM = {"elements": [
    nodo(1, LAT + 0.01, LON, shop="car_repair", name="Mecánica Lejana"),  # ~1,1 km
    nodo(2, LAT + 0.001, LON, shop="car_repair", name="Mecánica Cercana", phone="+593 2 222 2222",
         **{"addr:street": "Av. Amazonas", "addr:housenumber": "N34-12", "addr:city": "Quito",
            "service:vehicle:oil_change": "yes", "service:vehicle:brakes": "yes", "opening_hours": "Mo-Fr 08:00-18:00"}),
    via(3, LAT - 0.003, LON + 0.002, shop="tyres"),  # sin nombre
    nodo(4, LAT + 0.2, LON, shop="car_repair", name="Muy lejos"),  # ~22 km: fuera del radio
    {"type": "node", "id": 5, "tags": {"shop": "car_repair"}},  # sin coordenadas
]}


class OverpassFalso:
    def __init__(self, respuesta=RESPUESTA_OSM, error=None):
        self.respuesta, self.error, self.consultas = respuesta, error, []

    def __call__(self, consulta):
        self.consultas.append(consulta)
        if self.error:
            raise self.error
        return self.respuesta


@pytest.fixture
def overpass():
    talleres.cache._datos.clear()
    falso = OverpassFalso()
    app.dependency_overrides[consultor_overpass] = lambda: falso
    yield falso
    app.dependency_overrides.pop(consultor_overpass, None)


def buscar(client, lat=LAT, lon=LON, radio_km=5):
    r = client.get("/api/talleres", params={"lat": lat, "lon": lon, "radio_km": radio_km})
    assert r.status_code == 200, r.text
    return r.json()


def test_distancia():
    assert talleres.distancia_m(0, 0, 1, 0) == pytest.approx(111_195, abs=5)
    assert talleres.distancia_m(LAT, LON, LAT, LON) == 0


def test_consulta_overpass():
    q = talleres.consulta_overpass(-0.18, -78.48, 5000)
    assert '[out:json]' in q and 'nwr["shop"="car_repair"](around:5000,-0.18000,-78.48000);' in q
    assert 'nwr["shop"="tyres"]' in q and "out center tags" in q


def test_taller_de_osm():
    t = talleres.taller_de_osm(RESPUESTA_OSM["elements"][1])
    assert t["id"] == "osm:node/2" and t["tipo"] == "Taller mecánico"
    assert t["direccion"] == "Av. Amazonas N34-12, Quito"
    assert t["telefono"] == "+593 2 222 2222" and t["horario"] == "Mo-Fr 08:00-18:00"
    assert t["servicios"] == ["Cambio de aceite", "Frenos"]
    sin_nombre = talleres.taller_de_osm(RESPUESTA_OSM["elements"][2])
    assert (sin_nombre["nombre"], sin_nombre["tipo"], sin_nombre["id"]) == ("Llantas (sin nombre)", "Llantas", "osm:way/3")
    assert talleres.taller_de_osm(RESPUESTA_OSM["elements"][4]) is None


def test_ordenados_por_distancia_y_dentro_del_radio(client, overpass):
    r = buscar(client)
    assert r["osm_disponible"] is True and "OpenStreetMap" in r["atribucion"]
    nombres = [t["nombre"] for t in r["talleres"] if t["origen"] == "osm"]
    assert nombres == ["Mecánica Cercana", "Llantas (sin nombre)", "Mecánica Lejana"]
    distancias = [t["distancia_m"] for t in r["talleres"]]
    assert distancias == sorted(distancias) and distancias[0] == pytest.approx(111, abs=2)


def test_cache_por_zona(client, overpass):
    buscar(client)
    buscar(client, lat=LAT + 0.005)  # a ~500 m: misma celda
    assert len(overpass.consultas) == 1
    buscar(client, radio_km=10)  # otro radio: otra consulta
    assert len(overpass.consultas) == 2


def test_overpass_caido_devuelve_aliados_y_reintenta(client, overpass, monkeypatch):
    overpass.error = RuntimeError("429 Too Many Requests")
    r = buscar(client)
    assert r["osm_disponible"] is False
    assert all(t["origen"] == "aliado" for t in r["talleres"])
    overpass.error = None
    assert buscar(client)["osm_disponible"] is True  # el error no quedó en caché


@pytest.mark.parametrize("params", [{"lat": 100, "lon": 0}, {"lat": 0, "lon": 0, "radio_km": 50}, {"lat": 0}])
def test_parametros_invalidos(client, overpass, params):
    assert client.get("/api/talleres", params=params).status_code == 422


# --- Talleres aliados (panel admin) ---


@pytest.fixture
def admin(monkeypatch):
    monkeypatch.setattr(settings, "admin_clave", "clave")
    return ("admin", "clave")


def crear_aliado(client, admin, **campos):
    datos = {"nombre": "Taller Aliado", "lat": str(LAT + 0.02), "lon": str(LON), "direccion": "Av. 6 de Diciembre",
             "telefono": "0999999999", "servicios": "Cambio de aceite, Frenos", "notas": "10 % de descuento",
             "activo": "on", **campos}
    return client.post("/admin/talleres/nuevo", auth=admin, data=datos, follow_redirects=False)


def test_aliados_primero_aunque_esten_mas_lejos(client, overpass, admin):
    assert crear_aliado(client, admin, nombre="Aliado Norte").status_code == 303
    crear_aliado(client, admin, nombre="Aliado Inactivo", activo="")
    r = buscar(client)["talleres"]
    primero = r[0]
    assert (primero["nombre"], primero["origen"], primero["tipo"]) == ("Aliado Norte", "aliado", "Taller aliado")
    assert primero["servicios"] == ["Cambio de aceite", "Frenos"] and primero["notas"] == "10 % de descuento"
    assert "Aliado Inactivo" not in [t["nombre"] for t in r]
    assert "Aliado Norte" in client.get("/admin/talleres", auth=admin).text


def test_aliado_fuera_del_radio_no_aparece(client, overpass, admin):
    crear_aliado(client, admin, nombre="Aliado Guayaquil", lat="-2.1894", lon="-79.8891")
    assert "Aliado Guayaquil" not in [t["nombre"] for t in buscar(client)["talleres"]]


def test_aliado_datos_invalidos(client, admin):
    r = crear_aliado(client, admin, lat="norte", nombre="")
    assert r.status_code == 200 and "Latitud y longitud inválidas" in r.text and "obligatorio" in r.text
    r = crear_aliado(client, admin, sitio_web="javascript:alert(1)")
    assert "debe empezar con http" in r.text
    assert client.get("/admin/talleres/999999", auth=admin).status_code == 404
