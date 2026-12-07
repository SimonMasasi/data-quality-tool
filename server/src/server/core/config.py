from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class ServerSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="DQ_SERVER_", env_file=".env", extra="ignore")

    environment: str = "development"
    database_url: str = "postgresql+asyncpg://dq:dq@localhost:5433/dq_server"
    host: str = "127.0.0.1"
    port: int = 8000
    cors_origins: list[str] = ["http://localhost:3000"]
    log_level: str = "INFO"

    # Ed25519 key that signs access tokens and offline leases. Generated on
    # first start outside production; must be provisioned in production.
    signing_key_path: Path = Path("var/keys/signing_ed25519.pem")
    issuer: str = "dq-server"
    access_token_minutes: int = 15
    refresh_token_days: int = 30

    @property
    def is_production(self) -> bool:
        return self.environment == "production"


@lru_cache
def get_settings() -> ServerSettings:
    return ServerSettings()
