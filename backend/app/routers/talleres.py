from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app import talleres
from app.db import get_session
from app.schemas import TalleresOut

router = APIRouter(prefix="/api", tags=["talleres"])


def consultor_overpass() -> talleres.Consultor:
    """Dependencia para poder reemplazar Overpass en las pruebas."""
    return talleres.consultar_overpass_http


@router.get("/talleres", response_model=TalleresOut)
def talleres_cercanos(
    lat: float = Query(ge=-90, le=90),
    lon: float = Query(ge=-180, le=180),
    radio_km: float = Query(5, ge=0.5, le=20),
    session: Session = Depends(get_session),
    consultor: talleres.Consultor = Depends(consultor_overpass),
):
    """Talleres cerca de un punto: aliados primero, luego los de OpenStreetMap ordenados por distancia."""
    return talleres.buscar(session, lat, lon, radio_km, consultor)
