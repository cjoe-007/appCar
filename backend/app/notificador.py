"""Envío de notificaciones push. En producción por Firebase Cloud Messaging; en desarrollo solo se registran en el log."""

import logging
from typing import Protocol

from app.config import settings

log = logging.getLogger("appcar.push")


class Notificador(Protocol):
    def enviar(self, tokens: list[str], titulo: str, cuerpo: str, datos: dict[str, str]) -> list[str]:
        """Envía a todos los tokens. Devuelve los tokens inválidos (app desinstalada) para borrarlos."""
        ...


class NotificadorLog:
    def __init__(self) -> None:
        self.enviados: list[tuple[list[str], str, str, dict[str, str]]] = []

    def enviar(self, tokens, titulo, cuerpo, datos):
        self.enviados.append((tokens, titulo, cuerpo, datos))
        log.info("PUSH a %d dispositivo(s): %s — %s %s", len(tokens), titulo, cuerpo, datos)
        return []


class NotificadorFirebase:
    def enviar(self, tokens, titulo, cuerpo, datos):
        if not tokens:
            return []
        from firebase_admin import messaging

        from app.auth import firebase_app

        mensaje = messaging.MulticastMessage(
            tokens=tokens,
            notification=messaging.Notification(title=titulo, body=cuerpo),
            data=datos,
            # Alta prioridad: algunos fabricantes retrasan las de prioridad normal por ahorro de batería.
            android=messaging.AndroidConfig(
                priority="high",
                notification=messaging.AndroidNotification(channel_id="recordatorios"),
            ),
            apns=messaging.APNSConfig(headers={"apns-priority": "10"}),
        )
        respuesta = messaging.send_each_for_multicast(mensaje, app=firebase_app())
        invalidos = []
        for token, r in zip(tokens, respuesta.responses, strict=True):
            if r.success:
                continue
            if isinstance(r.exception, messaging.UnregisteredError | messaging.SenderIdMismatchError):
                invalidos.append(token)
            else:
                log.warning("Error enviando push: %s", r.exception)
        return invalidos


def crear_notificador() -> Notificador:
    return NotificadorFirebase() if settings.push_modo == "firebase" else NotificadorLog()
