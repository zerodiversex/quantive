"""One constrained decision. A draft outside the mandate set is dropped."""

import json
from collections.abc import Callable

from quantive.agents.spec import FORBIDDEN_OUTPUT_FIELDS
from quantive.mandate import allowed_actions
from quantive.models import CONVICTION_LEVELS, KILL_MENU, ClassificationRow, CommitteeOutput, FundDecision
from quantive.specialists import record_problems
from quantive.story import anthropic_json, read_api_key

_ORDER = CONVICTION_LEVELS
Completer = Callable[[str], dict]


def committee_prompt(row: ClassificationRow) -> str:
    """Research record and the allowed actions. A suggested weight is not included."""
    packet = {
        "ticker": row.ticker,
        "name": row.name,
        "playbook": row.industry_decision.playbook if row.industry_decision else None,
        "sub_industry": row.industry_decision.sub_industry if row.industry_decision else None,
        "category": row.category,
        "category_label": row.category_label,
        "allowed": allowed_actions(row),
        "kill_menu": list(KILL_MENU),
        "peg": row.peg,
        "pegy": row.pegy,
        "pegy_band": row.pegy_band,
        "research_confidence": row.research_confidence,
        "classification_confidence": row.confidence,
        "claims": [
            {"claim_id": claim.claim_id, "quote": claim.quote}
            for claim in row.claims
            if claim.verified
        ],
        "inputs": row.inputs,
        "scores": row.scores.model_dump() if row.scores is not None else None,
        "business": row.business.model_dump() if row.business is not None else None,
        "forensic": row.forensic.model_dump() if row.forensic is not None else None,
        "growth": row.growth.model_dump() if row.growth is not None else None,
    }
    return _card(row).base + "\n" + json.dumps(packet, default=str)


def decide_row(
    row: ClassificationRow,
    draft: CommitteeOutput | None = None,
    complete: Completer | None = None,
) -> FundDecision:
    """Record one allowed action. The draft cannot widen the mandate set."""
    allowed = allowed_actions(row)
    chosen = _accept(draft, allowed, row)
    source = "model" if chosen is not None else "record"
    if chosen is None and draft is None:
        caller = complete or _live_complete()
        if caller is not None:
            chosen = _from_model(row, caller, allowed)
            if chosen is not None:
                source = "model"
    if chosen is None:
        action_name = _default_action(row, allowed)
        chosen = CommitteeOutput(
            action=action_name,
            thesis=_thesis(row, allowed),
            kill_criteria=_criteria(row),
            conviction=_conviction(action_name),
        )
        source = "record"
    action = chosen.action if chosen.action in allowed else _default_action(row, allowed)
    conviction = chosen.conviction if chosen.conviction in _ORDER else _conviction(action)
    return FundDecision(
        action=action,
        allowed=list(allowed),
        thesis=chosen.thesis or _thesis(row, allowed),
        kill_criteria=[item for item in chosen.kill_criteria if item in KILL_MENU] or _criteria(row),
        conviction=conviction,
        source=source,
    )


def _from_model(row: ClassificationRow, complete: Completer, allowed: list[str]) -> CommitteeOutput | None:
    prompt = committee_prompt(row)
    note = ""
    for _attempt in range(2):
        try:
            raw = complete(prompt if not note else prompt + "\n\nRewrite. " + note)
            if isinstance(raw, dict) and FORBIDDEN_OUTPUT_FIELDS & set(raw):
                note = "The draft carries a field the committee is not allowed to write."
                continue
            draft = CommitteeOutput.model_validate(raw)
        except Exception:
            return None
        if _accept(draft, allowed, row) is not None:
            return draft
        note = _card(row).rewrite
    return None


def _accept(
    draft: CommitteeOutput | None,
    allowed: list[str],
    row: ClassificationRow,
) -> CommitteeOutput | None:
    if draft is None or draft.action not in allowed:
        return None
    if any(item not in KILL_MENU for item in draft.kill_criteria):
        return None
    if draft.conviction is not None and draft.conviction not in _ORDER:
        return None
    if record_problems(draft.thesis, row):
        return None
    return draft


def _live_complete() -> Completer | None:
    key = read_api_key()
    if not key:
        return None

    def complete(prompt: str) -> CommitteeOutput:
        from quantive.agents import resolve
        from quantive.story import STORY_MODEL

        row = ClassificationRow(ticker="card")
        spec = resolve("decide", row)
        return anthropic_json(
            _card(row).system,
            CommitteeOutput,
            prompt,
            api_key=key,
            name=spec.model or STORY_MODEL,
        )

    return complete


def _card(row: ClassificationRow):
    from quantive.agents import resolve
    from quantive.agents.load import PROMPTS, read_prompt_file

    spec = resolve("decide", row)
    if spec.prompts is not None:
        return spec.prompts
    return read_prompt_file(PROMPTS / "committee_v1.md")


def _default_action(row: ClassificationRow, allowed: list[str]) -> str:
    if "initiate" in allowed and row.research_confidence in {"high", "medium"}:
        return "initiate"
    if "watch" in allowed:
        return "watch"
    return "pass"


def _conviction(action: str) -> str:
    if action == "initiate":
        return "high"
    if action == "watch":
        return "medium"
    return "low"


def _thesis(row: ClassificationRow, allowed: list[str]) -> str:
    listed = ", ".join(allowed)
    label = row.category_label or row.category or "no category"
    return f"The mandate allows {listed}. The category on the record is {label}. The category is not the action."


def _criteria(row: ClassificationRow) -> list[str]:
    found = ["quality_drop", "review_flag", "dividend_uncovered"]
    history = (row.inputs or {}).get("debt_history")
    if isinstance(history, list) and len(history) >= 2:
        found.append("debt_increase")
    if (row.inputs or {}).get("shares") is not None:
        found.append("share_count_increase")
    if row.category in {"fast_grower", "stalwart"} and row.pegy_band == "attractive":
        found.append("pegy_leaves_attractive")
    return found
