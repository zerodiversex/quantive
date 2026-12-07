"""Schema-bound specialist and committee drafts. A rejected draft leaves the Python text."""

from datetime import date

from quantive.committee import committee_prompt, decide_row
from quantive.data.statements import RawFinancials
from quantive.filings import FilingText
from quantive.models import (
    BusinessRead,
    Claim,
    ClassificationRow,
    EvidenceQuote,
    FilingResearch,
    ForensicRead,
    GrowthRead,
    RecordState,
    Story,
)
from quantive.pipeline import run_classification
from quantive.score import score_row
from quantive.specialists import apply_specialists, business_prompt, growth_prompt


def _row() -> ClassificationRow:
    quote = "Revenue increased by 32%."
    return ClassificationRow(
        ticker="OR.PA",
        name="Example",
        category="fast_grower",
        category_label="Fast grower",
        state=RecordState.normalized,
        inputs={"eps_cagr_3y": 0.32, "revenue_cagr_3y": 0.10},
        claims=[
            Claim(
                claim_id="claim_001",
                statement=quote,
                source_id="filing",
                source_type="annual",
                quote=quote,
                verified=True,
            )
        ],
        research=FilingResearch(
            status="read",
            note="read",
            quotes=[EvidenceQuote(kind="single_business", quote=quote, source="filing")],
        ),
    )


def _draft(kind: str, sells: str = "Revenue increased by 32%.", claim_ids: list[str] | None = None) -> dict:
    if kind == "business":
        return {
            "status": "written",
            "sells": sells,
            "customers": "Not in the accepted claims.",
            "moat": "Not in the accepted claims.",
            "risks": [],
            "claim_ids": ["claim_001"] if claim_ids is None else claim_ids,
        }
    if kind == "forensic":
        return {
            "status": "written",
            "earnings_quality": "Earnings quality uses the stored ratios.",
            "flags": [],
            "claim_ids": ["claim_001"],
            "metric_keys": ["eps_cagr_3y"],
        }
    return {
        "status": "written",
        "historical": "Revenue increased by 32%.",
        "guidance": "No management target was accepted from the filing.",
        "execution": "Not compared.",
        "claim_ids": ["claim_001"],
    }


def test_a_draft_that_cites_a_claim_and_a_stored_ratio_is_kept():
    row = _row()

    def complete(kind, prompt):
        return _draft(kind)

    apply_specialists(row, complete=complete)
    assert row.business is not None and row.business.source == "model"
    assert row.business.claim_ids == ["claim_001"]
    assert "32" in row.business.sells
    assert row.forensic is not None and row.forensic.source == "model"
    assert row.growth is not None and row.growth.source == "model"


def test_a_draft_with_an_invented_figure_claim_or_category_is_dropped():
    invented = _row()
    apply_specialists(invented, complete=lambda kind, prompt: _draft(kind, sells="Revenue increased by 99%."))
    assert invented.business is not None
    assert invented.business.source == "record"
    assert invented.business.sells == "Revenue increased by 32%."
    assert "99" not in invented.business.sells

    unknown = _row()
    apply_specialists(unknown, complete=lambda kind, prompt: _draft(kind, claim_ids=["claim_999"]))
    assert unknown.business is not None
    assert unknown.business.source == "record"
    assert unknown.business.claim_ids == ["claim_001"]

    other = _row()
    apply_specialists(
        other,
        complete=lambda kind, prompt: _draft(kind, sells="The category is a slow grower."),
    )
    assert other.business is not None
    assert other.business.source == "record"
    assert "slow grower" not in other.business.sells.casefold()


def test_a_failed_call_keeps_the_python_section_and_one_rewrite_can_be_kept():
    failed = _row()
    apply_specialists(failed, complete=lambda kind, prompt: (_ for _ in ()).throw(RuntimeError("down")))
    assert failed.business is not None and failed.business.source == "record"

    calls = []

    def complete(kind, prompt):
        if kind == "business":
            calls.append(prompt)
            if len(calls) == 1:
                return _draft(kind, sells="Revenue increased by 99%.")
        return _draft(kind)

    kept = _row()
    apply_specialists(kept, complete=complete)
    assert len(calls) == 2
    assert "Rewrite." in calls[1]
    assert kept.business is not None and kept.business.source == "model"
    assert "99" not in kept.business.sells


