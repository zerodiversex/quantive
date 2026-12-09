"""Payments valuation. Goodwill is not an asset play."""

from quantive.models import ScorePart
from quantive.valuation.common import SOURCE, clamp, num


def score(inputs: dict) -> ScorePart:
    formula = "Payments: free-cash-flow conversion and net debt to EBITDA. Price to book is not the thesis."
    conversion = num(inputs.get("fcf_to_ebitda"))
    leverage = num(inputs.get("net_debt_to_ebitda"))
    evidence = ["Price to book is not an asset-play test."]
    if conversion is None and leverage is None:
        evidence.append("Free-cash-flow conversion and net debt to EBITDA are not on the record.")
        return ScorePart(score=None, formula=formula, evidence=evidence, source="none")
    points = 5.0
    if conversion is None:
        evidence.append("Free-cash-flow conversion is not on the record.")
    else:
        evidence.append(f"Free cash flow is {conversion:.0%} of EBITDA.")
        if conversion >= 0.7:
            points += 2
        elif conversion < 0.3:
            points -= 2
    if leverage is None:
        evidence.append("Net debt to EBITDA is not on the record.")
    else:
        evidence.append(f"Net debt is {leverage:.1f} times EBITDA.")
        if leverage >= 3:
            points -= 2
        elif leverage <= 1:
            points += 1
    growth = num(inputs.get("revenue_cagr_3y"))
    if growth is not None:
        evidence.append(f"Three-year revenue growth is {growth:.1%}.")
    take = num(inputs.get("take_rate"))
    if take is not None:
        evidence.append(f"The take rate is {take:.1%}.")
    return ScorePart(score=clamp(points), formula=formula, evidence=evidence, source=SOURCE)


def financials(inputs: dict) -> ScorePart:
    formula = "Payments health uses free-cash-flow conversion and net debt to EBITDA."
    conversion = num(inputs.get("fcf_to_ebitda"))
    leverage = num(inputs.get("net_debt_to_ebitda"))
    if conversion is None and leverage is None:
        return ScorePart(
            score=None,
            formula=formula,
            evidence=["Free-cash-flow conversion and net debt to EBITDA are not on the record."],
            source="none",
        )
    points = 5.0
    evidence: list[str] = []
    if conversion is not None:
        evidence.append(f"Free cash flow is {conversion:.0%} of EBITDA.")
        if conversion >= 0.7:
            points += 2
        elif conversion < 0.3:
            points -= 2
    if leverage is not None:
        evidence.append(f"Net debt is {leverage:.1f} times EBITDA.")
        if leverage >= 3:
            points -= 2
        elif leverage <= 1:
            points += 1
    return ScorePart(score=clamp(points), formula=formula, evidence=evidence, source=SOURCE)
