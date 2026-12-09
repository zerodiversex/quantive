"""Bank valuation. Deposits are not corporate debt, and price to book is not an asset play."""

from quantive.models import ScorePart
from quantive.valuation.common import SOURCE, clamp, num


def score(inputs: dict) -> ScorePart:
    formula = "Bank: price to tangible book beside return on tangible equity. PEGY is not the buy test."
    tangible = num(inputs.get("tangible_equity"))
    cet1 = num(inputs.get("cet1"))
    evidence = ["Price to book is not an asset-play test."]
    if tangible is None or tangible <= 0 or cet1 is None:
        evidence.append("Tangible book or a capital ratio is not on the record.")
        return ScorePart(score=None, formula=formula, evidence=evidence, source="none")
    equity = num(inputs.get("equity"))
    book = num(inputs.get("price_to_book"))
    ptbv = None
    if book is not None and equity not in (None, 0):
        ptbv = book * equity / tangible
    net = num(inputs.get("net_income_latest"))
    rote = net / tangible if net is not None else None
    points = 4.0
    if ptbv is not None:
        evidence.append(f"Price to tangible book is {ptbv:.2f}.")
        if ptbv <= 0.6:
            points = 7.0
        elif ptbv <= 0.8:
            points = 6.0
        elif ptbv <= 1:
            points = 5.0
        else:
            points = 3.0
    else:
        evidence.append("Price to tangible book could not be computed.")
    if rote is not None:
        evidence.append(f"Return on tangible equity is {rote:.1%}.")
        if rote >= 0.10:
            points += 1.5
        elif rote < 0:
            points -= 2
    else:
        evidence.append("Return on tangible equity is not on the record.")
    evidence.append(f"CET1 is {cet1:.1%}.")
    if cet1 < 0.10:
        points -= 2
    elif cet1 >= 0.12:
        points += 1
    bad = num(inputs.get("bad_loan_ratio"))
    if bad is not None:
        evidence.append(f"The bad-loan ratio is {bad:.1%}.")
        if bad > 0.05:
            points -= 1
    cost = num(inputs.get("cost_of_risk"))
    if cost is not None:
        evidence.append(f"Cost of risk is {cost:.1%}.")
    return ScorePart(score=clamp(points), formula=formula, evidence=evidence, source=SOURCE)


def financials(inputs: dict) -> ScorePart:
    formula = "Bank health uses the capital ratio and bad loans. Deposits are not corporate debt."
    evidence = ["Deposits are not scored as corporate debt."]
    cet1 = num(inputs.get("cet1"))
    if cet1 is None:
        evidence.append("CET1 is not on the record.")
        return ScorePart(score=None, formula=formula, evidence=evidence, source="none")
    points = 5.0
    evidence.append(f"CET1 is {cet1:.1%}.")
    if cet1 >= 0.12:
        points += 2
    elif cet1 < 0.10:
        points -= 2
    bad = num(inputs.get("bad_loan_ratio"))
    if bad is None:
        evidence.append("Bad loans are not on the record.")
    else:
        evidence.append(f"The bad-loan ratio is {bad:.1%}.")
        if bad > 0.05:
            points -= 2
        elif bad <= 0.02:
            points += 1
    return ScorePart(score=clamp(points), formula=formula, evidence=evidence, source=SOURCE)
