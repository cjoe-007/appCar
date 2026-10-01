# AppCar: estado del proyecto y guía para continuar

> Última actualización: 29 de septiembre de 2026.
> Este documento resume todo lo construido, cómo arrancarlo y qué falta. Si retomas el desarrollo (tú o Claude),
> empieza por aquí.

---

## 1. Qué es AppCar

App móvil que le dice al usuario **qué mantenimiento necesita su vehículo** según marca, modelo, año y kilometraje.

- **App Android** (Flutter; lista para iOS en el futuro). Funciona sin internet con los planes que ya tiene guardados.
- **Backend en la nube** (FastAPI + PostgreSQL, todo con Docker Compose). Guarda los planes de mantenimiento,
  las cuentas, el historial y envía recordatorios.
- **IA**: si un vehículo no está en la base de datos, la busca en manuales y fuentes públicas.
- **Panel web de administración** para revisar lo que genera la IA.
- **Mapa de talleres** cercanos (OpenStreetMap + talleres aliados).

Mercado inicial: **Ecuador / Latinoamérica** (textos en español, zona horaria America/Guayaquil, mapa centrado en Quito).

---

## 2. Estado: todas las fases del plan están terminadas

| Fase | Contenido | Estado |
|---|---|---|
| 0 | Datos semilla: 7 modelos comunes en Ecuador | ✅ (valores **referenciales**, falta verificarlos) |
| 1 | App: consulta de mantenimiento sin conexión | ✅ |
| 2 | Backend + Docker | ✅ |
| 3 | Cuentas (Firebase), "Mis vehículos", historial, sincronización | ✅ |
| 4 | Recordatorios push (FCM) y programador | ✅ |
| 5 | Búsqueda con IA (Gemini gratis o Claude) + panel admin | ✅ |
| 5b | Validación de fuentes confiables (oficial / confiable / no confiable) | ✅ |
| 6 | Mapa de talleres (OpenStreetMap + aliados) | ✅ |
| — | Migraciones de BD con Alembic | ✅ |

**Pruebas automáticas:** backend 127 pasan (`pytest`), app 59 pasan (`flutter test`), más una prueba de extremo a
extremo app ↔ backend real. El APK de depuración compila.

**Lo que NO se ha probado todavía** (requiere cuentas o equipos que no estaban disponibles):
- Firebase real (login y push llegando a un teléfono). Se probó con un modo de desarrollo sin Firebase.
- Búsqueda con IA real (Gemini o Claude). Se probó con clientes simulados que imitan los SDK.
- Docker Compose levantado de verdad (Docker no estaba corriendo en la PC). Se validó la configuración.
  Las migraciones se probaron con SQLite; falta verlas correr en PostgreSQL.
- La app en un teléfono o emulador (se compiló el APK y se probaron las pantallas con pruebas de widgets).
- Sí se probó en real: una consulta a OpenStreetMap (Overpass) desde el backend: 138 talleres a 3 km en Quito.

---

## 3. Arquitectura

```
APP FLUTTER (mobile/)                                BACKEND (backend/, Docker Compose)
┌─────────────────────────────────┐                  ┌──────────────────────────────────────────────┐
│ SQLite local                    │   HTTPS / JSON   │ api (FastAPI)                                │
│  - planes (paquete incluido)    │◄────────────────►│  /api/planes, /api/paquete   planes          │
│  - vehículos, historial,        │                  │  /api/sync, /api/yo          cuentas         │
│    recordatorios (sin conexión) │                  │  /api/ia/solicitudes         búsqueda IA     │
│ Cálculo de mantenimiento local  │                  │  /api/talleres               mapa            │
│ Firebase Auth + FCM (push)      │                  │  /admin                      panel web       │
│ Mapa (flutter_map + OSM)        │                  ├──────────────────────────────────────────────┤
└─────────────────────────────────┘                  │ programador    recordatorios cada 15 min     │
                                                     │ trabajador-ia  cola de búsquedas con IA      │
                                                     │ db (PostgreSQL)                              │
                                                     │ caddy          HTTPS automático (producción) │
                                                     └──────────────────────────────────────────────┘
      Servicios externos: Firebase (login y push) · Gemini o Claude (IA) · Overpass/OpenStreetMap (talleres)
```

---

## 4. Qué hace cada parte

### Consulta rápida (sin cuenta)
- Pestaña **Consultar**: marca, modelo, año, km y uso severo → "Vencido / Toca ahora / Próximos / Resto del plan".
- Sin historial se asume que el vehículo siguió el plan desde 0 km (múltiplos del intervalo).
- Si el vehículo no está en la app, lo pide al servidor; si tampoco está, ofrece **Buscar con IA**.
- La app trae incluidos los planes de `mobile/assets/paquete_base.json` y se actualiza con paquetes incrementales.

