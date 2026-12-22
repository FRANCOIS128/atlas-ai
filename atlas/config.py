from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="ATLAS_", env_file=".env", extra="ignore", hide_input_in_errors=True
    )
    port: int = Field(default=8000, ge=1, le=65535)
    log_level: Literal["INFO", "WARNING", "ERROR"] = "INFO"
    db_port: int = Field(default=55432, ge=1, le=65535)
    db_name: str = Field(default="atlas", pattern=r"^atlas(?:_[a-z0-9_]{1,50})?$")

    @property
    def database_url(self) -> str:
        return (
            f"postgresql+psycopg://atlas:atlas-local-only@127.0.0.1:{self.db_port}/{self.db_name}"
        )
