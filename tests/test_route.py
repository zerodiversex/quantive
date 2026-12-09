from datetime import date

from quantive.assemble import build_features
from quantive.backtest import run_backtest
from quantive.data.parse import statements_from_frames
from quantive.data.statements import RawFinancials
from quantive.events import apply_event
from quantive.filings import FilingText
from quantive.models import ClassificationRow, Story
from quantive.report import TITLES, write_report
from quantive.research import attach_filing
from quantive.review import review_row
from quantive.score import score_row
from quantive.screen import rank_rows

import pandas as pd


def test_five_year_growth_sits_beside_the_three_year_label():
    series = [1.61051, 1.4641, 1.331, 1.21, 1.1, 1.0]
    raw = RawFinancials(
        ticker="ALESE.PA",
        currency="EUR",
        market_cap=100,
        diluted_eps=series,
        total_revenue=series,
        operating_income=[20, 18, 16, 14, 12, 10],
        pretax_income=[20],
        tax_provision=[4],
        cash=10,
        total_debt=20,
        equity=80,
        free_cash_flow=[8],
        ebitda=[20],
        shares=[10, 8],
        debt_history=[22, 20],
        lease_liabilities=40,
        project_finance_debt=50,
        minority_interest=3,
    )
    snapshot = build_features(raw, 1)
    assert snapshot.eps_cagr_3y == snapshot.revenue_cagr_3y
    assert abs(snapshot.eps_cagr_3y - 0.10) < 0.01
    assert abs(snapshot.eps_cagr_5y - 0.10) < 0.01
    assert snapshot.net_debt == 50
    assert snapshot.fcf_to_ebitda == 0.4
    assert snapshot.shares == 10
    assert snapshot.share_change == 0.25
    assert abs(snapshot.roic - (20 * 0.8) / 130) < 1e-9
    assert "included in total debt" in snapshot.debt_note
    assert "Project-finance debt is 50" in snapshot.debt_note
    assert snapshot.total_debt == 60
    assert snapshot.roic_note is None
    assert snapshot.industry_class == "unknown"


def test_parser_keeps_cash_flow_shares_and_leaves_leases_beside_debt():
    columns = [pd.Timestamp("2024-12-31"), pd.Timestamp("2023-12-31")]
    income = pd.DataFrame(
        [[20.0, 16.0], [20.0, 16.0], [4.0, 3.0]],
        index=["Operating Income", "Pretax Income", "Tax Provision"],
        columns=columns,
    )
    balance = pd.DataFrame(
        [[10.0, 8.0], [30.0, 20.0], [80.0, 70.0], [40.0, 40.0], [5.0, 5.0]],
        index=[
            "Cash And Cash Equivalents",
            "Total Debt",
            "Stockholders Equity",
            "Capital Lease Obligations",
            "Minority Interest",
        ],
        columns=columns,
    )
    cashflow = pd.DataFrame(
        [[12.0, 9.0], [-4.0, -3.0]],
        index=["Operating Cash Flow", "Capital Expenditure"],
        columns=columns,
    )
    raw = statements_from_frames(
        "ALESE.PA",
        {"currency": "EUR", "isin": "FR0000000001"},
        income,
        balance,
        cashflow,
    )
    assert raw.free_cash_flow == [8.0, 6.0]
    assert raw.ebitda == []
    assert raw.debt_history == [30.0, 20.0]
    assert raw.lease_liabilities == 40
    assert raw.minority_interest == 5
    assert raw.isin == "FR0000000001"
    assert raw.total_debt == 30


def test_review_flags_weak_cash_and_does_not_relabel():
    row = ClassificationRow(
        ticker="ALESE.PA",
        category="fast_grower",
        category_label="Fast grower",
        confidence="high",
        inputs={"eps_cagr_3y": 0.25, "fcf_to_ebitda": 0.2, "debt_history": [30, 20]},
        scores=score_row(
            ClassificationRow(
                ticker="ALESE.PA",
                category="fast_grower",
                inputs={"eps_cagr_3y": 0.25, "fcf_to_ebitda": 0.2},
            )
        ),
        story=Story(status="written", headline="The shares look cheap.", story="Growth continues."),
        pegy_band="poor",
        research_confidence="high",
    )
    review_row(row, bear=lambda checks: checks + " and the category should be a turnaround. 99")
    assert row.category == "fast_grower"
    assert row.confidence == "medium"
    assert row.research_confidence == "medium"
    assert row.review.status == "flagged"
    assert any("free cash flow" in line for line in row.review.checks)
    assert any("Total debt" in line for line in row.review.checks)
    assert "99" not in row.review.bear_note
    assert "turnaround" not in row.review.bear_note.casefold()


