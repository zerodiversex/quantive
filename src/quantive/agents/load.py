"""Load agent cards. A card fills a slot. It does not add one."""

from __future__ import annotations

import json
from pathlib import Path

from pydantic import BaseModel, ConfigDict, ValidationError

from quantive.agents.registry import Registry
from quantive.agents.spec import (
    DRAFT_SLOTS,
    ENGINE_SLOTS,
    FORBIDDEN_TOOLS,
    SLOTS,
    AgentSpec,
    Prompts,
    RegistrationError,
)
from quantive.categories import Category

CARDS = Path(__file__).parent / "cards"


class PromptCard(BaseModel):
    model_config = ConfigDict(extra="forbid")

    system: str
    base: str
    rewrite: str


class AgentCard(BaseModel):
    """The file shape. Extra keys, including a process name, are rejected."""

    model_config = ConfigDict(extra="forbid")

    id: str
    slot: str
    kind: str
    steps: list[str]
    tools: list[str] = []
    runner: str | None = None
    prompts: PromptCard | None = None


def load_registry(directory: Path | None = None) -> Registry:
    folder = directory or CARDS
    registry = Registry()
    cards = sorted(path for path in folder.glob("*.json") if path.name != "routes.json")
    if not cards:
        raise RegistrationError(f"No agent cards in {folder}.")
    for path in cards:
        _register_card(registry, _read_card(path))
    _apply_routes(registry, _read_routes(folder / "routes.json"))
    return registry


def _read_card(path: Path) -> AgentCard:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
        return AgentCard.model_validate(payload)
    except (OSError, json.JSONDecodeError, ValidationError) as exc:
        raise RegistrationError(f"{path.name} is not an agent card.") from exc


def _read_routes(path: Path) -> dict:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise RegistrationError("routes.json is not a route table.") from exc
    if not isinstance(payload, dict):
        raise RegistrationError("routes.json is not a route table.")
    return payload


def _register_card(registry: Registry, card: AgentCard) -> None:
    if card.slot not in SLOTS:
        raise RegistrationError(f"{card.slot} is not a slot.")
    if not card.steps or any(not step.strip() for step in card.steps):
        raise RegistrationError(f"{card.id} has no steps.")
    if card.kind == "engine":
        spec = _engine(card)
    elif card.kind == "draft":
        spec = _draft(card)
    else:
        raise RegistrationError(f"{card.id} has kind {card.kind}.")
    registry.register(spec)


def _engine(card: AgentCard) -> AgentSpec:
    if card.slot not in ENGINE_SLOTS:
        raise RegistrationError(f"{card.slot} is not an engine slot.")
    if card.prompts is not None:
        raise RegistrationError(f"{card.id} is an engine and cannot carry prompts.")
    if card.tools:
        raise RegistrationError(f"{card.id} is an engine and cannot carry tools.")
    if not card.runner:
        raise RegistrationError(f"{card.id} has no runner.")
    runner = _engine_runners().get(card.runner)
    if runner is None:
        raise RegistrationError(f"{card.runner} is not a known engine runner.")
    return AgentSpec(
        id=card.id,
        slot=card.slot,
        kind="engine",
        steps=tuple(card.steps),
        skill=None,
        tools=(),
        runner=runner,
        prompts=None,
    )


def _draft(card: AgentCard) -> AgentSpec:
    if card.slot not in DRAFT_SLOTS:
        raise RegistrationError(f"{card.slot} is not a draft slot.")
    if card.runner:
        raise RegistrationError(f"{card.id} cannot name a runner. The slot owns it.")
    if card.prompts is None or not card.prompts.system.strip() or not card.prompts.base.strip():
        raise RegistrationError(f"{card.id} needs a system prompt and a base prompt.")
    if any(tool in FORBIDDEN_TOOLS for tool in card.tools):
        raise RegistrationError(f"{card.id} lists a tool that writes an engine-owned field.")
    return AgentSpec(
        id=card.id,
        slot=card.slot,
        kind="draft",
        steps=tuple(card.steps),
        skill=None,
        tools=tuple(card.tools),
        runner=_draft_runners()[card.slot],
        prompts=Prompts(
            system=card.prompts.system.strip(),
            base=card.prompts.base.strip(),
            rewrite=card.prompts.rewrite.strip(),
        ),
    )


def _apply_routes(registry: Registry, table: dict) -> None:
    expected = set(SLOTS)
    if set(table) != expected:
        raise RegistrationError("routes.json must name each slot once.")
    for slot, routes in table.items():
        if not isinstance(routes, dict) or "default" not in routes:
            raise RegistrationError(f"{slot} needs a default route.")
        if slot == "classify" and set(routes) != {"default"}:
            raise RegistrationError("Classification does not route by category.")
        if slot in DRAFT_SLOTS and set(routes) != {"default"}:
            raise RegistrationError(f"{slot} does not route by category.")
        if slot == "valuation":
            unknown = set(routes) - {"default"} - {item.value for item in Category}
            if unknown:
                raise RegistrationError(f"Unknown valuation category: {sorted(unknown)}.")
        for key, agent_id in routes.items():
            if not isinstance(agent_id, str):
                raise RegistrationError(f"{slot} route {key} is not an agent id.")
            registry.add_route(slot, key, agent_id)


def _engine_runners() -> dict:
    from quantive.agents.lynch import ENGINE_RUNNERS

    return ENGINE_RUNNERS


def _draft_runners() -> dict:
    from quantive.agents.drafts import DRAFT_RUNNERS

    return DRAFT_RUNNERS
