import os
from datetime import date
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from quantive.api import create_app
from quantive.data.statements import RawFinancials
from quantive.db import app_database_url, copy_saved, load_local_env, sqlalchemy_url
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


def test_sqlalchemy_url_selects_psycopg():
    raw = "postgres://user:secret@ep.example-pooler.neon.tech/neondb?sslmode=require"
    cleaned = sqlalchemy_url(raw)
    assert cleaned.startswith("postgresql+psycopg://user:secret@ep.example-pooler.neon.tech/neondb")
    assert "sslmode=require" in cleaned


def test_a_saved_payload_lands_in_the_matching_table():
    from quantive.store import Insert, Upsert, changes, save_payload
    from quantive.tables import Headline

    body = {"ticker": "GLE.PA", "currency": "EUR", "diluted_eps": [6.8], "total_revenue": [1.0]}
    statements = changes("web_statements", "GLE.PA:2026-12-09", body)
    company = changes(
        "record",
        "GLE.PA",
        {"ticker": "GLE.PA", "name": "Societe Generale", "category": "stalwart", "state": "classified"},
    )
    news = changes("news", "GLE.PA", {"ticker": "GLE.PA", "headlines": [{"title": "Full year results"}]})
    run = changes(
        "run",
        "abc",
        {"status": "completed", "tickers": ["GLE.PA"], "created_at": "2026-12-09T12:00:00+00:00"},
    )
    book = changes("book", "current", {"positions": []})
    names = [step.model.__tablename__ for step in (*statements, *company, *run, *book) if isinstance(step, Upsert)]
    names[2:2] = [step.row.__tablename__ for step in news if isinstance(step, Insert)]
    assert names == ["statement_snapshot", "company", "headline", "research_run", "artifact"]
    assert statements[0].values["ticker"] == "GLE.PA"
    assert statements[0].values["source"] == "web"
    assert statements[0].values["as_of"].isoformat() == "2026-12-09"

    session = _Session()
    save_payload(session, "web_statements", "GLE.PA:2026-12-09", body)
    save_payload(session, "news", "GLE.PA", {"ticker": "GLE.PA", "headlines": [{"title": "Full year results"}]})
    assert session.executed
    assert any(isinstance(row, Headline) and row.title == "Full year results" for row in session.added)


def test_the_catalog_sync_names_the_loaded_agents_and_sources():
    from quantive.store import sync_rows
    from quantive.tables import CatalogAgent, CatalogSource, CatalogStyle

    session = _Session()
    sync_rows(session)
    story = [row for row in session.added if isinstance(row, CatalogAgent) and row.slot == "story" and row.id == "story_v1"]
    assert story
    assert story[0].system_prompt
    styles = {row.id for row in session.added if isinstance(row, CatalogStyle)}
    assert styles == {"lynch", "canslim", "minervini"}
    sources = {row.id for row in session.added if isinstance(row, CatalogSource)}
    assert {"yahoo", "web", "eodhd"} <= sources
    assert len(session.executed) == 3


def test_the_research_schema_replaces_the_blob_table():
    from quantive.tables import SQLModel

    script = (
        Path(__file__).parents[1]
        / "src"
        / "quantive"
        / "migrations"
        / "versions"
        / "20261209_0001_research_tables.py"
    ).read_text(encoding="utf-8")
    tables = set(SQLModel.metadata.tables)
    assert {"statement_snapshot", "company", "agent", "source"} <= tables
    assert "DROP TABLE IF EXISTS local_state" in script


def test_migrate_asks_alembic_for_head(monkeypatch):
    seen: list[str] = []

    monkeypatch.setattr("alembic.command.upgrade", lambda config, revision: seen.append(revision))
    from quantive.db import _migrate

    _migrate()
    assert seen == ["head"]


def test_db_route_reports_a_failed_connection(tmp_path, monkeypatch):
    def broken():
        raise RuntimeError("down")

    monkeypatch.setattr("quantive.db.ping", broken)
    client = TestClient(create_app(output_dir=tmp_path))
    response = client.get("/db")
    assert response.status_code == 503
    assert response.json()["detail"] == "Database is unavailable."


class _Session:
    def __init__(self) -> None:
        self.added: list[object] = []
        self.executed: list[object] = []

    def add(self, row: object) -> None:
        self.added.append(row)

    def execute(self, statement: object) -> None:
        self.executed.append(statement)
