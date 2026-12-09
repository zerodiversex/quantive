import json

import httpx

from quantive.models import ClassificationRow, CommitteeOutput, CompanyScores, FilingResearch, ScorePart
from quantive.story import STORY_MODEL, StoryDraft, _prompt, anthropic_complete, strict_schema, write_story


def _entech() -> ClassificationRow:
    return ClassificationRow(
        ticker="ALESE.PA",
        name="ENTECH",
        category="unclassified",
        category_label="Unclassified",
        confidence="low",
        trace=["Unclassified. Three-year earnings growth could not be computed."],
        inputs={
            "industry": "Utilities - Renewable",
            "annual_years": 4,
            "eps_cagr_3y": None,
            "revenue_cagr_3y": 0.5394992533904077,
            "eps_latest": 0.048451273684453434,
            "revenue_latest": 75937536.0,
            "market_cap_eur": 135521052.11131573,
            "trailing_pe": 57.5625,
            "price_to_book": 4.737654,
        },
    )


def test_story_keeps_figures_that_are_in_the_snapshot():
    def complete(prompt: str) -> dict:
        assert '"category": "unclassified"' in prompt
        return {
            "headline": "ENTECH stays unclassified.",
            "story": (
                "Revenue grew 54% over 3 years, to 75.9 million. "
                "Earnings growth could not be computed. "
                "The latest earnings per share are 0.05. Price to book is 4.74."
            ),
            "split": "The growth ladder never started.",
        }

    story = write_story(_entech(), complete=complete)
    assert story.status == "written"
    assert story.model == STORY_MODEL
    assert story.headline == "ENTECH stays unclassified."


def test_story_rejects_an_invented_growth_rate_and_a_new_category():
    calls = {"n": 0}

    def complete(prompt: str) -> dict:
        calls["n"] += 1
        if calls["n"] == 2:
            assert "not in the snapshot" in prompt
        return {
            "headline": "The category is Fast grower.",
            "story": "Earnings grew 40%.",
            "split": "",
        }

    story = write_story(_entech(), complete=complete)
    assert calls["n"] == 2
    assert story.status == "rejected"
    assert story.story is None
    assert story.headline is None


def test_story_accepts_a_corrected_second_draft():
    calls = {"n": 0}

    def complete(prompt: str) -> dict:
        calls["n"] += 1
        if calls["n"] == 1:
            return {"headline": "Earnings grew 40%.", "story": "That rate is not on the statement.", "split": ""}
        return {
            "headline": "Unclassified.",
            "story": "Revenue grew 54% over 3 years.",
            "split": "Earnings growth could not be computed.",
        }

    story = write_story(_entech(), complete=complete)
    assert story.status == "written"
    assert story.story == "Revenue grew 54% over 3 years."


def test_missing_key_skips_the_call(monkeypatch, tmp_path):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.chdir(tmp_path)
    story = write_story(_entech())
    assert story.status == "skipped"
    assert story.note == "ANTHROPIC_API_KEY is not set."


def test_request_uses_sonnet_without_upfront_thinking():
    seen: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["body"] = json.loads(request.content)
        seen["key"] = request.headers.get("x-api-key")
        text = json.dumps({"headline": "H", "story": "S", "split": ""})
        return httpx.Response(200, json={"content": [{"type": "text", "text": text}]})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    parsed = anthropic_complete("prompt", api_key="test-key", client=client)
    assert isinstance(parsed, StoryDraft)
    assert parsed.headline == "H"
    body = seen["body"]
    assert body["model"] == "claude-sonnet-5-5"
    assert body["thinking"] == {"type": "between_tools"}
    assert body["output_config"]["effort"] == "medium"
    assert body["output_config"]["format"]["type"] == "json_schema"
    assert body["output_config"]["format"]["schema"] == strict_schema(StoryDraft)
    assert body["output_config"]["format"]["schema"] == {
        "type": "object",
        "additionalProperties": False,
        "required": ["headline", "story", "split"],
        "properties": {
            "headline": {"type": "string"},
            "story": {"type": "string"},
            "split": {"type": "string"},
        },
    }
    assert "test-key" not in json.dumps(body)
    assert seen["key"] == "test-key"


def test_committee_schema_lists_only_the_three_actions():
    schema = strict_schema(CommitteeOutput)
    assert schema["additionalProperties"] is False
    assert schema["properties"]["action"]["enum"] == ["pass", "watch", "initiate"]
    assert "category" not in schema["properties"]


def test_the_story_prompt_is_not_given_the_company_record():
    row = _entech()
    row.scores = CompanyScores(
        quality=ScorePart(formula="q", evidence=["No filing is attached."], source="none"),
        financials=ScorePart(score=5, formula="f", evidence=["Debt to equity is 0.5."], source="statements"),
        valuation=ScorePart(score=6, formula="v", evidence=["PEGY is 0.8."], source="statements"),
    )
    row.research = FilingResearch(
        status="not_applicable",
        note="The category is settled, so no filing is read.",
        headlines=["Paint demand holds"],
    )
    prompt = _prompt(row)
    assert "record.json" not in prompt
    assert "Paint demand holds" not in prompt
    assert "companies/" not in prompt
    assert '"category": "unclassified"' in prompt


def test_error_row_is_not_sent_to_the_model():
    def complete(prompt: str) -> dict:
        raise AssertionError(prompt)

    row = _entech()
    row.error = "no statements"
    story = write_story(row, complete=complete)
    assert story.status == "skipped"
