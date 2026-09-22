from datetime import date, datetime, timezone

from sqlalchemy import JSON, Boolean, Date, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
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
    # verificado | sin_verificar | generado_ia | en_revision (oculto a las apps) | rechazado
    estado: Mapped[str] = mapped_column(String(20))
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


# --- Datos de usuario (fase 3) ---
# Los ids son UUID generados por la app, para poder crear registros sin conexión y sincronizarlos después.
# `revision` viene del contador del usuario: la app pide "todo lo que cambió después de la revisión N".
# `actualizado_en` lo pone la app al editar; ante un conflicto gana el cambio más reciente.


class Usuario(Base):
    __tablename__ = "usuarios"

    id: Mapped[int] = mapped_column(primary_key=True)
    firebase_uid: Mapped[str] = mapped_column(String(128), unique=True)
    email: Mapped[str | None] = mapped_column(String(200))
    nombre: Mapped[str | None] = mapped_column(String(120))
    zona_horaria: Mapped[str] = mapped_column(String(60), default="America/Guayaquil")
    revision: Mapped[int] = mapped_column(Integer, default=0)
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=ahora)


class _Sincronizable:
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuarios.id", ondelete="CASCADE"), index=True)
    actualizado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    eliminado: Mapped[bool] = mapped_column(Boolean, default=False)
    revision: Mapped[int] = mapped_column(Integer, index=True)


class VehiculoUsuario(_Sincronizable, Base):
    __tablename__ = "vehiculos_usuario"

    # Sin FK: el plan puede no existir todavía (pendiente de la IA) y se enlaza cuando aparezca.
    plan_codigo: Mapped[str | None] = mapped_column(String(120))
    marca: Mapped[str] = mapped_column(String(80))
    modelo: Mapped[str] = mapped_column(String(80))
    anio: Mapped[int] = mapped_column(Integer)
    alias: Mapped[str | None] = mapped_column(String(80))
    placa: Mapped[str | None] = mapped_column(String(20))
    km_actual: Mapped[int] = mapped_column(Integer)
    uso_severo: Mapped[bool] = mapped_column(Boolean, default=False)


class LecturaKm(_Sincronizable, Base):
    __tablename__ = "lecturas_km"

    vehiculo_id: Mapped[str] = mapped_column(ForeignKey("vehiculos_usuario.id", ondelete="CASCADE"), index=True)
    km: Mapped[int] = mapped_column(Integer)
    fecha: Mapped[date] = mapped_column(Date)


class MantenimientoRealizado(_Sincronizable, Base):
    """Una visita al taller: puede cubrir varios componentes (aceite + filtro + rotación…)."""

    __tablename__ = "mantenimientos_realizados"

    vehiculo_id: Mapped[str] = mapped_column(ForeignKey("vehiculos_usuario.id", ondelete="CASCADE"), index=True)
    fecha: Mapped[date] = mapped_column(Date)
    km: Mapped[int] = mapped_column(Integer)
    componentes: Mapped[list[str]] = mapped_column(JSON)
    taller: Mapped[str | None] = mapped_column(String(120))
    costo: Mapped[float | None] = mapped_column(Float)
    notas: Mapped[str | None] = mapped_column(Text)


class ConfigRecordatorio(_Sincronizable, Base):
    """Preferencias de recordatorio de un vehículo. El id es el mismo del vehículo (relación 1 a 1)."""

    __tablename__ = "config_recordatorios"

    vehiculo_id: Mapped[str] = mapped_column(ForeignKey("vehiculos_usuario.id", ondelete="CASCADE"), unique=True)
    activo: Mapped[bool] = mapped_column(Boolean, default=True)
    dias_antes: Mapped[int] = mapped_column(Integer, default=7)
    km_antes: Mapped[int] = mapped_column(Integer, default=500)
    hora: Mapped[int] = mapped_column(Integer, default=8)  # hora local del usuario (0-23)
    repetir_dias: Mapped[int | None] = mapped_column(Integer, default=3)  # None = avisar una sola vez
    silenciados: Mapped[list[str]] = mapped_column(JSON, default=list)  # componentes sin recordatorio
    pospuestos: Mapped[dict[str, str]] = mapped_column(JSON, default=dict)  # componente → fecha ISO hasta cuándo


# --- Recordatorios push (fase 4) ---


