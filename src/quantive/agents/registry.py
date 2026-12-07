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
)
from quantive.models import AgentRun, ClassificationRow, CompanyScores

SECTION_FIELDS = ("business", "forensic", "growth", "story", "review", "fund")


class Registry:
    def __init__(self) -> None:
        self.agents: dict[str, dict[str, AgentSpec]] = {}
        self.routes: dict[str, dict[str, str]] = {slot: {} for slot in CALLSITE_TO_SLOT.values()}
        self._frozen = False

    def freeze(self) -> Registry:
        """A copy a run keeps. Later registrations do not change it."""
        frozen = Registry()
        frozen.agents = {slot: dict(table) for slot, table in self.agents.items()}
        frozen.routes = copy.deepcopy(self.routes)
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
        if spec.kind == "engine" and (spec.skill or spec.prompts):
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

    def resolve(self, callsite: str, row: ClassificationRow) -> AgentSpec:
        slot = CALLSITE_TO_SLOT[callsite]
        table = self.routes[slot]
        if slot == "valuation" and row.category and row.category in table:
            agent_id = table[row.category]
        else:
            agent_id = table["default"]
        return self.agents[slot][agent_id]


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
