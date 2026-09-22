from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.models import Componente, ItemPlan, Marca, Modelo, Plan, Version
from app.schemas import NO_PUBLICADOS, ComponenteSchema, ItemSchema, PaqueteSchema, PlanSchema

_CARGA_PLAN = (
    selectinload(Plan.items),
    selectinload(Plan.version).selectinload(Version.modelo).selectinload(Modelo.marca),
)


def version_datos_actual(session: Session) -> int:
    return session.scalar(select(func.coalesce(func.max(Plan.version_datos), 0)))


def _obtener_o_crear_marca(session: Session, nombre: str) -> Marca:
    marca = session.scalar(select(Marca).where(func.lower(Marca.nombre) == nombre.lower()))
    if marca is None:
        marca = Marca(nombre=nombre)
        session.add(marca)
        session.flush()
    return marca


def _obtener_o_crear_modelo(session: Session, marca: Marca, nombre: str) -> Modelo:
    modelo = session.scalar(
        select(Modelo).where(Modelo.marca_id == marca.id, func.lower(Modelo.nombre) == nombre.lower())
    )
    if modelo is None:
        modelo = Modelo(marca=marca, nombre=nombre)
        session.add(modelo)
        session.flush()
    return modelo


def importar_paquete(session: Session, paquete: PaqueteSchema, conservar_versiones: bool = False) -> int:
    """Inserta o reemplaza componentes y planes. Devuelve la versión de datos resultante.

    Con `conservar_versiones` se respeta el `version_datos` de cada plan (usado por la semilla, para que
    coincida con el paquete que viene incluido en la app). Si no, todos los planes importados reciben
    una versión nueva y la app los descargará en su próxima sincronización.
    """
    for c in paquete.componentes:
        session.merge(Componente(codigo=c.codigo, nombre=c.nombre, descripcion=c.descripcion))

    nueva_version = version_datos_actual(session) + 1
    for p in paquete.planes:
        modelo = _obtener_o_crear_modelo(session, _obtener_o_crear_marca(session, p.marca), p.modelo)
        plan = session.scalar(select(Plan).where(Plan.codigo == p.codigo).options(*_CARGA_PLAN))
        if plan is None:
            version = Version(modelo=modelo)
            session.add(version)
            plan = Plan(codigo=p.codigo, version=version)
            session.add(plan)
        version = plan.version
        version.modelo = modelo
        version.anio_desde, version.anio_hasta = p.anio_desde, p.anio_hasta
        version.motor, version.combustible, version.transmision = p.motor, p.combustible, p.transmision

        plan.estado, plan.confianza, plan.fuentes, plan.notas = p.estado, p.confianza, p.fuentes, p.notas
        plan.version_datos = p.version_datos if conservar_versiones else nueva_version
        plan.items = [ItemPlan(**i.model_dump()) for i in p.items]

    session.commit()
    return version_datos_actual(session)


def plan_a_schema(plan: Plan) -> PlanSchema:
    v = plan.version
    return PlanSchema(
        codigo=plan.codigo,
        marca=v.modelo.marca.nombre,
        modelo=v.modelo.nombre,
        anio_desde=v.anio_desde,
        anio_hasta=v.anio_hasta,
        motor=v.motor,
        combustible=v.combustible,
        transmision=v.transmision,
        estado=plan.estado,
        confianza=plan.confianza,
        fuentes=plan.fuentes,
        notas=plan.notas,
        version_datos=plan.version_datos,
        items=[ItemSchema.model_validate(i, from_attributes=True) for i in plan.items],
    )


def exportar_paquete(session: Session, desde_version: int = 0) -> PaqueteSchema:
    """El paquete completo (desde 0) no trae planes rechazados. Los incrementales sí, para que la app los borre.
    Los planes en revisión nunca salen: la app no los tiene."""
    consulta = (
        select(Plan)
        .where(Plan.version_datos > desde_version, Plan.estado != "en_revision")
        .options(*_CARGA_PLAN)
        .order_by(Plan.codigo)
    )
    if desde_version == 0:
        consulta = consulta.where(Plan.estado != "rechazado")
    planes = session.scalars(consulta).all()
    componentes = session.scalars(select(Componente).order_by(Componente.codigo)).all()
    return PaqueteSchema(
        version_datos=version_datos_actual(session),
        componentes=[ComponenteSchema.model_validate(c, from_attributes=True) for c in componentes],
        planes=[plan_a_schema(p) for p in planes],
    )


def buscar_planes(session: Session, marca: str, modelo: str, anio: int, motor: str | None = None) -> list[Plan]:
    consulta = (
        select(Plan)
        .join(Plan.version)
        .join(Version.modelo)
        .join(Modelo.marca)
        .where(
            func.lower(Marca.nombre) == marca.strip().lower(),
            func.lower(Modelo.nombre) == modelo.strip().lower(),
            Version.anio_desde <= anio,
            Version.anio_hasta >= anio,
            Plan.estado.not_in(NO_PUBLICADOS),
        )
        .options(*_CARGA_PLAN)
        .order_by(Version.motor)
    )
    if motor:
        consulta = consulta.where(func.lower(Version.motor) == motor.strip().lower())
    return list(session.scalars(consulta).all())


def obtener_plan(session: Session, codigo: str) -> Plan | None:
    return session.scalar(select(Plan).where(Plan.codigo == codigo).options(*_CARGA_PLAN))