### Cuentas y "Mis vehículos" (con cuenta)
- Login con correo y contraseña (Firebase Auth). Borrar cuenta disponible (requisito de Google Play).
- Vehículos, lecturas de km y mantenimientos se guardan primero en el teléfono y se sincronizan (`POST /api/sync`).
  Ids UUID generados en el teléfono; en conflicto gana el cambio más reciente.
- Con historial, cada ítem se cuenta desde la última vez que se hizo, en km **o** meses (lo que ocurra primero).

### Recordatorios
- Preferencias por vehículo: activo, km o días de anticipación, hora del aviso, repetir, ítems silenciados/pospuestos.
- El servicio `programador` estima el km de hoy con el promedio de uso y envía **un** push por vehículo a la hora
  elegida (zona horaria del usuario). Pide actualizar el km si pasan 30 días sin hacerlo.
- Bandeja de notificaciones dentro de la app.

### Búsqueda con IA
- Dos pasos: **investigar** (búsqueda web) → **extraer** (plan estructurado con nuestro catálogo de componentes).
- Proveedor configurable: **Gemini** (gratis, por defecto) o **Claude** (de pago, mejor calidad).
- **Validación automática**: intervalos fuera de rango, componentes desconocidos, versiones sin el año pedido,
  URLs inventadas → se descartan.
- **Fuentes confiables** (lista en `/admin/fuentes`):
  - con fuente **oficial** → se publica (confianza máx. 80 %);
  - solo **confiable** → se publica (máx. 60 %);
  - ninguna → **en revisión**, NO se publica hasta que un administrador lo apruebe;
  - fuentes **no confiables** (foros, redes, videos, ventas) se descartan.
- Solo un humano marca un plan como **verificado**.
- Control de costos: una búsqueda por vehículo, 50/día, 5 por IP/hora, 60 s entre reintentos (máx. 3).

### Panel admin (`/admin`, usuario `admin`, clave `ADMIN_CLAVE`)
- Resumen, planes **por revisar**, editar/verificar/rechazar planes, búsquedas IA (notas, reintentar),
  talleres aliados, lista de fuentes, importar paquetes JSON.

### Mapa de talleres
- Pestaña **Talleres**: mapa con tu ubicación, lista por distancia, detalle con **Cómo llegar**, **Llamar**, **Sitio web**.
- Backend combina talleres **aliados** (primero, destacados) con OpenStreetMap (caché 24 h por zona).

---

## 5. Mapa de archivos

### Backend (`backend/app/`)
| Archivo | Qué contiene |
|---|---|
| `main.py` | Arranque de FastAPI y registro de rutas |
| `config.py` | Todas las variables de configuración (se leen del `.env`) |
| `models.py` | Tablas de la BD |
| `schemas.py` | Formatos de entrada/salida de la API (incluye el formato del paquete) |
| `mantenimiento.py` | **Cálculo de mantenimiento** y estimación de km (idéntico a `mobile/lib/logic/mantenimiento.dart`) |
| `repositorio.py` | Importar/exportar planes y paquetes |
| `semilla.py` | Aplica las migraciones (Alembic) y carga datos iniciales |
| `auth.py` | Verificación de tokens Firebase (y modo `dev`) |
| `sincronizacion.py` | Protocolo de sincronización de datos del usuario |
| `estado.py` | Estado de mantenimiento de un vehículo con historial |
| `recordatorios.py`, `programador.py`, `notificador.py` | Recordatorios push |
| `ia.py`, `ia_gemini.py` | IA: prompts, proveedores Claude y Gemini, validación |
| `fuentes.py` | Clasificación de fuentes por dominio |
| `solicitudes_ia.py`, `trabajador_ia.py` | Cola de búsquedas IA y el proceso que la atiende |
| `talleres.py` | Talleres: Overpass + aliados + caché |
| `routers/` | Endpoints: `planes`, `catalogo`, `usuarios`, `notificaciones`, `ia`, `talleres`, `admin` |
| `plantillas/` | HTML del panel admin |
| `../migraciones/versions/` | Migraciones de la BD (Alembic); `../alembic.ini` es su configuración |
| `../data/paquete_semilla.json` | Planes iniciales (debe ser igual a `mobile/assets/paquete_base.json`) |
| `../data/fuentes_semilla.json` | Lista inicial de dominios oficiales / no confiables |

