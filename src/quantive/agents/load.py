"""Load agent cards. A card fills a slot. It does not add one."""

from __future__ import annotations

import json
from pathlib import Path

import yaml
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
PROMPTS = Path(__file__).parent / "prompts"
_SECTIONS = ("system", "base", "rewrite")


class AgentCard(BaseModel):
    """The file shape. Extra keys, including a process name, are rejected."""

    model_config = ConfigDict(extra="forbid")

    id: str
    slot: str
    kind: str
    steps: list[str]
    tools: list[str] = []
    runner: str | None = None
    prompt: str | None = None
    model: str | None = None


def load_registry(directory: Path | None = None) -> Registry:
    folder = directory or CARDS
    registry = Registry()
    cards = sorted(folder.glob("*.yaml"))
    if not cards:
        raise RegistrationError(f"No agent cards in {folder}.")
    for path in cards:
        _register_card(registry, _read_card(path), folder)
    _apply_routes(registry, _read_routes(folder / "routes.json"))
    _apply_styles(registry, _read_styles(folder / "styles.json"))
    return registry


def _read_card(path: Path) -> AgentCard:
    try:
        payload = yaml.safe_load(path.read_text(encoding="utf-8"))
        if not isinstance(payload, dict):
            raise RegistrationError(f"{path.name} is not an agent card.")
        return AgentCard.model_validate(payload)
    except (OSError, yaml.YAMLError, ValidationError) as exc:
        raise RegistrationError(f"{path.name} is not an agent card.") from exc


def _read_routes(path: Path) -> dict:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise RegistrationError("routes.json is not a route table.") from exc
    if not isinstance(payload, dict):
        raise RegistrationError("routes.json is not a route table.")
    return payload


def read_prompt_file(path: Path) -> Prompts:
    """Read system, base, and rewrite. A missing heading or an empty system or base fails."""
    sections = _sections(path)
    missing = [name for name in _SECTIONS if name not in sections]
    if missing:
        raise RegistrationError(f"{path.name} is missing a prompt section.")
    system = sections["system"]
    base = sections["base"]
    if not system or not base:
        raise RegistrationError(f"{path.name} needs a system prompt and a base prompt.")
    return Prompts(system=system, base=base, rewrite=sections["rewrite"])


def read_system_file(path: Path) -> str:
    """Read the system section. The filing examiner has no base or rewrite."""
    sections = _sections(path)
    system = sections.get("system", "")
    if not system:
        raise RegistrationError(f"{path.name} needs a system prompt.")
    return system


def _sections(path: Path) -> dict[str, str]:
    if not path.is_file():
        raise RegistrationError(f"{path.name} is missing.")
    found: dict[str, list[str]] = {}
    current: str | None = None
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("## "):
            current = line[3:].strip().lower()
            found[current] = []
            continue
        if current is not None:
            found[current].append(line)
    return {name: "\n".join(lines).strip() for name, lines in found.items()}


def _prompt_path(folder: Path, name: str) -> Path:
    local = folder / name
    if local.is_file():
        return local
    return PROMPTS / name


def _register_card(registry: Registry, card: AgentCard, folder: Path) -> None:
    if card.slot not in SLOTS:
        raise RegistrationError(f"{card.slot} is not a slot.")
    if not card.steps or any(not step.strip() for step in card.steps):
        raise RegistrationError(f"{card.id} has no steps.")
    if card.kind == "engine":
        spec = _engine(card)
    elif card.kind == "draft":
        spec = _draft(card, folder)
    else:
        raise RegistrationError(f"{card.id} has kind {card.kind}.")
    registry.register(spec)


def _engine(card: AgentCard) -> AgentSpec:
    if card.slot not in ENGINE_SLOTS:
        raise RegistrationError(f"{card.slot} is not an engine slot.")
    if card.prompt:
        raise RegistrationError(f"{card.id} is an engine and cannot carry prompts.")
    if card.tools:
        raise RegistrationError(f"{card.id} is an engine and cannot carry tools.")
    if card.model is not None:
        raise RegistrationError(f"{card.id} is an engine and cannot name a model.")
    if not card.runner:
        raise RegistrationError(f"{card.id} has no runner.")
    runner = _engine_runners().get(card.runner)
    if runner is None:
        raise RegistrationError(f"{card.runner} is not a known engine runner.")
    allowed_steps = _engine_steps(card.runner)
    if allowed_steps is not None:
        unknown = [step for step in card.steps if step not in allowed_steps]
        if unknown:
            raise RegistrationError(f"{card.id} has unknown steps: {unknown}.")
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