def test_specialist_prompts_do_not_include_another_section():
    row = _row()
    row.business = BusinessRead(
        status="written",
        sells="UNIQUE_BUSINESS",
        customers="customers",
        moat="moat",
    )
    row.growth = GrowthRead(
        status="written",
        historical="UNIQUE_GROWTH",
        guidance="guidance",
        execution="execution",
    )
    row.forensic = ForensicRead(status="written", earnings_quality="UNIQUE_FORENSIC")
    business = business_prompt(row)
    growth = growth_prompt(row)
    assert business.startswith("Business section.")
    assert growth.startswith("Growth section.")
    assert "UNIQUE_GROWTH" not in business
    assert "UNIQUE_FORENSIC" not in business
    assert "UNIQUE_BUSINESS" not in growth
    assert "Growth section." not in business
    assert "Business section." not in growth


def test_an_action_outside_the_mandate_is_dropped_and_a_stored_pegy_may_be_cited():
    blocked = ClassificationRow(
        ticker="FAST.PA",
        category="fast_grower",
        category_label="Fast grower",
        pegy=None,
        pegy_band=None,
        state=RecordState.valued,
        research_confidence="high",
        scores=score_row(ClassificationRow(ticker="FAST.PA", category="fast_grower", pegy=2)),
    )
    calls = []

    def complete(prompt):
        calls.append(prompt)
        return {
            "action": "initiate",
            "thesis": "Start the position.",
            "kill_criteria": ["quality_drop"],
            "conviction": "high",
        }

    decision = decide_row(blocked, complete=complete)
    assert len(calls) == 2
    assert "Rewrite." in calls[1]
    assert decision.action == "watch"
    assert decision.source == "record"
    assert "not the action" in decision.thesis
    assert "initiate" not in decision.allowed

    cited = ClassificationRow(
        ticker="FAST.PA",
        category="fast_grower",
        category_label="Fast grower",
        pegy=0.4,
        pegy_band="attractive",
        state=RecordState.valued,
        research_confidence="high",
        weight=0.0377,
        scores=score_row(ClassificationRow(ticker="FAST.PA", category="fast_grower", pegy=0.4)),
    )
    prompt = committee_prompt(cited)
    assert "0.0377" not in prompt
    assert "weight" not in prompt
    kept = decide_row(
        cited,
        complete=lambda prompt: {
            "action": "watch",
            "thesis": "PEGY is 0.4.",
            "kill_criteria": ["quality_drop"],
            "conviction": "medium",
        },
    )
    assert kept.action == "watch"
    assert kept.source == "model"
    assert kept.thesis == "PEGY is 0.4."

    invented = decide_row(
        cited,
        complete=lambda prompt: {
            "action": "watch",
            "thesis": "PEGY is 99.",
            "kill_criteria": ["quality_drop"],
            "conviction": "medium",
        },
    )
    assert invented.source == "record"
    assert "99" not in invented.thesis


def _growing(rate: float = 0.12) -> list[float]:
    start = 1.0
    values = [start]
    for _ in range(3):
        values.append(values[-1] * (1 + rate))
    values.reverse()
    return values


def test_a_run_with_no_completer_publishes_the_python_sections(tmp_path, monkeypatch):
    monkeypatch.setattr("quantive.specialists.read_api_key", lambda: None)
    monkeypatch.setattr("quantive.committee.read_api_key", lambda: None)
    financials = RawFinancials(
        ticker="OR.PA",
        name="OR.PA",
        industry="Household & Personal Products",
        sector="Consumer Defensive",
        currency="EUR",
        market_cap=20_000_000_000,
        dividend_yield=0.03,
        trailing_pe=10,
        price_to_book=4,
        diluted_eps=_growing(0.12),
        total_revenue=[value * 100 for value in _growing(0.10)],
        operating_income=[12, 11, 10, 9],
        net_income=[8, 7, 6, 5],
        cash=10,
        total_debt=4,
        equity=80,
    )

    class Provider:
        def snapshot(self, ticker: str, as_of: date | None = None) -> RawFinancials:
            return financials

    class Fx:
        def eur_per_unit(self, currency: str | None, day: date | None = None) -> float:
            return 1

    run = run_classification(
        ["OR.PA"],
        Provider(),
        Fx(),
        tmp_path,
        narrator=lambda row: Story(status="skipped", note="No classification to explain."),
        reader=lambda row: FilingText(
            text="The company sells only cosmetics.",
            period_end="2024-12-31",
            entity="OR",
        ),
        examiner=lambda prompt: {"observations": [{"kind": "single_business", "quote": "sells only cosmetics"}]},
        news=lambda ticker: [],
    )
    row = run.rows[0]
    assert row.business is not None and row.business.source == "record"
    assert row.business.sells == "sells only cosmetics"
    assert row.forensic is not None and row.forensic.source == "record"
    assert row.growth is not None and row.growth.source == "record"
    assert row.fund is not None and row.fund.source == "record"
    assert row.fund.action in row.fund.allowed
    assert "not the action" in row.fund.thesis
