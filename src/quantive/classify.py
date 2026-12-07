from dataclasses import dataclass

from quantive.categories import CATEGORY_LABELS, Category
from quantive.features import FeatureSnapshot
from quantive.rules import (
    FAST_MIN,
    GENEROUS_YIELD,
    HOT_GROWTH,
    MIN_ANNUAL_YEARS,
    NO_LONGER_SMALL_EUR,
    SLOW_MAX,
    STALWART_MAX,
    STALWART_MIN,
    STALWART_MIN_MARKET_CAP_EUR,
    EARNINGS_CV_HIGH,
    is_cyclical_industry,
    statement_model,
    peg_ratio,
    pegy_band,
    pegy_ratio,
    revenue_supports_fast_growth,
    sharp_disagreement,
)


CONFIDENCE_ORDER = ("high", "medium", "low")


@dataclass
class Classification:
    ticker: str
    name: str | None
    category: Category
    flags: list[str]
    confidence: str
    peg: float | None
    pegy: float | None
    pegy_band: str | None
    trace: list[str]
    inputs: dict[str, object]
    error: str | None = None

    def as_dict(self) -> dict[str, object]:
        return {
            "ticker": self.ticker,
            "name": self.name,
            "category": self.category.value,
            "category_label": CATEGORY_LABELS[self.category],
            "flags": list(self.flags),
            "confidence": self.confidence,
            "peg": self.peg,
            "pegy": self.pegy,
            "pegy_band": self.pegy_band,
            "trace": list(self.trace),
            "inputs": self.inputs,
            "error": self.error,
        }


