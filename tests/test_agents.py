"""The registry picks an implementation. It does not pick the next task."""

from datetime import date

from quantive.agents import (
    RegistrationError,
    apply_red_team,
    build_registry,
    commit_mutation,
    commit_pair,
    commit_specialists,
    merge_output,
    open_engine,
    publishable,
    resolve,
)
from quantive.agents.spec import AgentSpec
from quantive.categories import Category
from quantive.classify import classify
from quantive.data.statements import RawFinancials
from quantive.dossier import read_record, write_record
from quantive.features import FeatureSnapshot
from quantive.filings import FilingText
from quantive.models import (
    AgentRun,
    BusinessOutput,
    BusinessRead,
    ClassificationRow,
    CommitteeOutput,
    ForensicOutput,
    GrowthOutput,
    EvidenceQuote,
    FilingResearch,
    GrowthRead,
    RecordState,
    Story,
)
from quantive.pipeline import RunContext, _retry_material, run_classification
from quantive.review import review_row
from quantive.score import score_row
from quantive.specialists import apply_specialists, business_prompt, growth_prompt
from quantive.agents.spec import FORBIDDEN_OUTPUT_FIELDS


def _valued(category: str, **extra) -> ClassificationRow:
    row = ClassificationRow(
        ticker="OR.PA",
        name="Example",
        category=category,
        category_label="Fast grower" if category == "fast_grower" else category,
        peg=1.5,
        pegy=0.8,
        pegy_band="fair",
        confidence="high",
        research_confidence="high",
        state=RecordState.valued,
        inputs={"eps_cagr_3y": 0.12},
    )
    for key, value in extra.items():
        setattr(row, key, value)
    row.scores = score_row(row)
    return row


def test_empty_and_unknown_categories_use_the_lynch_default():
    assert resolve("score", ClassificationRow(ticker="NEW.PA")).id == "lynch_v1"
    assert resolve("classify", ClassificationRow(ticker="NEW.PA")).id == "lynch_v1"
    unknown = ClassificationRow(ticker="NEW.PA", category="made_up")
    assert resolve("score", unknown).id == "lynch_v1"
    stored = ClassificationRow(ticker="OLD.PA", category="fast_grower")
    assert resolve("classify", stored).id == "lynch_v1"
    row = _valued("stalwart")
    assert resolve("score", row).runner(row).valuation.score == score_row(row).valuation.score


def test_a_second_valuation_engine_is_used_only_for_its_category():
    registry = build_registry()

    def cyclical_score(row: ClassificationRow):
        scored = score_row(row)
        scored.valuation.evidence.append("cyclical engine")
        return scored

    registry.register(
        AgentSpec(
            id="cyclical_v1",
            slot="valuation",
            kind="engine",
            steps=("write the score",),
            skill=None,
            tools=(),
            runner=cyclical_score,
        )
    )
    registry.add_route("valuation", "cyclical", "cyclical_v1")
    cyclical = _valued("cyclical")
    stalwart = _valued("stalwart")
    assert "cyclical engine" in resolve("score", cyclical, registry).runner(cyclical).valuation.evidence
    assert "cyclical engine" not in resolve("score", stalwart, registry).runner(stalwart).valuation.evidence
    try:
        registry.add_route("valuation", "cyclical", "lynch_v1")
    except RegistrationError:
        rejected = True
    else:
        rejected = False
    assert rejected


def test_a_draft_cannot_register_as_an_engine_or_hold_a_writing_tool():
    registry = build_registry()
    draft = AgentSpec(
        id="draft_valuation",
        slot="valuation",
        kind="draft",
        steps=(),
        skill="Write a value.",
        tools=(),
        runner=lambda row: None,
    )
    armed = AgentSpec(
        id="business_bad",
        slot="business",
        kind="draft",
        steps=(),
        skill="Read.",
        tools=("set_pegy",),
        runner=lambda row: None,
    )
    for spec in (draft, armed):
        try:
            registry.register(spec)
        except RegistrationError:
            continue
        raise AssertionError(spec.id)


def test_a_draft_that_changes_pegy_or_the_category_is_dropped():
    pegy = _valued("fast_grower")
    pegy.business = BusinessRead(
        status="written",
        sells="Revenue increased by 12%.",
        customers="Not in the accepted quotes.",
        moat="No moat evidence was accepted.",
        source="record",
    )

    def change_pegy() -> None:
        pegy.pegy = 99
        pegy.business = BusinessRead(
            status="written",
            sells="PEGY is 99.",
            customers="Not in the accepted quotes.",
            moat="No moat evidence was accepted.",
            source="model",
        )

    assert commit_mutation(pegy, "business", change_pegy) == "python_fallback"
    assert pegy.pegy == 0.8
    assert pegy.business is not None and pegy.business.source == "record"
    assert "99" not in pegy.business.sells

    category = _valued("fast_grower")

    def change_category() -> None:
        category.category = "slow_grower"
        category.category_label = "Slow grower"

    assert commit_mutation(category, "business", change_category) == "python_fallback"
    assert category.category == "fast_grower"
    assert category.category_label == "Fast grower"


