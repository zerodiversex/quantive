import os
from datetime import date

import pytest
from fastapi.testclient import TestClient

from quantive.api import create_app
from quantive.data.statements import RawFinancials
from quantive.db import app_database_url, copy_saved, load_local_env
from quantive.dossier import write_news, write_statements
from quantive.dossier import Headline


def test_load_local_env_keeps_existing_values(tmp_path, monkeypatch):
    (tmp_path / ".env").write_text('DATABASE_URL="postgres://from-env"\n', encoding="utf-8")
    (tmp_path / ".env.local").write_text(
        'DATABASE_URL="postgres://from-local"\nNEON_BRANCH=production\n',
        encoding="utf-8",
    )
    monkeypatch.setenv("DATABASE_URL", "postgres://already-set")
    monkeypatch.delenv("NEON_BRANCH", raising=False)
    load_local_env(tmp_path)
    assert os.environ["DATABASE_URL"] == "postgres://already-set"
    assert os.environ["NEON_BRANCH"] == "production"


def test_pooled_url_drops_channel_binding():
    raw = (
        "postgresql://user:secret@ep.example-pooler.neon.tech/neondb"
        "?channel_binding=require&sslmode=require"
    )
    cleaned = app_database_url(raw)
    assert "channel_binding" not in cleaned
    assert "sslmode=require" in cleaned
    assert cleaned.startswith("postgresql://user:secret@ep.example-pooler.neon.tech/neondb")


def test_a_local_save_is_copied_after_the_file_is_written(tmp_path, monkeypatch):
    copied: list[tuple] = []

    def capture(kind, key, path, payload, root):
        copied.append((kind, key, path, payload["ticker"], root))

    monkeypatch.setattr("quantive.db.copy_saved", capture)
    path = write_statements(
        tmp_path,
        RawFinancials(ticker="OR.PA", currency="EUR"),
        date(2026, 12, 7),
    )
    assert path.is_file()
    assert "EUR" in path.read_text(encoding="utf-8")
    assert copied == [("statements", "OR.PA", path, "OR.PA", tmp_path)]

    write_news(tmp_path, "OR.PA", [Headline(title="Sales rose")])
    assert copied[1][0] == "news"
    assert (tmp_path / "companies" / "OR.PA" / "news.json").is_file()


def test_the_local_file_remains_when_the_copy_fails(tmp_path, monkeypatch):
    def broken(*args, **kwargs):
        raise RuntimeError("down")

    monkeypatch.setattr("quantive.db.copy_saved", broken)
    with pytest.raises(RuntimeError):
        write_statements(tmp_path, RawFinancials(ticker="OR.PA"), date(2026, 12, 7))
    assert (tmp_path / "companies" / "OR.PA" / "statements.json").is_file()


def test_copy_saved_ignores_a_database_outage(tmp_path, monkeypatch):
    def down():
        raise RuntimeError("down")

    monkeypatch.setattr("quantive.db._ensure_schema", down)
    copy_saved("statements", "OR.PA", tmp_path / "statements.json", {"ticker": "OR.PA"}, tmp_path)


def test_db_route_reports_a_failed_connection(tmp_path, monkeypatch):
    def broken():
        raise RuntimeError("down")

    monkeypatch.setattr("quantive.db.ping", broken)
    client = TestClient(create_app(output_dir=tmp_path))
    response = client.get("/db")
    assert response.status_code == 503
    assert response.json()["detail"] == "Database is unavailable."
