from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

CORE_ROOT = Path(__file__).resolve().parents[2]
ENV_FILE = CORE_ROOT / ".env"


class Settings(BaseSettings):
    app_name: str = "AppBanco BanBif Core"
    environment: str = "development"
    api_v1_prefix: str = "/api/v1"
    database_url: str = Field(default="", alias="DATABASE_URL")
    clientes_database_url: str = Field(default="", alias="CLIENTES_DATABASE_URL")
    ventas_database_url: str = Field(default="", alias="VENTAS_DATABASE_URL")
    jwt_secret_key: str = Field(default="change-me", alias="JWT_SECRET_KEY")
    jwt_algorithm: str = Field(default="HS256", alias="JWT_ALGORITHM")
    access_token_expire_minutes: int = Field(default=60, alias="ACCESS_TOKEN_EXPIRE_MINUTES")
    cors_origins_raw: str = Field(default="http://localhost:5173,http://localhost:3000", alias="CORS_ORIGINS")

    model_config = SettingsConfigDict(env_file=ENV_FILE, env_file_encoding="utf-8", extra="ignore")

    @property
    def cors_origins(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins_raw.split(",") if origin.strip()]

    @property
    def effective_clientes_database_url(self) -> str:
        return self.clientes_database_url or self.database_url

    @property
    def effective_ventas_database_url(self) -> str:
        return self.ventas_database_url or self.database_url


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
