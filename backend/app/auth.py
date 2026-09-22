"""Autenticación: la app inicia sesión con Firebase Auth y envía el ID token en `Authorization: Bearer <token>`."""

from dataclasses import dataclass
from functools import cache

from fastapi import Depends, Header, HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import settings
from app.db import get_session
from app.models import Usuario


@dataclass
class Identidad:
    uid: str
    email: str | None
    nombre: str | None


@cache
def firebase_app():
    import firebase_admin
    from firebase_admin import credentials

    if not settings.firebase_credenciales:
        raise RuntimeError("Falta FIREBASE_CREDENCIALES (ruta al JSON de la cuenta de servicio).")
    return firebase_admin.initialize_app(credentials.Certificate(settings.firebase_credenciales))


def verificar_token(token: str) -> Identidad:
    if settings.auth_modo == "dev":
        if not token.startswith("dev:") or len(token) <= 4:
            raise HTTPException(401, "Token de desarrollo inválido (formato: dev:<uid>)")
        uid = token[4:]
        return Identidad(uid=uid, email=f"{uid}@dev.local", nombre=None)

    from firebase_admin import auth

    try:
        datos = auth.verify_id_token(token, app=firebase_app())
    except Exception as e:  # token vencido, revocado, mal formado…
        raise HTTPException(401, "Sesión inválida o vencida") from e
    return Identidad(uid=datos["uid"], email=datos.get("email"), nombre=datos.get("name"))


def borrar_cuenta_firebase(uid: str) -> None:
    if settings.auth_modo == "dev":
        return
    from firebase_admin import auth

    auth.delete_user(uid, app=firebase_app())


def usuario_actual(
    authorization: str | None = Header(default=None),
    session: Session = Depends(get_session),
) -> Usuario:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(401, "Falta el token de sesión")
    identidad = verificar_token(authorization.removeprefix("Bearer ").strip())

    consulta = select(Usuario).where(Usuario.firebase_uid == identidad.uid)
    usuario = session.scalar(consulta)
    if usuario is None:
        usuario = Usuario(firebase_uid=identidad.uid, email=identidad.email, nombre=identidad.nombre)
        session.add(usuario)
        try:
            session.commit()
        except IntegrityError:
            # Dos peticiones simultáneas del mismo usuario nuevo: la otra ya lo creó.
            session.rollback()
            usuario = session.scalar(consulta)
    return usuario
