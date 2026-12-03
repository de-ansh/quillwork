"""Settings from the environment (or backend/.env)."""
from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+asyncpg://quillwork:quillwork@localhost:5433/quillwork"
    # The one address users open; the API and the React app are served from it (same origin, so cookies just work).
    public_url: str = "http://localhost:5173"
    secret_key: str  # signs session and OAuth cookies: `python -c "import secrets; print(secrets.token_urlsafe(32))"`
    encryption_key: str  # Fernet key for LinkedIn tokens and Gemini keys: `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`
    session_days: int = 30
    data_dir: str = "data"  # generated images live in <data_dir>/images/<user id>/
    default_gemini_api_key: str = ""  # optional server-wide fallback when a user hasn't set their own Gemini key
    scheduler_enabled: bool = True
    scheduler_interval_seconds: int = Field(60, ge=1)

    linkedin_client_id: str = ""
    linkedin_client_secret: str = ""
    google_client_id: str = ""
    google_client_secret: str = ""

    @property
    def secure_cookies(self) -> bool:
        return self.public_url.startswith("https://")


@lru_cache
def get_settings() -> Settings:
    return Settings()
