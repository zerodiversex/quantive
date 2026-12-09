"""Category valuation. Lynch calls one module per label."""

from quantive.models import PriceScenarios, ScorePart
from quantive.valuation import asset, cyclical, fast, slow, stalwart, turnaround
from quantive.valuation.common import num


def score_category(
    category: str | None,
    inputs: dict,
    peg: float | None,
    pegy: float | None,
) -> ScorePart:
    if category == "slow_grower":
        return slow.score(inputs)
    if category == "stalwart":
        return stalwart.score(inputs, peg)
    if category == "fast_grower":
        return fast.score(peg, pegy, inputs)
    if category == "cyclical":
        return cyclical.score(inputs)
    if category == "turnaround":
        return turnaround.score(inputs)
    if category == "asset_play":
        return asset.score(inputs)
    return ScorePart(
        score=None,
        formula="Valuation follows the category.",
        evidence=["No category, so there is no valuation formula."],
        source="none",
    )


def scenario_for(category: str | None, inputs: dict) -> PriceScenarios | None:
    if category == "fast_grower":
        return fast.scenarios(inputs)
    if category == "cyclical":
        return cyclical.scenarios(inputs)
    if category == "turnaround":
        return turnaround.scenarios(inputs)
    if category == "asset_play":
        return asset.scenarios(inputs)
    return None


def remember_discount(row_inputs: dict | None, scenarios: PriceScenarios | None) -> float | None:
    if not row_inputs or scenarios is None or scenarios.base is None:
        return None
    market = num(row_inputs.get("price"))
    if market is None or market <= 0:
        return None
    discount = round((scenarios.base - market) / market, 4)
    row_inputs["discount_to_base"] = discount
    return discount
