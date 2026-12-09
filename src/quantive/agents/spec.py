"""A registered implementation. The manager still decides when the slot runs."""

from collections.abc import Callable
from dataclasses import dataclass

REGISTRY_VERSION = "1.0"

ENGINE_SLOTS = frozenset({"classify", "valuation"})
DRAFT_SLOTS = frozenset({"business", "forensic", "growth", "story", "review", "committee", "industry"})
SLOTS = ENGINE_SLOTS | DRAFT_SLOTS

CALLSITE_TO_SLOT = {
    "classify": "classify",
    "score": "valuation",
    "business": "business",
    "forensic": "forensic",
    "growth": "growth",
    "story": "story",
    "review": "review",
    "decide": "committee",
    "industry": "industry",
}

# Draft agents may read. These names write a category, a ratio, a fair value, PEGY, an action, or a weight.
FORBIDDEN_TOOLS = frozenset({
    "classify",
    "score_row",
    "build_book",
    "classify_listing",
    "classify_run",
    "set_category",
    "set_pegy",
    "set_weight",
    "set_action",
    "write_category",
    "write_fair_value",
    "write_weight",
    "write_pegy",
    "allowed_actions",
})


# A draft schema may not carry these. The merge copies only the schema's own fields.
FORBIDDEN_OUTPUT_FIELDS = frozenset({
    "category",
    "category_label",
    "peg",
    "pegy",
    "pegy_band",
    "fair_value",
    "weight",
    "inputs",
    "scores",
    "confidence",
})


class RegistrationError(ValueError):
    """The spec or the route is not allowed."""


@dataclass(frozen=True)
class Prompts:
    """The three texts a draft may carry. The output schema is not one of them."""

    system: str
    base: str
    rewrite: str


# The order a profile is shown. It follows the walk. It does not add a step.
PROFILE_SLOTS = (
    "industry",
    "business",
    "forensic",
    "growth",
    "classify",
    "valuation",
    "story",
    "review",
    "committee",
)


@dataclass(frozen=True)
class StyleSpec:
    """One philosophy. It names the engines, and any draft a fund replaces. It does not add a manager step."""

    id: str
    label: str
    classify: str
    valuation: str
    drafts: tuple[tuple[str, str], ...] = ()

    def draft_id(self, slot: str) -> str | None:
        for name, agent_id in self.drafts:
            if name == slot:
                return agent_id
        return None


@dataclass(frozen=True)
class AgentSpec:
    id: str
    slot: str
    kind: str
    steps: tuple[str, ...]
    skill: str | None
    tools: tuple[str, ...]
    runner: Callable
    prompts: Prompts | None = None
    model: str | None = None
    prompt_name: str | None = None
