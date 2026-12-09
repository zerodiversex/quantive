"""Lynch classify, as ordered steps. The first step that returns a label wins."""

from dataclasses import dataclass

from quantive.categories import CATEGORY_LABELS, Category
from quantive.features import FeatureSnapshot
from quantive.rules import (
    EARNINGS_CV_HIGH,
    FAST_MIN,
    GENEROUS_YIELD,
    HOT_GROWTH,
    MIN_ANNUAL_YEARS,
    NO_LONGER_SMALL_EUR,
    STALWART_MIN_MARKET_CAP_EUR,
    category_growth,
    growth_rate_for_pegy,
    industry_class,
    peg_ratio,
    pegy_band,
    pegy_ratio,
    revenue_supports_fast_growth,
    sharp_disagreement,
    statement_model,
)


CONFIDENCE_ORDER = ("high", "medium", "low")
_MODEL_FLAGS = ("financial", "reit", "holding", "industry_unknown")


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


@dataclass
class _Work:
    snapshot: FeatureSnapshot
    flags: list[str]
    trace: list[str]
    peg: float | None
    pegy: float | None
    band: str | None
    growth: float | None
    pegy_growth: float | None

    def finish(self, category: Category, confidence: str) -> Classification:
        if "dividend_uncovered" in self.flags:
            confidence = _drop(confidence, True)
        for flag in _MODEL_FLAGS:
            if flag in self.flags:
                confidence = _drop(confidence, True)
        inputs = self.snapshot.public_inputs()
        inputs["growth_rate_used"] = self.pegy_growth
        inputs["industry_class"] = industry_class(self.snapshot.industry)
        return Classification(
            ticker=self.snapshot.ticker,
            name=self.snapshot.name,
            category=category,
            flags=self.flags,
            confidence=confidence,
            peg=self.peg,
            pegy=self.pegy,
            pegy_band=self.band,
            trace=self.trace,
            inputs=inputs,
        )


def classify(snapshot: FeatureSnapshot, steps: tuple[str, ...] | list[str] | None = None) -> Classification:
    """Run the card's steps in order. A step that returns a label stops the walk."""
    work = _prepare(snapshot)
    order = tuple(steps) if steps is not None else CLASSIFY_STEPS
    for name in order:
        fn = STEP_FNS.get(name)
        if fn is None:
            raise ValueError(f"{name} is not a classify step.")
        done = fn(work)
        if done is not None:
            return done
    work.trace.append("Unclassified. No growth rate and no asset-play signal.")
    return work.finish(Category.unclassified, "low")


def _prepare(snapshot: FeatureSnapshot) -> _Work:
    flags: list[str] = []
    trace: list[str] = []
    pegy_growth = growth_rate_for_pegy(
        snapshot.eps_cagr_3y,
        snapshot.revenue_cagr_3y,
        snapshot.eps_growth_latest,
    )
    growth = category_growth(snapshot.eps_cagr_3y, snapshot.eps_growth_latest)
    earnings_are_positive = snapshot.eps_latest is not None and snapshot.eps_latest > 0
    peg = peg_ratio(snapshot.trailing_pe, snapshot.eps_cagr_3y)
    pegy = pegy_ratio(snapshot.trailing_pe, pegy_growth, snapshot.dividend_yield) if earnings_are_positive else None
    band = pegy_band(pegy)
    earnings_unconfirmed = (
        snapshot.playbook != "bank"
        and snapshot.revenue_cagr_3y is None
        and growth is not None
        and growth >= FAST_MIN
    )
    if snapshot.playbook == "bank" or earnings_unconfirmed:
        band = None
    if snapshot.eps_cagr_3y is not None:
        trace.append(f"Trailing three-year earnings growth is {snapshot.eps_cagr_3y:.1%}.")
    if pegy_growth is not None and snapshot.eps_cagr_3y is not None and abs(pegy_growth - snapshot.eps_cagr_3y) > 1e-12:
        trace.append(
            f"PEGY uses {pegy_growth:.1%}, the lower of earnings growth, revenue growth, "
            "and a latest-year slowdown."
        )
    if pegy is not None and snapshot.playbook == "bank":
        trace.append(
            f"PEGY {pegy:.2f} is on the record. It is not the buy test for a bank."
        )
    elif pegy is not None and earnings_unconfirmed:
        trace.append(
            f"PEGY {pegy:.2f} is on the record. Revenue does not confirm the earnings growth, so it is not a buy band."
        )
    elif pegy is not None and band is not None:
        trace.append(
            f"PEGY {pegy:.2f} is {band}. "
            "That is P/E divided by the growth rate plus the dividend yield."
        )
    elif pegy_growth is not None and pegy_growth <= 0:
        trace.append("PEGY is blank because growth plus yield is not positive.")
    elif snapshot.eps_latest is not None and snapshot.eps_latest <= 0:
        trace.append("PEGY is blank because the latest earnings are not positive.")
    return _Work(
        snapshot=snapshot,
        flags=flags,
        trace=trace,
        peg=peg,
        pegy=pegy,
        band=band,
        growth=growth,
        pegy_growth=pegy_growth,
    )