def test_half_year_and_presentation_quotes_stay_on_the_record():
    row = ClassificationRow(
        ticker="PAINT.PA",
        name="Paint SA",
        category="stalwart",
        category_label="Stalwart",
        confidence="high",
        inputs={"eps_cagr_3y": 0.11},
    )
    row.scores = score_row(row)

    class Reader:
        def __call__(self, item):
            return FilingText(text="The company sells only paint.", period_end="2024-12-31", entity="Paint SA")

        def half_year(self, item):
            return FilingText(
                text="The interim order book is thirty million euros.",
                period_end="2024-06-30",
                entity="Paint SA",
            )

        def presentation(self, item):
            return FilingText(
                text="Management states a 2027 revenue target of growth.",
                period_end="2024-12-31",
                entity="Paint SA",
            )

    def examiner(prompt):
        if "only paint" in prompt:
            return {"observations": [{"kind": "single_business", "quote": "sells only paint"}]}
        if "interim order book" in prompt:
            return {
                "observations": [
                    {"kind": "customer_concentration", "quote": "interim order book is thirty"},
                    {"kind": "single_business", "quote": "not in this report at all"},
                ]
            }
        return {
            "observations": [
                {"kind": "management_target", "quote": "2027 revenue target of growth"},
            ]
        }

    attach_filing(row, Reader(), examiner=examiner)
    assert row.category == "stalwart"
    assert row.scores.quality.score == 6
    sources = {item.source for item in row.research.quotes}
    assert sources == {"esef annual report", "esef half-year report", "investor presentation"}
    assert row.growth.guidance == "2027 revenue target of growth"
    assert row.business.sells == "sells only paint"
    assert "Not compared" in row.growth.execution


def test_prices_follow_the_formula_and_do_not_change_the_score():
    scored = score_row(
        ClassificationRow(
            ticker="FAST.PA",
            category="fast_grower",
            peg=0.4,
            pegy=0.4,
            inputs={"eps_latest": 2, "eps_cagr_3y": 0.2, "dividend_yield": 0.0},
        )
    )
    assert scored.valuation.score == 8
    assert scored.scenarios.bear == 20
    assert scored.scenarios.base == round(2 * (2 / 3) * 20, 4)
    assert scored.scenarios.bull == 40
    assert scored.formula_version == "2026.12"
    blank = score_row(ClassificationRow(ticker="FAST.PA", category="fast_grower", peg=0.4, pegy=0.4))
    assert blank.scenarios is None
    assert blank.valuation.score == 8


def test_a_capital_increase_rescores_without_a_new_label(tmp_path):
    row = ClassificationRow(
        ticker="OR.PA",
        name="L'Oreal",
        category="stalwart",
        category_label="Stalwart",
        confidence="high",
        inputs={
            "operating_margin": 0.2,
            "debt_to_equity": 0.4,
            "net_cash_to_market_cap": 0.1,
            "eps_cagr_3y": 0.12,
        },
    )
    row.scores = score_row(row)
    row.scores.quality.score = 6
    row.scores.quality.source = "esef filing"
    updated, deferred = apply_event(row, "capital_increase")
    assert updated.category == "stalwart"
    assert deferred == []
    assert updated.scores.quality.score == 6
    assert updated.scores.quality.source == "esef filing"
    assert updated.report is not None
    assert [section.title for section in updated.report.sections] == list(TITLES)
    assert "remains Stalwart" in updated.report.sections[-1].body


def test_backtest_refuses_current_statements_and_compares_a_point_in_time_provider(tmp_path):
    row = ClassificationRow(ticker="OR.PA", category="stalwart", category_label="Stalwart")

    class Current:
        def snapshot(self, ticker, as_of=None):
            raise AssertionError("past date")

    reason = run_backtest(Current(), None, [row], tmp_path)
    assert "point-in-time" in reason
    saved = (tmp_path / "backtest.json").read_text(encoding="utf-8")
    assert "refused" in saved

    class Past:
        point_in_time = True

        def snapshot(self, ticker, as_of=None):
            assert as_of == date(2019, 1, 1)
            return RawFinancials(
                ticker=ticker,
                currency="EUR",
                market_cap=20_000_000_000,
                industry="Household & Personal Products",
                diluted_eps=[1.3, 1.2, 1.1, 1.0],
                total_revenue=[130, 120, 110, 100],
                operating_income=[12, 11, 10, 9],
            )

    class Fx:
        def eur_per_unit(self, currency, day=None):
            return 1

    compared = run_backtest(Past(), Fx(), [row], tmp_path)
    assert "does not measure returns" in compared


def test_screen_sorts_saved_scores_without_rescoring():
    dear = ClassificationRow(
        ticker="B.PA",
        category="stalwart",
        scores=score_row(ClassificationRow(ticker="B.PA", category="slow_grower", inputs={"trailing_pe": 28, "dividend_yield": 0.01})),
    )
    cheap = ClassificationRow(
        ticker="A.PA",
        category="slow_grower",
        scores=score_row(ClassificationRow(ticker="A.PA", category="slow_grower", inputs={"trailing_pe": 12, "dividend_yield": 0.04})),
    )
    ranked = rank_rows([dear, cheap, ClassificationRow(ticker="C.PA", error="missing")])
    assert [line.ticker for line in ranked] == ["A.PA", "B.PA"]
    assert ranked[0].rank == 1
    assert cheap.scores.valuation.score == 9
