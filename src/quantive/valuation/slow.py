from quantive.models import ScorePart
from quantive.valuation.common import SOURCE, clamp, num


def score(inputs: dict) -> ScorePart:
    formula = "Slow grower: trailing P/E and dividend yield."
    pe = num(inputs.get("trailing_pe"))
    yield_ = num(inputs.get("dividend_yield"))
    if pe is None or pe <= 0 or yield_ is None:
        return ScorePart(
            score=None,
            formula=formula,
            evidence=["Yield or P/E is missing."],
            source="none",
        )
    if pe <= 12:
        points = 7.0
    elif pe <= 15:
        points = 6.0
    elif pe <= 20:
        points = 4.0
    elif pe <= 25:
        points = 2.0
    else:
        points = 1.0
    if yield_ >= 0.03:
        points += 2
    elif yield_ >= 0.015:
        points += 1
    elif yield_ == 0:
        points -= 1
    return ScorePart(
        score=clamp(points),
        formula=formula,
        evidence=[f"Trailing P/E is {pe:.1f}. Dividend yield is {yield_:.1%}."],
        source=SOURCE,
    )