def _history(work: _Work) -> Classification | None:
    snapshot = work.snapshot
    if snapshot.annual_years >= MIN_ANNUAL_YEARS:
        return None
    work.trace.append(
        f"Unclassified. {snapshot.annual_years} annual years are on the statement, "
        f"and the rules need {MIN_ANNUAL_YEARS}."
    )
    return work.finish(Category.unclassified, "low")


def _note_statement_model(work: _Work) -> Classification | None:
    """A bank, REIT, holding company, or unknown industry is a flag. It is not a blank label."""
    snapshot = work.snapshot
    playbook = snapshot.playbook or ""
    model = statement_model(snapshot.industry)
    if playbook == "bank" or (not playbook and model == "financial"):
        work.flags.append("financial")
        if playbook == "bank":
            work.trace.append(
                "Bank steps use earnings growth. Price to book is not an asset-play test. "
                "Capital and bad loans are read from the filing when a quote is accepted."
            )
        else:
            work.trace.append(
                "Industrial growth bands and PEGY are applied. "
                "Capital and bad loans are not in the snapshot."
            )
    elif playbook == "other_financial":
        work.flags.append("other_financial")
        work.trace.append(
            "Lynch growth bands are applied. "
            "Debt to equity is used only when it is one of the selected metrics."
        )
    elif not playbook and model == "reit":
        work.flags.append("reit")
        work.trace.append("Industrial growth bands and PEGY are applied to a REIT.")
    elif not playbook and model == "holding":
        work.flags.append("holding")
        work.trace.append("Industrial growth bands and PEGY are applied to a holding company.")
    elif not playbook and industry_class(snapshot.industry) == "unknown":
        work.flags.append("industry_unknown")
        work.trace.append("The industry is not on the map. Confidence is lower.")
    if _dividend_uncovered(snapshot):
        work.flags.append("dividend_uncovered")
        work.trace.append("The dividend is not covered by the latest earnings.")
    growth = work.growth if work.growth is not None else snapshot.eps_cagr_3y
    if sharp_disagreement(growth, snapshot.revenue_cagr_3y):
        work.flags.append("earnings_revenue_diverge")
        work.trace.append("Earnings growth and revenue growth disagree. Confidence is lower.")
    return None


def _turnaround(work: _Work) -> Classification | None:
    snapshot = work.snapshot
    if not _is_turnaround(snapshot):
        return None
    work.trace.append("Latest earnings or operating income are negative, and revenue is still positive.")
    if _end_market(snapshot) in {"cyclical", "mixed"}:
        work.flags.append("fallen_cyclical")
        work.trace.append("The end market is cyclical. The primary label is turnaround.")
    if _book_is_selected(work) and any(_asset_signals(work)):
        work.flags.append("possible_asset_play")
    return work.finish(Category.turnaround, _drop("medium", "earnings_revenue_diverge" in work.flags))


def _cyclical(work: _Work) -> Classification | None:
    snapshot = work.snapshot
    volatile = snapshot.earnings_cv is not None and snapshot.earnings_cv >= EARNINGS_CV_HIGH
    market = _end_market(snapshot)
    if market in {"cyclical", "mixed"}:
        if snapshot.end_market:
            work.trace.append(f"The end market is {market}.")
        else:
            work.trace.append(f"Industry “{snapshot.industry}” is on the cyclical list.")
        confidence = "high" if volatile and market == "cyclical" else "medium"
        if volatile and market == "cyclical":
            work.trace.append("Earnings have moved around enough to support the cyclical label.")
        _cyclical_flags(work)
        return work.finish(Category.cyclical, _drop(confidence, "earnings_revenue_diverge" in work.flags))
    if volatile and market == "unknown":
        work.trace.append("Earnings varied enough to label this cyclical. The industry is not on the map.")
        _cyclical_flags(work)
        return work.finish(Category.cyclical, _drop("medium", "earnings_revenue_diverge" in work.flags))
    if volatile and market == "stable":
        work.flags.append("volatile_earnings")
        work.trace.append("Earnings are volatile. The end market is stable, so the growth label stays.")
    return None


