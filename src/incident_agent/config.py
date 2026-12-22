"""Application configuration.

All configuration comes from environment variables via pydantic-settings.
The GEMINI API key is optional so the project runs offline in mock mode.
Never commit real values to ``.env`` — copy ``.env.example`` instead.
"""

from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime settings for the incident investigation framework."""

    GEMINI_API_KEY: SecretStr | None = None
    IA_LLM: Literal["gemini", "mock"] = "gemini"
    IA_MODEL: str = "gemini-3.8-flash"
    IA_SEED: int | None = None
    IA_MAX_ITERATIONS: int = Field(5, ge=1, le=20)
    IA_MAX_TOOL_CALLS: int = Field(25, ge=1, le=100)

    model_config = SettingsConfigDict(
        env_ignore_empty=True, env_file=".env", env_file_encoding="utf-8"
    )


settings = Settings()
