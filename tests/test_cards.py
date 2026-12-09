"""Agent cards are data. The slot, the schema, and the runner stay in Python."""

import json
import shutil

import pytest
import yaml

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
    path = folder / name
    if path.suffix == ".yaml":
        path.write_text(yaml.safe_dump(payload, sort_keys=False), encoding="utf-8")
        return
    path.write_text(json.dumps(payload), encoding="utf-8")


def _read(path) -> dict:
    text = path.read_text(encoding="utf-8")
    if path.suffix == ".yaml":
        return yaml.safe_load(text)
    return json.loads(text)


def test_the_shipped_cards_fill_the_nine_slots():
    registry = load_registry()
    row = ClassificationRow(ticker="OR.PA", category="stalwart")
    classify_spec = registry.resolve("classify", row)
    business = registry.resolve("business", row)
    industry = registry.resolve("industry", row)
    assert classify_spec.runner is classify
    assert classify_spec.prompts is None
    assert registry.resolve("score", row).runner is score_row
    assert business.prompts is not None
    assert business.prompts.base == "Business section."
    assert business.prompts.system
    assert business.prompts.rewrite
    assert business.steps[0] == "identify_business_model"
    assert industry.slot == "industry"
    assert industry.steps[0] == "read_the_description"
    assert set(registry.styles) == {"lynch", "canslim", "minervini"}
    assert industry.steps[-1] == "choose_the_metrics"


def test_a_missing_prompt_file_fails_to_load(tmp_path):
    folder = _copy(tmp_path)
    payload = _read(folder / "business.yaml")
    payload["prompt"] = "missing.md"
    _write(folder, "business.yaml", payload)
    with pytest.raises(RegistrationError):
        load_registry(folder)


def test_a_card_cannot_add_a_slot_or_a_process(tmp_path):
    folder = _copy(tmp_path)
    _write(
        folder,
        "planner.yaml",
        {
            "id": "planner_v1",
            "slot": "planner",
            "kind": "draft",
            "steps": ["pick_the_next_agent"],
            "prompt": "planner.md",
        },
    )
    with pytest.raises(RegistrationError):
        load_registry(folder)


