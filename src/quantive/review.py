"""Challenge a finished row. The category and the ratios stay as they were."""

from __future__ import annotations

import json

import httpx

from quantive.categories import CATEGORY_LABELS
from quantive.models import ClassificationRow, ReviewNote, Story
from quantive.story import (
    ANTHROPIC_URL,
    ANTHROPIC_VERSION,
    STORY_MODEL,
    StoryUnavailable,
    _numbers_in_text,
    read_api_key,
)

CHEAP_WORDS = ("cheap", "undervalued", "attractive")
RICH_WORDS = ("expensive", "overpriced")
_ORDER = ("high", "medium", "low")


def review_row(row: ClassificationRow, bear=None) -> None:
    """Flag contradictions. Confidence may drop one step. The category does not change."""
    category = row.category
    if row.error or row.scores is None:
        row.review = ReviewNote(
            status="skipped",
            confidence_before=row.confidence,
            confidence_after=row.confidence,
        )
        row.category = category
        return

    checks = _checks(row)
    if checks and row.confidence in _ORDER:
        row.confidence = _lower(row.confidence)
    before = row.research_confidence
    after = _lower(before) if checks and before in _ORDER else before
    if after != before:
        row.research_confidence = after
    note = _bear(checks, row, bear) if checks and bear is not None else None
    row.material = bool(checks)
    row.review = ReviewNote(
        status="flagged" if checks else "clear",
        checks=checks,
        bear_note=note,
        confidence_before=before,
        confidence_after=after,
    )
    row.category = category


def _checks(row: ClassificationRow) -> list[str]:
    from quantive.playbook import playbook_of

    inputs = row.inputs or {}
    found: list[str] = []
    if playbook_of(row) != "bank":
        cash = _cash_note(inputs)
        if cash:
            found.append(cash)
        if _rising(inputs.get("debt_history")):
            found.append("Total debt is higher than the prior annual figure.")
    if _dividend_uncovered(inputs, row.flags):
        found.append("The dividend is not covered by earnings.")
    story = _story_check(row)
    if story:
        found.append(story)
    return found


def thesis_tracker(record: dict) -> list[dict]:
    """Read the stored row and mark each review condition. Nothing is written."""
    inputs = record.get("inputs") if isinstance(record.get("inputs"), dict) else {}
    flags = [item for item in record.get("flags", []) if isinstance(item, str)] if isinstance(record.get("flags"), list) else []
    story = record.get("story") if isinstance(record.get("story"), dict) else None
    row = ClassificationRow(
        ticker=str(record.get("ticker") or ""),
        category=record.get("category") if isinstance(record.get("category"), str) else None,
        category_label=record.get("category_label") if isinstance(record.get("category_label"), str) else None,
        flags=flags,
        pegy_band=record.get("pegy_band") if isinstance(record.get("pegy_band"), str) else None,
        inputs=inputs,
        story=Story.model_validate(story) if story and isinstance(story.get("status"), str) else None,
    )
    return [
        _thesis_line("cash_conversion", "Earnings growth with weak cash", _cash_note(inputs), _cash_known(inputs)),
        _thesis_line(
            "rising_debt",
            "Rising debt",
            "Total debt is higher than the prior annual figure." if _rising(inputs.get("debt_history")) else None,
            _debt_known(inputs.get("debt_history")),
        ),
        _thesis_line(
            "dividend_cover",
            "Dividend covered by earnings",
            "The dividend is not covered by earnings." if _dividend_uncovered(inputs, flags) else None,
            True,
        ),
        _thesis_line(
            "story_consistency",
            "Story matches the category",
            _story_check(row),
            row.story is not None and row.story.status == "written",
        ),
    ]


def _thesis_line(check_id: str, label: str, evidence: str | None, known: bool) -> dict:
    if not known:
        return {"id": check_id, "label": label, "status": "not on the record", "evidence": None}
    if evidence:
        return {"id": check_id, "label": label, "status": "flagged", "evidence": evidence}
    return {"id": check_id, "label": label, "status": "not flagged", "evidence": None}


def _cash_note(inputs: dict) -> str | None:
    growth = _num(inputs.get("eps_cagr_3y"))
    conversion = _num(inputs.get("fcf_to_ebitda"))
    cash_flow = _num(inputs.get("free_cash_flow"))
    if growth is None or growth < 0.08:
        return None
    if conversion is not None and conversion < 0.5:
        return f"Earnings growth is {growth:.1%} and free cash flow is {conversion:.0%} of EBITDA."
    if conversion is None and cash_flow is not None and cash_flow < 0:
        return f"Earnings growth is {growth:.1%} and free cash flow is negative."
    return None


def _cash_known(inputs: dict) -> bool:
    growth = _num(inputs.get("eps_cagr_3y"))
    if growth is None:
        return False
    if growth < 0.08:
        return True
    return _num(inputs.get("fcf_to_ebitda")) is not None or _num(inputs.get("free_cash_flow")) is not None


