"""Panel de administración (HTML): revisar planes generados por IA, editarlos, verificarlos o rechazarlos.

Acceso: usuario "admin" y la clave ADMIN_CLAVE (HTTP Basic; úsalo siempre detrás de HTTPS).
"""

import json
import secrets
from pathlib import Path
from urllib.parse import urlparse

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from fastapi.templating import Jinja2Templates
from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import fuentes, repositorio
from app.config import settings
from app.db import get_session
from app.models import Componente, DominioFuente, Marca, Modelo, Plan, TallerAliado, TrabajoIA, Version
from app.schemas import ItemSchema, PaqueteSchema, PlanSchema
from app.solicitudes_ia import plan_aprobado, reintentar, resumen

_basic = HTTPBasic(realm="AppCar admin")
plantillas = Jinja2Templates(directory=Path(__file__).resolve().parent.parent / "plantillas")

ESTADOS_PLAN = ["en_revision", "generado_ia", "sin_verificar", "verificado", "rechazado"]
POR_REVISAR = ("en_revision", "generado_ia")


def verificar_admin(request: Request, cred: HTTPBasicCredentials = Depends(_basic)) -> None:
    if not settings.admin_clave:
        raise HTTPException(404, "Panel deshabilitado (define ADMIN_CLAVE)")
    ok_usuario = secrets.compare_digest(cred.username.encode(), b"admin")
    ok_clave = secrets.compare_digest(cred.password.encode(), settings.admin_clave.encode())
    if not (ok_usuario and ok_clave):
        raise HTTPException(401, "Credenciales inválidas", headers={"WWW-Authenticate": 'Basic realm="AppCar admin"'})
    # El navegador reenvía HTTP Basic automáticamente: se rechazan formularios enviados desde otro sitio (CSRF).
    if request.method == "POST":
        origen = request.headers.get("origin") or request.headers.get("referer")
        if origen and urlparse(origen).netloc != request.url.netloc:
            raise HTTPException(403, "Origen no permitido")


router = APIRouter(prefix="/admin", dependencies=[Depends(verificar_admin)], include_in_schema=False)


def _pagina(request: Request, plantilla: str, **contexto) -> HTMLResponse:
    return plantillas.TemplateResponse(request, plantilla, contexto)


def _consulta_planes(estado: str | None, texto: str | None):
    consulta = (
        select(Plan)
        .join(Plan.version).join(Version.modelo).join(Modelo.marca)
        .options(*repositorio._CARGA_PLAN)
        .order_by(Marca.nombre, Modelo.nombre, Version.anio_desde)
    )
    if estado == "por_revisar":
        consulta = consulta.where(Plan.estado.in_(POR_REVISAR))
    elif estado:
        consulta = consulta.where(Plan.estado == estado)
    if texto:
        patron = f"%{texto.lower()}%"
        consulta = consulta.where(func.lower(Marca.nombre + " " + Modelo.nombre).like(patron))
    return consulta


@router.get("", response_class=HTMLResponse)
def inicio(request: Request, session: Session = Depends(get_session)):
    por_estado = dict(session.execute(select(Plan.estado, func.count()).group_by(Plan.estado)).all())
    por_revisar = session.scalars(_consulta_planes("por_revisar", None).limit(50)).all()
    trabajos = session.scalars(select(TrabajoIA).order_by(TrabajoIA.creado_en.desc()).limit(15)).all()
    return _pagina(request, "inicio.html", por_estado=por_estado, trabajos_resumen=resumen(session),
                   por_revisar=[repositorio.plan_a_schema(p) for p in por_revisar], trabajos=trabajos)


@router.get("/planes", response_class=HTMLResponse)
def listar_planes(request: Request, estado: str | None = None, q: str | None = None, session: Session = Depends(get_session)):
    planes = session.scalars(_consulta_planes(estado or None, q or None).limit(300)).all()
    return _pagina(request, "planes.html", planes=[repositorio.plan_a_schema(p) for p in planes],
                   estado=estado or "", q=q or "", estados=ESTADOS_PLAN)


def _obtener(session: Session, codigo: str) -> PlanSchema:
    plan = repositorio.obtener_plan(session, codigo)
    if plan is None:
        raise HTTPException(404, "Plan no encontrado")
    return repositorio.plan_a_schema(plan)


def _componentes(session: Session) -> list[Componente]:
    return list(session.scalars(select(Componente).order_by(Componente.nombre)))


@router.get("/planes/{codigo}", response_class=HTMLResponse)
def ver_plan(request: Request, codigo: str, guardado: bool = False, session: Session = Depends(get_session)):
    # La búsqueda de IA que generó el plan (para ver sus notas). Los planes son una lista JSON: se filtra en Python.
    trabajo = next(
        (t for t in session.scalars(select(TrabajoIA).where(TrabajoIA.estado == "completado")) if codigo in (t.planes or [])),
        None,
    )
    plan = _obtener(session, codigo)
    return _pagina(request, "plan.html", plan=plan, componentes=_componentes(session), errores=[],
                   guardado=guardado, trabajo=trabajo, niveles=_niveles(session, plan.fuentes))


