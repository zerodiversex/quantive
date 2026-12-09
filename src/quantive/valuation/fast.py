from quantive.models import PriceScenarios, ScorePart
from quantive.rules import PEGY_ATTRACTIVE, PEGY_OKAY, pegy_band
from quantive.valuation.common import SOURCE, apply_discount, num, price


def score(peg: float | None, pegy: float | None, inputs: dict) -> ScorePart:
    formula = "Fast grower: PEGY. PEG is recorded beside it and is not a second score."
    band = pegy_band(pegy)
    if band is None or pegy is None:
        return ScorePart(
            score=None,
            formula=formula,
            evidence=["PEGY needs positive earnings and growth plus yield above zero."],
            source="none",
        )
    points = {"attractive": 8.0, "okay": 6.0, "fair": 4.0, "poor": 2.0}[band]
    evidence = [f"PEGY is {pegy:.2f}, {band}."]
    if peg is not None:
        evidence.append(f"PEG is {peg:.2f}.")
    part = ScorePart(score=points, formula=formula, evidence=evidence, source=SOURCE)
    return apply_discount(part, inputs, scenarios(inputs))


def scenarios(inputs: dict) -> PriceScenarios | None:
    eps = num(inputs.get("eps_latest"))
    growth = num(inputs.get("growth_rate_used"))
    if growth is None:
        growth = num(inputs.get("eps_cagr_3y"))
    yield_ = num(inputs.get("dividend_yield"))
    if eps is None or eps <= 0 or growth is None or growth <= 0 or yield_ is None:
        return None
    denom = growth * 100 + yield_ * 100
    if denom <= 0:
        return None
    formula = (
        "Fast grower prices are EPS times PEGY times earnings growth plus dividend yield, in percent. "
        "Bull is PEGY 1, base is PEGY 2/3, and bear is PEGY 0.5."
    )
    return PriceScenarios(
        bull=price(eps * 1.0 * denom),
        base=price(eps * PEGY_OKAY * denom),
        bear=price(eps * PEGY_ATTRACTIVE * denom),
        formula=formula,
        evidence=[f"The growth-plus-yield denominator is {denom:.1f}."],
    )