def test_a_fast_grower_can_be_reclassified_by_the_general_lynch_path():
    row = ClassificationRow(ticker="OLD.PA", category="fast_grower", category_label="Fast grower")
    spec = resolve("classify", row)
    assert spec.runner is classify
    result = spec.runner(
        FeatureSnapshot(
            ticker="OLD.PA",
            industry="Household & Personal Products",
            annual_years=4,
            eps_latest=-1,
            revenue_latest=10,
            operating_income_latest=-2,
        )
    )
    assert result.category == Category.turnaround


def test_a_record_without_agent_ids_loads(tmp_path):
    row = ClassificationRow.model_validate({"ticker": "OR.PA", "category": "stalwart"})
    assert row.agent_ids == []
    folder = tmp_path / "companies" / "OR.PA"
    folder.mkdir(parents=True)
    (folder / "record.json").write_text('{"ticker": "OR.PA", "category": "stalwart"}', encoding="utf-8")
    payload = read_record(tmp_path, "OR.PA")
    known = set(ClassificationRow.model_fields)
    loaded = ClassificationRow.model_validate({key: value for key, value in payload.items() if key in known})
    assert loaded.agent_ids == []
    assert "agent_ids" not in payload


def test_red_team_material_retries_once_and_a_second_flag_does_not(tmp_path, monkeypatch):
    row = ClassificationRow(
        ticker="OR.PA",
        category="stalwart",
        category_label="Stalwart",
        confidence="high",
        research_confidence="high",
        state=RecordState.valued,
        inputs={"eps_cagr_3y": 0.05},
        story=Story(status="skipped", note="none"),
    )
    row.scores = score_row(row)
    review_row(row)
    assert row.material is False

    def challenge(prompt: str) -> dict:
        return {"material": True, "bear_note": "Demand may fade.", "research_confidence": "low", "checks": []}

    apply_red_team(row, complete=challenge)
    assert row.material is True
    assert row.confidence == "high"
    assert row.research_confidence == "high"
    assert row.review is not None and row.review.bear_note == "Demand may fade."
    assert row.agent_ids[-1].runner == "model"
    assert row.agent_ids[-1].slot == "review"

    calls = {"n": 0}
    monkeypatch.setattr("quantive.pipeline.attach_filing", lambda *args, **kwargs: calls.__setitem__("n", calls["n"] + 1))
    monkeypatch.setattr("quantive.pipeline._finish_research", lambda *args, **kwargs: None)
    monkeypatch.setattr("quantive.pipeline._classify_item", lambda *args, **kwargs: False)
    ctx = RunContext(
        tickers=["OR.PA"],
        provider=None,
        fx=None,
        output_dir=tmp_path,
        as_of=None,
        max_workers=1,
        narrator=None,
        reader=lambda item: None,
        examiner=None,
        news=None,
        log=None,
        rows=[row],
        loaded=[("ok", None, None)],
    )
    _retry_material(ctx)
    assert calls["n"] == 1
    assert row.retries == 1
    apply_red_team(row, complete=challenge)
    _retry_material(ctx)
    assert calls["n"] == 1
    assert row.retries == 1


def test_a_red_team_category_or_invented_figure_is_dropped():
    row = _valued("fast_grower")
    review_row(row)
    apply_red_team(
        row,
        complete=lambda prompt: {"material": True, "bear_note": "The category is a slow grower. PEGY is 99."},
    )
    assert row.category == "fast_grower"
    assert row.pegy == 0.8
    assert row.review is not None and row.review.bear_note is None
    assert row.agent_ids[-1].runner == "python_fallback"


def test_specialist_prompts_stay_isolated():
    row = _valued("stalwart")
    row.business = BusinessRead(status="written", sells="UNIQUE_BUSINESS", customers="c", moat="m")
    row.growth = GrowthRead(status="written", historical="UNIQUE_GROWTH", guidance="g", execution="e")
    assert "UNIQUE_GROWTH" not in business_prompt(row)
    assert "UNIQUE_BUSINESS" not in growth_prompt(row)


def _growing(rate: float = 0.12) -> list[float]:
    values = [1.0]
    for _ in range(3):
        values.append(values[-1] * (1 + rate))
    values.reverse()
    return values


def test_a_run_with_no_completer_records_the_python_fallback(tmp_path, monkeypatch):
    monkeypatch.setattr("quantive.agents.drafts.read_api_key", lambda: None)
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
        reader=lambda row: FilingText(text="The company sells only cosmetics.", period_end="2024-12-31", entity="OR"),
        examiner=lambda prompt: {"observations": [{"kind": "single_business", "quote": "sells only cosmetics"}]},
        news=lambda ticker: [],
    )
    row = run.rows[0]
    by_slot = {}
    for item in row.agent_ids:
        by_slot.setdefault(item.slot, item)
    assert by_slot["classify"].runner == "lynch"
    assert by_slot["classify"].agent_id == "lynch_v1"
    assert by_slot["valuation"].runner == "lynch"
    assert by_slot["business"].runner == "python_fallback"
    assert by_slot["forensic"].runner == "python_fallback"
    assert by_slot["growth"].runner == "python_fallback"
    assert by_slot["story"].runner == "python_fallback"
    assert by_slot["review"].runner == "python_fallback"
    assert by_slot["committee"].runner == "python_fallback"
    assert row.fund is not None and row.fund.action in row.fund.allowed
    assert row.business is not None and row.business.sells == "sells only cosmetics"
    saved = write_record(tmp_path, row)
    assert saved is not None
    stored = read_record(tmp_path, "OR.PA")["agent_ids"]
    assert stored
    assert stored[0]["attempt"] == 1
    assert stored[0]["status"] == "completed"
    assert all(item.status == "completed" for item in row.agent_ids)
    assert publishable(row)


