from pathlib import Path

from platformdirs import user_data_dir
from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

# Origins the Tauri webview can load from: macOS/Linux use the custom scheme,
# Windows uses http(s)://tauri.localhost, and `tauri dev` serves Vite on :1420.
DEFAULT_ALLOWED_ORIGINS = [
    "tauri://localhost",
    "http://tauri.localhost",
    "https://tauri.localhost",
    "http://localhost:1420",
]


class EngineSettings(BaseSettings):
    """Engine configuration, read from `DQ_ENGINE_*` environment variables.

    The desktop shell sets `DQ_ENGINE_TOKEN` and `DQ_ENGINE_DATA_DIR` when it
    spawns the sidecar. The token travels in the environment, not argv, so it
    is not visible in process listings.
    """

    model_config = SettingsConfigDict(env_prefix="DQ_ENGINE_", extra="ignore")

    token: SecretStr = Field(description="Bearer token every API request must present")
    data_dir: Path = Field(default_factory=lambda: Path(user_data_dir("DataQualityTool", appauthor=False)))
    log_level: str = "INFO"
    allowed_origins: list[str] = Field(default_factory=lambda: list(DEFAULT_ALLOWED_ORIGINS))

    # Central server. The user can change it on the sign-in screen; that choice
    # is stored locally and wins over this default.
    server_url: str = "http://127.0.0.1:8000"
    server_timeout_seconds: float = 10.0
    sync_interval_seconds: float = 30.0
    # Queries against source databases are cancelled after this long.
    source_statement_timeout_seconds: int = 300
    # Service name under which secrets are stored in the OS keychain.
    keyring_service: str = "com.dataqualitytool.desktop"

    @property
    def logs_dir(self) -> Path:
        return self.data_dir / "logs"

    @property
    def database_path(self) -> Path:
        return self.data_dir / "engine.db"
