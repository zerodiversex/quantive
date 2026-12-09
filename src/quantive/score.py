"""Category-specific valuation and one financial-health score. Quality starts blank."""

from dataclasses import fields

from quantive.features import FeatureSnapshot
from quantive.models import FORMULA_VERSION, ClassificationRow, CompanyScores, ScorePart
from quantive.valuation import remember_discount, scenario_for, score_category

SOURCE = "current statements"


def score_row(row: ClassificationRow) -> CompanyScores:
    """Score a finished row. This does not choose or change the category."""
    from quantive.playbook import metrics_of

    inputs = row.inputs or {}
    valuation = _valuation(row.category, inputs, row.peg, row.pegy)
    scenarios = price_scenarios(row.category, inputs)
    if scenarios is not None and row.category == "fast_grower":
        valuation.evidence.append("Growth-adjusted prices are stored beside this score.")
    chosen = metrics_of(row) if row.industry_decision is not None else None
    if chosen:
        valuation.evidence.append("Lynch metrics for this business: " + ", ".join(chosen) + ".")
    return _pack(row, valuation, _financials(inputs, row.flags, chosen), scenarios)


def score_bank(row: ClassificationRow) -> CompanyScores:
    from quantive.playbook import merge_quotes
    from quantive.valuation.bank import financials, score

    inputs = merge_quotes(row)
    return _pack(row, score(inputs), financials(inputs), None)


def score_payments(row: ClassificationRow) -> CompanyScores:
    from quantive.playbook import merge_quotes
    from quantive.valuation.payments import financials, score

    inputs = merge_quotes(row)
    return _pack(row, score(inputs), financials(inputs), None)


def score_unfitted(row: ClassificationRow) -> CompanyScores:
    from quantive.playbook import playbook_of
    from quantive.valuation.unfitted import financials, score

    playbook = playbook_of(row) or "unknown"
    return _pack(row, score(playbook), financials(playbook), None)


def _pack(row: ClassificationRow, valuation: ScorePart, financials: ScorePart, scenarios) -> CompanyScores:
    if row.inputs is not None and scenarios is not None:
        remember_discount(row.inputs, scenarios)
    return CompanyScores(
        quality=_quality(),
        financials=financials,
        valuation=valuation,
        formula_version=FORMULA_VERSION,
        scenarios=scenarios,
    )


def _quality() -> ScorePart:
    return ScorePart(
        score=None,
        formula="Business quality is read from a filing.",
        evidence=["No filing is attached."],
        source="none",
    )


QUALITY_FORMULA = (
    "Business quality starts at 5 from the filing. "
    "A going-concern or audit warning sets it to 2. "
    "Customer concentration subtracts 2. "
    "Several activities, a one-off, or a working-capital warning subtract 1. "
    "A single line of business adds 1."
)
FILING_SOURCE = "esef filing"
FILING_REJECTED = "The filing was read and no quoted fact was accepted."

_FLOORS = frozenset({"going_concern", "audit_warning"})
_DELTAS = {
    "customer_concentration": -2,
    "many_businesses": -1,
    "one_off": -1,
    "working_capital_warning": -1,
    "single_business": 1,
}
_KIND_ORDER = (
    "going_concern",
    "audit_warning",
    "customer_concentration",
    "many_businesses",
    "one_off",
    "working_capital_warning",
    "single_business",
)


def quality_from_observations(observations: list, text: str) -> ScorePart:
    """Score accepted quotes. A quote that is not in the filing is ignored."""
    flat = _flat(text)
    found: dict[str, str] = {}
    for item in observations or []:
        if not isinstance(item, dict):
            continue
        kind = item.get("kind")
        quote = item.get("quote")
        if kind not in _FLOORS and kind not in _DELTAS:
            continue
        if not isinstance(quote, str):
            continue
        snippet = " ".join(quote.split())
        if len(snippet) < 12 or _flat(snippet) not in flat:
            continue
        found.setdefault(str(kind), snippet)
    if "single_business" in found and "many_businesses" in found:
        found.pop("single_business")
        found.pop("many_businesses")
    if not found:
        return ScorePart(
            score=None,
            formula=QUALITY_FORMULA,
            evidence=[FILING_REJECTED],
            source=FILING_SOURCE,
        )
    evidence = [found[kind] for kind in _KIND_ORDER if kind in found]
    if any(kind in found for kind in _FLOORS):
        points = 2.0
    else:
        points = 5.0 + sum(_DELTAS[kind] for kind in found)
    return ScorePart(
        score=_clamp(points),
        formula=QUALITY_FORMULA,
        evidence=evidence,
        source=FILING_SOURCE,
    )


def _flat(value: str) -> str:
    return " ".join(value.split()).casefold()


