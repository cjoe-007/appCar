# AppCar

App que indica qué mantenimiento necesita un vehículo según marca, modelo, año y kilometraje.

```
mobile/    App Flutter (Android; iOS en el futuro). BD SQLite local, funciona sin internet.
backend/   API FastAPI + PostgreSQL + programador de recordatorios push + trabajador de IA + panel admin.
```

## Cómo funciona

1. La app trae incluido `mobile/assets/paquete_base.json` y lo carga en SQLite en el primer arranque.
2. Al consultar un vehículo busca primero en SQLite; si no lo tiene, lo pide a `GET /api/planes/buscar` y lo guarda.
3. El botón de sincronizar descarga solo los planes nuevos o modificados: `GET /api/paquete?desde=<versión local>`.
4. El cálculo (`vencido` / `toca ahora` / `próximos` / `al día`) se hace en el teléfono. La misma lógica existe en
   `backend/app/mantenimiento.py` y `mobile/lib/logic/mantenimiento.dart` con los mismos casos de prueba.
   - Consulta rápida (sin cuenta): calcula por múltiplos del intervalo, suponiendo que se siguió el plan desde 0 km.
   - Mis vehículos (con cuenta): usa el historial real; cuenta el intervalo desde el último registro, en km y en
     meses (lo que ocurra primero).

### Cuentas y sincronización (fase 3)

- Login con Firebase Auth (correo + contraseña). La app envía el ID token y el backend lo valida.
- Vehículos, lecturas de km y mantenimientos se guardan primero en SQLite (funciona sin conexión) y se
  sincronizan con `POST /api/sync`: la app sube lo pendiente y baja lo cambiado desde su última `revision`.
  Ante un conflicto gana el cambio más reciente (`actualizado_en`). Los ids son UUID generados en el teléfono.
- Al cerrar sesión se borran los datos locales del usuario (quedan en su cuenta).
- `DELETE /api/yo` borra la cuenta y todos sus datos (requisito de Google Play).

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

### Recordatorios push (fase 4)

- Cada vehículo tiene sus preferencias (se sincronizan igual que el resto): activo, cuántos km o días antes avisar,
  hora del aviso (en la zona horaria del usuario), cada cuántos días repetir si no lo hace, componentes silenciados
  y pospuestos ("recordarme en 7 días").
- El servicio `programador` (`python -m app.programador`) revisa cada 15 minutos. A la hora elegida:
  1. estima el km de hoy con el promedio de las lecturas del usuario (si registró 41.550 km el 1/jun y 40.000 el
     1/may, son 50 km/día);
  2. evalúa el plan con el historial y envía **un** push por vehículo con lo que vence dentro de la anticipación;
  3. si el usuario no actualiza el km hace más de 30 días, le pregunta cuántos km tiene.
- Cada aviso queda también en la bandeja de la app (`GET /api/notificaciones`), aunque se descarte el push.
- Al tocar la notificación se abre el vehículo (o el diálogo para ingresar el km).
- Debe correr **una sola** instancia del programador; dos enviarían avisos duplicados.
- Probar sin Firebase: `PUSH_MODO=log` escribe los avisos en el log (`docker compose logs -f programador`), y
  `python -m app.programador --una-vez` hace una sola revisión.

### Búsqueda con IA y panel de administración (fase 5)

Cuando un vehículo no está ni en la app ni en el servidor, la app ofrece **"Buscar con IA"**:

1. `POST /api/ia/solicitudes` crea una búsqueda (o reutiliza una igual en curso) y la app consulta
   `GET /api/ia/solicitudes/{id}` cada pocos segundos hasta que termina.
