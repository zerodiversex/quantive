from quantive.models import ScorePart
from quantive.valuation.common import SOURCE, clamp, num


def score(inputs: dict, peg: float | None) -> ScorePart:
    formula = "Stalwart: PEG, plus operating margin where free cash flow is not on the statement."
    margin = num(inputs.get("operating_margin"))
    pe = num(inputs.get("trailing_pe"))
    evidence: list[str] = []
    if peg is None:
        if pe is None or pe <= 0:
            return ScorePart(
                score=None,
                formula=formula,
                evidence=["PEG and P/E are missing."],
                source="none",
            )
        if pe <= 12:
            points = 5.0
        elif pe <= 18:
            points = 4.0
        elif pe <= 25:
            points = 2.0
        else:
            points = 1.0
        evidence.append(f"PEG could not be computed. Trailing P/E is {pe:.1f}.")
    else:
        if peg <= 1:
            points = 7.0
        elif peg <= 1.5:
            points = 5.0
        elif peg <= 2:
            points = 3.0
        else:
            points = 2.0
        evidence.append(f"PEG is {peg:.2f}.")
    if margin is None:
        evidence.append("Operating margin is missing, so cash generation is left out.")
    elif margin >= 0.10:
        points += 1.5
        evidence.append(f"Operating margin is {margin:.1%}.")
    elif margin >= 0:
        points += 0.5
        evidence.append(f"Operating margin is {margin:.1%}.")
    else:
        points -= 2
        evidence.append(f"Operating margin is {margin:.1%}.")
    roic = num(inputs.get("roic"))
    if roic is not None:
        evidence.append(f"ROIC is {roic:.1%}.")
        if roic >= 0.12:
            points += 1
        elif roic < 0:
            points -= 1
    conversion = num(inputs.get("fcf_to_ebitda"))
    if conversion is not None:
        evidence.append(f"Free cash flow is {conversion:.0%} of EBITDA.")
        if conversion >= 0.7:
            points += 1
        elif conversion < 0.3:
            points -= 1
    return ScorePart(score=clamp(points), formula=formula, evidence=evidence, source=SOURCE)