def _niveles(session: Session, urls: list[str]) -> dict[str, str]:
    nivel_de = fuentes.clasificador_bd(session)
    return {u: nivel_de(u) for u in urls}


def _entero(valor: str | None) -> int | None:
    valor = (valor or "").strip().replace(".", "")
    return int(valor) if valor else None


@router.post("/planes/{codigo}", response_class=HTMLResponse)
async def guardar_plan(request: Request, codigo: str, session: Session = Depends(get_session)):
    actual = _obtener(session, codigo)
    form = await request.form()
    accion = form.get("accion", "guardar")
    errores: list[str] = []

    items: list[ItemSchema] = []
    filas = zip(*(form.getlist(c) for c in ("i_componente", "i_accion", "i_km", "i_meses", "i_severo", "i_espec", "i_notas")),
                strict=True)
    for n, (comp, acc, km, meses, severo, espec, notas) in enumerate(filas, start=1):
        if not comp:
            continue  # fila vacía (las filas en blanco sirven para agregar ítems)
        try:
            items.append(ItemSchema(componente=comp, accion=acc, km=_entero(km), meses=_entero(meses),
                                    severo_km=_entero(severo), espec=espec.strip() or None, notas=notas.strip() or None))
        except (ValueError, ValidationError) as e:
            errores.append(f"Fila {n} ({comp}): {e}")
    if not items:
        errores.append("El plan debe tener al menos un ítem.")

    estado = {"verificar": "verificado", "rechazar": "rechazado"}.get(accion, actual.estado)
    try:
        nuevo = PlanSchema(
            **actual.model_dump(exclude={"items", "estado", "confianza", "notas", "fuentes", "motor", "combustible",
                                         "transmision", "anio_desde", "anio_hasta"}),
            estado=estado,
            confianza=1.0 if accion == "verificar" else float(form.get("confianza") or actual.confianza),
            notas=(form.get("notas") or "").strip() or None,
            fuentes=[u.strip() for u in (form.get("fuentes") or "").splitlines() if u.strip()],
            motor=(form.get("motor") or "").strip() or actual.motor,
            combustible=(form.get("combustible") or "").strip() or actual.combustible,
            transmision=(form.get("transmision") or "").strip() or None,
            anio_desde=_entero(form.get("anio_desde")) or actual.anio_desde,
            anio_hasta=_entero(form.get("anio_hasta")) or actual.anio_hasta,
            items=items or actual.items,
        )
        if nuevo.anio_desde > nuevo.anio_hasta:
            errores.append("El año desde no puede ser mayor que el año hasta.")
    except (ValueError, ValidationError) as e:
        errores.append(str(e))
        nuevo = None

    if errores:
        return _pagina(request, "plan.html", plan=actual, componentes=_componentes(session), errores=errores,
                       guardado=False, trabajo=None, niveles=_niveles(session, actual.fuentes))
    repositorio.importar_paquete(session, PaqueteSchema(version_datos=0, componentes=[], planes=[nuevo]))
    if nuevo.estado == "verificado":
        plan_aprobado(session, codigo)
    return RedirectResponse(f"/admin/planes/{codigo}?guardado=1", status_code=303)


@router.get("/trabajos", response_class=HTMLResponse)
def listar_trabajos(request: Request, estado: str | None = None, session: Session = Depends(get_session)):
    consulta = select(TrabajoIA).order_by(TrabajoIA.creado_en.desc()).limit(200)
    if estado:
        consulta = consulta.where(TrabajoIA.estado == estado)
    return _pagina(request, "trabajos.html", trabajos=session.scalars(consulta).all(), estado=estado or "",
                   resumen=resumen(session))


@router.get("/trabajos/{trabajo_id}", response_class=HTMLResponse)
def ver_trabajo(request: Request, trabajo_id: str, session: Session = Depends(get_session)):
    trabajo = session.get(TrabajoIA, trabajo_id)
    if trabajo is None:
        raise HTTPException(404, "Búsqueda no encontrada")
    return _pagina(request, "trabajo.html", t=trabajo, niveles=_niveles(session, trabajo.fuentes or []))


@router.post("/trabajos/{trabajo_id}/reintentar")
def reintentar_trabajo(trabajo_id: str, session: Session = Depends(get_session)):
    trabajo = session.get(TrabajoIA, trabajo_id)
    if trabajo is None:
        raise HTTPException(404, "Búsqueda no encontrada")
    if trabajo.estado in ("error", "sin_resultado"):
        reintentar(session, trabajo)
    return RedirectResponse(f"/admin/trabajos/{trabajo_id}", status_code=303)


@router.get("/importar", response_class=HTMLResponse)
def form_importar(request: Request):
    return _pagina(request, "importar.html", mensaje=None, error=None)


