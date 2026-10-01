# AppCar

App de mantenimiento vehicular: app Flutter (`mobile/`) + backend FastAPI con Docker Compose (`backend/`).

**Antes de trabajar, lee `docs/ESTADO_DEL_PROYECTO.md`**: qué está hecho, decisiones, mapa de archivos,
configuración y lo que falta.

## Reglas del proyecto

- Responde al usuario **en español**. El código, comentarios y textos de la app también van en español.
- El cálculo de mantenimiento existe en dos lugares con los mismos casos de prueba:
  `backend/app/mantenimiento.py` y `mobile/lib/logic/mantenimiento.dart`. Si cambias uno, cambia el otro.
- `backend/data/paquete_semilla.json` y `mobile/assets/paquete_base.json` deben ser idénticos (hay una prueba).
- Los planes generados por IA nunca se marcan como `verificado` automáticamente; solo un administrador.
- Planes `en_revision` y `rechazado` nunca se envían a las apps (`NO_PUBLICADOS` en `backend/app/schemas.py`).
- El programador y el trabajador IA deben correr una sola instancia cada uno.
- Todo cambio en `backend/app/models.py` necesita su migración: `alembic revision --autogenerate -m "..."`
  (en `backend/`). Revisa el archivo generado; no uses `create_all`.
- No subir `.env` ni `secrets/`.

## Comandos

- Backend: `cd backend && .venv\Scripts\activate && pytest` · servidor: `uvicorn app.main:app --reload`
  (desarrollo con `AUTH_MODO=dev PUSH_MODO=log`).
- App: `cd mobile && flutter analyze && flutter test` · ejecutar sin Firebase: `flutter run --dart-define=AUTH=dev`.
- Probar la IA real sin guardar: `python -m app.trabajador_ia --probar Marca Modelo Año`.
