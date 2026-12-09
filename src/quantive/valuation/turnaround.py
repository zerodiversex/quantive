from quantive.models import PriceScenarios, ScorePart
from quantive.valuation.common import SOURCE, apply_discount, num, price


def score(inputs: dict) -> ScorePart:
    formula = "Turnaround: whether losses are narrowing, and the balance sheet. P/E is left blank."
    history = inputs.get("operating_income_history") or inputs.get("eps_history") or []
    narrowing = _narrowing(history)
    if narrowing is None:
        return ScorePart(
            score=None,
            formula=formula,
            evidence=["Two annual figures are needed to see whether losses are narrowing."],
            source="none",
        )
    net_cash = num(inputs.get("net_cash_to_market_cap"))
    debt = num(inputs.get("debt_to_equity"))
    liquid = net_cash is not None and net_cash >= 0
    heavy_debt = debt is not None and debt >= 2
    if narrowing and liquid:
        points = 7.0
    elif narrowing and not heavy_debt:
        points = 5.0
    elif narrowing:
        points = 3.0
    elif liquid:
        points = 4.0
    else:
        points = 2.0
    direction = "Losses are narrowing." if narrowing else "Losses are not narrowing."
    evidence = [direction, "Trailing P/E is left blank."]
    cash = num(inputs.get("total_cash"))
    operating = num(inputs.get("operating_income_latest"))
    if cash is not None and cash >= 0 and operating is not None and operating < 0:
        evidence.append(f"Cash covers {cash / abs(operating):.1f} years of the latest operating loss.")
    dilution = num(inputs.get("share_change"))
    if dilution is not None and dilution > 0:
        evidence.append(f"The share count is {dilution:.1%} above the oldest figure on the statement.")
    part = ScorePart(score=points, formula=formula, evidence=evidence, source=SOURCE)
    return apply_discount(part, inputs, scenarios(inputs))


def scenarios(inputs: dict) -> PriceScenarios | None:
    book = _per_share(inputs.get("equity"), inputs.get("shares"))
    cash = _per_share(_net_cash_amount(inputs), inputs.get("shares"))
    if book is None and cash is None:
        return None
    formula = (
        "Turnaround base is book value per share. Bear is net cash per share. "
        "Bull is blank because recovery earnings are not on the statements."
    )
    evidence = ["Bull is blank because recovery earnings are not on the statements."]
    return PriceScenarios(bull=None, base=book, bear=cash, formula=formula, evidence=evidence)


def _narrowing(history: list) -> bool | None:
    numbers = [num(value) for value in history]
    pair = [value for value in numbers if value is not None]
    if len(pair) < 2:
        return None
    return pair[0] > pair[1]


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
