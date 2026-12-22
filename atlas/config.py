from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="ATLAS_", env_file=".env", extra="ignore", hide_input_in_errors=True
    )
    port: int = Field(default=8000, ge=1, le=65535)
    log_level: Literal["INFO", "WARNING", "ERROR"] = "INFO"
