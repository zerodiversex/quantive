"""Read one annual report for a saved name. The category is not changed."""

from __future__ import annotations

import json

import httpx
from pydantic import BaseModel, ValidationError

from quantive.filings import FilingMissing, FilingText, outside_index_note
from quantive.models import ClassificationRow, EvidenceQuote, FilingResearch, ScorePart
from quantive.reads import business_from_row, growth_from_row
from quantive.score import FILING_REJECTED, FILING_SOURCE, quality_from_observations
from quantive.story import ANTHROPIC_URL, ANTHROPIC_VERSION, STORY_MODEL, read_api_key

SYSTEM = """You read one annual report and list only the facts below. Quote the report. Do not score the company and do not name a Lynch category.

Return observations. Each observation has a kind and a quote.
The quote is copied from the report, at least a short clause, and contains the fact.
If a fact is not in the report, omit it.

Kinds:
- single_business: the company describes one main activity
- many_businesses: the company describes several unrelated activities
- customer_concentration: one customer or a small number of customers account for a large share of sales
- going_concern: the report raises substantial doubt about continuing as a going concern
- audit_warning: the auditor's opinion is qualified, adverse, or a disclaimer, or the report states an emphasis of matter on the audit
- one_off: earnings include a gain or charge the report calls one-off, non-recurring, or exceptional
- working_capital_warning: the report says inventory or receivables rose in a way that is a concern
- management_target: the report states a revenue, margin, or earnings target for a named year

If none apply, return an empty list.
"""

_KINDS = [
    "single_business",
    "many_businesses",
    "customer_concentration",
    "going_concern",
    "audit_warning",
    "one_off",
    "working_capital_warning",
    "management_target",
]
ANNUAL_SOURCE = "esef annual report"
HALF_YEAR_SOURCE = "esef half-year report"


class _Observation(BaseModel):
    kind: str
    quote: str


class _Draft(BaseModel):
    observations: list[_Observation] = []


def attach_filing(row: ClassificationRow, reader, examiner=None) -> None:
    """Read the annual report for every saved name this index can hold.

    Quality moves only when a quote is in that report. The category is not changed.
    examiner is the structured read. When it is omitted, the live model is used.
    """
    try:
        _read_filing(row, reader, examiner)
    finally:
        _sections(row)


def _read_filing(row: ClassificationRow, reader, examiner) -> None:
    gated = _gate(row)
    if gated is not None:
        row.research = gated
        if gated.status in {"missing", "not_applicable"}:
            _keep_quality(row, _blank(gated.note))
        return

    try:
        found = reader(row)
    except FilingMissing as exc:
        _missing(row, str(exc))
        return
    except Exception:
        _missing(row, "The filing could not be read.")
        return
    if not isinstance(found, FilingText) or not found.text:
        _missing(row, "The filing could not be read.")
        return

    caller = examiner if examiner is not None else _live_examiner()
    if caller is None:
        note = "ANTHROPIC_API_KEY is not set."
        row.research = FilingResearch(
            status="read",
            note=note,
            source=ANNUAL_SOURCE,
            period_end=found.period_end,
        )
        _keep_quality(
            row,
            ScorePart(
                score=None,
                formula="Business quality is read from a filing.",
                evidence=[note],
                source=FILING_SOURCE,
            ),
        )
        _attach_half_year(row, reader, None)
        _attach_presentation(row, reader, None)
        return

    try:
        raw = caller(_prompt(found.text))
        draft = _Draft.model_validate(raw)
    except (ValidationError, TypeError, ValueError, QualityUnavailable):
        note = "The filing was read, and the quality read failed."
        row.research = FilingResearch(
            status="read",
            note=note,
            source=ANNUAL_SOURCE,
            period_end=found.period_end,
        )
        _keep_quality(row, _blank(note, source=FILING_SOURCE))
        return

    observations = [{"kind": item.kind, "quote": item.quote} for item in draft.observations]
    part = quality_from_observations(observations, found.text)
    _keep_quality(row, part)
    accepted = _accepted(observations, found.text, ANNUAL_SOURCE, found.period_end)
    if part.score is None:
        note = FILING_REJECTED
    else:
        note = f"ESEF annual report for {found.entity}, period end {found.period_end}."
    row.research = FilingResearch(
        status="read",
        note=note,
        source=ANNUAL_SOURCE,
        period_end=found.period_end,
        quotes=accepted,
    )
    _attach_half_year(row, reader, caller)
    _attach_presentation(row, reader, caller)


def _gate(row: ClassificationRow) -> FilingResearch | None:
    if "financial" in row.flags:
        return FilingResearch(status="not_applicable", note="A bank filing is not read yet.")
    if "reit" in row.flags or "holding" in row.flags:
        return FilingResearch(status="not_applicable", note="This statement model is not read yet.")
    outside = outside_index_note(row.ticker)
    if outside:
        return FilingResearch(status="missing", note=outside)
    if not (row.name or "").strip():
        return FilingResearch(
            status="missing",
            note="The company name is missing, so no filing was searched.",
        )
    return None


def _keep_quality(row: ClassificationRow, part: ScorePart) -> None:
    row.filing_quality = part
    if row.scores is not None:
        row.scores.quality = part


def _missing(row: ClassificationRow, note: str) -> None:
    row.research = FilingResearch(status="missing", note=note)
    _keep_quality(row, _blank(note))


