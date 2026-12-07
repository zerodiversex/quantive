"""Category-specific valuation and one financial-health score. Quality starts blank."""

from dataclasses import fields

from quantive.features import FeatureSnapshot
from quantive.models import FORMULA_VERSION, ClassificationRow, CompanyScores, PriceScenarios, ScorePart
from quantive.rules import PEGY_ATTRACTIVE, PEGY_OKAY, pegy_band

SOURCE = "current statements"


def score_row(row: ClassificationRow) -> CompanyScores:
    """Score a finished row. This does not choose or change the category."""
    inputs = row.inputs or {}
    valuation = _valuation(row.category, inputs, row.peg, row.pegy)
    scenarios = price_scenarios(row.category, inputs)
    if scenarios is not None and row.category == "fast_grower":
        valuation.evidence.append("Growth-adjusted prices are stored beside this score.")
    return CompanyScores(
        quality=_quality(),
        financials=_financials(inputs, row.flags),
        valuation=valuation,
        formula_version=FORMULA_VERSION,
        scenarios=scenarios,
    )


def _quality() -> ScorePart:
    return ScorePart(
        score=None,
        formula="Business quality is read from a filing.",
        evidence=["No filing is attached."],
        source="none",
    )


QUALITY_FORMULA = (
    "Business quality starts at 5 from the filing. "
    "A going-concern or audit warning sets it to 2. "
    "Customer concentration subtracts 2. "
    "Several activities, a one-off, or a working-capital warning subtract 1. "
    "A single line of business adds 1."
)
FILING_SOURCE = "esef filing"
FILING_REJECTED = "The filing was read and no quoted fact was accepted."

_FLOORS = frozenset({"going_concern", "audit_warning"})
_DELTAS = {
    "customer_concentration": -2,
    "many_businesses": -1,
    "one_off": -1,
    "working_capital_warning": -1,
    "single_business": 1,
}
_KIND_ORDER = (
    "going_concern",
    "audit_warning",
    "customer_concentration",
    "many_businesses",
    "one_off",
    "working_capital_warning",
    "single_business",
)


def quality_from_observations(observations: list, text: str) -> ScorePart:
    """Score accepted quotes. A quote that is not in the filing is ignored."""
    flat = _flat(text)
    found: dict[str, str] = {}
    for item in observations or []:
        if not isinstance(item, dict):
            continue
        kind = item.get("kind")
        quote = item.get("quote")
        if kind not in _FLOORS and kind not in _DELTAS:
            continue
        if not isinstance(quote, str):
            continue
        snippet = " ".join(quote.split())
        if len(snippet) < 12 or _flat(snippet) not in flat:
            continue
        found.setdefault(str(kind), snippet)
    if "single_business" in found and "many_businesses" in found:
        found.pop("single_business")
        found.pop("many_businesses")
    if not found:
        return ScorePart(
            score=None,
            formula=QUALITY_FORMULA,
            evidence=[FILING_REJECTED],
            source=FILING_SOURCE,
        )
    evidence = [found[kind] for kind in _KIND_ORDER if kind in found]
    if any(kind in found for kind in _FLOORS):
        points = 2.0
    else:
        points = 5.0 + sum(_DELTAS[kind] for kind in found)
    return ScorePart(
        score=_clamp(points),
        formula=QUALITY_FORMULA,
        evidence=evidence,
        source=FILING_SOURCE,
    )


def _flat(value: str) -> str:
    return " ".join(value.split()).casefold()