def test_retry_records_the_next_attempt_and_the_declared_steps():
    row = ClassificationRow(ticker="OR.PA", state=RecordState.normalized)
    commit_specialists(row)
    commit_specialists(row)
    business = [item for item in row.agent_ids if item.slot == "business"]
    assert [item.attempt for item in business] == [1, 2]
    assert business[0].steps == [
        "identify_business_model",
        "identify_customers",
        "assess_competitive_advantage",
        "identify_business_risks",
    ]
    assert business[0].status == "completed"
    assert business[1].runner == "python_fallback"


def test_a_draft_schema_cannot_carry_an_engine_field_and_a_smuggled_key_is_dropped():
    for model in (BusinessOutput, ForensicOutput, GrowthOutput, CommitteeOutput):
        assert not FORBIDDEN_OUTPUT_FIELDS & set(model.model_fields)
    row = _valued("fast_grower")
    result = merge_output(
        row,
        "business",
        {
            "status": "written",
            "sells": "Sells paint.",
            "customers": "Shops.",
            "moat": "None.",
            "risks": [],
            "claim_ids": [],
            "category": "slow_grower",
            "pegy": 99,
            "weight": 0.5,
        },
    )
    assert result == "python_fallback"
    assert row.category == "fast_grower"
    assert row.pegy == 0.8
    assert row.weight is None
    assert row.business is not None and row.business.source == "record"
    assert "paint" not in row.business.sells.casefold()

    drafted = _valued("fast_grower")

    def complete(kind, prompt):
        if kind != "business":
            return {
                "status": "written",
                "earnings_quality": "Stored ratios.",
                "flags": [],
                "claim_ids": [],
                "metric_keys": [],
                "historical": "No figure was added.",
                "guidance": "No target.",
                "execution": "Not compared.",
            }
        return {
            "status": "written",
            "sells": "Sells paint.",
            "customers": "Shops.",
            "moat": "None.",
            "risks": [],
            "claim_ids": [],
            "pegy": 99,
        }

    apply_specialists(drafted, complete=complete)
    assert drafted.pegy == 0.8
    assert drafted.business is not None and drafted.business.source == "record"


def test_a_failed_slot_is_not_a_completed_fallback_and_is_not_published():
    row = ClassificationRow(ticker="OR.PA", category="stalwart")

    def blow() -> None:
        raise RuntimeError("down")

    assert commit_pair(row, "business", blow, lambda: None) == "completed"
    assert row.agent_ids[-1].status == "completed"
    assert row.agent_ids[-1].runner == "python_fallback"
    assert commit_pair(row, "business", blow, blow) == "failed"
    assert row.agent_ids[-1].status == "failed"
    assert row.agent_ids[-1].attempt == 2
    assert publishable(row) is False
    older = AgentRun.model_validate(
        {"slot": "story", "agent_id": "story_v1", "kind": "draft", "runner": "python_fallback"}
    )
    assert older.attempt == 1
    assert older.steps == []
    assert older.status == "completed"


def test_a_run_keeps_the_registry_it_started_with():
    registry = build_registry()
    frozen = registry.freeze()

    def cyclical_score(row):
        return score_row(row)

    registry.register(
        AgentSpec(
            id="cyclical_v1",
            slot="valuation",
            kind="engine",
            steps=("write_the_score",),
            skill=None,
            tools=(),
            runner=cyclical_score,
        )
    )
    registry.add_route("valuation", "cyclical", "cyclical_v1")
    cyclical = ClassificationRow(ticker="C.PA", category="cyclical")
    assert resolve("score", cyclical, frozen).id == "lynch_v1"
    assert resolve("score", cyclical, registry).id == "cyclical_v1"
    assert resolve("classify", cyclical, registry).id == "lynch_v1"
    try:
        frozen.add_route("valuation", "stalwart", "lynch_v1")
    except RegistrationError:
        fixed = True
    else:
        fixed = False
    assert fixed


def test_the_quality_gate_blocks_a_direct_engine_call():
    blocked = ClassificationRow(
        ticker="PAINT.PA",
        state=RecordState.blocked,
        block_reason="Fewer than four annual years.",
    )
    assert open_engine("classify", blocked) is None
    assert open_engine("score", blocked) is None
    assert blocked.category is None
    assert blocked.scores is None
