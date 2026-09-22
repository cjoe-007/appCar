"""Proceso que revisa y envía recordatorios cada `INTERVALO_RECORDATORIOS_MIN` minutos.

Uso: python -m app.programador          (en Docker es el servicio `programador`)
     python -m app.programador --una-vez

Debe correr UNA sola instancia; dos instancias podrían enviar el mismo aviso dos veces.
"""

import argparse
import logging
import time

from app.config import settings
from app.db import SessionLocal
from app.notificador import crear_notificador
from app.recordatorios import Programador
from app.semilla import inicializar

log = logging.getLogger("appcar.programador")


def ejecutar_una_vez() -> int:
    with SessionLocal() as session:
        return Programador(session, crear_notificador()).ejecutar()


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    parser = argparse.ArgumentParser()
    parser.add_argument("--una-vez", action="store_true", help="revisa una vez y termina")
    args = parser.parse_args()

    inicializar(con_semilla=False)  # por si el programador arranca antes que la API
    if args.una_vez:
        log.info("Recordatorios enviados: %d", ejecutar_una_vez())
        return

    log.info("Programador iniciado (cada %d min)", settings.intervalo_recordatorios_min)
    while True:
        try:
            enviados = ejecutar_una_vez()
            if enviados:
                log.info("Recordatorios enviados: %d", enviados)
        except Exception:
            log.exception("Error en la ronda de recordatorios")
        time.sleep(settings.intervalo_recordatorios_min * 60)


if __name__ == "__main__":
    main()
