"""Esquemas de la API. `PaqueteOut` es el formato del archivo que alimenta la BD local de la app."""

from datetime import date, datetime, timezone
from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints, field_validator

FORMATO_PAQUETE = 1

Accion = Literal["cambiar", "inspeccionar", "ajustar"]
EstadoPlan = Literal["verificado", "sin_verificar", "generado_ia", "en_revision", "rechazado"]
# Estados que las apps nunca ven: rechazado (descartado) y en_revision (IA sin fuentes confiables, falta aprobarlo).
NO_PUBLICADOS = {"rechazado", "en_revision"}


class ComponenteSchema(BaseModel):
    codigo: str
    nombre: str
    descripcion: str | None = None


class ItemSchema(BaseModel):
    componente: str
    accion: Accion
    km: int | None = Field(default=None, gt=0)
    meses: int | None = Field(default=None, gt=0)
    severo_km: int | None = Field(default=None, gt=0)
    espec: str | None = None
    notas: str | None = None


class PlanSchema(BaseModel):
    codigo: str
    marca: str
    modelo: str
    anio_desde: int
    anio_hasta: int
    motor: str
    combustible: str
    transmision: str | None = None
    estado: EstadoPlan
    confianza: float = Field(ge=0, le=1)
    fuentes: list[str] = []
    notas: str | None = None
    version_datos: int = 0
    items: list[ItemSchema]


class PaqueteSchema(BaseModel):
    formato: int = FORMATO_PAQUETE
    version_datos: int
    componentes: list[ComponenteSchema]
    planes: list[PlanSchema]


class MarcaOut(BaseModel):
    id: int
    nombre: str


class ModeloOut(BaseModel):
    id: int
    nombre: str


class VersionOut(BaseModel):
    id: int
    anio_desde: int
    anio_hasta: int
    motor: str
    combustible: str
    transmision: str | None
    plan_codigo: str | None


class CalculoIn(BaseModel):
    plan_codigo: str
    km_actual: int = Field(ge=0)
    uso_severo: bool = False


class ResultadoItem(BaseModel):
    componente: str
    nombre: str
    accion: Accion
    estado: Literal["vencido", "ahora", "proximo", "al_dia", "solo_tiempo"]
    intervalo_km: int | None
    meses: int | None
    km_objetivo: int | None
    km_faltantes: int | None
    ultimo_km_programado: int | None
    fecha_objetivo: date | None = None
    dias_faltantes: int | None = None
    espec: str | None
    notas: str | None


class CalculoOut(BaseModel):
    plan_codigo: str
    km_actual: int
    uso_severo: bool
    estado_plan: EstadoPlan
    items: list[ResultadoItem]


# --- Datos de usuario (fase 3) ---

Uuid = Annotated[str, StringConstraints(pattern=r"^[0-9a-fA-F-]{36}$")]
TextoCorto = Annotated[str, StringConstraints(strip_whitespace=True, max_length=120)]


class UsuarioOut(BaseModel):
    email: str | None
    nombre: str | None
    zona_horaria: str


class UsuarioUpdate(BaseModel):
    nombre: TextoCorto | None = None
    zona_horaria: str | None = None


class _Sincronizable(BaseModel):
    id: Uuid
    actualizado_en: datetime
    eliminado: bool = False
    revision: int = 0  # lo asigna el servidor; se ignora al subir

    @field_validator("actualizado_en")
    @classmethod
    def _en_utc(cls, v: datetime) -> datetime:
        # Sin zona horaria (p. ej. leído de SQLite) se asume UTC; así la app nunca lo interpreta como hora local.
        return v.replace(tzinfo=timezone.utc) if v.tzinfo is None else v.astimezone(timezone.utc)


class VehiculoSync(_Sincronizable):
    plan_codigo: str | None = None
    marca: TextoCorto
    modelo: TextoCorto
    anio: int = Field(ge=1950, le=2100)
    alias: TextoCorto | None = None
    placa: Annotated[str, StringConstraints(strip_whitespace=True, max_length=20)] | None = None
    km_actual: int = Field(ge=0)
    uso_severo: bool = False


class LecturaSync(_Sincronizable):
    vehiculo_id: Uuid
    km: int = Field(ge=0)
    fecha: date


class MantenimientoSync(_Sincronizable):
    vehiculo_id: Uuid
    fecha: date
    km: int = Field(ge=0)
    componentes: list[str] = Field(min_length=1)
    taller: TextoCorto | None = None
    costo: float | None = Field(default=None, ge=0)
    notas: Annotated[str, StringConstraints(max_length=2000)] | None = None


class ConfigRecordatorioSync(_Sincronizable):
    """El `id` debe ser igual a `vehiculo_id` (una configuración por vehículo)."""

    vehiculo_id: Uuid
    activo: bool = True
    dias_antes: int = Field(7, ge=0, le=60)
    km_antes: int = Field(500, ge=0, le=5000)
    hora: int = Field(8, ge=0, le=23)
    repetir_dias: int | None = Field(3, ge=1, le=30)
    silenciados: list[str] = []
    pospuestos: dict[str, date] = {}


class SyncIn(BaseModel):
    desde_revision: int = Field(0, ge=0)
    vehiculos: list[VehiculoSync] = []
    lecturas: list[LecturaSync] = []
    mantenimientos: list[MantenimientoSync] = []
    configuraciones: list[ConfigRecordatorioSync] = []


class SyncOut(BaseModel):
    revision: int
    vehiculos: list[VehiculoSync]
    lecturas: list[LecturaSync]
    mantenimientos: list[MantenimientoSync]
    configuraciones: list[ConfigRecordatorioSync] = []
    rechazados: list[str] = []  # ids que no se aplicaron (de otro usuario o de un vehículo inexistente)


class EstadoVehiculoOut(BaseModel):
    vehiculo_id: str
    km_actual: int
    plan_codigo: str | None
    estado_plan: EstadoPlan | None
    items: list[ResultadoItem]


# --- Recordatorios (fase 4) ---


class DispositivoIn(BaseModel):
    token: Annotated[str, StringConstraints(min_length=10, max_length=512)]
    plataforma: Literal["android", "ios"]


class NotificacionOut(BaseModel):
    id: int
    titulo: str
    cuerpo: str
    datos: dict[str, str]
    leida: bool
    creada_en: datetime


# --- Búsqueda con IA (fase 5) ---


class SolicitudIAIn(BaseModel):
    marca: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
    modelo: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
    anio: int = Field(ge=1950, le=2100)


class SolicitudIAOut(BaseModel):
    id: str | None  # None cuando el plan ya existía y no hizo falta buscar
    estado: Literal["pendiente", "procesando", "completado", "en_revision", "sin_resultado", "error"]
    mensaje: str
    planes: list[PlanSchema] = []


# --- Talleres (fase 6) ---


class TallerOut(BaseModel):
    id: str  # "osm:node/123" o "aliado:5"
    origen: Literal["osm", "aliado"]
    nombre: str
    tipo: str  # "Taller mecánico", "Llantas", …
    lat: float
    lon: float
    distancia_m: int
    direccion: str | None = None
    telefono: str | None = None
    horario: str | None = None
    sitio_web: str | None = None
    servicios: list[str] = []
    notas: str | None = None


class TalleresOut(BaseModel):
    talleres: list[TallerOut]
    osm_disponible: bool  # False si OpenStreetMap no respondió (se muestran solo los aliados)
    atribucion: str = "© Colaboradores de OpenStreetMap"