def classify(snapshot: FeatureSnapshot) -> Classification:
    flags: list[str] = []
    trace: list[str] = []
    earnings_are_positive = snapshot.eps_latest is not None and snapshot.eps_latest > 0
    peg = peg_ratio(snapshot.trailing_pe, snapshot.eps_cagr_3y)
    pegy = (
        pegy_ratio(snapshot.trailing_pe, snapshot.eps_cagr_3y, snapshot.dividend_yield)
        if earnings_are_positive
        else None
    )
    band = pegy_band(pegy)
    if pegy is not None and band is not None:
        trace.append(
            f"PEGY {pegy:.2f} is {band}. "
            "That is P/E divided by the three-year earnings growth rate plus the dividend yield."
        )
    elif snapshot.eps_cagr_3y is not None and snapshot.eps_cagr_3y <= 0:
        trace.append("PEGY is blank because growth plus yield is not positive.")
    elif snapshot.eps_latest is not None and snapshot.eps_latest <= 0:
        trace.append("PEGY is blank because the latest earnings are not positive.")

    def finish(category: Category, confidence: str) -> Classification:
        if "dividend_uncovered" in flags:
            confidence = _drop(confidence, True)
        return Classification(
            ticker=snapshot.ticker,
            name=snapshot.name,
            category=category,
            flags=flags,
            confidence=confidence,
            peg=peg,
            pegy=pegy,
            pegy_band=band,
            trace=trace,
            inputs=snapshot.public_inputs(),
        )

    if snapshot.annual_years < MIN_ANNUAL_YEARS:
        trace.append(
            f"Unclassified. {snapshot.annual_years} annual years are on the statement, "
            f"and the rules need {MIN_ANNUAL_YEARS}."
        )
        return finish(Category.unclassified, "low")

    model = statement_model(snapshot.industry)
    if model == "financial":
        flags.append("financial")
        trace.append(
            "Unclassified. Banks and insurers stay off the industrial growth ladder. "
            "A later score would use capital and bad loans, not these categories."
        )
        return finish(Category.unclassified, "medium")
    if model == "reit":
        flags.append("reit")
        trace.append(
            "Unclassified. REITs stay off the industrial statements until they have their own model."
        )
        return finish(Category.unclassified, "medium")
    if model == "holding":
        flags.append("holding")
        trace.append(
            "Unclassified. Holding companies stay off the industrial statements "
            "until they have their own model."
        )
        return finish(Category.unclassified, "medium")

    if _dividend_uncovered(snapshot):
        flags.append("dividend_uncovered")
        trace.append("The dividend is not covered by the latest earnings.")

    asset_strict, asset_weak = _asset_signals(snapshot)
    growth = snapshot.eps_cagr_3y
    disagree = sharp_disagreement(growth, snapshot.revenue_cagr_3y)
    if disagree:
        flags.append("earnings_revenue_diverge")
        trace.append("Earnings growth and revenue growth disagree. Confidence is lower.")

    if _is_turnaround(snapshot):
        trace.append("Latest earnings or operating income are negative, and revenue is still positive.")
        if is_cyclical_industry(snapshot.industry):
            flags.append("fallen_cyclical")
            trace.append("The industry is cyclical. The primary label is turnaround.")
        if asset_strict or asset_weak:
            flags.append("possible_asset_play")
        return finish(Category.turnaround, _drop("medium", disagree))

    if is_cyclical_industry(snapshot.industry):
        trace.append(f"Industry “{snapshot.industry}” is on the cyclical list.")
        confidence = "medium"
        if snapshot.earnings_cv is not None and snapshot.earnings_cv >= EARNINGS_CV_HIGH:
            confidence = "high"
            trace.append("Earnings have moved around enough to support the cyclical label.")
        if growth is not None and growth >= FAST_MIN:
            flags.append("looks_like_fast_grower")
            trace.append("Trailing growth looks like a fast grower. The label stays cyclical.")
        if asset_strict or asset_weak:
            flags.append("possible_asset_play")
        return finish(Category.cyclical, _drop(confidence, disagree))

    if asset_strict:
        trace.append(
            "Cheap against book or net cash, and growth is not the story. "
            "Hidden assets such as property, licenses, and stakes are not in these statements."
        )
        return finish(Category.asset_play, _drop("medium", disagree))

    if asset_weak:
        flags.append("possible_asset_play")
        trace.append(
            "The balance sheet looks cheap, but not enough to make asset play the label. "
            "Hidden assets are not in these statements."
        )

    if growth is None:
        trace.append("Unclassified. Three-year earnings growth could not be computed.")
        return finish(Category.unclassified, "low")

    zone, zone_confidence = _growth_zone(growth)
    if zone == "fast":
        if revenue_supports_fast_growth(growth, snapshot.revenue_cagr_3y):
            _apply_fast_flags(snapshot, flags, trace)
            return finish(Category.fast_grower, _size_confidence(snapshot, zone_confidence))
        trace.append("Earnings are growing at a fast-grower rate, but revenue does not confirm it.")
        return finish(Category.unclassified, "low")

    if zone in {"stalwart", "high_boundary"}:
        return _finish_stalwart_or_fall_through(
            snapshot, flags, trace, finish, zone_confidence, disagree
        )

    if zone == "low_boundary":
        if _large_enough_for_stalwart(snapshot):
            trace.append("Growth sits between a slow grower and a stalwart. Size makes this a stalwart.")
            return finish(Category.stalwart, _drop(_size_confidence(snapshot, "medium"), disagree))
        if _pays_dividend(snapshot):
            trace.append("Growth sits between a slow grower and a stalwart. The dividend keeps it a slow grower.")
            return finish(Category.slow_grower, _slow_confidence(snapshot, "medium", disagree))
        trace.append("Unclassified. Growth is between the slow-grower and stalwart bands.")
        return finish(Category.unclassified, "low")

    if _pays_dividend(snapshot):
        if growth < 0:
            trace.append("Earnings have shrunk over three years. Slow grower is a weak fit.")
            return finish(Category.slow_grower, "low")
        trace.append("Growth is around the economy, and the company pays a dividend.")
        return finish(Category.slow_grower, _slow_confidence(snapshot, zone_confidence, disagree))

    trace.append("Unclassified. No category rule fired.")
    return finish(Category.unclassified, "low")


def _growth_zone(growth: float) -> tuple[str, str]:
    if growth < SLOW_MAX:
        return "slow", "high"
    if growth <= STALWART_MIN:
        return "low_boundary", "medium"
    if growth < STALWART_MAX:
        return "stalwart", "high"
    if growth < FAST_MIN:
        return "high_boundary", "medium"
    if growth <= FAST_MIN:
        return "fast", "medium"
    return "fast", "high"


