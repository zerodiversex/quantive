"""Three specialist sections. Each one reads the record, not another draft."""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor

from quantive.agents.spec import FORBIDDEN_OUTPUT_FIELDS
from quantive.models import (
    BusinessOutput,
    BusinessRead,
    ClassificationRow,
    ForensicOutput,
    ForensicRead,
    GrowthOutput,
    GrowthRead,
    RecordState,
)
from quantive.reads import business_from_row, growth_from_row
from quantive.story import (
    _collect,
    _invented_numbers,
    _other_category,
    anthropic_json,
    read_api_key,
)

_METRIC_KEYS = (
    "fcf_to_ebitda",
    "net_debt",
    "roic",
    "share_change",
    "lease_liabilities",
    "project_finance_debt",
    "minority_interest",
    "eps_cagr_3y",
    "revenue_cagr_3y",
)

_FLAG_KINDS = (
    "going_concern",
    "audit_warning",
    "one_off",
    "working_capital_warning",
    "customer_concentration",
)


_WEIGHT = re.compile(r"\bweight\b", re.IGNORECASE)
Completer = Callable[[str, str], dict]

_SYSTEMS = {
    "business": (
        "You describe what the company sells, who buys it, whether a moat is in the claims, and the business risks. "
        "Use only the claims and metrics in the JSON. Cite claim_ids from that list. "
        "Do not invent a figure. Do not assign a Lynch category. Do not state a portfolio weight. "
        "If a fact is absent, say it is not in the accepted claims."
    ),
    "forensic": (
        "You interpret earnings quality from the stored metrics and the claims. "
        "Use only those claim_ids and metric keys. Do not recompute a ratio. "
        "Do not invent a figure. Do not assign a Lynch category. Do not state a portfolio weight. "
        "Flags may repeat a claim kind that is already in the JSON and nothing else."
    ),
    "growth": (
        "You describe historical growth, management guidance, and whether a target can be compared with a result. "
        "Use only the claims and metrics in the JSON. Cite claim_ids from that list. "
        "Do not invent a figure. Do not assign a Lynch category. Do not state a portfolio weight. "
        "If a target or a result is absent, say it is not on the record."
    ),
}


def _card(kind: str, row: ClassificationRow):
    """The prompts on the registered card. The Python text is only a fallback."""
    from quantive.agents import resolve
    from quantive.agents.spec import Prompts

    spec = resolve(kind, row)
    if spec.prompts is not None:
        return spec.prompts
    return Prompts(
        system=_SYSTEMS[kind],
        base={"business": "Business section.", "forensic": "Forensic section.", "growth": "Growth section."}[kind],
        rewrite="The draft cited a figure, a claim, a category, or a weight that is not allowed.",
    )


def evidence_packet(row: ClassificationRow) -> dict:
    """Claims and stored metrics. Another section's draft is not included."""
    metrics = {}
    for key, value in (row.inputs or {}).items():
        if value is None or isinstance(value, bool):
            continue
        metrics[key] = value
    return {
        "ticker": row.ticker,
        "name": row.name,
        "claims": [
            {"claim_id": claim.claim_id, "quote": claim.quote, "period": claim.period}
            for claim in row.claims
            if claim.verified
        ],
        "metrics": metrics,
    }


def business_prompt(row: ClassificationRow) -> str:
    return _prompt("business", row)


def forensic_prompt(row: ClassificationRow) -> str:
    return _prompt("forensic", row)


def growth_prompt(row: ClassificationRow) -> str:
    return _prompt("growth", row)


def apply_specialists(row: ClassificationRow, complete: Completer | None = None) -> None:
    """Fill business, forensic, and growth. None of the three reads the others' result."""
    caller = complete or _live_complete()
    with ThreadPoolExecutor(max_workers=3) as pool:
        if caller is None:
            business = pool.submit(business_from_row, row)
            forensic = pool.submit(forensic_from_record, row)
            growth = pool.submit(growth_from_row, row)
        else:
            business = pool.submit(_section, "business", row, caller)
            forensic = pool.submit(_section, "forensic", row, caller)
            growth = pool.submit(_section, "growth", row, caller)
        row.business = business.result()
        row.forensic = forensic.result()
        row.growth = growth.result()
    if row.state != RecordState.blocked:
        row.state = RecordState.researched
    assign_research_confidence(row)