def _financials(inputs: dict, flags: list[str]) -> ScorePart:
    formula = (
        "Financial health starts at 5 and moves with operating margin, "
        "debt to equity, and net cash to market cap. "
        "Free-cash-flow conversion and ROIC move the score only when the statements include them."
    )
    if "financial" in flags:
        return ScorePart(
            score=None,
            formula=formula,
            evidence=["Banks and insurers need capital and bad-loan figures, which are not here."],
            source="none",
        )
    margin = _num(inputs.get("operating_margin"))
    debt = _num(inputs.get("debt_to_equity"))
    net_cash = _num(inputs.get("net_cash_to_market_cap"))
    if margin is None and debt is None and net_cash is None:
        return ScorePart(
            score=None,
            formula=formula,
            evidence=["Operating margin, debt, and cash are missing."],
            source="none",
        )
    points = 5.0
    evidence: list[str] = []
    if margin is None:
        evidence.append("Operating margin is missing.")
    elif margin < 0:
        points -= 2
        evidence.append(f"Operating margin is {margin:.1%}.")
    elif margin >= 0.15:
        points += 2
        evidence.append(f"Operating margin is {margin:.1%}.")
    elif margin >= 0.05:
        points += 1
        evidence.append(f"Operating margin is {margin:.1%}.")
    else:
        evidence.append(f"Operating margin is {margin:.1%}.")
    if debt is None:
        evidence.append("Debt to equity is missing.")
    elif debt <= 0.5:
        points += 1.5
        evidence.append(f"Debt to equity is {debt:.2f}.")
    elif debt <= 1:
        points += 0.5
        evidence.append(f"Debt to equity is {debt:.2f}.")
    elif debt >= 4:
        points -= 2.5
        evidence.append(f"Debt to equity is {debt:.2f}.")
    elif debt >= 2:
        points -= 1.5
        evidence.append(f"Debt to equity is {debt:.2f}.")
    else:
        evidence.append(f"Debt to equity is {debt:.2f}.")
    if net_cash is None:
        evidence.append("Net cash to market cap is missing.")
    elif net_cash >= 0.25:
        points += 1.5
        evidence.append(f"Net cash to market cap is {net_cash:.1%}.")
    elif net_cash > 0:
        points += 0.5
        evidence.append(f"Net cash to market cap is {net_cash:.1%}.")
    elif net_cash <= -0.5:
        points -= 1.5
        evidence.append(f"Net cash to market cap is {net_cash:.1%}.")
    else:
        points -= 0.5
        evidence.append(f"Net cash to market cap is {net_cash:.1%}.")
    conversion = _num(inputs.get("fcf_to_ebitda"))
    if conversion is not None:
        if conversion < 0.3:
            points -= 1.5
        elif conversion >= 0.7:
            points += 1
        evidence.append(f"Free cash flow is {conversion:.0%} of EBITDA.")
    roic = _num(inputs.get("roic"))
    if roic is not None:
        if roic >= 0.12:
            points += 1
        elif roic < 0:
            points -= 1
        evidence.append(f"ROIC is {roic:.1%}.")
    note = inputs.get("debt_note")
    if isinstance(note, str) and note:
        evidence.append(note)
    return ScorePart(score=_clamp(points), formula=formula, evidence=evidence, source=SOURCE)


def _valuation(
    category: str | None,
    inputs: dict,
    peg: float | None,
    pegy: float | None,
) -> ScorePart:
    if category == "slow_grower":
        return _slow(inputs)
    if category == "stalwart":
        return _stalwart(inputs, peg)
    if category == "fast_grower":
        return _fast(peg, pegy)
    if category == "cyclical":
        return _cyclical(inputs)
    if category == "turnaround":
        return _turnaround(inputs)
    if category == "asset_play":
        return _asset(inputs)
    return ScorePart(
        score=None,
        formula="Valuation follows the category.",
        evidence=["No category, so there is no valuation formula."],
        source="none",
    )


def _slow(inputs: dict) -> ScorePart:
    formula = "Slow grower: trailing P/E and dividend yield."
    pe = _num(inputs.get("trailing_pe"))
    yield_ = _num(inputs.get("dividend_yield"))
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
        score=_clamp(points),
        formula=formula,
        evidence=[f"Trailing P/E is {pe:.1f}. Dividend yield is {yield_:.1%}."],
        source=SOURCE,
    )


def _stalwart(inputs: dict, peg: float | None) -> ScorePart:
    formula = "Stalwart: PEG, plus operating margin where free cash flow is not on the statement."
    margin = _num(inputs.get("operating_margin"))
    pe = _num(inputs.get("trailing_pe"))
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
    return ScorePart(score=_clamp(points), formula=formula, evidence=evidence, source=SOURCE)


def _fast(peg: float | None, pegy: float | None) -> ScorePart:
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
    return ScorePart(score=points, formula=formula, evidence=evidence, source=SOURCE)


def _cyclical(inputs: dict) -> ScorePart:
    formula = "Cyclical: mid-cycle earnings. A hot trailing year does not make the P/E cheap."
    history = [_num(value) for value in inputs.get("eps_history") or []]
    observed = [value for value in history if value is not None]
    if len(observed) < 3 or history[0] is None:
        return ScorePart(
            score=None,
            formula=formula,
            evidence=["Mid-cycle earnings need at least three annual earnings figures."],
            source="none",
        )
    mid = sum(observed) / len(observed)
    latest = history[0]
    pe = _num(inputs.get("trailing_pe"))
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
    return ScorePart(score=points, formula=formula, evidence=evidence, source=SOURCE)


def _turnaround(inputs: dict) -> ScorePart:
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
    net_cash = _num(inputs.get("net_cash_to_market_cap"))
    debt = _num(inputs.get("debt_to_equity"))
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
    cash = _num(inputs.get("total_cash"))
    operating = _num(inputs.get("operating_income_latest"))
    if cash is not None and cash >= 0 and operating is not None and operating < 0:
        evidence.append(f"Cash covers {cash / abs(operating):.1f} years of the latest operating loss.")
    dilution = _num(inputs.get("share_change"))
    if dilution is not None and dilution > 0:
        evidence.append(f"The share count is {dilution:.1%} above the oldest figure on the statement.")
    return ScorePart(score=points, formula=formula, evidence=evidence, source=SOURCE)