@router.post("/importar", response_class=HTMLResponse)
async def importar(request: Request, session: Session = Depends(get_session)):
    form = await request.form()
    archivo = form.get("archivo")
    texto = (await archivo.read()).decode("utf-8") if getattr(archivo, "filename", "") else (form.get("json") or "")
    try:
        paquete = PaqueteSchema.model_validate(json.loads(texto))
    except (ValueError, ValidationError) as e:
        return _pagina(request, "importar.html", mensaje=None, error=f"Paquete inválido: {e}")
    version = repositorio.importar_paquete(session, paquete)
    return _pagina(request, "importar.html", error=None,
                   mensaje=f"Importados {len(paquete.planes)} planes. Versión de datos: {version}.")


# --- Talleres aliados (fase 6) ---


@router.get("/talleres", response_class=HTMLResponse)
def listar_talleres(request: Request, session: Session = Depends(get_session)):
    talleres = session.scalars(select(TallerAliado).order_by(TallerAliado.activo.desc(), TallerAliado.nombre)).all()
    return _pagina(request, "talleres.html", talleres=talleres)


def _taller_o_nuevo(session: Session, taller_id: str) -> TallerAliado:
    if taller_id == "nuevo":
        return TallerAliado(activo=True, servicios=[])
    taller = session.get(TallerAliado, int(taller_id)) if taller_id.isdigit() else None
    if taller is None:
        raise HTTPException(404, "Taller no encontrado")
    return taller


@router.get("/talleres/{taller_id}", response_class=HTMLResponse)
def ver_taller(request: Request, taller_id: str, session: Session = Depends(get_session)):
    return _pagina(request, "taller.html", t=_taller_o_nuevo(session, taller_id), errores=[])


@router.post("/talleres/{taller_id}", response_class=HTMLResponse)
async def guardar_taller(request: Request, taller_id: str, session: Session = Depends(get_session)):
    taller = _taller_o_nuevo(session, taller_id)
    form = await request.form()

    def texto(campo: str, maximo: int) -> str | None:
        return (form.get(campo) or "").strip()[:maximo] or None

    errores = []
    try:
        lat, lon = float(form.get("lat", "").replace(",", ".")), float(form.get("lon", "").replace(",", "."))
        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            raise ValueError
    except ValueError:
        errores.append("Latitud y longitud inválidas (ej.: -0.1807, -78.4678).")
        lat = lon = None
    nombre = texto("nombre", 120)
    if not nombre:
        errores.append("El nombre es obligatorio.")
    sitio = texto("sitio_web", 300)
    if sitio and not sitio.startswith(("http://", "https://")):
        errores.append("El sitio web debe empezar con http:// o https://")

    taller.nombre, taller.lat, taller.lon = nombre, lat, lon
    taller.direccion, taller.telefono = texto("direccion", 200), texto("telefono", 40)
    taller.horario, taller.sitio_web, taller.notas = texto("horario", 200), sitio, texto("notas", 2000)
    taller.servicios = [s.strip() for s in (form.get("servicios") or "").split(",") if s.strip()]
    taller.activo = form.get("activo") == "on"
    if errores:  # no se hace commit: la sesión se cierra y los cambios se descartan
        return _pagina(request, "taller.html", t=taller, errores=errores)
    session.add(taller)
    session.commit()
    return RedirectResponse("/admin/talleres", status_code=303)


# --- Fuentes de la IA ---


@router.get("/fuentes", response_class=HTMLResponse)
def listar_fuentes(request: Request, session: Session = Depends(get_session), error: str | None = None):
    dominios = session.scalars(select(DominioFuente).order_by(DominioFuente.nivel, DominioFuente.marca,
                                                              DominioFuente.dominio)).all()
    return _pagina(request, "fuentes.html", dominios=dominios, niveles=fuentes.NIVELES, error=error)


@router.post("/fuentes", response_class=HTMLResponse)
async def guardar_fuente(request: Request, session: Session = Depends(get_session)):
    form = await request.form()
    dominio = fuentes.dominio_de(form.get("dominio") or "")
    nivel = form.get("nivel")
    if "." not in dominio or nivel not in fuentes.NIVELES:
        return listar_fuentes(request, session, error="Escribe un dominio válido (p. ej. toyota.com.ec) y un nivel.")
    session.merge(DominioFuente(
        dominio=dominio, nivel=nivel,
        marca=(form.get("marca") or "").strip()[:80] or None,
        notas=(form.get("notas") or "").strip()[:500] or None,
    ))
    session.commit()
    return RedirectResponse("/admin/fuentes", status_code=303)


@router.post("/fuentes/{dominio}/eliminar")
def eliminar_fuente(dominio: str, session: Session = Depends(get_session)):
    fila = session.get(DominioFuente, dominio)
    if fila is not None:
        session.delete(fila)
        session.commit()
    return RedirectResponse("/admin/fuentes", status_code=303)
