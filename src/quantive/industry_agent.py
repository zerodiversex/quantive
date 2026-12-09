"""Name the playbook, the industry, and the sub-industry from the current description."""

from __future__ import annotations

import json

from quantive.agents.registry import record
from quantive.data.statements import RawFinancials
from quantive.models import ClassificationRow, IndustryDecision, IndustryOutput
from quantive.playbook import (
    AGENT_END_MARKETS,
    METRIC_MENU,
    PLAYBOOKS,
    canonical_playbook,
    description_hash,
    fallback_decision,
    keep_metrics,
    packet_text,
)
from quantive.story import anthropic_json, read_api_key


def assign_industry(
    row: ClassificationRow,
    raw: RawFinancials | None = None,
    stored: IndustryDecision | None = None,
    complete=None,
    spec=None,
) -> IndustryDecision:
    """Reuse a stored decision while the description is unchanged. Otherwise call the agent or the fallback."""
    industry = raw.industry if raw is not None else (row.inputs or {}).get("industry")
    summary = raw.business_summary if raw is not None else None
    if not isinstance(industry, str):
        industry = None
    digest = description_hash(industry, summary)
    if stored is not None and stored.description_hash == digest and stored.playbook in PLAYBOOKS:
        decision = stored.model_copy(update={"source": "stored"})
        row.industry_decision = decision
        if spec is not None:
            record(row, spec, "stored")
        return decision

    name = row.name or (raw.name if raw is not None else None)
    sector = raw.sector if raw is not None else row.sector
    text = packet_text(name, sector if isinstance(sector, str) else None, industry, summary)
    caller = complete if complete is not None else _live_complete()
    decision = _from_caller(
        caller,
        row.ticker,
        name,
        sector if isinstance(sector, str) else None,
        industry,
        summary,
        text,
        digest,
    )
    if decision is None:
        decision = fallback_decision(name, industry, summary)
        decision.description_hash = digest
    row.industry_decision = decision
    if spec is not None:
        record(row, spec, "model" if decision.source == "model" else "fallback")
    return decision


def _from_caller(caller, ticker, name, sector, industry, summary, text, digest) -> IndustryDecision | None:
    if caller is None:
        return None
    prompt = json.dumps(
        {
            "ticker": ticker,
            "name": name,
            "yahoo_sector": sector,
            "yahoo_industry": industry,
            "business_summary": summary or "",
            "metric_menu": list(METRIC_MENU),
        },
        default=str,
    )
    try:
        raw = caller(prompt)
    except Exception:
        return None
    try:
        draft = raw if isinstance(raw, IndustryOutput) else IndustryOutput.model_validate(raw)
    except (TypeError, ValueError):
        return None
    playbook = canonical_playbook(draft.playbook)
    if playbook is None or draft.end_market not in AGENT_END_MARKETS:
        return None
    if not draft.industry.strip() or not draft.sub_industry.strip():
        return None
    basis = " ".join(draft.basis.split())
    if len(basis) < 8 or basis.casefold() not in text.casefold():
        return None
    return IndustryDecision(
        playbook=playbook,
        industry=draft.industry.strip(),
        sub_industry=draft.sub_industry.strip(),
        end_market=draft.end_market,
        basis=basis,
        description_hash=digest,
        metrics=keep_metrics(draft.metrics, playbook, draft.end_market),
        source="model",
    )


def _live_complete():
    key = read_api_key()
    if not key:
        return None

    def complete(prompt: str) -> dict:
        from quantive.agents import resolve
        from quantive.agents.load import PROMPTS, read_system_file
        from quantive.story import STORY_MODEL

        spec = resolve("industry", ClassificationRow(ticker="card"))
        return anthropic_json(
            read_system_file(PROMPTS / "industry_v1.md"),
            IndustryOutput,
            prompt,
            api_key=key,
            name=spec.model or STORY_MODEL,
        )

    return complete
