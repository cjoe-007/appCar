from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # En Docker se sobreescribe con la URL de PostgreSQL; en desarrollo local usa SQLite.
    database_url: str = "sqlite:///./appcar.db"
    cors_origins: list[str] = ["*"]
    seed_on_start: bool = True
    # Protege POST /api/admin/paquete. Vacío = endpoint deshabilitado.
    admin_api_key: str = ""


settings = Settings()