def _blank(note: str, source: str = "none") -> ScorePart:
    return ScorePart(
        score=None,
        formula="Business quality is read from a filing.",
        evidence=[note],
        source=source,
    )


def _sections(row: ClassificationRow) -> None:
    row.business = business_from_row(row)
    row.growth = growth_from_row(row)


def _accepted(observations: list[dict], text: str, source: str, period_end: str) -> list[EvidenceQuote]:
    flat = " ".join(text.split()).casefold()
    found: list[EvidenceQuote] = []
    seen: set[str] = set()
    for item in observations:
        kind = item.get("kind")
        quote = item.get("quote")
        if kind not in _KINDS or not isinstance(quote, str):
            continue
        snippet = " ".join(quote.split())
        if len(snippet) < 12 or snippet.casefold() not in flat or snippet in seen:
            continue
        seen.add(snippet)
        found.append(EvidenceQuote(kind=str(kind), quote=snippet, source=source, period_end=period_end))
    return found


def _attach_half_year(row: ClassificationRow, reader, examiner) -> None:
    if row.research is None:
        return
    method = getattr(reader, "half_year", None)
    if method is None:
        row.research.half_year_note = "No half-year report was requested."
        return
    try:
        found = method(row)
    except FilingMissing as exc:
        row.research.half_year_note = str(exc)
        return
    except Exception:
        row.research.half_year_note = "The half-year report could not be read."
        return
    if not isinstance(found, FilingText) or not found.text:
        row.research.half_year_note = "The half-year report could not be read."
        return
    row.research.half_year_note = (
        f"ESEF half-year report for {found.entity}, period end {found.period_end}."
    )
    if examiner is None:
        return
    try:
        raw = examiner(_prompt(found.text))
        draft = _Draft.model_validate(raw)
    except (ValidationError, TypeError, ValueError, QualityUnavailable):
        row.research.half_year_note = "The half-year report was read, and the quote check failed."
        return
    observations = [{"kind": item.kind, "quote": item.quote} for item in draft.observations]
    row.research.quotes.extend(
        _accepted(observations, found.text, HALF_YEAR_SOURCE, found.period_end)
    )


def _attach_presentation(row: ClassificationRow, reader, examiner) -> None:
    if row.research is None:
        return
    method = getattr(reader, "presentation", None)
    if method is None:
        row.research.presentation_note = "No investor presentation source is configured."
        return
    try:
        found = method(row)
    except FilingMissing as exc:
        row.research.presentation_note = str(exc)
        return
    except Exception:
        row.research.presentation_note = "The investor presentation could not be read."
        return
    if not isinstance(found, FilingText) or not found.text:
        row.research.presentation_note = "The investor presentation could not be read."
        return
    row.research.presentation_note = (
        f"Investor presentation for {found.entity}, period end {found.period_end}."
    )
    if examiner is None:
        return
    try:
        raw = examiner(_prompt(found.text))
        draft = _Draft.model_validate(raw)
    except (ValidationError, TypeError, ValueError, QualityUnavailable):
        row.research.presentation_note = "The investor presentation was read, and the quote check failed."
        return
    observations = [{"kind": item.kind, "quote": item.quote} for item in draft.observations]
    row.research.quotes.extend(
        _accepted(observations, found.text, "investor presentation", found.period_end)
    )


def _prompt(text: str) -> str:
    return "Annual report text follows. Quote only from this text.\n" + text


def _live_examiner():
    key = read_api_key()
    if not key:
        return None

    def examine(prompt: str) -> dict:
        return anthropic_quality(prompt, api_key=key)

    return examine


class QualityUnavailable(Exception):
    pass


def anthropic_quality(prompt: str, api_key: str, client: httpx.Client | None = None) -> dict:
    body = {
        "model": STORY_MODEL,
        "max_tokens": 1200,
        "thinking": {"type": "between_tools"},
        "output_config": {
            "effort": "medium",
            "format": {"type": "json_schema", "schema": _schema()},
        },
        "system": SYSTEM,
        "messages": [{"role": "user", "content": prompt}],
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
        raise QualityUnavailable("The filing was read, and the quality read failed.") from exc
    return _parse_message(response)


def _schema() -> dict:
    return {
        "type": "object",
        "additionalProperties": False,
        "required": ["observations"],
        "properties": {
            "observations": {
                "type": "array",
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "required": ["kind", "quote"],
                    "properties": {
                        "kind": {"type": "string", "enum": _KINDS},
                        "quote": {"type": "string"},
                    },
                },
            }
        },
    }


def _parse_message(response: httpx.Response) -> dict:
    try:
        payload = response.json()
    except json.JSONDecodeError as exc:
        raise QualityUnavailable("The filing was read, and the quality read failed.") from exc
    if response.status_code >= 400:
        raise QualityUnavailable("The filing was read, and the quality read failed.")
    blocks = payload.get("content") if isinstance(payload, dict) else None
    texts = [
        block.get("text", "")
        for block in blocks or []
        if isinstance(block, dict) and block.get("type") == "text" and block.get("text")
    ]
    if not texts:
        raise QualityUnavailable("The filing was read, and the quality read failed.")
    try:
        parsed = json.loads(texts[-1])
    except json.JSONDecodeError as exc:
        raise QualityUnavailable("The filing was read, and the quality read failed.") from exc
    if not isinstance(parsed, dict):
        raise QualityUnavailable("The filing was read, and the quality read failed.")
    return parsed