def _debt_known(history: object) -> bool:
    if not isinstance(history, list) or len(history) < 2:
        return False
    prior = _num(history[1])
    return _num(history[0]) is not None and prior is not None and prior > 0


def _dividend_uncovered(inputs: dict, flags: list[str]) -> bool:
    payout = _num(inputs.get("payout_ratio"))
    return "dividend_uncovered" in flags or (payout is not None and payout > 1)


def _rising(history: object) -> bool:
    if not isinstance(history, list) or len(history) < 2:
        return False
    latest = _num(history[0])
    prior = _num(history[1])
    if latest is None or prior is None or prior <= 0:
        return False
    return latest > prior * 1.1


def _story_check(row: ClassificationRow) -> str | None:
    story = row.story
    if story is None or story.status != "written":
        return None
    text = " ".join(part for part in (story.headline, story.story, story.split) if part)
    other = _other_label(text, row.category_label or "")
    if other:
        return f"The story names {other}, and the category is {row.category_label}."
    lowered = text.casefold()
    if row.pegy_band == "poor" and any(word in lowered for word in CHEAP_WORDS):
        return "PEGY is poor, and the story calls the shares cheap."
    if row.pegy_band == "attractive" and any(word in lowered for word in RICH_WORDS):
        return "PEGY is attractive, and the story calls the shares expensive."
    return None


def _other_label(text: str, label: str) -> str | None:
    assigned = label.casefold()
    folded = text.casefold()
    for candidate in CATEGORY_LABELS.values():
        if candidate.casefold() == assigned:
            continue
        if candidate.casefold() in folded:
            return candidate
    return None


def _lower(confidence: str) -> str:
    index = _ORDER.index(confidence)
    return _ORDER[min(index + 1, len(_ORDER) - 1)]


def _bear(checks: list[str], row: ClassificationRow, bear) -> str:
    fallback = " ".join(checks)
    caller = bear if bear is not None else _live_bear()
    if caller is None:
        return fallback
    try:
        written = caller(fallback)
    except (StoryUnavailable, TypeError, ValueError):
        return fallback
    if not isinstance(written, str) or not written.strip():
        return fallback
    text = " ".join(written.split())
    if _rejected(text, fallback, row):
        return fallback
    return text


def _rejected(text: str, checks: str, row: ClassificationRow) -> bool:
    if _other_label(text, row.category_label or ""):
        return True
    allowed = set(_numbers_in_text(checks))
    for token in _numbers_in_text(text):
        if token not in allowed:
            return True
    return False


def _live_bear():
    key = read_api_key()
    if not key:
        return None

    def write(checks: str) -> str:
        from quantive.agents import resolve

        spec = resolve("review", ClassificationRow(ticker="card"))
        return anthropic_bear(checks, api_key=key, name=spec.model or STORY_MODEL)

    return write


def anthropic_bear(checks: str, api_key: str, client: httpx.Client | None = None, name: str = STORY_MODEL) -> str:
    body = {
        "model": name,
        "max_tokens": 400,
        "thinking": {"type": "between_tools"},
        "output_config": {
            "effort": "low",
            "format": {
                "type": "json_schema",
                "schema": {
                    "type": "object",
                    "additionalProperties": False,
                    "required": ["bear_note"],
                    "properties": {"bear_note": {"type": "string"}},
                },
            },
        },
        "system": (
            "Rewrite the checks as one bear note. Use only the words and figures in the checks. "
            "Do not name a Lynch category. Do not add a ratio or a price."
        ),
        "messages": [{"role": "user", "content": checks}],
    }
    headers = {
        "x-api-key": api_key,
        "anthropic-version": ANTHROPIC_VERSION,
        "content-type": "application/json",
    }
    try:
        if client is None:
            with httpx.Client(timeout=60) as owned:
                response = owned.post(ANTHROPIC_URL, headers=headers, json=body)
        else:
            response = client.post(ANTHROPIC_URL, headers=headers, json=body)
    except httpx.HTTPError as exc:
        raise StoryUnavailable("The bear note was not written.") from exc
    try:
        payload = response.json()
    except json.JSONDecodeError as exc:
        raise StoryUnavailable("The bear note was not written.") from exc
    if response.status_code >= 400:
        raise StoryUnavailable("The bear note was not written.")
    blocks = payload.get("content") if isinstance(payload, dict) else None
    texts = [
        block.get("text", "")
        for block in blocks or []
        if isinstance(block, dict) and block.get("type") == "text" and block.get("text")
    ]
    if not texts:
        raise StoryUnavailable("The bear note was not written.")
    try:
        parsed = json.loads(texts[-1])
    except json.JSONDecodeError as exc:
        raise StoryUnavailable("The bear note was not written.") from exc
    note = parsed.get("bear_note") if isinstance(parsed, dict) else None
    if not isinstance(note, str):
        raise StoryUnavailable("The bear note was not written.")
    return note


def _num(value: object) -> float | None:
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    return None
