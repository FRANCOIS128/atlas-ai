"""Allocate a fresh database and remove only the database created by this run."""

import secrets
from contextlib import contextmanager
from uuid import uuid4

from alembic import command
from alembic.config import Config

from atlas.auth import COOKIE, Actor, digest, provision
from atlas.config import Settings
from atlas.database import engine_for
from atlas.storage import ObjectStore

# Credentials only live in this process, never in worker settings or command arguments.
_passwords: dict[str, str] = {}


def credentials(settings: Settings, username: str = "sandbox-owner"):
    return {"username": username, "password": _passwords[settings.db_name]}


def authenticated(client, settings: Settings, username: str = "sandbox-owner"):
    client.headers["X-Atlas-CSRF"] = "1"
    client.post("/auth/login", json=credentials(settings, username)).raise_for_status()
    return client


def retrieval_actor(client) -> Actor:
    """Bind direct queries to the logged-in sandbox client before starting any timers."""
    if client.app.state.settings.db_name not in _passwords:
        raise ValueError("Retrieval harness requires an active isolated database.")
    identity = client.get("/auth/me").raise_for_status().json()
    return Actor(
        user_id=identity["id"],
        digest=digest(client.cookies[COOKIE]),
        workspace_id=int(client.headers.get("x-atlas-workspace", "1")),
    )


@contextmanager
def isolated_database(revision: str = "head"):
    name = f"atlas_test_{uuid4().hex}"
    admin = engine_for(Settings(db_name="atlas"))
    with admin.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
        conn.exec_driver_sql(f'CREATE DATABASE "{name}"')
        try:
            cfg = Config("alembic.ini")
            cfg.attributes["database_name"] = name
            cfg.attributes["legacy_owner"] = "sandbox-owner"
            command.upgrade(cfg, revision)
            settings = Settings(db_name=name)
            _passwords[name] = secrets.token_urlsafe(24)
            try:
                if revision == "head":
                    provision(settings, **credentials(settings))
                yield settings
            finally:
                _passwords.pop(name, None)
                ObjectStore(settings).clear_test_objects()
        finally:
            conn.exec_driver_sql(f'DROP DATABASE "{name}"')
    admin.dispose()
