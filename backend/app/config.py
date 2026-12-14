"""Application configuration loaded strictly from backend/.env."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent
ENV_FILE_PATH = BACKEND_DIR / ".env"

_PLACEHOLDER_MARKERS = (
    "your_coingecko",
    "your_gemini",
    "changeme",
    "replace_me",
)


def _is_configured_secret(secret: SecretStr | None) -> bool:
    if secret is None:
        return False
    value = secret.get_secret_value().strip()
    if not value:
        return False
    lowered = value.lower()
    return not any(marker in lowered for marker in _PLACEHOLDER_MARKERS)


class Settings(BaseSettings):
    """Typed environment settings for TailGuard AI backend."""

    model_config = SettingsConfigDict(
        env_file=str(ENV_FILE_PATH),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    coingecko_api_key: SecretStr | None = None
    gemini_api_key: SecretStr | None = None

    coingecko_rest_base_url: str = "https://pro-api.coingecko.com/api/v3"
    coingecko_ws_url: str = "wss://stream.coingecko.com/v1"
    coingecko_timeout_seconds: float = 12.0

    gemini_model: str = "gemini-3.5-flash-lite"
    gemini_timeout_seconds: float = 20.0

    radar_cache_ttl_seconds: int = 15
    dossier_cache_ttl_seconds: int = 30

    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    @property
    def has_coingecko_key(self) -> bool:
        return _is_configured_secret(self.coingecko_api_key)

    @property
    def has_gemini_key(self) -> bool:
        return _is_configured_secret(self.gemini_api_key)

    @property
    def cors_origins_list(self) -> list[str]:
        return [
            origin.strip()
            for origin in self.cors_origins.split(",")
            if origin.strip()
        ]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached Settings instance."""
    return Settings()
