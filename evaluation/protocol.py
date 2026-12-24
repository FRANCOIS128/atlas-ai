"""Read and enforce a tracked evaluation freeze without requiring Git history in CI."""

import json
import platform
import subprocess
from hashlib import sha256
from pathlib import Path

from atlas.config import Settings
from atlas.database import engine_for
from atlas.models import Ollama

ROOT = Path(__file__).resolve().parent
BASE = ROOT.parent
LOCK = ROOT / "freeze.json"
RULES = BASE / "docs/EVALUATION_PROTOCOL.md"


def digest(value):
    return sha256(
        json.dumps(
            value, sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(",", ":")
        ).encode()
    ).hexdigest()


def checksum(path):
    return sha256(path.read_bytes()).hexdigest()


def product():
    files = [BASE / "uv.lock", BASE / "pyproject.toml", BASE / "alembic.ini"]
    for folder in ("atlas", "migrations"):
        files.extend((BASE / folder).rglob("*.py"))
    return digest({str(p.relative_to(BASE)): checksum(p) for p in files})


def machine():
    def read(name):
        return subprocess.check_output(["sysctl", "-n", name], text=True).strip()

    if platform.system() != "Darwin":
        raise ValueError("This live protocol requires the frozen Mac environment.")
    return {
        "cpu": read("machdep.cpu.brand_string"),
        "threads": int(read("hw.ncpu")),
        "memory_bytes": int(read("hw.memsize")),
        "arch": platform.machine(),
        "macos": platform.mac_ver()[0],
        "python": platform.python_version(),
    }


def inventory(settings):
    if (
        settings.compose_worker
        or settings.force_dense
        or settings.retrieval_strategy != "dense"
        or settings.model_timeout != 120
    ):
        raise ValueError("Product options differ from freeze")
    service = Ollama(settings)
    names = {service.name, service.chat_model}
    models = {
        m["name"]: m["digest"] for m in service.request("tags")["models"] if m["name"] in names
    }
    if set(models) != names:
        raise ValueError("Missing local model")
    return models, service.request("version")["version"]


def verify(cfg, source, models, hardware):
    for key, current in [
        ("product_hash", source),
        ("models", models),
        ("machine", hardware),
        ("rules", checksum(RULES)),
    ]:
        if cfg[key] != current:
            raise ValueError(f"Freeze mismatch: {key}")


def frozen():
    cfg = json.loads(LOCK.read_text())
    if digest(cfg) != (ROOT / "freeze.sha256").read_text().strip():
        raise ValueError("Configuration checksum mismatch")
    return cfg


def live():
    cfg = frozen()
    models, version = inventory(Settings())
    verify(cfg, product(), models, machine())
    if cfg["ollama"] != version:
        raise ValueError("Ollama version changed")
    engine = engine_for(Settings(db_name="atlas"))
    try:
        with engine.connect() as connection:
            row = connection.exec_driver_sql(
                "SELECT current_setting('server_version'), extversion, version_num FROM pg_extension CROSS JOIN alembic_version WHERE extname='vector'"
            ).one()
        if (row[0].split()[0], row[1], row[2]) != (cfg["postgres"], cfg["pgvector"], cfg["schema"]):
            raise ValueError("Database version changed")
    finally:
        engine.dispose()
    return cfg


if __name__ == "__main__":
    print("Verified", digest(live()))
