"""One structured model call after classify(). The category is already decided."""

from __future__ import annotations

import json
import os
import re
from collections.abc import Callable
from pathlib import Path
from typing import TypeVar

import httpx
from pydantic import BaseModel, ValidationError

from quantive.categories import CATEGORY_LABELS
from quantive.models import ClassificationRow, Story

STORY_MODEL = "claude-sonnet-5-5"
KNOWN_MODELS = frozenset({STORY_MODEL})
ANTHROPIC_VERSION = "2026-10-21"
ANTHROPIC_URL = "https://api.anthropic.com/v1/messages"
GROWTH_WINDOW_YEARS = 3

_NUMBER = re.compile(r"-?\d+(?:\.\d+)?")
_ASSIGN = re.compile(
    r"(?<!not )(?:category is|label is|classified as|should be) (?:a |an )?([A-Za-z]+(?: [A-Za-z]+){0,2})",
    re.IGNORECASE,
)


class StoryDraft(BaseModel):
    headline: str
    story: str
    split: str = ""


T = TypeVar("T", bound=BaseModel)
_SCHEMA_DROP = {"title", "description", "default", "examples", "$defs", "$schema"}


def strict_schema(model: type[BaseModel]) -> dict:
    """The Anthropic schema for one model. Every field is required and nothing extra is allowed."""
    raw = model.model_json_schema()
    schema = _strict_node(raw, raw.get("$defs", {}))
    if not isinstance(schema, dict):
        raise TypeError("A response schema must be an object.")
    return schema


def _strict_node(node: object, defs: dict) -> object:
    if isinstance(node, list):
        return [_strict_node(item, defs) for item in node]
    if not isinstance(node, dict):
        return node
    if "$ref" in node:
        name = str(node["$ref"]).rsplit("/", 1)[-1]
        return _strict_node(defs[name], defs)
    cleaned: dict = {}
    for key, value in node.items():
        if key in _SCHEMA_DROP:
            continue
        if key == "properties" and isinstance(value, dict):
            cleaned[key] = {name: _strict_node(item, defs) for name, item in value.items()}
        elif key in {"anyOf", "allOf", "oneOf"} and isinstance(value, list):
            cleaned[key] = [_strict_node(item, defs) for item in value]
        elif key in {"items", "additionalProperties"}:
            cleaned[key] = _strict_node(value, defs)
        else:
            cleaned[key] = value
    if cleaned.get("type") == "object" or "properties" in cleaned:
        cleaned["type"] = "object"
        cleaned["additionalProperties"] = False
        cleaned["required"] = list(cleaned.get("properties") or {})
    return cleaned


def write_story(
    row: ClassificationRow,
    complete: Callable[[str], dict] | None = None,
) -> Story:
    """Return a story for a finished row. A rejected draft is not returned as prose."""
    if row.error or not row.category:
        return Story(status="skipped", note="No classification to explain.")
    caller = complete or _live_complete()
    name = _story_model(row)
    if caller is None:
        return Story(
            status="skipped",
            model=name,
            note="ANTHROPIC_API_KEY is not set.",
            draft="fallback",
        )

    prompt = _prompt(row)
    note = "The story was empty."
    for attempt in range(2):
        try:
            raw = caller(prompt)
            draft = StoryDraft.model_validate(raw)
        except (StoryUnavailable, ValidationError, TypeError, ValueError) as exc:
            return Story(status="unavailable", model=name, note=str(exc), draft="fallback")
        prose = " ".join(part for part in (draft.headline, draft.story, draft.split) if part)
        problems = _problems(prose, row)
        if draft.headline.strip() and draft.story.strip() and not problems:
            return Story(
                status="written",
                model=name,
                headline=draft.headline.strip(),
                story=draft.story.strip(),
                split=draft.split.strip() or None,
                draft="model" if attempt == 0 else "rewritten",
            )
        note = " ".join(problems) if problems else _card(row).rewrite
        prompt = _prompt(row) + "\n\nRewrite. " + note
    return Story(status="rejected", model=name, note=note, draft="fallback")


def anthropic_json(
    system: str,
    model: type[T],
    prompt: str,
    api_key: str,
    client: httpx.Client | None = None,
    name: str = STORY_MODEL,
) -> T:
    """One structured call. The model is the schema and the parser."""
    body = {
        "model": name,
        "max_tokens": 1200,
        "thinking": {"type": "between_tools"},
        "output_config": {
            "effort": "medium",
            "format": {"type": "json_schema", "schema": strict_schema(model)},
        },
        "system": system,
        "messages": [{"role": "user", "content": prompt}],
    }
    headers = {
        "x-api-key": api_key,
        "anthropic-version": ANTHROPIC_VERSION,
        "content-type": "application/json",
    }
    if client is None:
        with httpx.Client(timeout=45) as owned:
            response = owned.post(ANTHROPIC_URL, headers=headers, json=body)
    else:
        response = client.post(ANTHROPIC_URL, headers=headers, json=body)
    return model.model_validate(_parse_message(response))


def anthropic_complete(prompt: str, api_key: str, client: httpx.Client | None = None) -> StoryDraft:
    row = ClassificationRow(ticker="card")
    return anthropic_json(
        _card(row).system,
        StoryDraft,
        prompt,
        api_key,
        client,
        name=_story_model(row),
    )


class StoryUnavailable(Exception):
    pass