### App (`mobile/lib/`)
| Carpeta / archivo | Qué contiene |
|---|---|
| `main.dart` | Arranque: Firebase o modo dev, BD local, servicios |
| `servicios.dart` | Contenedor de servicios que usan las pantallas |
| `logic/mantenimiento.dart` | Cálculo de mantenimiento (mismo que el backend) |
| `data/` | BD local SQLite, API, repositorio de planes, datos del usuario, sincronizador |
| `models/` | Plan, datos de usuario, taller |
| `auth/`, `push/`, `ubicacion/` | Login, notificaciones push, GPS |
| `ui/` | Pantallas |
| `firebase_options.dart` | **Marcador**: lo reemplaza `flutterfire configure` |

---

## 6. Decisiones importantes (y por qué)

- **Flutter** para Android e iOS con un solo código.
- **FastAPI (Python)**: cómodo para IA y procesamiento de datos.
- **Sin Redis/Celery**: el programador y el trabajador IA son procesos simples en Docker; suficiente para empezar.
  **Deben correr una sola instancia cada uno.**
- **Offline-first**: todo se guarda en el teléfono y se sincroniza; la consulta no necesita internet.
- **La lógica de mantenimiento está duplicada** (Python y Dart) con los mismos casos de prueba en ambos lados.
  Si cambias una, cambia la otra.
- **Gemini por defecto** porque es gratis para empezar; Claude cuando quieras mejor calidad (una línea en `.env`).
- **Los planes de IA nunca se marcan solos como verificados**; sin fuente confiable ni siquiera se publican.
- **Alembic para la BD**: al arrancar, la API (y el programador y el trabajador IA) ejecuta `alembic upgrade head`.
  En PostgreSQL un candado (`pg_advisory_lock`) hace que migre uno solo. Una BD creada antes de Alembic se marca
  como la revisión `0001` sin perder datos. **Cada cambio en `models.py` necesita su migración**:
  `cd backend && alembic revision --autogenerate -m "descripción"` (una prueba falla si se olvida).
- **OpenStreetMap** para el mapa (gratis). Con muchos usuarios hay que usar un proveedor de teselas propio.

---

## 7. Configuración (`.env`)

Copia `.env.example` a `.env` en la raíz y completa:

| Variable | Para qué | Valor |
|---|---|---|
| `POSTGRES_PASSWORD` | Clave de la base de datos | Una clave segura |
| `ADMIN_CLAVE` | Clave del panel `/admin` | Una clave segura |
| `ADMIN_API_KEY` | Importar paquetes por API (opcional) | Clave o vacío |
| `AUTH_MODO` | `firebase` (producción) o `dev` (pruebas, **nunca en un servidor público**) | `firebase` |
| `PUSH_MODO` | `firebase` o `log` (solo escribe en el log) | `firebase` |
| `IA_PROVEEDOR` | `gemini` o `anthropic` | `gemini` |
| `GEMINI_API_KEY` | Clave de Gemini | De aistudio.google.com |
| `ANTHROPIC_API_KEY` | Clave de Claude (si usas Claude) | De platform.claude.com |
| `IA_EXIGIR_FUENTE_CONFIABLE` | No publicar planes IA sin fuente confiable | `true` |
| `DOMINIO` | Dominio del servidor (producción) | p. ej. `appcar.duckdns.org` |

Además: `secrets/firebase.json` (cuenta de servicio de Firebase). **Nunca subas `.env` ni `secrets/` a git.**

---

## 8. Guía para arrancar todo (en orden)

### Paso 1. Guardar el trabajo en git
```bash
git rm -r --cached mobile/android/.kotlin
git add .
git commit -m "Fases 3 a 6, IA con Gemini y validación de fuentes"
```

### Paso 2. Probar en tu PC sin Firebase ni IA
Backend (terminal 1, carpeta `backend`):
```bash
python -m venv .venv                 # solo la primera vez
.venv\Scripts\activate
pip install -r requirements-dev.txt  # solo la primera vez
set AUTH_MODO=dev
set PUSH_MODO=log
set ADMIN_CLAVE=una-clave
uvicorn app.main:app --reload
```
- API: http://localhost:8000/docs
- Panel: http://localhost:8000/admin

App (terminal 2, carpeta `mobile`, con el emulador Android abierto):
```bash
flutter pub get
flutter run --dart-define=AUTH=dev
```
Prueba: consulta, "Mis vehículos" (cualquier correo entra), registrar mantenimiento, talleres.

### Paso 3. Firebase (cuentas y notificaciones)
1. https://console.firebase.google.com → crear proyecto.
2. **Authentication** → activar **Correo/contraseña**.
3. **Configuración del proyecto → Cuentas de servicio** → generar clave privada → guardar como `secrets/firebase.json`.
4. Conectar la app:
   ```bash
   dart pub global activate flutterfire_cli
   cd mobile
   flutterfire configure --platforms=android,ios
   ```