def _prompt(kind: str, row: ClassificationRow) -> str:
    return _card(kind, row).base + "\n" + json.dumps(evidence_packet(row), default=str)


def _section(kind: str, row: ClassificationRow, complete: Completer):
    fallback = _fallback(kind, row)
    prompt = _prompts(kind)(row)
    note = ""
    for _attempt in range(2):
        try:
            raw = complete(kind, prompt if not note else prompt + "\n\nRewrite. " + note)
            if isinstance(raw, dict) and FORBIDDEN_OUTPUT_FIELDS & set(raw):
                note = "The draft carries a field the section is not allowed to write."
                continue
            draft = _models(kind).model_validate(raw)
        except Exception:
            return fallback
        kept = _keep(kind, draft, row)
        if kept is not None:
            return kept
        note = _card(kind, row).rewrite
    return fallback


def _fallback(kind: str, row: ClassificationRow):
    if kind == "business":
        return business_from_row(row)
    if kind == "forensic":
        return forensic_from_record(row)
    return growth_from_row(row)


def _prompts(kind: str):
    return {"business": business_prompt, "forensic": forensic_prompt, "growth": growth_prompt}[kind]


def _models(kind: str):
    return {"business": BusinessOutput, "forensic": ForensicOutput, "growth": GrowthOutput}[kind]


def _keep(kind: str, draft, row: ClassificationRow):
    if kind == "business":
        return _keep_business(draft, row)
    if kind == "forensic":
        return _keep_forensic(draft, row)
    return _keep_growth(draft, row)


def _keep_business(draft: BusinessOutput, row: ClassificationRow) -> BusinessRead | None:
    prose = " ".join([draft.sells, draft.customers, draft.moat, *draft.risks])
    if _claim_problems(draft.claim_ids, row) or record_problems(prose, row):
        return None
    return BusinessRead(
        status=draft.status or "written",
        sells=draft.sells,
        customers=draft.customers,
        moat=draft.moat,
        risks=list(draft.risks),
        claim_ids=list(draft.claim_ids),
        source="model",
    )


def _keep_forensic(draft: ForensicOutput, row: ClassificationRow) -> ForensicRead | None:
    present = {key for key, value in (row.inputs or {}).items() if value is not None}
    kinds = {quote.kind for quote in (row.research.quotes if row.research else [])}
    if any(key not in present for key in draft.metric_keys):
        return None
    if any(flag not in kinds for flag in draft.flags):
        return None
    if _claim_problems(draft.claim_ids, row) or record_problems(draft.earnings_quality, row):
        return None
    return ForensicRead(
        status=draft.status or "written",
        earnings_quality=draft.earnings_quality,
        flags=list(draft.flags),
        claim_ids=list(draft.claim_ids),
        metric_keys=list(draft.metric_keys),
        source="model",
    )


def _keep_growth(draft: GrowthOutput, row: ClassificationRow) -> GrowthRead | None:
    prose = " ".join([draft.historical, draft.guidance, draft.execution])
    if _claim_problems(draft.claim_ids, row) or record_problems(prose, row):
        return None
    return GrowthRead(
        status=draft.status or "written",
        historical=draft.historical,
        guidance=draft.guidance,
        execution=draft.execution,
        claim_ids=list(draft.claim_ids),
        source="model",
    )


def _claim_problems(claim_ids: list[str], row: ClassificationRow) -> bool:
    verified = {claim.claim_id for claim in row.claims if claim.verified}
    return any(claim_id not in verified for claim_id in claim_ids)


def record_problems(prose: str, row: ClassificationRow) -> list[str]:
    """Figures, categories, and weights that are not allowed in a draft."""
    problems: list[str] = []
    invented = _invented_numbers(prose, record_numbers(row))
    if invented:
        problems.append("These figures are not on the record: " + ", ".join(invented[:6]) + ".")
    other = _other_category(prose, row.category_label or "")
    if other:
        problems.append(f"Do not assign {other}.")
    if _WEIGHT.search(prose):
        problems.append("Do not state a weight.")
    return problems


