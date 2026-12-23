from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="ATLAS_", env_file=".env", extra="ignore", hide_input_in_errors=True
    )
    port: int = Field(default=8000, ge=1, le=65535)
    log_level: Literal["INFO", "WARNING", "ERROR"] = "INFO"
    minio_port: int = Field(default=19000, ge=1, le=65535)
    db_port: int = Field(default=55432, ge=1, le=65535)
    db_name: str = Field(default="atlas", pattern=r"^atlas(?:_[a-z0-9_]{1,50})?$")

    ollama_port: int = Field(default=11434, ge=1, le=65535)
    embedding_model: str = Field(
        default="qwen3-embedding:0.6b", pattern=r"^[a-zA-Z0-9._-]+:[a-zA-Z0-9._-]+$"
    )
    chat_model: Literal["qwen3:4b-instruct"] = "qwen3:4b-instruct"
    model_timeout: float = Field(default=120, gt=0, le=600)

    @property
    def database_url(self) -> str:
        return (
            f"postgresql+psycopg://atlas:atlas-local-only@127.0.0.1:{self.db_port}/{self.db_name}"
        )
