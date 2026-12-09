"""The registry selects an implementation. It does not invent the next task."""

from __future__ import annotations

import copy

from quantive.agents.spec import (
    CALLSITE_TO_SLOT,
    DRAFT_SLOTS,
    ENGINE_SLOTS,
    FORBIDDEN_TOOLS,
    REGISTRY_VERSION,
    AgentSpec,
    RegistrationError,
    StyleSpec,
)
from quantive.models import AgentRun, ClassificationRow, CompanyScores

SECTION_FIELDS = ("business", "forensic", "growth", "story", "review", "fund")


class Registry:
    def __init__(self) -> None:
        self.agents: dict[str, dict[str, AgentSpec]] = {}
        self.routes: dict[str, dict[str, str]] = {slot: {} for slot in CALLSITE_TO_SLOT.values()}
        self.styles: dict[str, StyleSpec] = {}
        self._frozen = False

    def freeze(self) -> Registry:
        """A copy a run keeps. Later registrations do not change it."""
        frozen = Registry()
        frozen.agents = {slot: dict(table) for slot, table in self.agents.items()}
        frozen.routes = copy.deepcopy(self.routes)
        frozen.styles = dict(self.styles)
        frozen._frozen = True
        return frozen

    def register(self, spec: AgentSpec) -> None:
        if self._frozen:
            raise RegistrationError("A run's registry is fixed.")
        if spec.slot not in self.routes:
            raise RegistrationError(f"{spec.slot} is not a slot.")
        if spec.slot in ENGINE_SLOTS and spec.kind != "engine":
            raise RegistrationError(f"{spec.slot} accepts an engine, not a draft.")
        if spec.slot in DRAFT_SLOTS and spec.kind != "draft":
            raise RegistrationError(f"{spec.slot} accepts a draft, not an engine.")
        if spec.kind == "draft" and any(tool in FORBIDDEN_TOOLS for tool in spec.tools):
            raise RegistrationError("A draft cannot hold a tool that writes an engine-owned field.")
        if spec.kind == "engine" and (spec.skill or spec.prompts or spec.model or spec.prompt_name):
            raise RegistrationError("An engine has no prompt.")
        slot_agents = self.agents.setdefault(spec.slot, {})
        if spec.id in slot_agents:
            raise RegistrationError(f"{spec.id} is already registered for {spec.slot}.")
        slot_agents[spec.id] = spec

    def add_route(self, slot: str, key: str, agent_id: str) -> None:
        if self._frozen:
            raise RegistrationError("A run's registry is fixed.")
        if slot not in self.routes:
            raise RegistrationError(f"{slot} is not a slot.")
        if key in self.routes[slot]:
            raise RegistrationError(f"{slot} already routes {key}.")
        if agent_id not in self.agents.get(slot, {}):
            raise RegistrationError(f"{agent_id} is not registered for {slot}.")
        self.routes[slot][key] = agent_id

    def add_style(self, style: StyleSpec) -> None:
        if self._frozen:
            raise RegistrationError("A run's registry is fixed.")
        if style.id in self.styles:
            raise RegistrationError(f"{style.id} is already a style.")
        if style.classify not in self.agents.get("classify", {}):
            raise RegistrationError(f"{style.classify} is not a classify engine.")
        if style.valuation not in self.agents.get("valuation", {}):
            raise RegistrationError(f"{style.valuation} is not a valuation engine.")
        seen: set[str] = set()
        for slot, agent_id in style.drafts:
            if slot not in DRAFT_SLOTS:
                raise RegistrationError(f"{style.id} cannot name a draft for {slot}.")
            if slot in seen:
                raise RegistrationError(f"{style.id} names {slot} twice.")
            if agent_id not in self.agents.get(slot, {}):
                raise RegistrationError(f"{agent_id} is not registered for {slot}.")
            seen.add(slot)
        self.styles[style.id] = style

    def resolve(self, callsite: str, row: ClassificationRow) -> AgentSpec:
        slot = CALLSITE_TO_SLOT[callsite]
        named = self._named_draft(slot, row)
        if named is not None:
            return named
        table = self.routes[slot]
        agent_id = _route_id(slot, table, row)
        return self.agents[slot][agent_id]

    def _named_draft(self, slot: str, row: ClassificationRow) -> AgentSpec | None:
        if slot not in DRAFT_SLOTS:
            return None
        style = self.styles.get(row.active_style or "lynch")
        if style is None:
            return None
        agent_id = style.draft_id(slot)
        if agent_id is None:
            return None
        return self.agents[slot][agent_id]


def _route_id(slot: str, table: dict[str, str], row: ClassificationRow) -> str:
    from quantive.playbook import PLAYBOOKS, playbook_of

    playbook = playbook_of(row)
    category = row.category if row.category else None
    if slot == "valuation":
        if playbook and category and f"{playbook}:{category}" in table:
            return table[f"{playbook}:{category}"]
        if playbook and playbook in table:
            return table[playbook]
        if category and category in table:
            return table[category]
    elif playbook in PLAYBOOKS and playbook in table:
        return table[playbook]
    return table["default"]


def take(row: ClassificationRow) -> dict:
    """Engine-owned fields a draft is not allowed to change."""
    return {
        "category": row.category,
        "category_label": row.category_label,
        "inputs": copy.deepcopy(row.inputs),
        "peg": row.peg,
        "pegy": row.pegy,
        "pegy_band": row.pegy_band,
        "scores": row.scores.model_dump() if row.scores is not None else None,
        "weight": row.weight,
        "confidence": row.confidence,
        "allowed": list(row.fund.allowed) if row.fund is not None else None,
    }


def drifted(row: ClassificationRow, before: dict) -> bool:
    current = take(row)
    if before["allowed"] is None:
        current["allowed"] = None
    return current != before


def restore(row: ClassificationRow, before: dict, scores: CompanyScores | None) -> None:
    row.category = before["category"]
    row.category_label = before["category_label"]
    row.inputs = before["inputs"]
    row.peg = before["peg"]
    row.pegy = before["pegy"]
    row.pegy_band = before["pegy_band"]
    row.scores = scores
    row.weight = before["weight"]
    row.confidence = before["confidence"]
    if row.fund is not None and before["allowed"] is not None:
        row.fund.allowed = list(before["allowed"])


def capture_sections(row: ClassificationRow) -> dict:
    saved = {}
    for name in SECTION_FIELDS:
        value = getattr(row, name)
        saved[name] = value.model_copy(deep=True) if value is not None else None
    return saved


def restore_sections(row: ClassificationRow, saved: dict) -> None:
    for name, value in saved.items():
        setattr(row, name, value)


def record(row: ClassificationRow, spec: AgentSpec, runner: str, status: str = "completed") -> None:
    attempt = 1 + sum(1 for item in row.agent_ids if item.slot == spec.slot)
    row.agent_ids.append(
        AgentRun(
            slot=spec.slot,
            agent_id=spec.id,
            kind=spec.kind,
            runner=runner,
            status=status,
            attempt=attempt,
            registry_version=REGISTRY_VERSION,
            steps=list(spec.steps),
        )
    )


def publishable(row: ClassificationRow) -> bool:
    """A failed slot is not a completed fallback. The row stays unpublished."""
    return not any(item.status == "failed" for item in row.agent_ids)
