"""Minervini trend template. A missing average is a gap, not a stage-2 pass."""

from quantive.features import FeatureSnapshot
from quantive.models import ClassificationRow, CompanyScores
from quantive.stylekit import Letter, _bool_letter, _threshold, finish, letter_scores
from quantive.valuation.common import num

MINERVINI_STEPS = (
    "price_above_averages",
    "average_stack",
    "distance_from_range",
    "relative_strength",
    "earnings_acceleration",
    "volatility_contraction",
    "write_the_verdict",
)
_FORMULA = "Minervini: the trend template and earnings acceleration. A missing average is a gap. PEGY is not this test."
_ASIDE = "Minervini does not score debt to equity. The trend template is the test."


def minervini_classify(snapshot: FeatureSnapshot, steps: tuple[str, ...] | list[str] | None = None):
    selected = list(steps or MINERVINI_STEPS)
    letters: list[Letter] = []
    for step in selected:
        if step == "write_the_verdict":
            continue
        letters.extend(_STEPS[step](snapshot))
    return finish(snapshot, letters, "Minervini")


def minervini_valuation(row: ClassificationRow) -> CompanyScores:
    from quantive.canslim import snapshot_of

    return letter_scores(minervini_classify(snapshot_of(row)), _FORMULA, _ASIDE)


def _averages(snapshot: FeatureSnapshot) -> list[Letter]:
    return [
        _bool_letter("ma50", "Price above the 50-day average", snapshot.price_above_ma50, "The 50-day average is not on the record."),
        _bool_letter("ma150", "Price above the 150-day average", snapshot.price_above_ma150, "The 150-day average is not on the record."),
        _bool_letter("ma200", "Price above the 200-day average", snapshot.price_above_ma200, "The 200-day average is not on the record."),
    ]


def _stack(snapshot: FeatureSnapshot) -> list[Letter]:
    return [
        _bool_letter("ma_stack", "The 150-day average is above the 200-day", snapshot.ma150_above_ma200, "The average stack is not on the record."),
        _bool_letter("ma200_slope", "The 200-day average is rising", snapshot.ma200_rising, "The 200-day slope is not on the record."),
    ]


def _range(snapshot: FeatureSnapshot) -> list[Letter]:
    return [
        _bool_letter("above_low", "Price is at least 30% above the 52-week low", snapshot.above_low_30, "The 52-week low is not on the record."),
        _bool_letter("near_high", "Price is within 25% of the 52-week high", snapshot.within_25_of_high, "The 52-week high is not on the record."),
    ]


def _strength(snapshot: FeatureSnapshot) -> list[Letter]:
    return [
        _threshold(
            "relative_strength",
            "Relative strength",
            snapshot.relative_strength,
            70,
            "Relative strength is not on the record.",
            f"Relative strength is {snapshot.relative_strength}.",
        )
    ]


def _acceleration(snapshot: FeatureSnapshot) -> list[Letter]:
    latest = num(snapshot.eps_growth_latest)
    trend = num(snapshot.eps_cagr_3y)
    if latest is None or trend is None:
        return [Letter("earnings", "Earnings acceleration", "gap", "Gap. Earnings acceleration is not on the statement.")]
    detail = f"Latest earnings growth is {latest:.0%}. Three-year growth is {trend:.0%}."
    if latest > trend and latest > 0 and trend > 0:
        return [Letter("earnings", "Earnings acceleration", "pass", f"Earnings acceleration: pass. {detail}")]
    return [Letter("earnings", "Earnings acceleration", "fail", f"Earnings acceleration: fail. {detail}")]


def _contraction(snapshot: FeatureSnapshot) -> list[Letter]:
    return [
        _bool_letter(
            "contraction",
            "Volatility contraction",
            snapshot.volatility_contraction,
            "A volatility contraction is not on the record.",
        )
    ]


_STEPS = {
    "price_above_averages": _averages,
    "average_stack": _stack,
    "distance_from_range": _range,
    "relative_strength": _strength,
    "earnings_acceleration": _acceleration,
    "volatility_contraction": _contraction,
}

minervini_classify.allowed_steps = MINERVINI_STEPS
minervini_valuation.allowed_steps = ("read_the_verdict", "write_the_score")
