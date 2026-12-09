"""A run uses one strategy. The others stay registered and are not scored."""

from datetime import date

import pytest

from quantive.canslim import canslim_classify, canslim_valuation
from quantive.data.statements import RawFinancials
from quantive.features import FeatureSnapshot
from quantive.filings import FilingText
from quantive.minervini import minervini_classify
from quantive.mandate import allowed_actions
from quantive.models import ClassificationRow, CompanyScores, RecordState, ScorePart
from quantive.pipeline import run_classification
from quantive.story import Story


def _ready(category: str, score: float | None, style: str) -> ClassificationRow:
    part = ScorePart(score=score, formula="test", evidence=["test"], source="test")
    blank = ScorePart(score=None, formula="test", evidence=["test"], source="none")
    return ClassificationRow(
        ticker="X.PA",
        category=category,
        active_style=style,
        state=RecordState.valued,
        scores=CompanyScores(quality=blank, financials=blank, valuation=part, scenarios=None),
    )


def test_a_complete_canslim_record_is_a_setup_and_a_slow_grower_is_not():
    ready = FeatureSnapshot(
        ticker="FAST.PA",
        quarterly_eps_growth=0.4,
        eps_cagr_3y=0.3,
        eps_latest=2,
        near_high=True,
        share_change=0,
        relative_strength=90,
        held_percent_institutions=0.4,
        market_uptrend=True,
    )
    label = canslim_classify(ready)
    assert label.category == "setup"
    assert label.as_dict()["pegy"] is None
    scored = canslim_valuation(ClassificationRow(ticker="FAST.PA", inputs=ready.public_inputs()))
    assert scored.valuation.score is not None
    assert scored.valuation.formula.startswith("CANSLIM:")

    slow = FeatureSnapshot(ticker="SLOW.PA", eps_cagr_3y=0.12, eps_latest=2)
    assert canslim_classify(slow).category == "no_setup"


def test_minervini_needs_the_trend_template_and_can_pass_when_it_is_present():
    bare = FeatureSnapshot(ticker="BARE.PA", eps_cagr_3y=0.2, eps_growth_latest=0.4)
    missing = minervini_classify(bare)
    assert missing.category == "incomplete"
    assert any(line.startswith("Gap.") for line in missing.trace)

    ready = FeatureSnapshot(
        ticker="TREND.PA",
        eps_cagr_3y=0.2,
        eps_growth_latest=0.4,
        price_above_ma50=True,
        price_above_ma150=True,
        price_above_ma200=True,
        ma150_above_ma200=True,
        ma200_rising=True,
        above_low_30=True,
        within_25_of_high=True,
        relative_strength=80,
        volatility_contraction=True,
    )
    assert minervini_classify(ready).category == "setup"


def test_a_confirmed_setup_can_be_initiated_and_a_lynch_gap_cannot_use_that_gate():
    setup = _ready("setup", 8, "canslim")
    assert "initiate" in allowed_actions(setup)
    incomplete = _ready("incomplete", None, "minervini")
    assert "initiate" not in allowed_actions(incomplete)
    lynch = _ready("stalwart", 8, "lynch")
    lynch.pegy = None
    assert "initiate" not in allowed_actions(lynch)


def test_the_default_run_uses_only_lynch(tmp_path):
    run = _run(tmp_path, "lynch")
    row = run.rows[0]
    assert row.active_style == "lynch"
    assert row.category == "stalwart"
    assert [item.style for item in row.styles] == ["lynch"]
    assert row.styles[0].verdict == "stalwart"


def test_canslim_can_be_the_only_strategy_and_does_not_use_pegy(tmp_path):
    run = _run(tmp_path, "canslim")
    row = run.rows[0]
    assert row.active_style == "canslim"
    assert row.category == "no_setup"
    assert row.pegy is None
    assert row.scores.valuation.formula.startswith("CANSLIM:")
    assert "initiate" not in row.fund.allowed
    assert [item.style for item in row.styles] == ["canslim"]


def test_an_unknown_style_is_rejected(tmp_path):
    with pytest.raises(ValueError, match="Unknown style"):
        run_classification(["OR.PA"], None, None, tmp_path, style="buffett")


def _run(tmp_path, style: str):
    financials = RawFinancials(
        ticker="OR.PA",
        name="L'Oreal",
        industry="Household & Personal Products",
        sector="Consumer Defensive",
        currency="EUR",
        market_cap=20_000_000_000,
        dividend_yield=0.02,
        trailing_pe=20,
        price_to_book=4,
        diluted_eps=[2.2, 2.0, 1.8, 1.6],
        total_revenue=[120, 110, 100, 90],
        operating_income=[20, 18, 16, 14],
        net_income=[12, 11, 10, 9],
        cash=10,
        total_debt=4,
        equity=40,
        business_summary="L'Oreal sells cosmetics.",
    )

    class Provider:
        def snapshot(self, ticker: str, as_of: date | None = None) -> RawFinancials:
            return financials

    class Fx:
        def eur_per_unit(self, currency: str | None, day: date | None = None) -> float:
            return 1

    return run_classification(
        ["OR.PA"],
        Provider(),
        Fx(),
        tmp_path,
        narrator=lambda row: Story(status="skipped", note="No classification to explain.", draft="fallback"),
        reader=lambda row: FilingText(text="The company sells cosmetics.", period_end="2024-12-31", entity="OR"),
        examiner=lambda prompt: {"observations": []},
        news=lambda ticker: [],
        style=style,
    )
