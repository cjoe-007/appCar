from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # En Docker se sobreescribe con la URL de PostgreSQL; en desarrollo local usa SQLite.
    database_url: str = "sqlite:///./appcar.db"
    cors_origins: list[str] = ["*"]
    seed_on_start: bool = True
    # Protege POST /api/admin/paquete. Vacío = endpoint deshabilitado.
    admin_api_key: str = ""

    # "firebase": valida tokens de Firebase Auth (producción).
    # "dev": acepta "Bearer dev:<uid>" sin verificar nada. Solo para desarrollo local y pruebas.
    auth_modo: Literal["firebase", "dev"] = "firebase"
    # Ruta al JSON de la cuenta de servicio de Firebase (Configuración del proyecto → Cuentas de servicio).
    firebase_credenciales: str = ""

    # "firebase": envía push por FCM. "log": solo los escribe en el log (desarrollo).
    push_modo: Literal["firebase", "log"] = "firebase"
    # Cada cuántos minutos revisa el programador si hay recordatorios que enviar.
    intervalo_recordatorios_min: int = 15

    # --- IA (fase 5): búsqueda de planes para vehículos que no están en la BD ---
    # "gemini": Google Gemini (tiene nivel gratuito, ideal para empezar). "anthropic": Claude (mejor calidad, de pago).
    # Sin la clave del proveedor elegido, la búsqueda con IA queda deshabilitada.
    ia_proveedor: Literal["gemini", "anthropic"] = "gemini"
    gemini_api_key: str = ""
    ia_modelo_gemini: str = "gemini-3.8-flash"
    anthropic_api_key: str = ""
    ia_modelo: str = "claude-opus-5"  # modelo de Claude cuando IA_PROVEEDOR=anthropic
    ia_max_trabajos_dia: int = 50  # tope global de búsquedas nuevas por día (controla el gasto)
    ia_max_por_ip_hora: int = 5  # tope por cliente, para evitar abuso
    intervalo_trabajador_seg: int = 5
    # Un plan de IA sin ninguna fuente oficial o confiable no se publica: queda "en_revision" hasta que un
    # administrador lo apruebe en el panel.
    ia_exigir_fuente_confiable: bool = True  # cada cuánto revisa el trabajador si hay búsquedas pendientes

    # --- Talleres (fase 6) ---
    # Servidor Overpass (OpenStreetMap). El público es gratuito con uso moderado; los resultados se guardan en caché.
    overpass_url: str = "https://overpass-api.de/api/interpreter"
    # Overpass pide identificarse con un User-Agent que permita contactarte.
    overpass_user_agent: str = "AppCar/1.0 (app de mantenimiento vehicular)"
    talleres_cache_horas: int = 24

    # Panel de administración (/admin): usuario "admin" y esta clave. Vacía = panel deshabilitado.
    admin_clave: str = ""


settings = Settings()
