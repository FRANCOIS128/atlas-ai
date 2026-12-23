from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

Strategy = Literal["dense", "keyword", "rrf", "rerank"]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="ATLAS_", env_file=".env", extra="ignore", hide_input_in_errors=True
    )
    port: int = Field(default=8000, ge=1, le=65535)
    log_level: Literal["INFO", "WARNING", "ERROR"] = "INFO"
    compose_worker: bool = False
    retrieval_strategy: Strategy = "dense"
    force_dense: bool = False
    redis_port: int = Field(default=16379, ge=1, le=65535)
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
        endpoint = "db:5432" if self.compose_worker else f"127.0.0.1:{self.db_port}"
        return f"postgresql+psycopg://atlas:atlas-local-only@{endpoint}/{self.db_name}"

    @property
    def broker_url(self) -> str:
        endpoint = "redis:6379" if self.compose_worker else f"127.0.0.1:{self.redis_port}"
        return f"redis://{endpoint}/0"

    @property
    def minio_endpoint(self) -> str:
        return "minio:9000" if self.compose_worker else f"127.0.0.1:{self.minio_port}"

    @property
    def ollama_url(self) -> str:
        host = "host.docker.internal" if self.compose_worker else "127.0.0.1"
        return f"http://{host}:{self.ollama_port}/api/"