class Dispositivo(Base):
    __tablename__ = "dispositivos"

    id: Mapped[int] = mapped_column(primary_key=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuarios.id", ondelete="CASCADE"), index=True)
    token_fcm: Mapped[str] = mapped_column(String(512), unique=True)
    plataforma: Mapped[str] = mapped_column(String(20))  # android | ios
    ultimo_uso: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=ahora, onupdate=ahora)


class RecordatorioEnviado(Base):
    """Registro para no repetir avisos. `clave` identifica qué se avisó (p. ej. "aceite_motor:45000:2026-11-01")."""

    __tablename__ = "recordatorios_enviados"

    id: Mapped[int] = mapped_column(primary_key=True)
    vehiculo_id: Mapped[str] = mapped_column(ForeignKey("vehiculos_usuario.id", ondelete="CASCADE"), index=True)
    clave: Mapped[str] = mapped_column(String(200))
    enviado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=ahora)


class Notificacion(Base):
    """Bandeja de mensajes dentro de la app (queda aunque el usuario descarte el push)."""

    __tablename__ = "notificaciones"

    id: Mapped[int] = mapped_column(primary_key=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuarios.id", ondelete="CASCADE"), index=True)
    titulo: Mapped[str] = mapped_column(String(200))
    cuerpo: Mapped[str] = mapped_column(Text)
    datos: Mapped[dict[str, str]] = mapped_column(JSON, default=dict)
    leida: Mapped[bool] = mapped_column(Boolean, default=False)
    creada_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=ahora, index=True)


# --- Búsqueda con IA (fase 5) ---


class TrabajoIA(Base):
    """Solicitud de buscar con IA el plan de un vehículo que no está en la BD. La procesa `app.trabajador_ia`."""

    __tablename__ = "trabajos_ia"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    marca: Mapped[str] = mapped_column(String(80))
    modelo: Mapped[str] = mapped_column(String(80))
    anio: Mapped[int] = mapped_column(Integer)
    # Clave normalizada "marca|modelo|año" para no buscar dos veces el mismo vehículo.
    clave: Mapped[str] = mapped_column(String(200), index=True)
    # pendiente → procesando → completado | en_revision (sin fuentes confiables) | sin_resultado | error
    estado: Mapped[str] = mapped_column(String(20), index=True, default="pendiente")
    planes: Mapped[list[str]] = mapped_column(JSON, default=list)  # códigos de los planes creados
    investigacion: Mapped[str | None] = mapped_column(Text)  # notas de la búsqueda, para revisar en el panel
    fuentes: Mapped[list[str]] = mapped_column(JSON, default=list)
    error: Mapped[str | None] = mapped_column(Text)
    intentos: Mapped[int] = mapped_column(Integer, default=0)
    ip: Mapped[str | None] = mapped_column(String(64))
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=ahora, index=True)
    actualizado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=ahora, onupdate=ahora)


# --- Talleres (fase 6) ---


class TallerAliado(Base):
    """Taller registrado por nosotros (convenio). Se muestra primero y destacado, junto a los de OpenStreetMap."""

    __tablename__ = "talleres_aliados"

    id: Mapped[int] = mapped_column(primary_key=True)
    nombre: Mapped[str] = mapped_column(String(120))
    lat: Mapped[float] = mapped_column(Float, index=True)
    lon: Mapped[float] = mapped_column(Float, index=True)
    direccion: Mapped[str | None] = mapped_column(String(200))
    telefono: Mapped[str | None] = mapped_column(String(40))
    horario: Mapped[str | None] = mapped_column(String(200))
    sitio_web: Mapped[str | None] = mapped_column(String(300))
    servicios: Mapped[list[str]] = mapped_column(JSON, default=list)  # p. ej. ["Cambio de aceite", "Frenos"]
    notas: Mapped[str | None] = mapped_column(Text)  # p. ej. "10 % de descuento con AppCar"
    activo: Mapped[bool] = mapped_column(Boolean, default=True)
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=ahora)


class DominioFuente(Base):
    """Nivel de confianza de un sitio web como fuente de la IA (se administra en /admin/fuentes)."""

    __tablename__ = "dominios_fuente"

    dominio: Mapped[str] = mapped_column(String(200), primary_key=True)  # sin "www.", cubre subdominios
    nivel: Mapped[str] = mapped_column(String(20))  # oficial | confiable | no_confiable
    marca: Mapped[str | None] = mapped_column(String(80))  # para los oficiales: a qué marca pertenece
    notas: Mapped[str | None] = mapped_column(Text)
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=ahora)
