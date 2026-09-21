"""Esquemas de la API. `PaqueteOut` es el formato del archivo que alimenta la BD local de la app."""

from typing import Literal

from pydantic import BaseModel, Field

FORMATO_PAQUETE = 1

Accion = Literal["cambiar", "inspeccionar", "ajustar"]
EstadoPlan = Literal["verificado", "sin_verificar", "generado_ia", "rechazado"]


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
    estado: Literal["ahora", "proximo", "al_dia", "solo_tiempo"]
    intervalo_km: int | None
    meses: int | None
    km_objetivo: int | None
    km_faltantes: int | None
    ultimo_km_programado: int | None
    espec: str | None
    notas: str | None


class CalculoOut(BaseModel):
    plan_codigo: str
    km_actual: int
    uso_severo: bool
    estado_plan: EstadoPlan
    items: list[ResultadoItem]
