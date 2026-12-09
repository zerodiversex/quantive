from quantive.models import PriceScenarios, ScorePart
from quantive.valuation.common import SOURCE, apply_discount, num, price


def score(inputs: dict) -> ScorePart:
    formula = "Asset play: price to book and net cash. Hidden assets are not in the statements."
    pb = num(inputs.get("price_to_book"))
    net_cash = num(inputs.get("net_cash_to_market_cap"))
    if pb is None:
        return ScorePart(
            score=None,
            formula=formula,
            evidence=["Price to book is missing."],
            source="none",
        )
    if pb < 0.6 or (pb < 1 and net_cash is not None and net_cash >= 0.25):
        points = 8.0
    elif pb < 1:
        points = 6.0
    elif pb < 1.5:
        points = 4.0
    else:
        points = 2.0
    cash = "missing" if net_cash is None else f"{net_cash:.1%}"
    part = ScorePart(
        score=points,
        formula=formula,
        evidence=[
            f"Price to book is {pb:.2f}. Net cash to market cap is {cash}.",
            "Hidden assets such as property, licenses, and stakes are not in these statements.",
        ],
        source=SOURCE,
    )
    return apply_discount(part, inputs, scenarios(inputs))


def scenarios(inputs: dict) -> PriceScenarios | None:
    book = _per_share(inputs.get("equity"), inputs.get("shares"))
    cash = _per_share(_net_cash_amount(inputs), inputs.get("shares"))
    if book is None and cash is None:
        return None
    formula = (
        "Asset-play base is book value per share. Bear is net cash per share. "
        "Bull is blank because property, licenses, and stakes are not in the statements."
    )
    return PriceScenarios(
        bull=None,
        base=book,
        bear=cash,
        formula=formula,
        evidence=["Property, licenses, and stakes are not in these statements."],
    )


def _per_share(amount: object, shares: object) -> float | None:
    value = num(amount)
    count = num(shares)
    if value is None or count is None or count <= 0:
        return None
    return price(value / count)


def _net_cash_amount(inputs: dict) -> float | None:
    cash = num(inputs.get("total_cash"))
    debt = num(inputs.get("total_debt"))
    if cash is None or debt is None:
        return None
    return cash - debt
