from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.routers import admin, catalogo, ia, notificaciones, planes, talleres, usuarios
from app.semilla import inicializar


@asynccontextmanager
async def lifespan(_: FastAPI):
    inicializar(con_semilla=settings.seed_on_start)
    yield


app = FastAPI(title="AppCar API", version="0.1.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins, allow_methods=["*"], allow_headers=["*"])
app.include_router(catalogo.router)
app.include_router(planes.router)
app.include_router(usuarios.router)
app.include_router(notificaciones.router)
app.include_router(ia.router)
app.include_router(talleres.router)
app.include_router(admin.router)


@app.get("/health", tags=["sistema"])
def health():
    return {"ok": True}