def _end_market(snapshot: FeatureSnapshot) -> str:
    if snapshot.end_market in {"cyclical", "stable", "mixed", "unknown"}:
        return snapshot.end_market
    kind = industry_class(snapshot.industry)
    if kind == "cyclical":
        return "cyclical"
    if kind == "unknown":
        return "unknown"
    return "stable"


def _note_leverage(work: _Work) -> Classification | None:
    ratio = work.snapshot.net_debt_to_ebitda
    if ratio is not None and ratio >= 3:
        work.flags.append("high_leverage")
        work.trace.append(f"Net debt is {ratio:.1f} times EBITDA.")
    return None


def _cyclical_flags(work: _Work) -> None:
    snapshot = work.snapshot
    if work.growth is not None and work.growth >= FAST_MIN:
        work.flags.append("looks_like_fast_grower")
        work.trace.append("Trailing growth looks like a fast grower. The label stays cyclical.")
    if _book_is_selected(work) and any(_asset_signals(work)):
        work.flags.append("possible_asset_play")


def _note_selected_metrics(work: _Work) -> Classification | None:
    """A selected leverage metric can flag the row. It does not choose the category."""
    selected = work.snapshot.selected_metrics
    if "net_debt_to_ebitda" not in selected:
        return None
    ratio = work.snapshot.net_debt_to_ebitda
    if ratio is not None and ratio >= 3:
        work.flags.append("high_leverage")
        work.trace.append(f"Net debt is {ratio:.1f} times EBITDA.")
    return None


def _book_is_selected(work: _Work) -> bool:
    if work.snapshot.playbook in {"bank", "other_financial"}:
        return False
    selected = work.snapshot.selected_metrics
    if not selected:
        return True
    return "price_to_book" in selected or "net_cash_to_market_cap" in selected


def _asset_play(work: _Work) -> Classification | None:
    if not _book_is_selected(work):
        return None
    strict, weak = _asset_signals(work)
    if strict:
        work.trace.append(
            "Cheap against book or net cash, and growth is not the story. "
            "Hidden assets such as property, licenses, and stakes are not in these statements."
        )
        return work.finish(Category.asset_play, _drop("medium", "earnings_revenue_diverge" in work.flags))
    if weak:
        work.flags.append("possible_asset_play")
        work.trace.append(
            "The balance sheet looks cheap, but not enough to make asset play the label. "
            "Hidden assets are not in these statements."
        )
    return None


def _fast_grower(work: _Work) -> Classification | None:
    if work.growth is None:
        return None
    zone, zone_confidence = _growth_zone(work.growth)
    if zone != "fast":
        return None
    snapshot = work.snapshot
    confirmed = revenue_supports_fast_growth(work.growth, snapshot.revenue_cagr_3y)
    if not confirmed:
        work.flags.append("unconfirmed_earnings")
        work.trace.append(
            "Earnings grew at a fast-grower rate. Revenue does not confirm it, so this is not labeled a fast grower."
        )
        _apply_fast_flags(work, confirmed=False)
        return None
    _apply_fast_flags(work)
    return work.finish(Category.fast_grower, _size_confidence(snapshot, zone_confidence))


def _stalwart(work: _Work) -> Classification | None:
    if work.growth is None:
        return None
    zone, zone_confidence = _growth_zone(work.growth)
    if zone not in {"stalwart", "high_boundary"}:
        return None
    return _finish_stalwart(work, zone_confidence)


def _slow_grower(work: _Work) -> Classification | None:
    if work.growth is None:
        return None
    zone, zone_confidence = _growth_zone(work.growth)
    snapshot = work.snapshot
    disagree = "earnings_revenue_diverge" in work.flags
    if zone == "low_boundary":
        if _large_enough_for_stalwart(snapshot):
            work.trace.append("Growth sits between a slow grower and a stalwart. Size makes this a stalwart.")
            return work.finish(Category.stalwart, _drop(_size_confidence(snapshot, "medium"), disagree))
        work.trace.append("Growth sits between a slow grower and a stalwart. The nearer label is slow grower.")
        return work.finish(Category.slow_grower, _slow_confidence(snapshot, "medium", disagree))
    if zone != "slow":
        return None
    if work.growth < 0:
        work.trace.append("Earnings have shrunk. Slow grower is a weak fit.")
        return work.finish(Category.slow_grower, "low")
    if _pays_dividend(snapshot):
        work.trace.append("Growth is around the economy, and the company pays a dividend.")
    else:
        work.trace.append("Growth is around the economy. There is no dividend, so confidence is lower.")
    return work.finish(Category.slow_grower, _slow_confidence(snapshot, zone_confidence, disagree))


