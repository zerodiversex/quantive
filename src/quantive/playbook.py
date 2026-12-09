"""Statement playbook. The industry agent writes it. The Lynch category stays a rule."""

from __future__ import annotations

import hashlib
import re
from pathlib import Path

from quantive.features import FeatureSnapshot
from quantive.models import END_MARKET_NAMES, METRIC_MENU, PLAYBOOK_NAMES, ClassificationRow, IndustryDecision
from quantive.rules import industry_class, normalize_industry

# Three statement shapes. Industry and sub-industry stay free text.
# A new European industry picks metrics. It does not add a playbook.
PLAYBOOKS = frozenset(PLAYBOOK_NAMES)
_ALIASES = {
    "industrial": "operating",
    "payments": "operating",
    "unknown": "operating",
    "insurer": "other_financial",
    "reit": "other_financial",
    "holding": "other_financial",
}
AGENT_END_MARKETS = frozenset(END_MARKET_NAMES)
_OPERATING_METRICS = (
    "eps_cagr_3y",
    "revenue_cagr_3y",
    "roic",
    "operating_margin",
    "fcf_to_ebitda",
    "dividend_yield",
)
_CYCLICAL_METRICS = _OPERATING_METRICS + ("inventory_days", "earnings_cv", "net_debt_to_ebitda")
_BANK_METRICS = ("cet1", "tangible_equity", "bad_loan_ratio", "cost_of_risk", "dividend_yield", "payout_ratio")
_OTHER_FINANCIAL_METRICS = ("dividend_yield", "payout_ratio", "price_to_book", "eps_cagr_3y")
METRIC_QUOTES = {
    "cet1": "cet1",
    "bad_loan_ratio": "bad_loans",
    "cost_of_risk": "cost_of_risk",
    "tangible_equity": "tangible_book",
    "take_rate": "take_rate",
}
_PERCENT = re.compile(r"(\d+(?:\.\d+)?)\s*(?:%|percent)", re.IGNORECASE)
_AMOUNT = re.compile(r"(\d+(?:\.\d+)?)")


def canonical_playbook(value: str | None) -> str | None:
    if not value:
        return None
    name = _ALIASES.get(value, value)
    if name in PLAYBOOKS:
        return name
    return None


def playbook_of(row: ClassificationRow | None) -> str | None:
    if row is None or row.industry_decision is None:
        return None
    return canonical_playbook(row.industry_decision.playbook)


def metrics_for(playbook: str, end_market: str) -> list[str]:
    """Lynch metrics used when the agent does not return a usable list."""
    if playbook == "bank":
        return list(_BANK_METRICS)
    if playbook == "other_financial":
        return list(_OTHER_FINANCIAL_METRICS)
    if end_market in {"cyclical", "mixed"}:
        return list(_CYCLICAL_METRICS)
    return list(_OPERATING_METRICS)


def keep_metrics(values: list[str] | None, playbook: str, end_market: str) -> list[str]:
    chosen = []
    for item in values or []:
        if item in METRIC_MENU and item not in chosen:
            chosen.append(item)
    return chosen or metrics_for(playbook, end_market)


def metrics_of(row: ClassificationRow | None) -> list[str]:
    if row is None or row.industry_decision is None:
        return []
    return list(row.industry_decision.metrics)


def description_hash(industry: str | None, summary: str | None) -> str:
    text = f"{(industry or '').strip().casefold()}\n{(summary or '').strip().casefold()}"
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def packet_text(name: str | None, sector: str | None, industry: str | None, summary: str | None) -> str:
    return " ".join(part for part in (name, sector, industry, summary) if part)


