"""Keep the specialist and committee calls off the network unless a test injects a completer."""

import pytest


@pytest.fixture(autouse=True)
def _no_live_model(monkeypatch):
    monkeypatch.setattr("quantive.specialists.read_api_key", lambda: None)
    monkeypatch.setattr("quantive.committee.read_api_key", lambda: None)
    monkeypatch.setattr("quantive.agents.drafts.read_api_key", lambda: None)
    monkeypatch.setattr("quantive.industry_agent.read_api_key", lambda: None)


@pytest.fixture(autouse=True)
def _keep_saves_local(monkeypatch):
    """Files stay the saved state. Tests do not write the development database."""
    monkeypatch.setattr("quantive.db.copy_saved", lambda *args, **kwargs: None)