def _asset(inputs: dict) -> ScorePart:
    formula = "Asset play: price to book and net cash. Hidden assets are not in the statements."
    pb = _num(inputs.get("price_to_book"))
    net_cash = _num(inputs.get("net_cash_to_market_cap"))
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
    return ScorePart(
        score=points,
        formula=formula,
        evidence=[
            f"Price to book is {pb:.2f}. Net cash to market cap is {cash}.",
            "Hidden assets such as property, licenses, and stakes are not in these statements.",
        ],
        source=SOURCE,
    )


def price_scenarios(category: str | None, inputs: dict) -> PriceScenarios | None:
    """Prices follow the category formula. Missing inputs leave the case blank."""
    if category == "fast_grower":
        return _fast_prices(inputs)
    if category == "cyclical":
        return _cyclical_prices(inputs)
    if category == "turnaround":
        return _turnaround_prices(inputs)
    if category == "asset_play":
        return _asset_prices(inputs)
    return None


def _fast_prices(inputs: dict) -> PriceScenarios | None:
    eps = _num(inputs.get("eps_latest"))
    growth = _num(inputs.get("eps_cagr_3y"))
    yield_ = _num(inputs.get("dividend_yield"))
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
        bull=_price(eps * 1.0 * denom),
        base=_price(eps * PEGY_OKAY * denom),
        bear=_price(eps * PEGY_ATTRACTIVE * denom),
        formula=formula,
        evidence=[f"The growth-plus-yield denominator is {denom:.1f}."],
    )


def _cyclical_prices(inputs: dict) -> PriceScenarios | None:
    pe = _num(inputs.get("trailing_pe"))
    history = [_num(value) for value in inputs.get("eps_history") or []]
    observed = [value for value in history if value is not None and value > 0]
    if pe is None or pe <= 0 or len(observed) < 3:
        return None
    mid = sum(observed) / len(observed)
    formula = (
        "Cyclical prices apply the trailing P/E to mid-cycle, peak, and trough earnings. "
        "No other multiple is used."
    )
    return PriceScenarios(
        bull=_price(pe * max(observed)),
        base=_price(pe * mid),
        bear=_price(pe * min(observed)),
        formula=formula,
        evidence=[f"Trailing P/E is {pe:.1f}. Mid-cycle earnings are {mid:.2f}."],
    )


def _turnaround_prices(inputs: dict) -> PriceScenarios | None:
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


def _asset_prices(inputs: dict) -> PriceScenarios | None:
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


def _mid_cycle_margin(inputs: dict) -> float | None:
    operating = [_num(value) for value in inputs.get("operating_income_history") or []]
    revenue = [_num(value) for value in inputs.get("revenue_history") or []]
    margins: list[float] = []
    for profit, sales in zip(operating, revenue):
        if profit is None or sales in (None, 0):
            continue
        margins.append(profit / sales)
    if len(margins) < 3:
        return None
    return sum(margins) / len(margins)


def _per_share(amount: object, shares: object) -> float | None:
    value = _num(amount)
    count = _num(shares)
    if value is None or count is None or count <= 0:
        return None
    return _price(value / count)


def _net_cash_amount(inputs: dict) -> float | None:
    cash = _num(inputs.get("total_cash"))
    debt = _num(inputs.get("total_debt"))
    if cash is None or debt is None:
        return None
    return cash - debt


def _price(value: float) -> float:
    return round(value, 4)


def _narrowing(history: list) -> bool | None:
    numbers = [_num(value) for value in history]
    pair = [value for value in numbers if value is not None]
    if len(pair) < 2:
        return None
    return pair[0] > pair[1]


def _num(value: object) -> float | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    return None


def _clamp(value: float) -> float:
    return round(max(0.0, min(10.0, value)), 1)


_INPUT_KEYS = {item.name for item in fields(FeatureSnapshot)} - {"ticker"}

# Which stored inputs lead the page. PEG and PEGY stay on the row, not in this map.
EMPHASIS: dict[str, tuple[str, ...]] = {
    "slow_grower": ("dividend_yield", "payout_ratio", "free_cash_flow", "net_debt", "trailing_pe"),
    "stalwart": ("eps_cagr_3y", "roic", "operating_margin", "fcf_to_ebitda"),
    "fast_grower": ("revenue_cagr_3y", "revenue_cagr_5y", "eps_cagr_3y", "eps_cagr_5y", "roic", "share_change"),
    "cyclical": ("operating_margin", "earnings_cv", "inventory", "debt_to_equity"),
    "turnaround": ("total_cash", "total_debt", "free_cash_flow", "share_change"),
    "asset_play": ("price_to_book", "net_cash_to_market_cap", "net_debt"),
}


def emphasis_for(category: str | None) -> tuple[str, ...]:
    """Input keys to lead with. An unknown category leads with nothing."""
    keys = EMPHASIS.get(category or "", ())
    return tuple(key for key in keys if key in _INPUT_KEYS)
