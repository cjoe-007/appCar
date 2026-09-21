# AppCar

App que indica qué mantenimiento necesita un vehículo según marca, modelo, año y kilometraje.

```
mobile/    App Flutter (Android; iOS en el futuro). BD SQLite local, funciona sin internet.
backend/   API FastAPI + PostgreSQL. Entrega los planes y los paquetes de sincronización.
```

## Cómo funciona

1. La app trae incluido `mobile/assets/paquete_base.json` y lo carga en SQLite en el primer arranque.
2. Al consultar un vehículo busca primero en SQLite; si no lo tiene, lo pide a `GET /api/planes/buscar` y lo guarda.
3. El botón de sincronizar descarga solo los planes nuevos o modificados: `GET /api/paquete?desde=<versión local>`.
4. El cálculo (`toca ahora` / `próximos` / `al día`) se hace en el teléfono. La misma lógica existe en
   `backend/app/mantenimiento.py` y `mobile/lib/logic/mantenimiento.dart` con los mismos casos de prueba.

> Los planes semilla están marcados como `sin_verificar`: son valores referenciales, no copiados del manual del
> fabricante. Verifícalos antes de publicar y cámbiales el estado a `verificado`.

## Backend

### Con Docker (recomendado)

```bash
cp .env.example .env        # y cambia POSTGRES_PASSWORD / ADMIN_API_KEY
docker compose up -d --build
```

Documentación interactiva de la API: http://localhost:8000/docs

Producción con HTTPS automático (necesita un dominio apuntando al servidor y `DOMINIO` en `.env`):

```bash
docker compose --profile prod up -d --build
```

### Sin Docker (desarrollo)

```bash
cd backend
python -m venv .venv
.venv/Scripts/activate            # Windows  (Linux/Mac: source .venv/bin/activate)
pip install -r requirements-dev.txt
uvicorn app.main:app --reload     # usa SQLite (backend/appcar.db)
pytest
```

### Cargar o actualizar planes

Mientras no exista el panel admin, se envía un paquete JSON (mismo formato que `backend/data/paquete_semilla.json`):

```bash
curl -X POST http://localhost:8000/api/admin/paquete \
  -H "X-Admin-Key: <ADMIN_API_KEY>" -H "Content-Type: application/json" \
  -d @mi_paquete.json
```

Cada plan importado recibe una versión de datos nueva, y las apps lo descargan en su próxima sincronización.

## App móvil

```bash
cd mobile
flutter test
flutter run                                             # emulador Android → backend en http://10.0.2.2:8000
flutter run --dart-define=API_URL=http://192.168.1.50:8000   # teléfono físico en tu red
flutter build apk --release --dart-define=API_URL=https://tu-dominio
```

Si modificas `backend/data/paquete_semilla.json`, cópialo a `mobile/assets/paquete_base.json`
(hay una prueba del backend que falla si difieren).

## Fases

- [x] 0 · Datos semilla
- [x] 1 · App sin conexión (consulta de mantenimiento)
- [x] 2 · Backend + Docker
- [ ] 3 · Cuentas (Firebase Auth), mis vehículos, historial de mantenimientos
- [ ] 4 · Recordatorios push (FCM + scheduler)
- [ ] 5 · IA para vehículos que no están en la BD + panel admin
- [ ] 6 · Mapa de talleres (OpenStreetMap)