def _draft(card: AgentCard, folder: Path) -> AgentSpec:
    if card.slot not in DRAFT_SLOTS:
        raise RegistrationError(f"{card.slot} is not a draft slot.")
    if card.runner:
        raise RegistrationError(f"{card.id} cannot name a runner. The slot owns it.")
    if not card.prompt or not card.prompt.strip():
        raise RegistrationError(f"{card.id} needs a prompt file.")
    if any(tool in FORBIDDEN_TOOLS for tool in card.tools):
        raise RegistrationError(f"{card.id} lists a tool that writes an engine-owned field.")
    if card.tools:
        from quantive.tools import TOOLS

        unknown = [name for name in card.tools if name not in TOOLS]
        if unknown:
            raise RegistrationError(f"{card.id} names an unknown tool.")
    prompt_name = card.prompt.strip()
    return AgentSpec(
        id=card.id,
        slot=card.slot,
        kind="draft",
        steps=tuple(card.steps),
        skill=None,
        tools=tuple(card.tools),
        runner=_draft_runners()[card.slot],
        prompts=read_prompt_file(_prompt_path(folder, prompt_name)),
        model=_model_name(card),
        prompt_name=prompt_name,
    )


def _model_name(card: AgentCard) -> str:
    from quantive.story import KNOWN_MODELS, STORY_MODEL

    if card.model is None:
        return STORY_MODEL
    chosen = card.model.strip()
    if not chosen or chosen not in KNOWN_MODELS:
        raise RegistrationError(f"{card.id} names an unknown model.")
    return chosen


def _apply_routes(registry: Registry, table: dict) -> None:
    expected = set(SLOTS)
    if set(table) != expected:
        raise RegistrationError("routes.json must name each slot once.")
    for slot, routes in table.items():
        if not isinstance(routes, dict) or "default" not in routes:
            raise RegistrationError(f"{slot} needs a default route.")
        if slot == "classify" and not set(routes) <= {"default"} | _playbooks():
            raise RegistrationError("Classification does not route by category.")
        if slot in DRAFT_SLOTS and not set(routes) <= {"default"} | _playbooks():
            raise RegistrationError(f"{slot} does not route by category.")
        if slot == "valuation":
            unknown = [key for key in routes if not _valuation_key(key)]
            if unknown:
                raise RegistrationError(f"Unknown valuation category: {sorted(unknown)}.")
        for key, agent_id in routes.items():
            if not isinstance(agent_id, str):
                raise RegistrationError(f"{slot} route {key} is not an agent id.")
            registry.add_route(slot, key, agent_id)


def _read_styles(path: Path) -> dict:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise RegistrationError("styles.json is not a style table.") from exc
    if not isinstance(payload, dict):
        raise RegistrationError("styles.json is not a style table.")
    return payload


def _apply_styles(registry: Registry, table: dict) -> None:
    from quantive.agents.spec import StyleSpec

    if "lynch" not in table:
        raise RegistrationError("styles.json needs a lynch style.")
    for style_id, payload in table.items():
        if not isinstance(payload, dict):
            raise RegistrationError(f"{style_id} is not a style.")
        label = payload.get("label")
        classify_id = payload.get("classify")
        valuation_id = payload.get("valuation")
        if not isinstance(label, str) or not isinstance(classify_id, str) or not isinstance(valuation_id, str):
            raise RegistrationError(f"{style_id} needs a label, a classify engine, and a valuation engine.")
        drafts = payload.get("drafts", {})
        if not isinstance(drafts, dict):
            raise RegistrationError(f"{style_id} drafts are not a table.")
        named = []
        for slot, agent_id in drafts.items():
            if not isinstance(slot, str) or not isinstance(agent_id, str):
                raise RegistrationError(f"{style_id} names a draft that is not an agent id.")
            named.append((slot, agent_id))
        registry.add_style(
            StyleSpec(
                id=style_id,
                label=label,
                classify=classify_id,
                valuation=valuation_id,
                drafts=tuple(named),
            )
        )


def _playbooks() -> frozenset[str]:
    from quantive.playbook import PLAYBOOKS

    return PLAYBOOKS


def _valuation_key(key: str) -> bool:
    if key == "default" or key in _playbooks() or key in {item.value for item in Category}:
        return True
    if ":" not in key:
        return False
    playbook, category = key.split(":", 1)
    return playbook in _playbooks() and category in {item.value for item in Category}


def _engine_steps(runner: str) -> frozenset[str] | None:
    from quantive.classify import BANK_STEPS, CLASSIFY_STEPS, PAYMENTS_STEPS

    tables = {
        "lynch_classify": CLASSIFY_STEPS,
        "bank_classify": BANK_STEPS,
        "payments_classify": PAYMENTS_STEPS,
        "lynch_valuation": ("read_the_category", "write_the_score"),
        "bank_valuation": ("read_tangible_book", "read_capital", "write_the_score"),
        "payments_valuation": ("read_cash_conversion", "read_leverage", "write_the_score"),
        "unfitted_valuation": ("state_the_gap",),
    }
    found = tables.get(runner)
    if found is not None:
        return frozenset(found)
    allowed = getattr(_engine_runners().get(runner), "allowed_steps", None)
    if allowed is None:
        return None
    return frozenset(allowed)


def _engine_runners() -> dict:
    from quantive.agents.lynch import ENGINE_RUNNERS

    return ENGINE_RUNNERS


def _draft_runners() -> dict:
    from quantive.agents.drafts import DRAFT_RUNNERS

    return DRAFT_RUNNERS
