"""CANSLIM. Seven letters. A letter with no stored input stays a gap."""

from quantive.features import FeatureSnapshot
from quantive.models import ClassificationRow, CompanyScores
from quantive.stylekit import Letter, _bool_letter, _threshold, finish, letter_scores
from quantive.valuation.common import num

CANSLIM_STEPS = (
    "current_earnings",
    "annual_earnings",
    "new_factor",
    "supply_demand",
    "leader",
    "sponsorship",
    "market_direction",
    "write_the_verdict",
)
_FORMULA = "CANSLIM: each measured letter. A gap is not a pass. PEGY is not this test."
_ASIDE = "CANSLIM does not score debt to equity. The letters are the test."


def canslim_classify(snapshot: FeatureSnapshot, steps: tuple[str, ...] | list[str] | None = None):
    selected = list(steps or CANSLIM_STEPS)
    letters: list[Letter] = []
    for step in selected:
        if step == "write_the_verdict":
            continue
        letters.extend(_STEPS[step](snapshot))
    return finish(snapshot, letters, "CANSLIM")


def canslim_valuation(row: ClassificationRow) -> CompanyScores:
    return letter_scores(canslim_classify(snapshot_of(row)), _FORMULA, _ASIDE)


def snapshot_of(row: ClassificationRow) -> FeatureSnapshot:
    from quantive.stylekit import snapshot_from_row

    return snapshot_from_row(row)


def _current(snapshot: FeatureSnapshot) -> list[Letter]:
    growth = num(snapshot.quarterly_eps_growth)
    if growth is None:
        return [Letter("current_earnings", "Current quarterly earnings", "gap", "Gap. The current quarter is not on the statement.")]
    detail = f"Quarterly earnings growth is {growth:.0%}."
    if growth >= 0.25:
        return [Letter("current_earnings", "Current quarterly earnings", "pass", f"Current quarterly earnings: pass. {detail}")]
    return [Letter("current_earnings", "Current quarterly earnings", "fail", f"Current quarterly earnings: fail. {detail}")]


def _annual(snapshot: FeatureSnapshot) -> list[Letter]:
    growth = num(snapshot.eps_cagr_3y)
    if growth is None:
        return [Letter("annual_earnings", "Annual earnings", "gap", "Gap. Three-year earnings growth is not on the statement.")]
    latest = num(snapshot.eps_latest)
    detail = f"Three-year earnings growth is {growth:.0%}."
    if growth >= 0.25 and (latest is None or latest > 0):
        return [Letter("annual_earnings", "Annual earnings", "pass", f"Annual earnings: pass. {detail}")]
    return [Letter("annual_earnings", "Annual earnings", "fail", f"Annual earnings: fail. {detail}")]


def _new(snapshot: FeatureSnapshot) -> list[Letter]:
    return [
        _bool_letter(
            "new_high",
            "New high",
            snapshot.near_high,
            "A new high is not on the record.",
        )
    ]


def _supply(snapshot: FeatureSnapshot) -> list[Letter]:
    change = num(snapshot.share_change)
    if change is None:
        return [Letter("supply", "Supply", "gap", "Gap. Share change is not on the statement. Volume is not on the record.")]
    detail = f"Share count changed {change:.0%}."
    if change <= 0.05:
        return [Letter("supply", "Supply", "pass", f"Supply: pass. {detail} Volume is not on the record.")]
    return [Letter("supply", "Supply", "fail", f"Supply: fail. {detail}")]


def _leader(snapshot: FeatureSnapshot) -> list[Letter]:
    return [
        _threshold(
            "leader",
            "Leader",
            snapshot.relative_strength,
            80,
            "Relative strength versus the market is not on the record.",
            f"Relative strength is {snapshot.relative_strength}.",
        )
    ]


def _sponsorship(snapshot: FeatureSnapshot) -> list[Letter]:
    held = num(snapshot.held_percent_institutions)
    if held is None:
        return [Letter("sponsorship", "Sponsorship", "gap", "Gap. Institutional ownership is not on the record.")]
    detail = f"Institutions hold {held:.0%}."
    if held >= 0.10:
        return [Letter("sponsorship", "Sponsorship", "pass", f"Sponsorship: pass. {detail}")]
    return [Letter("sponsorship", "Sponsorship", "fail", f"Sponsorship: fail. {detail}")]


def _market(snapshot: FeatureSnapshot) -> list[Letter]:
    return [
        _bool_letter(
            "market",
            "Market direction",
            snapshot.market_uptrend,
            "The market's direction is not on the record.",
        )
    ]


_STEPS = {
    "current_earnings": _current,
    "annual_earnings": _annual,
    "new_factor": _new,
    "supply_demand": _supply,
    "leader": _leader,
    "sponsorship": _sponsorship,
    "market_direction": _market,
}

canslim_classify.allowed_steps = CANSLIM_STEPS
canslim_valuation.allowed_steps = ("read_the_verdict", "write_the_score")
