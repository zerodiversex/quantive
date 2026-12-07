"""Agent cards are data. The slot, the schema, and the runner stay in Python."""

import json
import shutil

import pytest

from quantive.agents.load import CARDS, load_registry
from quantive.agents.spec import RegistrationError
from quantive.classify import classify
from quantive.models import ClassificationRow
from quantive.score import score_row


def _copy(tmp_path, name: str = "cards"):
    dest = tmp_path / name
    shutil.copytree(CARDS, dest)
    return dest


def _write(folder, name: str, payload: dict) -> None:
    (folder / name).write_text(json.dumps(payload), encoding="utf-8")


def test_the_shipped_cards_fill_the_eight_slots():
    registry = load_registry()
    row = ClassificationRow(ticker="OR.PA", category="stalwart")
    classify_spec = registry.resolve("classify", row)
    business = registry.resolve("business", row)
    assert classify_spec.runner is classify
    assert classify_spec.prompts is None
    assert registry.resolve("score", row).runner is score_row
    assert business.prompts is not None
    assert business.prompts.base == "Business section."
    assert business.prompts.system
    assert business.prompts.rewrite
    assert business.steps[0] == "identify_business_model"


def test_a_card_cannot_add_a_slot_or_a_process(tmp_path):
    folder = _copy(tmp_path)
    _write(
        folder,
        "planner.json",
        {
            "id": "planner_v1",
            "slot": "planner",
            "kind": "draft",
            "steps": ["pick_the_next_agent"],
            "prompts": {"system": "Plan.", "base": "Plan.", "rewrite": "Again."},
        },
    )
    with pytest.raises(RegistrationError):
        load_registry(folder)


def test_an_engine_card_cannot_carry_a_prompt_or_an_unknown_runner(tmp_path):
    prompted = _copy(tmp_path, "prompted")
    _write(
        prompted,
        "classify.json",
        {
            "id": "lynch_v1",
            "slot": "classify",
            "kind": "engine",
            "runner": "lynch_classify",
            "steps": ["read_the_rules"],
            "prompts": {"system": "Choose a category.", "base": "Classify.", "rewrite": "Again."},
        },
    )
    with pytest.raises(RegistrationError):
        load_registry(prompted)

    unknown = _copy(tmp_path, "unknown")
    _write(
        unknown,
        "valuation.json",
        {
            "id": "lynch_v1",
            "slot": "valuation",
            "kind": "engine",
            "runner": "import quantive.score",
            "steps": ["write_the_score"],
        },
    )
    with pytest.raises(RegistrationError):
        load_registry(unknown)


def test_a_draft_cannot_name_a_runner_or_a_writing_tool(tmp_path):
    named = _copy(tmp_path, "named")
    payload = json.loads((named / "business.json").read_text(encoding="utf-8"))
    payload["runner"] = "business_from_row"
    _write(named, "business.json", payload)
    with pytest.raises(RegistrationError):
        load_registry(named)

    armed = _copy(tmp_path, "armed")
    payload = json.loads((armed / "business.json").read_text(encoding="utf-8"))
    payload["tools"] = ["set_pegy"]
    _write(armed, "business.json", payload)
    with pytest.raises(RegistrationError):
        load_registry(armed)


def test_classification_routes_stay_on_the_default(tmp_path):
    folder = _copy(tmp_path)
    routes = json.loads((folder / "routes.json").read_text(encoding="utf-8"))
    routes["classify"]["fast_grower"] = "lynch_v1"
    _write(folder, "routes.json", routes)
    with pytest.raises(RegistrationError):
        load_registry(folder)


def test_a_valuation_card_can_be_routed_by_category(tmp_path):
    folder = _copy(tmp_path)
    _write(
        folder,
        "cyclical.json",
        {
            "id": "cyclical_v1",
            "slot": "valuation",
            "kind": "engine",
            "runner": "lynch_valuation",
            "steps": ["write_the_score"],
            "tools": [],
        },
    )
    routes = json.loads((folder / "routes.json").read_text(encoding="utf-8"))
    routes["valuation"]["cyclical"] = "cyclical_v1"
    _write(folder, "routes.json", routes)
    registry = load_registry(folder)
    cyclical = ClassificationRow(ticker="C.PA", category="cyclical")
    stalwart = ClassificationRow(ticker="S.PA", category="stalwart")
    assert registry.resolve("score", cyclical).id == "cyclical_v1"
    assert registry.resolve("score", stalwart).id == "lynch_v1"
    assert registry.resolve("classify", cyclical).id == "lynch_v1"