def record_numbers(row: ClassificationRow) -> list[float]:
    found: list[float] = []
    for claim in row.claims:
        if claim.verified:
            _collect(claim.quote, found)
            _collect(claim.statement, found)
    _collect(row.inputs, found)
    _collect(row.peg, found)
    _collect(row.pegy, found)
    if row.scores is not None:
        _collect(row.scores.model_dump(), found)
    allowed: list[float] = []
    for value in found:
        for scale in (1, 100, 0.01):
            allowed.append(value * scale)
    return allowed


def _live_complete() -> Completer | None:
    key = read_api_key()
    if not key:
        return None

    def complete(kind: str, prompt: str) -> dict:
        return anthropic_json(_card(kind, ClassificationRow(ticker="card")).system, _schema(kind), prompt, api_key=key)

    return complete


def _schema(kind: str) -> dict:
    text = {"type": "string"}
    claims = {"type": "array", "items": {"type": "string"}}
    if kind == "business":
        return _object(
            ["status", "sells", "customers", "moat", "risks", "claim_ids"],
            {
                "status": text,
                "sells": text,
                "customers": text,
                "moat": text,
                "risks": claims,
                "claim_ids": claims,
            },
        )
    if kind == "forensic":
        return _object(
            ["status", "earnings_quality", "flags", "claim_ids", "metric_keys"],
            {
                "status": text,
                "earnings_quality": text,
                "flags": claims,
                "claim_ids": claims,
                "metric_keys": claims,
            },
        )
    return _object(
        ["status", "historical", "guidance", "execution", "claim_ids"],
        {
            "status": text,
            "historical": text,
            "guidance": text,
            "execution": text,
            "claim_ids": claims,
        },
    )


def _object(required: list[str], properties: dict) -> dict:
    return {
        "type": "object",
        "additionalProperties": False,
        "required": required,
        "properties": properties,
    }


def forensic_from_record(row: ClassificationRow) -> ForensicRead:
    inputs = row.inputs or {}
    keys = [key for key in _METRIC_KEYS if inputs.get(key) is not None]
    quotes = list(row.research.quotes) if row.research is not None else []
    claim_ids = [
        claim.claim_id
        for claim, quote in zip(row.claims, quotes)
        if quote.kind in _FLAG_KINDS and claim.verified
    ]
    flags = [quote.kind for quote in quotes if quote.kind in _FLAG_KINDS]
    notes = ["Earnings quality uses the stored ratios."]
    if "lease_liabilities" in keys:
        notes.append("IFRS 16 lease liabilities are stored beside corporate debt.")
    if "project_finance_debt" in keys:
        notes.append("Project-finance debt is stored separately from corporate debt.")
    if "minority_interest" in keys:
        notes.append("Minority interest is on the statement.")
    return ForensicRead(
        status="written",
        earnings_quality=" ".join(notes),
        flags=flags,
        claim_ids=claim_ids,
        metric_keys=keys,
    )


def assign_research_confidence(row: ClassificationRow) -> None:
    """Set research confidence from the gate and the evidence. Blocked rows stay blank."""
    if row.state == RecordState.blocked or row.error:
        row.research_confidence = None
        return
    if row.research is None or row.research.status in {"missing", "not_applicable"}:
        row.research_confidence = "low"
        return
    cited = 0
    for section in (row.business, row.forensic, row.growth):
        ids = getattr(section, "claim_ids", None) or []
        if ids:
            cited += 1
    row.research_confidence = "high" if cited == 3 else "medium"


def other_categories(category: str | None) -> str:
    """Why the other five labels were not written. This does not choose a label."""
    labels = {
        "slow_grower": "Slow grower was not the rule result.",
        "stalwart": "Stalwart was not the rule result.",
        "fast_grower": "Fast grower was not the rule result.",
        "cyclical": "Cyclical was not the rule result.",
        "turnaround": "Turnaround was not the rule result.",
        "asset_play": "Asset play was not the rule result.",
    }
    lines = ["The rules wrote the category."]
    for key, sentence in labels.items():
        if key != category:
            lines.append(sentence)
    return " ".join(lines)