5. Desde aquí la app se ejecuta sin `--dart-define=AUTH=dev` y el backend con `AUTH_MODO=firebase`.

### Paso 4. IA con Gemini (gratis)
1. https://aistudio.google.com → **Get API key**.
2. Prueba real (no guarda nada):
   ```bash
   cd backend
   .venv\Scripts\activate
   set GEMINI_API_KEY=tu-clave
   python -m app.trabajador_ia --probar Suzuki Swift 2020
   ```
   Muestra las notas, las fuentes con su nivel (oficial/confiable/…), las advertencias y el plan.
3. Completa la lista de sitios oficiales de cada marca en Ecuador en `/admin/fuentes`
   (hoy solo están toyota.com.ec y chevrolet.com.ec de Ecuador; sin su sitio oficial, los planes quedan en revisión).
4. Lee los términos de Google sobre resultados de búsqueda: https://ai.google.dev/gemini-api/terms

### Paso 5. Subir el servidor (Oracle Cloud, gratis)
1. Cuenta en Oracle Cloud → VM **Always Free** (ARM, Ubuntu). Instalar Docker.
2. Dominio gratis en https://www.duckdns.org apuntando a la IP de la VM.
3. Abrir puertos **80 y 443** en la red de Oracle (y en el firewall de Ubuntu).
4. Copiar el proyecto, `.env` completo y `secrets/firebase.json` a la VM.
5. Levantar:
   ```bash
   docker compose --profile prod up -d --build
   docker compose logs -f          # ver que todo arranque
   ```
   La API aplica las migraciones al arrancar (aún no se han visto correr en PostgreSQL). Para confirmarlo:
   ```bash
   docker compose exec api alembic current    # debe mostrar: 0001 (head)
   ```
6. Compilar la app contra tu servidor:
   ```bash
   flutter build apk --release --dart-define=API_URL=https://tu-dominio
   ```

### Paso 6. Antes de publicar en Google Play
- [x] **Alembic (migraciones de BD)**: hecho. Ver la sección 6.
- [ ] Verificar los 7 planes semilla contra los manuales y marcarlos "verificado" en el panel.
- [ ] Firma de la app (keystore) y cuenta de Google Play Console (pago único).
- [ ] Política de privacidad publicada (Google Play la exige).
- [ ] Proveedor de teselas de mapa propio (MapTiler, Stadia…): `--dart-define=TILES_URL=...`.
- [ ] Cargar talleres aliados si tienes convenios (`/admin/talleres`).

---

## 9. Comandos de pruebas

```bash
# Backend
cd backend && .venv\Scripts\activate && pytest

# App
cd mobile && flutter analyze && flutter test

# Migraciones (en backend/, con el .venv activo)
alembic revision --autogenerate -m "descripción"   # después de cambiar app/models.py
alembic upgrade head                               # aplicar (la API también lo hace al arrancar)
alembic current                                    # versión actual de la BD
alembic check                                      # avisa si models.py tiene cambios sin migración

# Extremo a extremo (backend real + app): en una terminal
cd backend && set AUTH_MODO=dev && set PUSH_MODO=log && uvicorn app.main:app --port 8765
# en otra
cd mobile && set API_URL_TEST=http://127.0.0.1:8765 && flutter test test/datos_usuario_test.dart
```

---

## 10. Ideas pendientes (no implementadas)

- Recordar la última consulta de quien no tiene cuenta (marca/modelo/año ya llenos al abrir).
- "Mis vehículos" sin cuenta (solo en el teléfono, se sube al crear cuenta).
- Login con Google.
- Foto de la factura en cada mantenimiento.
- Versión iOS (necesita Mac o un servicio de compilación y cuenta de Apple Developer).
- Estadísticas de gasto por vehículo; más marcas/modelos en la semilla.

---

## 11. Registro de cambios

| Fecha | Cambio |
|---|---|
| 22-sep-2026 | Fases 0 a 6 terminadas; IA con Gemini y validación de fuentes (commit `5bdfd31`). |
| 29-sep-2026 | Migraciones de BD con Alembic: `backend/alembic.ini`, `backend/migraciones/` (revisión `0001` con las 18 tablas), `migrar()` en `app/semilla.py` reemplaza a `create_all`, 5 pruebas nuevas en `tests/test_migraciones.py`. Probado con SQLite; falta PostgreSQL. |

---

## 12. Cómo continuar con Claude

Abre Claude Code en la carpeta del proyecto. El archivo `CLAUDE.md` de la raíz le da el contexto y le indica
leer este documento. Puedes pedir, por ejemplo: *"agrega login con Google"* o *"ayúdame con el paso 5"*.