def test_an_engine_card_cannot_carry_a_prompt_or_an_unknown_runner(tmp_path):
    prompted = _copy(tmp_path, "prompted")
    _write(
        prompted,
        "classify.yaml",
        {
            "id": "lynch_v1",
            "slot": "classify",
            "kind": "engine",
            "runner": "lynch_classify",
            "steps": ["read_the_rules"],
            "prompt": "classify.md",
        },
    )
    with pytest.raises(RegistrationError):
        load_registry(prompted)

    unknown = _copy(tmp_path, "unknown")
    _write(
        unknown,
        "valuation.yaml",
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
    payload = _read(named / "business.yaml")
    payload["runner"] = "business_from_row"
    _write(named, "business.yaml", payload)
    with pytest.raises(RegistrationError):
        load_registry(named)

    armed = _copy(tmp_path, "armed")
    payload = _read(armed / "business.yaml")
    payload["tools"] = ["set_pegy"]
    _write(armed, "business.yaml", payload)
    with pytest.raises(RegistrationError):
        load_registry(armed)


def test_a_draft_names_only_a_catalog_tool(tmp_path):
    named = _copy(tmp_path, "named-tool")
    payload = _read(named / "business.yaml")
    payload["tools"] = ["fetch_news"]
    _write(named, "business.yaml", payload)
    registry = load_registry(named)
    assert registry.resolve("business", ClassificationRow(ticker="OR.PA")).tools == ("fetch_news",)

    unknown = _copy(tmp_path, "unknown-tool")
    payload = _read(unknown / "business.yaml")
    payload["tools"] = ["not_a_tool"]
    _write(unknown, "business.yaml", payload)
    with pytest.raises(RegistrationError):
        load_registry(unknown)


def test_a_profile_can_name_one_draft_and_leaves_the_rest_on_the_route(tmp_path):
    folder = _copy(tmp_path, "profile")
    _write(
        folder,
        "business_note.yaml",
        {
            "id": "business_note",
            "slot": "business",
            "kind": "draft",
            "steps": ["identify_business_model", "identify_customers", "assess_competitive_advantage", "identify_business_risks"],
            "tools": [],
            "prompt": "business_v1.md",
        },
    )
    styles = _read(folder / "styles.json")
    styles["note"] = {
        "label": "Note",
        "classify": "lynch_v1",
        "valuation": "lynch_v1",
        "drafts": {"business": "business_note"},
    }
    _write(folder, "styles.json", styles)
    registry = load_registry(folder)
    noted = ClassificationRow(ticker="N.PA", active_style="note")
    plain = ClassificationRow(ticker="P.PA", active_style="lynch")
    assert registry.resolve("business", noted).id == "business_note"
    assert registry.resolve("forensic", noted).id == "forensic_v1"
    assert registry.resolve("business", plain).id == "business_v1"
    assert registry.resolve("classify", noted).id == "lynch_v1"

    missing = _copy(tmp_path, "missing-draft")
    styles = _read(missing / "styles.json")
    styles["note"] = {
        "label": "Note",
        "classify": "lynch_v1",
        "valuation": "lynch_v1",
        "drafts": {"business": "missing"},
    }
    _write(missing, "styles.json", styles)
    with pytest.raises(RegistrationError):
        load_registry(missing)

    engine = _copy(tmp_path, "engine-draft")
    styles = _read(engine / "styles.json")
    styles["note"] = {
        "label": "Note",
        "classify": "lynch_v1",
        "valuation": "lynch_v1",
        "drafts": {"classify": "lynch_v1"},
    }
    _write(engine, "styles.json", styles)
    with pytest.raises(RegistrationError):
        load_registry(engine)


def test_styles_list_every_slot_a_profile_fills():
    from fastapi.testclient import TestClient

    from quantive.agents.spec import PROFILE_SLOTS
    from quantive.api import create_app

    client = TestClient(create_app())
    response = client.get("/styles")
    assert response.status_code == 200
    listed = {item["id"]: item for item in response.json()}
    lynch = listed["lynch"]
    slots = {item["slot"]: item for item in lynch["slots"]}
    assert tuple(item["slot"] for item in lynch["slots"]) == PROFILE_SLOTS
    assert slots["classify"]["agent_id"] == "lynch_v1"
    assert slots["valuation"]["agent_id"] == "lynch_v1"
    assert slots["business"]["agent_id"] == "business_v1"
    assert slots["business"]["steps"][0] == "identify_business_model"
    assert slots["business"]["model"] == "claude-sonnet-5-5"
    assert slots["business"]["tools"] == []
    assert slots["business"]["prompt"]["file"] == "business_v1.md"
    assert "Do not assign a Lynch category" in slots["business"]["prompt"]["system"]
    assert slots["classify"]["model"] is None
    assert slots["classify"]["prompt"] is None
    assert slots["classify"]["tools"] == []
    assert slots["committee"]["agent_id"] == "committee_v1"


def test_a_draft_model_must_be_known(tmp_path):
    from quantive.story import STORY_MODEL

    named = _copy(tmp_path, "named-model")
    payload = _read(named / "business.yaml")
    payload["model"] = STORY_MODEL
    _write(named, "business.yaml", payload)
    registry = load_registry(named)
    assert registry.agents["business"]["business_v1"].model == STORY_MODEL

    empty = _copy(tmp_path, "empty-model")
    payload = _read(empty / "business.yaml")
    payload["model"] = "  "
    _write(empty, "business.yaml", payload)
    with pytest.raises(RegistrationError):
        load_registry(empty)

    unknown = _copy(tmp_path, "unknown-model")
    payload = _read(unknown / "business.yaml")
    payload["model"] = "not-a-model"
    _write(unknown, "business.yaml", payload)
    with pytest.raises(RegistrationError):
        load_registry(unknown)

    engine = _copy(tmp_path, "engine-model")
    payload = _read(engine / "classify.yaml")
    payload["model"] = STORY_MODEL
    _write(engine, "classify.yaml", payload)
    with pytest.raises(RegistrationError):
        load_registry(engine)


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
        "cyclical.yaml",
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