def _write_the_label(work: _Work) -> Classification:
    if "unconfirmed_earnings" in work.flags:
        work.trace.append(
            "Unclassified. The earnings jump was not confirmed by revenue, "
            "so it is not a fast grower, a stalwart, or a slow grower."
        )
        return work.finish(Category.unclassified, "low")
    work.trace.append("Unclassified. No growth rate and no asset-play signal.")
    return work.finish(Category.unclassified, "low")


STEP_FNS = {
    "history_length": _history,
    "note_statement_model": _note_statement_model,
    "note_selected_metrics": _note_selected_metrics,
    "turnaround": _turnaround,
    "cyclical": _cyclical,
    "asset_play": _asset_play,
    "fast_grower": _fast_grower,
    "stalwart": _stalwart,
    "slow_grower": _slow_grower,
    "note_leverage": _note_leverage,
    "write_the_label": _write_the_label,
}

CLASSIFY_STEPS = (
    "history_length",
    "note_statement_model",
    "note_selected_metrics",
    "turnaround",
    "cyclical",
    "asset_play",
    "fast_grower",
    "stalwart",
    "slow_grower",
    "write_the_label",
)

BANK_STEPS = (
    "history_length",
    "note_statement_model",
    "turnaround",
    "fast_grower",
    "stalwart",
    "slow_grower",
    "write_the_label",
)

PAYMENTS_STEPS = (
    "history_length",
    "note_statement_model",
    "note_leverage",
    "turnaround",
    "fast_grower",
    "stalwart",
    "slow_grower",
    "write_the_label",
)


def bank_classify(snapshot: FeatureSnapshot, steps: tuple[str, ...] | list[str] | None = None) -> Classification:
    snapshot.playbook = snapshot.playbook or "bank"
    return classify(snapshot, steps=steps or BANK_STEPS)


def payments_classify(snapshot: FeatureSnapshot, steps: tuple[str, ...] | list[str] | None = None) -> Classification:
    snapshot.playbook = snapshot.playbook or "payments"
    return classify(snapshot, steps=steps or PAYMENTS_STEPS)


def _growth_zone(growth: float) -> tuple[str, str]:
    from quantive.rules import FAST_MIN, SLOW_MAX, STALWART_MAX, STALWART_MIN

    if growth < SLOW_MAX:
        return "slow", "high"
    if growth <= STALWART_MIN:
        return "low_boundary", "medium"
    if growth < STALWART_MAX:
        return "stalwart", "high"
    if growth < FAST_MIN:
        return "high_boundary", "medium"
    return "fast", "high"


def _finish_stalwart(work: _Work, confidence: str) -> Classification:
    snapshot = work.snapshot
    disagree = "earnings_revenue_diverge" in work.flags
    if snapshot.market_cap_eur is None:
        work.trace.append("Market cap in euros is missing, so the stalwart size floor was not applied.")
        return work.finish(Category.stalwart, _drop("low", disagree))
    if snapshot.market_cap_eur >= STALWART_MIN_MARKET_CAP_EUR:
        work.trace.append("Earnings growth and size match a stalwart.")
        return work.finish(Category.stalwart, _drop(confidence, disagree))
    work.flags.append("moderate_growth_small")
    work.trace.append(
        "Earnings growth is in the stalwart band, but the company is below the €5 billion floor."
    )
    return work.finish(Category.stalwart, "low")


def _apply_fast_flags(work: _Work, confirmed: bool = True) -> None:
    snapshot = work.snapshot
    if confirmed:
        work.trace.append("Earnings and revenue are both growing at a fast-grower rate.")
    growth = work.growth or 0
    if growth > HOT_GROWTH:
        work.flags.append("hot_growth")
        work.trace.append("Growth is above 25%. He treated that pace as hard to sustain.")
    if snapshot.market_cap_eur is not None and snapshot.market_cap_eur >= NO_LONGER_SMALL_EUR:
        work.flags.append("no_longer_small")
        work.trace.append("Market cap is about €40 billion or more, so this is no longer the small fast grower he preferred.")
    elif snapshot.market_cap_eur is None:
        work.trace.append("Market cap in euros is missing, so the size flag was left off.")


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


def _asset_signals(work: _Work) -> tuple[bool, bool]:
    from quantive.rules import STALWART_MIN

    snapshot = work.snapshot
    growth = work.growth if work.growth is not None else snapshot.eps_cagr_3y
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
