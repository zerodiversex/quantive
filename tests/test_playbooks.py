"""Frozen statements for the names a fund analyst would not file as one industrial."""

import json
from datetime import date

from quantive.filings import FilingText
from quantive.models import ClassificationRow, IndustryDecision, RecordState
from quantive.pipeline import run_classification
from quantive.research import attach_filing
from quantive.data.statements import RawFinancials
from quantive.story import Story


def _growing(rate: float) -> list[float]:
    start = 1.0
    values = [start]
    for _ in range(3):
        values.append(values[-1] * (1 + rate))
    values.reverse()
    return values


def _base(ticker: str, industry: str, summary: str, **extra) -> RawFinancials:
    values = dict(
        ticker=ticker,
        name=ticker,
        industry=industry,
        sector="Industrials",
        currency="EUR",
        market_cap=20_000_000_000,
        dividend_yield=0.03,
        trailing_pe=12,
        price_to_book=2.5,
        diluted_eps=_growing(0.11),
        total_revenue=[value * 100 for value in _growing(0.09)],
        operating_income=[12, 11, 10, 9],
        net_income=[8, 7, 6, 5],
        cash=10,
        total_debt=4,
        equity=80,
        pretax_income=[16, 14, 12, 11],
        tax_provision=[4, 3.5, 3, 2.5],
        business_summary=summary,
    )
    values.update(extra)
    return RawFinancials(**values)


def _provider(names: dict[str, RawFinancials]):
    class Fake:
        def snapshot(self, ticker: str, as_of: date | None = None) -> RawFinancials:
            return names[ticker]

    class Fx:
        def eur_per_unit(self, currency: str | None, day: date | None = None) -> float:
            return 1

    return Fake(), Fx()


def _agent(prompt: str) -> dict:
    packet = json.loads(prompt)
    ticker = packet["ticker"]
    summary = packet["business_summary"]
    if ticker == "SU.PA":
        return {
            "playbook": "operating",
            "industry": "Electrical equipment",
            "sub_industry": "Electrical equipment",
            "end_market": "stable",
            "basis": "electrification of buildings",
            "metrics": ["roic", "operating_margin", "fcf_to_ebitda", "eps_cagr_3y", "dividend_yield"],
        }
    if ticker == "STLAP.PA":
        return {
            "playbook": "operating",
            "industry": "Auto manufacturing",
            "sub_industry": "Auto manufacturing",
            "end_market": "cyclical",
            "basis": "designs and sells automobiles",
            "metrics": ["operating_margin", "inventory_days", "eps_cagr_3y", "earnings_cv"],
        }
    if ticker == "BNP.PA":
        return {
            "playbook": "bank",
            "industry": "Banks",
            "sub_industry": "retail and corporate banking",
            "end_market": "stable",
            "basis": "collects deposits and lends",
            "metrics": ["cet1", "tangible_equity", "bad_loan_ratio", "dividend_yield"],
        }
    if ticker == "GLE.PA":
        return {
            "playbook": "bank",
            "industry": "Banks",
            "sub_industry": "retail and investment banking",
            "end_market": "stable",
            "basis": "retail bank and markets",
            "metrics": ["cet1", "tangible_equity", "dividend_yield"],
        }
    if ticker == "WLN.PA":
        return {
            "playbook": "operating",
            "industry": "Merchant acquiring",
            "sub_industry": "merchant acquiring",
            "end_market": "stable",
            "basis": "merchant acquiring services",
            "metrics": ["fcf_to_ebitda", "net_debt_to_ebitda", "take_rate", "eps_cagr_3y"],
        }
    raise AssertionError(summary)


def _names() -> dict[str, RawFinancials]:
    return {
        "SU.PA": _base(
            "SU.PA",
            "Specialty Industrial Machinery",
            "Schneider sells equipment for the electrification of buildings and industry.",
        ),
        "STLAP.PA": _base(
            "STLAP.PA",
            "Auto Manufacturers",
            "Stellantis designs and sells automobiles.",
            diluted_eps=[3, -1, 2, 4],
            total_revenue=[100, 90, 80, 70],
            operating_income=[8, -2, 6, 10],
            inventory=20,
            trailing_pe=8,
        ),
        "BNP.PA": _base(
            "BNP.PA",
            "Banks - Diversified",
            "BNP collects deposits and lends to companies and households.",
            price_to_book=0.45,
            tangible_equity=50,
            equity=80,
            net_income=[4, 3, 3, 2],
        ),
        "GLE.PA": _base(
            "GLE.PA",
            "Banks - Regional",
            "Societe Generale is a retail bank and markets franchise.",
            diluted_eps=_growing(0.03),
            total_revenue=[value * 100 for value in _growing(0.02)],
            price_to_book=0.4,
            dividend_yield=0.04,
        ),
        "WLN.PA": _base(
            "WLN.PA",
            "Information Technology Services",
            "Worldline provides merchant acquiring services for retailers.",
            diluted_eps=[-1, 0.4, 0.8, 1.2],
            total_revenue=[40, 42, 44, 46],
            operating_income=[-2, 3, 4, 5],
            free_cash_flow=[2, 2, 2, 2],
            ebitda=[10, 9, 8, 7],
            cash=1,
            total_debt=40,
            price_to_book=0.5,
        ),
    }


