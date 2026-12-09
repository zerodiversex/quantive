"""Read one annual report for a saved name. The category is not changed."""

from __future__ import annotations

import json
from typing import Literal

import httpx
from pydantic import BaseModel, ValidationError

from quantive.filings import FilingMissing, FilingText, outside_index_note
from quantive.models import ClassificationRow, EvidenceQuote, FilingResearch, ScorePart
from quantive.reads import business_from_row, growth_from_row
from quantive.score import FILING_REJECTED, FILING_SOURCE, quality_from_observations
from quantive.story import ANTHROPIC_URL, ANTHROPIC_VERSION, STORY_MODEL, read_api_key, strict_schema

_KINDS = (
    "single_business",
    "many_businesses",
    "customer_concentration",
    "going_concern",
    "audit_warning",
    "one_off",
    "working_capital_warning",
    "management_target",
)
_ALL_KINDS = _KINDS + (
    "cet1",
    "cost_of_risk",
    "tangible_book",
    "bad_loans",
    "take_rate",
    "takes_deposits",
)
_Kind = Literal.__getitem__(_ALL_KINDS)
ANNUAL_SOURCE = "esef annual report"
HALF_YEAR_SOURCE = "esef half-year report"


class _Observation(BaseModel):
    kind: _Kind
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
        raw = caller(_prompt(found.text, _kinds_for(row)))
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
    accepted = _accepted(observations, found.text, ANNUAL_SOURCE, found.period_end, _kinds_for(row))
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


def _kinds_for(row: ClassificationRow) -> list[str]:
    from quantive.playbook import METRIC_QUOTES, metrics_of, playbook_of

    kinds = list(_KINDS)
    selected = set(metrics_of(row))
    for metric, kind in METRIC_QUOTES.items():
        if metric in selected and kind not in kinds:
            kinds.append(kind)
    if playbook_of(row) != "bank" and "takes_deposits" not in kinds:
        kinds.append("takes_deposits")
    return kinds


def _accepted(
    observations: list[dict],
    text: str,
    source: str,
    period_end: str,
    kinds: list[str],
) -> list[EvidenceQuote]:
    flat = " ".join(text.split()).casefold()
    found: list[EvidenceQuote] = []
    seen: set[str] = set()
    for item in observations:
        kind = item.get("kind")
        quote = item.get("quote")
        if kind not in kinds or not isinstance(quote, str):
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
        raw = examiner(_prompt(found.text, _kinds_for(row)))
        draft = _Draft.model_validate(raw)
    except (ValidationError, TypeError, ValueError, QualityUnavailable):
        row.research.half_year_note = "The half-year report was read, and the quote check failed."
        return
    observations = [{"kind": item.kind, "quote": item.quote} for item in draft.observations]
    row.research.quotes.extend(
        _accepted(observations, found.text, HALF_YEAR_SOURCE, found.period_end, _kinds_for(row))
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
        raw = examiner(_prompt(found.text, _kinds_for(row)))
        draft = _Draft.model_validate(raw)
    except (ValidationError, TypeError, ValueError, QualityUnavailable):
        row.research.presentation_note = "The investor presentation was read, and the quote check failed."
        return
    observations = [{"kind": item.kind, "quote": item.quote} for item in draft.observations]
    row.research.quotes.extend(
        _accepted(observations, found.text, "investor presentation", found.period_end, _kinds_for(row))
    )


def _prompt(text: str, kinds: list[str] | None = None) -> str:
    allowed = ", ".join(kinds or _KINDS)
    return f"Allowed kinds: {allowed}.\nAnnual report text follows. Quote only from this text.\n" + text


def _live_examiner():
    key = read_api_key()
    if not key:
        return None

    def examine(prompt: str) -> dict:
        return anthropic_quality(prompt, api_key=key)

    return examine


class QualityUnavailable(Exception):
    pass


def _filing_system() -> str:
    from quantive.agents.load import PROMPTS, read_system_file

    return read_system_file(PROMPTS / "filing.md")


def anthropic_quality(prompt: str, api_key: str, client: httpx.Client | None = None, name: str = STORY_MODEL) -> _Draft:
    body = {
        "model": name,
        "max_tokens": 1200,
        "thinking": {"type": "between_tools"},
        "output_config": {
            "effort": "medium",
            "format": {"type": "json_schema", "schema": strict_schema(_Draft)},
        },
        "system": _filing_system(),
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
    return _Draft.model_validate(_parse_message(response))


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
