from datetime import datetime, timezone

from sqlalchemy import JSON, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


def ahora() -> datetime:
    return datetime.now(timezone.utc)


class Marca(Base):
    __tablename__ = "marcas"

    id: Mapped[int] = mapped_column(primary_key=True)
    nombre: Mapped[str] = mapped_column(String(80), unique=True)

    modelos: Mapped[list["Modelo"]] = relationship(back_populates="marca")


class Modelo(Base):
    __tablename__ = "modelos"
    __table_args__ = (UniqueConstraint("marca_id", "nombre"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    marca_id: Mapped[int] = mapped_column(ForeignKey("marcas.id"))
    nombre: Mapped[str] = mapped_column(String(80))

    marca: Mapped[Marca] = relationship(back_populates="modelos")
    versiones: Mapped[list["Version"]] = relationship(back_populates="modelo")


class Version(Base):
    """Variante concreta de un modelo: rango de años + motor + transmisión."""

    __tablename__ = "versiones"

    id: Mapped[int] = mapped_column(primary_key=True)
    modelo_id: Mapped[int] = mapped_column(ForeignKey("modelos.id"))
    anio_desde: Mapped[int] = mapped_column(Integer)
    anio_hasta: Mapped[int] = mapped_column(Integer)
    motor: Mapped[str] = mapped_column(String(80))
    combustible: Mapped[str] = mapped_column(String(20))
    transmision: Mapped[str | None] = mapped_column(String(20))

    modelo: Mapped[Modelo] = relationship(back_populates="versiones")
    plan: Mapped["Plan | None"] = relationship(back_populates="version", uselist=False)


class Componente(Base):
    __tablename__ = "componentes"

    codigo: Mapped[str] = mapped_column(String(40), primary_key=True)
    nombre: Mapped[str] = mapped_column(String(80))
    descripcion: Mapped[str | None] = mapped_column(Text)


class Plan(Base):
    __tablename__ = "planes"

    id: Mapped[int] = mapped_column(primary_key=True)
    # Identificador estable compartido con la app (la BD local usa este código como clave).
    codigo: Mapped[str] = mapped_column(String(120), unique=True)
    version_id: Mapped[int] = mapped_column(ForeignKey("versiones.id"), unique=True)
    estado: Mapped[str] = mapped_column(String(20))  # verificado | sin_verificar | generado_ia | rechazado
    confianza: Mapped[float] = mapped_column(Float, default=0.0)
    fuentes: Mapped[list[str]] = mapped_column(JSON, default=list)
    notas: Mapped[str | None] = mapped_column(Text)
    # Contador global: cada alta o cambio de plan recibe un número mayor, para sincronizar la app por deltas.
    version_datos: Mapped[int] = mapped_column(Integer, index=True)
    actualizado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=ahora, onupdate=ahora)

    version: Mapped[Version] = relationship(back_populates="plan")
    items: Mapped[list["ItemPlan"]] = relationship(
        back_populates="plan", cascade="all, delete-orphan", order_by="ItemPlan.id"
    )


class ItemPlan(Base):
    __tablename__ = "items_plan"

    id: Mapped[int] = mapped_column(primary_key=True)
    plan_id: Mapped[int] = mapped_column(ForeignKey("planes.id"))
    componente: Mapped[str] = mapped_column(ForeignKey("componentes.codigo"))
    accion: Mapped[str] = mapped_column(String(20))  # cambiar | inspeccionar | ajustar
    km: Mapped[int | None] = mapped_column(Integer)
    meses: Mapped[int | None] = mapped_column(Integer)
    severo_km: Mapped[int | None] = mapped_column(Integer)
    espec: Mapped[str | None] = mapped_column(String(200))
    notas: Mapped[str | None] = mapped_column(Text)

    plan: Mapped[Plan] = relationship(back_populates="items")
