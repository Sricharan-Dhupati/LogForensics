"""Application configuration.

All configuration comes from environment variables via pydantic-settings.
The GEMINI API key is optional so the project runs offline in mock mode.
Never commit real values to ``.env`` — copy ``.env.example`` instead.
"""

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime settings for the incident investigation framework."""

    GEMINI_API_KEY: SecretStr | None = None
    IA_LLM: str = "gemini"
    IA_MODEL: str = "gemini-3.8-flash"
    IA_SEED: int | None = None
    IA_MAX_ITERATIONS: int = 5
    IA_MAX_TOOL_CALLS: int = 25

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")


settings = Settings()