def _finish_stalwart_or_fall_through(
    snapshot: FeatureSnapshot,
    flags: list[str],
    trace: list[str],
    finish,
    confidence: str,
    disagree: bool,
) -> Classification:
    if snapshot.market_cap_eur is None:
        trace.append("Market cap in euros is missing, so the stalwart size floor was not applied.")
        return finish(Category.stalwart, _drop("low", disagree))
    if snapshot.market_cap_eur >= STALWART_MIN_MARKET_CAP_EUR:
        trace.append("Earnings growth and size match a stalwart.")
        return finish(Category.stalwart, _drop(confidence, disagree))
    flags.append("moderate_growth_small")
    trace.append(
        "Earnings growth is in the stalwart band, but the company is below the €5 billion floor."
    )
    return finish(Category.unclassified, "low")


def _apply_fast_flags(snapshot: FeatureSnapshot, flags: list[str], trace: list[str]) -> None:
    trace.append("Earnings and revenue are both growing at a fast-grower rate.")
    growth = snapshot.eps_cagr_3y or 0
    if growth > HOT_GROWTH:
        flags.append("hot_growth")
        trace.append("Growth is above 25%. He treated that pace as hard to sustain.")
    if snapshot.market_cap_eur is not None and snapshot.market_cap_eur >= NO_LONGER_SMALL_EUR:
        flags.append("no_longer_small")
        trace.append("Market cap is about €40 billion or more, so this is no longer the small fast grower he preferred.")
    elif snapshot.market_cap_eur is None:
        trace.append("Market cap in euros is missing, so the size flag was left off.")


def _size_confidence(snapshot: FeatureSnapshot, confidence: str) -> str:
    if snapshot.fx_missing or snapshot.market_cap_eur is None:
        return _drop(confidence, True)
    return confidence


def _slow_confidence(snapshot: FeatureSnapshot, confidence: str, disagree: bool) -> str:
    confidence = _drop(confidence, disagree)
    if _pays_dividend(snapshot) and (snapshot.dividend_yield or 0) >= GENEROUS_YIELD:
        return confidence
    return _drop(confidence, True)


def _large_enough_for_stalwart(snapshot: FeatureSnapshot) -> bool:
    if snapshot.market_cap_eur is None:
        return True
    return snapshot.market_cap_eur >= STALWART_MIN_MARKET_CAP_EUR


def _pays_dividend(snapshot: FeatureSnapshot) -> bool:
    return snapshot.dividend_yield is not None and snapshot.dividend_yield > 0


def _dividend_uncovered(snapshot: FeatureSnapshot) -> bool:
    if not _pays_dividend(snapshot):
        return False
    if snapshot.eps_latest is not None and snapshot.eps_latest <= 0:
        return True
    return snapshot.payout_ratio is not None and snapshot.payout_ratio > 1


def _is_turnaround(snapshot: FeatureSnapshot) -> bool:
    if snapshot.revenue_latest is None or snapshot.revenue_latest <= 0:
        return False
    earnings_broken = snapshot.eps_latest is not None and snapshot.eps_latest < 0
    operations_broken = (
        snapshot.operating_income_latest is not None and snapshot.operating_income_latest < 0
    )
    return earnings_broken or operations_broken


def _asset_signals(snapshot: FeatureSnapshot) -> tuple[bool, bool]:
    growth = snapshot.eps_cagr_3y
    growth_is_not_the_story = growth is None or growth < STALWART_MIN
    book = snapshot.price_to_book
    cash_ratio = snapshot.net_cash_to_market_cap
    if not growth_is_not_the_story or book is None or book >= 1:
        return False, False
    strict = book < 0.6 or (cash_ratio is not None and cash_ratio >= 0.25)
    if strict:
        return True, False
    weak = cash_ratio is not None and cash_ratio > 0
    return False, weak


def _drop(confidence: str, should_drop: bool) -> str:
    if not should_drop:
        return confidence
    index = CONFIDENCE_ORDER.index(confidence)
    return CONFIDENCE_ORDER[min(index + 1, len(CONFIDENCE_ORDER) - 1)]