def _live_complete() -> Callable[[str], dict] | None:
    key = read_api_key()
    if not key:
        return None

    def complete(prompt: str) -> dict:
        return anthropic_complete(prompt, api_key=key)

    return complete


def read_api_key() -> str | None:
    found = os.environ.get("ANTHROPIC_API_KEY", "").strip()
    if found:
        return found
    for name in (".env", ".env.local"):
        path = Path.cwd() / name
        if not path.is_file():
            continue
        for line in path.read_text(encoding="utf-8").splitlines():
            stripped = line.strip()
            if not stripped or stripped.startswith("#") or "=" not in stripped:
                continue
            key, value = stripped.split("=", 1)
            if key.strip() == "ANTHROPIC_API_KEY":
                return value.strip().strip('"').strip("'") or None
    return None


def _story_model(row: ClassificationRow) -> str:
    from quantive.agents import resolve

    spec = resolve("story", row)
    return spec.model or STORY_MODEL


def _card(row: ClassificationRow):
    from quantive.agents import resolve
    from quantive.agents.load import PROMPTS, read_prompt_file

    spec = resolve("story", row)
    if spec.prompts is not None:
        return spec.prompts
    return read_prompt_file(PROMPTS / "story_v1.md")


def _prompt(row: ClassificationRow) -> str:
    payload = {
        "ticker": row.ticker,
        "name": row.name,
        "category": row.category,
        "category_label": row.category_label,
        "confidence": row.confidence,
        "flags": row.flags,
        "playbook": row.industry_decision.playbook if row.industry_decision else None,
        "industry": row.industry_decision.industry if row.industry_decision else None,
        "sub_industry": row.industry_decision.sub_industry if row.industry_decision else None,
        "peg": row.peg,
        "pegy": row.pegy,
        "pegy_band": row.pegy_band,
        "trace": row.trace,
        "inputs": row.inputs,
    }
    return _card(row).base + "\n" + json.dumps(payload, default=str)


def _parse_message(response: httpx.Response) -> dict:
    try:
        payload = response.json()
    except json.JSONDecodeError as exc:
        raise StoryUnavailable("Claude returned a response that was not JSON.") from exc
    if response.status_code >= 400:
        error = payload.get("error") if isinstance(payload, dict) else None
        message = error.get("message") if isinstance(error, dict) else None
        detail = message or f"HTTP {response.status_code}"
        raise StoryUnavailable(detail)
    blocks = payload.get("content") if isinstance(payload, dict) else None
    texts = [
        block.get("text", "")
        for block in blocks or []
        if isinstance(block, dict) and block.get("type") == "text" and block.get("text")
    ]
    if not texts:
        raise StoryUnavailable("Claude returned no story text.")
    try:
        parsed = json.loads(texts[-1])
    except json.JSONDecodeError as exc:
        raise StoryUnavailable("Claude returned text that was not the story schema.") from exc
    if not isinstance(parsed, dict):
        raise StoryUnavailable("Claude returned text that was not the story schema.")
    return parsed


def _problems(prose: str, row: ClassificationRow) -> list[str]:
    problems: list[str] = []
    invented = _invented_numbers(prose, _allowed_numbers(row))
    if invented:
        shown = ", ".join(invented[:6])
        problems.append(f"These figures are not in the snapshot: {shown}.")
    other = _other_category(prose, row.category_label or "")
    if other:
        problems.append(
            f"The category is {row.category_label}. Do not assign {other}."
        )
    return problems


def _other_category(prose: str, label: str) -> str | None:
    assigned = label.casefold()
    for match in _ASSIGN.finditer(prose):
        named = " ".join(match.group(1).split())
        for candidate in CATEGORY_LABELS.values():
            if candidate.casefold() in named.casefold() and candidate.casefold() != assigned:
                return candidate
    return None


def _invented_numbers(prose: str, allowed: list[float]) -> list[str]:
    invented: list[str] = []
    for token in _numbers_in_text(prose):
        value = float(token)
        if any(_close(value, candidate) for candidate in allowed):
            continue
        invented.append(token)
    return invented


def _allowed_numbers(row: ClassificationRow) -> list[float]:
    found: list[float] = [float(GROWTH_WINDOW_YEARS)]
    payload = {
        "peg": row.peg,
        "pegy": row.pegy,
        "inputs": row.inputs,
        "trace": row.trace,
        "flags": row.flags,
        "confidence": row.confidence,
        "category_label": row.category_label,
    }
    _collect(payload, found)
    allowed: list[float] = []
    for value in found:
        for scale in (1, 100, 1e-6, 1e-9):
            allowed.append(value * scale)
    return allowed


def _collect(value: object, found: list[float]) -> None:
    if isinstance(value, bool) or value is None:
        return
    if isinstance(value, (int, float)):
        found.append(float(value))
        return
    if isinstance(value, str):
        for token in _numbers_in_text(value):
            found.append(float(token))
        return
    if isinstance(value, dict):
        for item in value.values():
            _collect(item, found)
        return
    if isinstance(value, list):
        for item in value:
            _collect(item, found)


def _numbers_in_text(text: str) -> list[str]:
    flattened = re.sub(r"(?<=\d),(?=\d)", "", text)
    return _NUMBER.findall(flattened)


def _close(found: float, candidate: float) -> bool:
    return abs(found - candidate) <= max(0.051, abs(candidate) * 0.03)
