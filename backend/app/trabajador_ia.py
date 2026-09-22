"""Proceso que atiende la cola de búsquedas con IA (proveedor según IA_PROVEEDOR: gemini o anthropic).

Uso: python -m app.trabajador_ia                       (en Docker es el servicio `trabajador-ia`)
     python -m app.trabajador_ia --probar Toyota Yaris 2019
         Ejecuta la búsqueda y muestra el resultado sin guardar nada (usa la cuota o los créditos del proveedor).
"""

import argparse
import json
import logging
import time

from sqlalchemy import select

from app import fuentes, ia
from app.config import settings
from app.db import SessionLocal
from app.models import Componente, Plan
from app.schemas import ComponenteSchema
from app.semilla import inicializar
from app.solicitudes_ia import procesar_siguiente

log = logging.getLogger("appcar.trabajador_ia")


def probar(marca: str, modelo: str, anio: int) -> None:
    proveedor = ia.crear_proveedor()
    if proveedor is None:
        raise SystemExit(f"Falta la clave de {settings.ia_proveedor} (GEMINI_API_KEY o ANTHROPIC_API_KEY).")
    with SessionLocal() as session:
        componentes = [ComponenteSchema.model_validate(c, from_attributes=True) for c in session.scalars(select(Componente))]
        codigos = set(session.scalars(select(Plan.codigo)))
    print(f"Investigando {marca} {modelo} {anio} con {proveedor.nombre}…")
    with SessionLocal() as session:
        oficiales, bloqueados = fuentes.oficiales_de(session, marca), fuentes.no_confiables(session)
        nivel_de = fuentes.clasificador_bd(session)
    inv = proveedor.investigar(marca, modelo, anio, oficiales=oficiales, bloqueados=bloqueados)
    print("\n=== NOTAS ===\n" + inv.notas + f"\n\n({len(inv.urls)} URLs consultadas)")
    resultado = proveedor.extraer(marca, modelo, anio, inv.notas, componentes)
    validado = ia.validar(resultado, marca, modelo, anio, {c.codigo for c in componentes}, inv.urls, codigos,
                          generado_por=proveedor.nombre, nivel_de=nivel_de,
                          exigir_fuente_confiable=settings.ia_exigir_fuente_confiable)
    print("\n=== FUENTES ===")
    for u in validado.fuentes:
        print(f"  [{nivel_de(u)}] {u}")
    print(f"Mejor fuente: {validado.mejor_fuente}")
    print("\n=== ADVERTENCIAS ===\n" + ("\n".join(validado.advertencias) or "(ninguna)"))
    print("\n=== PLANES ===")
    for p in validado.planes:
        print(json.dumps(p.model_dump(), ensure_ascii=False, indent=2))


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    parser = argparse.ArgumentParser()
    parser.add_argument("--probar", nargs=3, metavar=("MARCA", "MODELO", "ANIO"))
    args = parser.parse_args()

    inicializar(con_semilla=False)
    if args.probar:
        marca, modelo, anio = args.probar
        probar(marca, modelo, int(anio))
        return

    proveedor = ia.crear_proveedor()
    if proveedor is None:
        log.warning("Falta la clave de %s: la búsqueda con IA está deshabilitada.", settings.ia_proveedor)
        while True:  # queda vivo sin hacer nada, para que Docker no lo reinicie en bucle
            time.sleep(3600)

    log.info("Trabajador IA iniciado (%s: %s)", settings.ia_proveedor, proveedor.nombre)
    while True:
        try:
            with SessionLocal() as session:
                hubo_trabajo = procesar_siguiente(session, proveedor)
        except Exception:
            log.exception("Error en el trabajador IA")
            hubo_trabajo = False
        if not hubo_trabajo:
            time.sleep(settings.intervalo_trabajador_seg)


if __name__ == "__main__":
    main()
