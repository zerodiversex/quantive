"""Neon Postgres for the long-running API.

App traffic uses the pooled DATABASE_URL through SQLModel. Alembic uses the
direct URL, because PgBouncer is already the pool and schema changes need a
session connection. Prepared statements stay off in transaction-mode pooling.

Saved files stay on disk and are what a run reads. copy_saved writes the same
payload into the research tables. A database failure leaves the file in place.
"""

from __future__ import annotations

import json
import os
import threading
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.pool import NullPool
from sqlmodel import Session

_lock = threading.Lock()
_engine: Engine | None = None
_schema_ready = False


def repo_root() -> Path:
    return Path(__file__).resolve().parents[2]


def load_local_env(root: Path | None = None) -> None:
    """Fill missing env vars from .env, then .env.local. Existing vars stay."""
    base = root or repo_root()
    found: dict[str, str] = {}
    for name in (".env", ".env.local"):
        path = base / name
        if not path.is_file():
            continue
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            found[key.strip()] = value.strip().strip('"').strip("'")
    for key, value in found.items():
        os.environ.setdefault(key, value)


def app_database_url(url: str) -> str:
    """Drop channel binding. The pooled endpoint does not finish that handshake."""
    parts = urlparse(url)
    query = urlencode(
        [
            (key, value)
            for key, value in parse_qsl(parts.query, keep_blank_values=True)
            if key != "channel_binding"
        ]
    )
    return urlunparse(parts._replace(query=query))


def sqlalchemy_url(url: str) -> str:
    """Point a Neon URL at the psycopg driver SQLAlchemy already uses."""
    cleaned = app_database_url(url)
    if cleaned.startswith("postgresql+psycopg://"):
        return cleaned
    if cleaned.startswith("postgresql://"):
        return "postgresql+psycopg://" + cleaned[len("postgresql://") :]
    if cleaned.startswith("postgres://"):
        return "postgresql+psycopg://" + cleaned[len("postgres://") :]
    return cleaned


def app_sqlalchemy_url() -> str:
    load_local_env()
    raw = os.environ.get("DATABASE_URL")
    if not raw:
        raise RuntimeError("DATABASE_URL is not set")
    return sqlalchemy_url(raw)


def direct_database_url() -> str:
    """Schema changes use the unpooled host. App traffic stays on the pooler."""
    load_local_env()
    raw = os.environ.get("DATABASE_URL_UNPOOLED") or os.environ.get("DATABASE_URL")
    if not raw:
        raise RuntimeError("DATABASE_URL is not set")
    return sqlalchemy_url(raw)


def copy_saved(kind: str, key: str, path: Path, payload: object, root: Path) -> None:
    """Store one local file in the research tables. The file write has already succeeded."""
    del path, root
    try:
        _ensure_schema()
        body = json.loads(json.dumps(payload, default=str))
        if not isinstance(body, dict):
            body = {"value": body}
        with _lock:
            with Session(_engine_for_app()) as session:
                from quantive.store import save_payload

                save_payload(session, kind, key, body)
                session.commit()
    except Exception:
        close()


def sync_catalog() -> None:
    """Write the agents, styles, and sources this process loaded. A failure leaves them unchanged."""
    try:
        _ensure_schema()
        from quantive.store import sync_rows

        with _lock:
            with Session(_engine_for_app()) as session:
                sync_rows(session)
                session.commit()
    except Exception:
        close()


def _ensure_schema() -> None:
    global _schema_ready
    if _schema_ready:
        return
    with _lock:
        if _schema_ready:
            return
        _migrate()
        _schema_ready = True


def _migrate() -> None:
    from alembic import command
    from alembic.config import Config

    location = Path(__file__).resolve().parent / "migrations"
    config = Config(str(repo_root() / "alembic.ini"))
    config.set_main_option("script_location", str(location))
    command.upgrade(config, "head")


def _engine_for_app() -> Engine:
    global _engine
    if _engine is None:
        _engine = create_engine(
            app_sqlalchemy_url(),
            poolclass=NullPool,
            connect_args={"prepare_threshold": None, "connect_timeout": 20},
        )
    return _engine


def ping() -> dict[str, str | bool]:
    load_local_env()
    with Session(_engine_for_app()) as session:
        row = session.execute(
            text("select current_database(), current_setting('server_version')")
        ).one()
    return {
        "ok": True,
        "database": row[0],
        "server_version": row[1],
        "branch": os.environ.get("NEON_BRANCH", ""),
    }


def close() -> None:
    global _engine
    with _lock:
        if _engine is not None:
            _engine.dispose()
        _engine = None
