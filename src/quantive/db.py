"""Neon Postgres for the long-running API.

App traffic uses the pooled DATABASE_URL. PgBouncer is the pool, so the API
opens that connection on the calling thread. Prepared statements stay off
because the pooler is in transaction mode.

Saved files stay on disk. copy_saved writes a second copy of that JSON into
local_state. A database failure leaves the file in place.
"""

from __future__ import annotations

import json
import os
import threading
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

import psycopg
from psycopg.types.json import Json

_lock = threading.Lock()
_conn: psycopg.Connection | None = None
_schema_ready = False
_SCHEMA = (Path(__file__).parent / "sql" / "001_local_state.sql").read_text(encoding="utf-8")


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


def _open() -> psycopg.Connection:
    global _conn
    load_local_env()
    url = os.environ.get("DATABASE_URL")
    if not url:
        raise RuntimeError("DATABASE_URL is not set")
    if _conn is None or _conn.closed:
        _conn = psycopg.connect(
            app_database_url(url),
            prepare_threshold=None,
            connect_timeout=20,
            autocommit=True,
        )
    return _conn


def copy_saved(kind: str, key: str, path: Path, payload: object, root: Path) -> None:
    """Store one local file in Postgres. The file write has already succeeded."""
    try:
        relative = path.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        relative = path.as_posix()
    try:
        _ensure_schema()
        body = json.loads(json.dumps(payload, default=str))
        with _lock:
            connection = _open()
            connection.execute(
                """
                insert into local_state (kind, item_key, local_path, body)
                values (%s, %s, %s, %s)
                on conflict (kind, item_key) do update set
                    local_path = excluded.local_path,
                    body = excluded.body,
                    updated_at = now()
                """,
                (kind, key, relative, Json(body)),
            )
    except Exception:
        close()


def read_saved(kind: str, key: str) -> dict | None:
    """Return one copied row. The app still reads the local file."""
    with _lock:
        _ensure_schema()
        row = _open().execute(
            """
            select kind, item_key, local_path, body
            from local_state
            where kind = %s and item_key = %s
            """,
            (kind, key),
        ).fetchone()
    if row is None:
        return None
    return {"kind": row[0], "item_key": row[1], "local_path": row[2], "body": row[3]}


def delete_saved(kind: str, key: str) -> None:
    with _lock:
        _ensure_schema()
        _open().execute(
            "delete from local_state where kind = %s and item_key = %s",
            (kind, key),
        )


def _ensure_schema() -> None:
    global _schema_ready
    if _schema_ready:
        return
    load_local_env()
    direct = os.environ.get("DATABASE_URL_UNPOOLED") or os.environ.get("DATABASE_URL")
    if not direct:
        raise RuntimeError("DATABASE_URL is not set")
    with psycopg.connect(
        app_database_url(direct),
        prepare_threshold=None,
        connect_timeout=20,
        autocommit=True,
    ) as connection:
        connection.execute(_SCHEMA)
    _schema_ready = True


def ping() -> dict[str, str | bool]:
    with _lock:
        try:
            row = _query(_open())
        except psycopg.Error:
            close()
            row = _query(_open())
    if row is None:
        raise RuntimeError("Database returned no row")
    return {
        "ok": True,
        "database": row[0],
        "server_version": row[1],
        "branch": os.environ.get("NEON_BRANCH", ""),
    }


def _query(conn: psycopg.Connection):
    return conn.execute(
        "select current_database(), current_setting('server_version')"
    ).fetchone()


def close() -> None:
    global _conn
    if _conn is not None and not _conn.closed:
        _conn.close()
    _conn = None
