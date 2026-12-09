from quantive.models import PriceScenarios, ScorePart
from quantive.valuation.common import SOURCE, apply_discount, clamp, num, price


def score(inputs: dict) -> ScorePart:
    formula = "Cyclical: mid-cycle earnings. A hot trailing year does not make the P/E cheap."
    history = [num(value) for value in inputs.get("eps_history") or []]
    observed = [value for value in history if value is not None and value > 0]
    if len(observed) < 3 or history[0] is None:
        return ScorePart(
            score=None,
            formula=formula,
            evidence=["Mid-cycle earnings need at least three annual earnings figures."],
            source="none",
        )
    mid = sum(observed) / len(observed)
    latest = history[0]
    pe = num(inputs.get("trailing_pe"))
    if mid <= 0 or pe is None or pe <= 0 or latest <= 0:
        return ScorePart(
            score=None,
            formula=formula,
            evidence=["Mid-cycle earnings are not positive, so no mid-cycle P/E is computed."],
            source="none",
        )
    mid_pe = pe * (latest / mid)
    if mid_pe <= 8:
        points = 8.0
    elif mid_pe <= 12:
        points = 6.0
    elif mid_pe <= 16:
        points = 4.0
    elif mid_pe <= 20:
        points = 3.0
    else:
        points = 1.0
    evidence = [f"Mid-cycle P/E is {mid_pe:.1f}. Mid-cycle earnings are {mid:.2f}."]
    margin = _mid_cycle_margin(inputs)
    if margin is not None:
        evidence.append(f"Mid-cycle operating margin is {margin:.1%}.")
    if latest > mid:
        evidence.append("The latest year is above mid-cycle, so the trailing P/E is not used.")
    days = num(inputs.get("inventory_days"))
    if days is not None:
        evidence.append(f"Inventory days are {days:.0f}.")
        if days > 120:
            points -= 1
        elif days < 45:
            points += 0.5
    part = ScorePart(score=clamp(points), formula=formula, evidence=evidence, source=SOURCE)
    return apply_discount(part, inputs, scenarios(inputs))


def scenarios(inputs: dict) -> PriceScenarios | None:
    pe = num(inputs.get("trailing_pe"))
    history = [num(value) for value in inputs.get("eps_history") or []]
    observed = [value for value in history if value is not None and value > 0]
    if pe is None or pe <= 0 or len(observed) < 3:
        return None
    mid = sum(observed) / len(observed)
    formula = (
        "Cyclical prices apply the trailing P/E to mid-cycle, peak, and trough earnings. "
        "No other multiple is used."
    )
    return PriceScenarios(
        bull=price(pe * max(observed)),
        base=price(pe * mid),
        bear=price(pe * min(observed)),
        formula=formula,
        evidence=[f"Trailing P/E is {pe:.1f}. Mid-cycle earnings are {mid:.2f}."],
    )


def _mid_cycle_margin(inputs: dict) -> float | None:
    operating = [num(value) for value in inputs.get("operating_income_history") or []]
    revenue = [num(value) for value in inputs.get("revenue_history") or []]
    margins: list[float] = []
    for profit, sales in zip(operating, revenue):
        if profit is None or sales in (None, 0):
            continue
        margins.append(profit / sales)
    if len(margins) < 3:
        return None
    return sum(margins) / len(margins)