2. El servicio `trabajador-ia` (`python -m app.trabajador_ia`) la procesa con el proveedor de `IA_PROVEEDOR`,
   en dos pasos:
   - **Investigación** con búsqueda web: manual del propietario o fuentes confiables → notas con URLs.
   - **Extracción** con salida estructurada: las notas se convierten en un plan con nuestro catálogo de componentes.

   | `IA_PROVEEDOR` | Modelo | Costo | Clave |
   |---|---|---|---|
   | `gemini` (por defecto) | `IA_MODELO_GEMINI`, por defecto `gemini-3.8-flash`, con búsqueda de Google | Nivel gratuito con límites por minuto/día y búsquedas mensuales incluidas | `GEMINI_API_KEY` ([AI Studio](https://aistudio.google.com)) |
   | `anthropic` | `claude-opus-5` con búsqueda y lectura web | De pago, mejor calidad | `ANTHROPIC_API_KEY` |

   Se cambia de proveedor con una línea en `.env`, sin tocar la app. En el nivel gratuito de Gemini, Google puede
   usar lo enviado para mejorar sus productos (aquí solo se envía marca, modelo y año). Revisa también los
   [términos de la búsqueda de Google en Gemini](https://ai.google.dev/gemini-api/terms) sobre cómo mostrar y
   guardar resultados.
3. **Validación automática** (`app/ia.py`): descarta intervalos fuera de rango, componentes desconocidos, versiones
   que no incluyen el año pedido o sin cambio de aceite, y fuentes que no aparecieron en la búsqueda (URLs
   inventadas). La confianza de un plan de IA nunca supera 0,8.
4. **Fuentes confiables.** Cada fuente se clasifica con la lista de dominios de `/admin/fuentes` (se carga una
   inicial desde `backend/data/fuentes_semilla.json`; complétala con los sitios oficiales de tu país):

   | Mejor fuente del plan | Resultado | Confianza máx. |
   |---|---|---|
   | **oficial** (sitio del fabricante) | se publica como `generado_ia` | 80 % |
   | **confiable** (sitio técnico serio) | se publica como `generado_ia` | 60 % |
   | ninguna de las anteriores | `en_revision`: **no se publica** hasta que lo apruebes | 40 % |

   Las fuentes **no confiables** (foros, redes sociales, videos, sitios de venta) se descartan. La IA recibe los
   sitios oficiales de la marca para buscarlos primero; con Claude, además, los no confiables se bloquean en la
   búsqueda. Para publicar sin exigir fuente confiable: `IA_EXIGIR_FUENTE_CONFIABLE=false`.
5. Los planes publicados llegan a las apps por la sincronización normal, con el aviso "Plan generado por IA…
   confirma con tu manual" y la lista de fuentes. **Solo un administrador puede marcarlos como `verificado`.**

Control de costos: una búsqueda por vehículo (se reutiliza), `IA_MAX_TRABAJOS_DIA` (50) y `IA_MAX_POR_IP_HORA` (5).
Tras un error (p. ej. el límite por minuto del nivel gratuito) se esperan 60 s antes de reintentar, hasta 3 intentos.
Lo que la IA no encontró no se vuelve a buscar durante 30 días. Sin `ANTHROPIC_API_KEY` la función queda
deshabilitada (la app muestra "no disponible"). Con Claude se activa el *fallback* del servidor
(`fallbacks: "default"`): si el modelo declina una solicitud, la API la reintenta automáticamente con otro modelo.

Probar una búsqueda real sin guardar nada (usa la cuota gratuita de Gemini o los créditos de Claude):

```bash
cd backend && GEMINI_API_KEY=... python -m app.trabajador_ia --probar Suzuki Swift 2020
```

Cada plan guarda en sus notas qué modelo lo generó, para comparar calidad en el panel admin.

**Panel admin** en `/admin` (usuario `admin`, clave `ADMIN_CLAVE`; úsalo solo detrás de HTTPS):
- Resumen y lista de planes **por revisar** (generados por IA).
- Editar un plan (datos de la versión, ítems, fuentes) y **verificarlo** o **rechazarlo**. Cada cambio genera una
  versión de datos nueva: las apps lo reciben al sincronizar, y los rechazados se borran de las apps.
- Búsquedas con IA: estado, notas de la investigación, advertencias de la validación y **reintentar**.
- Importar paquetes JSON.

### Mapa de talleres (fase 6)

- Pestaña **Talleres** en la app: mapa (OpenStreetMap) con tu ubicación, lista ordenada por distancia y detalle
  con **Cómo llegar** (abre Google Maps), **Llamar** y **Sitio web**. "Buscar en esta zona" al mover el mapa y
  radio de 2 a 20 km. Sin permiso de ubicación, el mapa arranca en Quito y se puede mover a mano.
- El vehículo con mantenimientos vencidos o por hacer muestra un acceso directo a los talleres cercanos.
- `GET /api/talleres?lat=&lon=&radio_km=` combina:
  - **Talleres aliados** (tabla propia, se administran en `/admin/talleres`): aparecen primero y destacados,
    con servicios y notas (p. ej. descuentos).
  - **OpenStreetMap** vía Overpass (`shop=car_repair`, `shop=tyres`, `craft=car_repair`). Las consultas se
    agrupan por zona (~5 km) y se guardan en caché 24 h, respetando el uso justo del servicio comunitario.
    Si Overpass no responde se devuelven solo los aliados y la app lo avisa.
- En OpenStreetMap la cobertura de nombres es buena, pero pocos talleres tienen teléfono u horario: los aliados
  complementan esa información.
- **Teselas del mapa:** por defecto `tile.openstreetmap.org`, adecuado para desarrollo y poco tráfico. Con muchos
  usuarios su política de uso pide un proveedor propio (MapTiler, Stadia Maps, etc., con capa gratuita):
  `--dart-define=TILES_URL=https://…/{z}/{x}/{y}.png`. La atribución a OpenStreetMap es obligatoria y ya se muestra.

### Firebase (cuentas)

1. Crea un proyecto en https://console.firebase.google.com y activa **Authentication → Correo/contraseña**.
   Cloud Messaging (push) viene activado por defecto.
2. Backend: en *Configuración del proyecto → Cuentas de servicio* genera una clave privada y guárdala como
   `secrets/firebase.json` (la carpeta está en `.gitignore`; nunca la subas al repositorio).
3. App: instala la CLI y genera la configuración (reemplaza `mobile/lib/firebase_options.dart`):

   ```bash
   dart pub global activate flutterfire_cli
   cd mobile && flutterfire configure --platforms=android,ios
   ```

**Modo desarrollo sin Firebase:** backend con `AUTH_MODO=dev PUSH_MODO=log` y app con `--dart-define=AUTH=dev`.
Cualquier correo entra sin contraseña y no hay push (la bandeja sí funciona). Nunca uses `AUTH_MODO=dev` en un
servidor público.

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
flutter run --dart-define=AUTH=dev                      # sin Firebase, emulador → backend en http://10.0.2.2:8000
flutter run                                             # con Firebase (después de flutterfire configure)
flutter run --dart-define=API_URL=http://192.168.1.50:8000   # teléfono físico en tu red
flutter build apk --release --dart-define=API_URL=https://tu-dominio
```

Si modificas `backend/data/paquete_semilla.json`, cópialo a `mobile/assets/paquete_base.json`
(hay una prueba del backend que falla si difieren).

Prueba de sincronización contra el backend real:

```bash
cd backend && AUTH_MODO=dev PUSH_MODO=log uvicorn app.main:app --port 8765     # en otra terminal
cd mobile && API_URL_TEST=http://127.0.0.1:8765 flutter test test/datos_usuario_test.dart
```

## Fases

- [x] 0 · Datos semilla
- [x] 1 · App sin conexión (consulta de mantenimiento)
- [x] 2 · Backend + Docker
- [x] 3 · Cuentas (Firebase Auth), mis vehículos, historial de mantenimientos
- [x] 4 · Recordatorios push (FCM + programador)
- [x] 5 · IA para vehículos que no están en la BD + panel admin
- [x] 6 · Mapa de talleres (OpenStreetMap + talleres aliados)

## Migraciones de la BD (Alembic)

La API aplica sola las migraciones pendientes al arrancar. Después de cambiar `backend/app/models.py`:

```bash
cd backend
alembic revision --autogenerate -m "descripción del cambio"   # crea migraciones/versions/000X_....py
```

Revisa el archivo generado (Alembic a veces no detecta renombres) y súbelo junto con el cambio del modelo.
La prueba `test_las_migraciones_coinciden_con_los_modelos` falla si olvidas crear la migración.

## Pendiente antes de producción

- Verificar los planes semilla con los manuales y marcarlos como `verificado`.
- Firma de la app para Google Play (keystore) y política de privacidad publicada.
