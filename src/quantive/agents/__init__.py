"""Registered research implementations. The manager owns the order."""

from quantive.agents.drafts import (
    apply_red_team,
    commit_decision,
    commit_mutation,
    commit_pair,
    commit_specialists,
    commit_story,
    merge_output,
)
from quantive.agents.registry import Registry, publishable, record
from quantive.agents.spec import CALLSITE_TO_SLOT, RegistrationError
from quantive.models import RecordState

def build_registry() -> Registry:
    from quantive.agents.load import load_registry

    return load_registry()


DEFAULT = build_registry()


def resolve(callsite: str, row, registry: Registry | None = None):
    """The call site keeps its name. The table returns the slot's implementation."""
    chosen = DEFAULT if registry is None else registry
    return chosen.resolve(callsite, row)


def open_engine(callsite: str, row, registry: Registry | None = None):
    """Classify and valuation do not run when the quality gate has blocked the row."""
    if callsite in {"classify", "score"} and (
        row.state == RecordState.blocked or row.block_reason or row.error
    ):
        return None
    return resolve(callsite, row, registry)


__all__ = [
    "CALLSITE_TO_SLOT",
    "DEFAULT",
    "RegistrationError",
    "apply_red_team",
    "build_registry",
    "commit_decision",
    "commit_mutation",
    "commit_pair",
    "commit_specialists",
    "commit_story",
    "merge_output",
    "open_engine",
    "publishable",
    "record",
    "resolve",
]