def _run(tmp_path, names, agent):
    provider, fx = _provider(names)

    def reader(row):
        text = names[row.ticker].business_summary or "The annual report was filed."
        if row.ticker == "BNP.PA":
            text = text + " The CET1 ratio was 13.2 percent."
        return FilingText(text=text, period_end="2024-12-31", entity=row.ticker)

    def examiner(prompt):
        if "The CET1 ratio was 13.2 percent." in prompt:
            return {"observations": [{"kind": "cet1", "quote": "The CET1 ratio was 13.2 percent."}]}
        return {"observations": []}

    return run_classification(
        list(names),
        provider,
        fx,
        tmp_path,
        narrator=lambda row: Story(status="skipped", note="No classification to explain.", draft="fallback"),
        reader=reader,
        examiner=examiner,
        news=lambda ticker: [],
        industry=agent,
    )


def test_the_five_names_follow_their_playbooks(tmp_path):
    run = _run(tmp_path, _names(), _agent)
    rows = {row.ticker: row for row in run.rows}

    schneider = rows["SU.PA"]
    assert schneider.industry_decision.playbook == "operating"
    assert "roic" in schneider.industry_decision.metrics
    assert schneider.industry_decision.sub_industry == "Electrical equipment"
    assert schneider.industry_decision.end_market == "stable"
    assert schneider.category == "stalwart"
    assert "industry_unknown" not in schneider.flags
    assert any("ROIC is" in line for line in schneider.scores.valuation.evidence)

    stellantis = rows["STLAP.PA"]
    assert stellantis.category == "cyclical"
    assert stellantis.industry_decision.playbook == "operating"
    assert "inventory_days" in stellantis.industry_decision.metrics
    assert stellantis.industry_decision.sub_industry == "Auto manufacturing"
    evidence = " ".join(stellantis.scores.valuation.evidence)
    assert "Mid-cycle operating margin" in evidence
    assert "Inventory days" in evidence
    assert "mid-cycle margin" in stellantis.growth.historical

    bnp = rows["BNP.PA"]
    assert bnp.category == "stalwart"
    assert bnp.category != "asset_play"
    assert bnp.industry_decision.sub_industry == "retail and corporate banking"
    assert "Debt to equity" not in " ".join(bnp.scores.financials.evidence)
    assert bnp.scores.valuation.formula.startswith("Bank:")
    assert bnp.scores.valuation.score is not None
    assert "initiate" in bnp.fund.allowed
    assert "CET1 is present" in bnp.forensic.earnings_quality

    generale = rows["GLE.PA"]
    assert generale.category != "asset_play"
    assert generale.category == "slow_grower"
    assert generale.industry_decision.sub_industry == "retail and investment banking"
    assert "Debt to equity" not in " ".join(generale.scores.financials.evidence)
    assert generale.scores.valuation.score is None

    worldline = rows["WLN.PA"]
    assert worldline.industry_decision.playbook == "operating"
    assert worldline.industry_decision.industry == "Merchant acquiring"
    assert "net_debt_to_ebitda" in worldline.industry_decision.metrics
    assert "take_rate" in worldline.industry_decision.metrics
    assert worldline.industry_decision.sub_industry == "merchant acquiring"
    assert worldline.category == "turnaround"
    assert worldline.category != "asset_play"
    assert "high_leverage" in worldline.flags
    assert worldline.scores.valuation.formula.startswith("Turnaround:")
    assert "Lynch metrics for this business" in " ".join(worldline.scores.valuation.evidence)
    assert "earned per transaction is not in the accepted claims" in worldline.business.sells


def test_an_unchanged_description_is_reused_and_a_new_one_is_reread(tmp_path):
    calls = {"n": 0}
    names = {
        "SU.PA": _base(
            "SU.PA",
            "Specialty Industrial Machinery",
            "Schneider sells equipment for the electrification of buildings and industry.",
        )
    }

    def agent(prompt: str) -> dict:
        calls["n"] += 1
        return _agent(prompt)

    _run(tmp_path, names, agent)
    assert calls["n"] == 1
    _run(tmp_path, names, agent)
    assert calls["n"] == 1
    names["SU.PA"].business_summary = (
        "Schneider sells equipment for the electrification of buildings and industry. "
        "The mix shifted toward software."
    )
    _run(tmp_path, names, agent)
    assert calls["n"] == 2


def test_a_bank_filing_is_read_from_the_playbook_before_the_label(tmp_path):
    called: list[str] = []

    def reader(row):
        called.append(row.ticker)
        return FilingText(text="The group collects deposits and lends.", period_end="2024-12-31", entity="BNP")

    bank = ClassificationRow(
        ticker="BNP.PA",
        name="BNP Paribas",
        flags=["financial"],
        state=RecordState.normalized,
        industry_decision=IndustryDecision(
            playbook="bank",
            industry="Banks",
            sub_industry="retail and corporate banking",
            end_market="stable",
            basis="collects deposits and lends",
            description_hash="hash",
            source="model",
        ),
    )
    attach_filing(bank, reader, examiner=lambda prompt: {"observations": []})
    assert called == ["BNP.PA"]
    assert bank.research.status == "read"

    flagged = ClassificationRow(
        ticker="GLE.PA",
        name="Societe Generale",
        flags=["financial"],
        state=RecordState.normalized,
    )
    attach_filing(flagged, reader, examiner=lambda prompt: {"observations": []})
    assert "GLE.PA" in called
    assert flagged.research.status == "read"