def _financials(inputs: dict, flags: list[str], metrics: list[str] | None = None) -> ScorePart:
    formula = (
        "Financial health starts at 5 and moves with the selected Lynch metrics. "
        "A ratio that was not selected is left out."
    )
    wanted = (lambda key: True) if metrics is None else (lambda key: key in metrics)
    margin = _num(inputs.get("operating_margin")) if wanted("operating_margin") else None
    debt = _num(inputs.get("debt_to_equity")) if wanted("debt_to_equity") else None
    net_cash = _num(inputs.get("net_cash_to_market_cap")) if wanted("net_cash_to_market_cap") else None
    if metrics is None and margin is None and debt is None and net_cash is None:
        return ScorePart(
            score=None,
            formula=formula,
            evidence=["Operating margin, debt, and cash are missing."],
            source="none",
        )
    points = 5.0
    evidence: list[str] = []
    if "financial" in flags and metrics is None:
        evidence.append(
            "Capital and bad-loan figures are not in the snapshot. These are the industrial ratios."
        )
    if not wanted("operating_margin"):
        margin = None
    elif margin is None:
        evidence.append("Operating margin is missing.")
    elif margin < 0:
        points -= 2
        evidence.append(f"Operating margin is {margin:.1%}.")
    elif margin >= 0.15:
        points += 2
        evidence.append(f"Operating margin is {margin:.1%}.")
    elif margin >= 0.05:
        points += 1
        evidence.append(f"Operating margin is {margin:.1%}.")
    else:
        evidence.append(f"Operating margin is {margin:.1%}.")
    if wanted("debt_to_equity"):
        if debt is None:
            evidence.append("Debt to equity is missing.")
        elif debt <= 0.5:
            points += 1.5
            evidence.append(f"Debt to equity is {debt:.2f}.")
        elif debt <= 1:
            points += 0.5
            evidence.append(f"Debt to equity is {debt:.2f}.")
        elif debt >= 4:
            points -= 2.5
            evidence.append(f"Debt to equity is {debt:.2f}.")
        elif debt >= 2:
            points -= 1.5
            evidence.append(f"Debt to equity is {debt:.2f}.")
        else:
            evidence.append(f"Debt to equity is {debt:.2f}.")
    if wanted("net_cash_to_market_cap"):
        if net_cash is None:
            evidence.append("Net cash to market cap is missing.")
        elif net_cash >= 0.25:
            points += 1.5
            evidence.append(f"Net cash to market cap is {net_cash:.1%}.")
        elif net_cash > 0:
            points += 0.5
            evidence.append(f"Net cash to market cap is {net_cash:.1%}.")
        elif net_cash <= -0.5:
            points -= 1.5
            evidence.append(f"Net cash to market cap is {net_cash:.1%}.")
        else:
            points -= 0.5
            evidence.append(f"Net cash to market cap is {net_cash:.1%}.")
    if wanted("fcf_to_ebitda"):
        conversion = _num(inputs.get("fcf_to_ebitda"))
        if conversion is not None:
            if conversion < 0.3:
                points -= 1.5
            elif conversion >= 0.7:
                points += 1
            evidence.append(f"Free cash flow is {conversion:.0%} of EBITDA.")
    if wanted("roic"):
        roic = _num(inputs.get("roic"))
        if roic is not None:
            if roic >= 0.12:
                points += 1
            elif roic < 0:
                points -= 1
            evidence.append(f"ROIC is {roic:.1%}.")
        else:
            note = inputs.get("roic_note")
            evidence.append(note if isinstance(note, str) and note else "ROIC is missing.")
    note = inputs.get("debt_note")
    if isinstance(note, str) and note:
        evidence.append(note)
    return ScorePart(score=_clamp(points), formula=formula, evidence=evidence, source=SOURCE)


def _valuation(category, inputs, peg, pegy):
    return score_category(category, inputs, peg, pegy)


def price_scenarios(category, inputs):
    """Prices follow the category formula. Missing inputs leave the case blank."""
    return scenario_for(category, inputs)


def _num(value: object) -> float | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    return None


def _clamp(value: float) -> float:
    return round(max(0.0, min(10.0, value)), 1)


_INPUT_KEYS = {item.name for item in fields(FeatureSnapshot)} - {"ticker"}

# Which stored inputs lead the page. PEG and PEGY stay on the row, not in this map.
EMPHASIS: dict[str, tuple[str, ...]] = {
    "slow_grower": ("dividend_yield", "payout_ratio", "free_cash_flow", "net_debt", "trailing_pe"),
    "stalwart": ("eps_cagr_3y", "roic", "operating_margin", "fcf_to_ebitda"),
    "fast_grower": ("revenue_cagr_3y", "revenue_cagr_5y", "eps_cagr_3y", "eps_cagr_5y", "roic", "share_change"),
    "cyclical": ("operating_margin", "earnings_cv", "inventory", "inventory_days", "debt_to_equity"),
    "turnaround": ("total_cash", "total_debt", "free_cash_flow", "share_change"),
    "asset_play": ("price_to_book", "net_cash_to_market_cap", "net_debt"),
}


def emphasis_for(category: str | None) -> tuple[str, ...]:
    """Input keys to lead with. An unknown category leads with nothing."""
    keys = EMPHASIS.get(category or "", ())
    return tuple(key for key in keys if key in _INPUT_KEYS)