def fallback_decision(name: str | None, industry: str | None, summary: str | None) -> IndustryDecision:
    """Keyword fill used only when the industry agent does not return a schema.

    The keywords find a statement shape. They are not a catalog of industries.
    """
    label = (industry or "").strip() or "Unstated"
    kind = industry_class(industry)
    lowered = normalize_industry(industry)
    if "bank" in lowered or kind == "financial":
        playbook, end_market = "bank", "stable"
    elif "insurance" in lowered or "insurer" in lowered or kind in {"reit", "holding"}:
        playbook, end_market = "other_financial", "stable"
    elif kind == "cyclical":
        playbook, end_market = "operating", "cyclical"
    elif kind == "stable":
        playbook, end_market = "operating", "stable"
    else:
        playbook, end_market = "operating", "unknown"
    basis = label if len(label) >= 8 else "No business summary was supplied."
    return IndustryDecision(
        playbook=playbook,
        industry=label,
        sub_industry=label,
        end_market=end_market,
        basis=basis,
        description_hash=description_hash(industry, summary),
        metrics=metrics_for(playbook, end_market),
        source="fallback",
    )


def stamp_snapshot(snapshot: FeatureSnapshot, decision: IndustryDecision | None) -> FeatureSnapshot:
    if decision is None:
        return snapshot
    snapshot.playbook = canonical_playbook(decision.playbook) or decision.playbook
    snapshot.end_market = decision.end_market
    snapshot.sub_industry = decision.sub_industry
    snapshot.stated_industry = decision.industry
    snapshot.selected_metrics = list(decision.metrics)
    return snapshot


def prior_decision(output_dir: Path, ticker: str) -> IndustryDecision | None:
    from quantive.dossier import read_json

    payload = read_json(output_dir, ticker, "record.json")
    raw = payload.get("industry_decision") if isinstance(payload, dict) else None
    if not isinstance(raw, dict):
        return None
    try:
        return IndustryDecision.model_validate(raw)
    except ValueError:
        return None


def ratio_from_quote(quote: str) -> float | None:
    match = _PERCENT.search(quote)
    if match is None:
        return None
    value = float(match.group(1))
    if value > 1:
        value = value / 100
    if value <= 0 or value > 1:
        return None
    return value


def amount_from_quote(quote: str) -> float | None:
    if "%" in quote or "percent" in quote.casefold():
        return None
    match = _AMOUNT.search(quote.replace(",", ""))
    if match is None:
        return None
    value = float(match.group(1))
    if value <= 0:
        return None
    return value


def quoted_inputs(row: ClassificationRow) -> dict[str, float]:
    """Numbers that appear inside an accepted filing quote. A bare quote does not invent one."""
    found: dict[str, float] = {}
    if row.research is None:
        return found
    for quote in row.research.quotes:
        if quote.kind in {"cet1", "cost_of_risk", "bad_loans", "take_rate"}:
            value = ratio_from_quote(quote.quote)
            if value is None:
                continue
            key = {"cet1": "cet1", "cost_of_risk": "cost_of_risk", "bad_loans": "bad_loan_ratio", "take_rate": "take_rate"}[
                quote.kind
            ]
            found[key] = value
        elif quote.kind == "tangible_book":
            value = amount_from_quote(quote.quote)
            if value is not None:
                found["tangible_equity"] = value
    return found


def merge_quotes(row: ClassificationRow) -> dict:
    extra = quoted_inputs(row)
    if row.inputs is None:
        row.inputs = {}
    row.inputs.update(extra)
    return row.inputs


def note_filing(row: ClassificationRow) -> None:
    """A filing quote can lower confidence. It does not switch the playbook mid-run."""
    if row.research is not None and any(quote.kind == "one_off" for quote in row.research.quotes):
        if "one_off_amount" not in (row.inputs or {}):
            row.trace.append("A one-off charge was noted and not removed from the growth rate.")
    deposits = row.research is not None and any(quote.kind == "takes_deposits" for quote in row.research.quotes)
    playbook = playbook_of(row)
    if deposits and playbook not in {None, "bank"}:
        if row.industry_decision is not None:
            row.industry_decision.conflict = "playbook_conflict"
        if "playbook_conflict" not in row.flags:
            row.flags.append("playbook_conflict")
        row.confidence = _lower(row.confidence)
        row.trace.append("The filing describes deposit taking. The playbook was not switched.")


def _lower(confidence: str | None) -> str:
    order = ("high", "medium", "low")
    if confidence not in order:
        return "low"
    index = order.index(confidence)
    return order[min(index + 1, len(order) - 1)]
