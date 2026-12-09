"""Shared pieces for one category valuation. Engines do not call a data provider."""

from quantive.models import PriceScenarios, ScorePart

SOURCE = "current statements"


def num(value: object) -> float | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    return None


def clamp(value: float) -> float:
    return round(max(0.0, min(10.0, value)), 1)


def price(value: float) -> float:
    return round(value, 4)


def apply_discount(part: ScorePart, inputs: dict, scenarios: PriceScenarios | None) -> ScorePart:
    """A base case below the market price cannot keep the top band on its own."""
    if part.score is None or scenarios is None or scenarios.base is None:
        return part
    market = num(inputs.get("price"))
    base = scenarios.base
    if market is None or market <= 0:
        return part
    discount = (base - market) / market
    evidence = list(part.evidence)
    evidence.append(
        f"Market price is {market:.2f}. Base case is {base:.2f}. Discount to base is {discount:.1%}."
    )
    score = part.score
    if base < market:
        score = clamp(score - 2)
    return ScorePart(score=score, formula=part.formula, evidence=evidence, source=part.source)
