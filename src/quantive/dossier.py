"""Save the statements already loaded, and a short news file. Neither changes the category."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from datetime import date, datetime, timezone
from pathlib import Path

from quantive.data.statements import RawFinancials
from quantive.models import ClassificationRow

HEADLINE_LIMIT = 8
NEWS_FAILED = "News headlines could not be saved."


@dataclass(frozen=True)
class Headline:
    title: str
    publisher: str | None = None
    link: str | None = None
    published: str | None = None


def write_statements(output_dir: Path, raw: RawFinancials, pulled_on: date) -> Path:
    """Write the reported series from a snapshot that was already loaded."""
    payload = {
        "ticker": raw.ticker,
        "name": raw.name,
        "currency": raw.currency,
        "pulled_on": pulled_on.isoformat(),
        "diluted_eps": list(raw.diluted_eps or []),
        "total_revenue": list(raw.total_revenue or []),
        "operating_income": list(raw.operating_income or []),
        "net_income": list(raw.net_income or []),
        "cash": raw.cash,
        "total_debt": raw.total_debt,
        "equity": raw.equity,
        "free_cash_flow": list(raw.free_cash_flow or []),
        "ebitda": list(raw.ebitda or []),
        "shares": list(raw.shares or []),
        "debt_history": list(raw.debt_history or []),
        "lease_liabilities": raw.lease_liabilities,
        "minority_interest": raw.minority_interest,
        "project_finance_debt": raw.project_finance_debt,
        "isin": raw.isin,
    }
    path = _path(output_dir, raw.ticker, "statements.json")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload), encoding="utf-8")
    _copy("statements", raw.ticker, path, payload, output_dir)
    return path


def read_statements(output_dir: Path, ticker: str) -> dict:
    path = _path(output_dir, ticker, "statements.json")
    return json.loads(path.read_text(encoding="utf-8"))


def fetch_headlines(ticker: str, download=None) -> list[Headline]:
    """Return at most eight headlines. download replaces the Yahoo call in tests."""
    payload = (download or _yahoo_news)(ticker)
    return headlines_from_payload(payload)[:HEADLINE_LIMIT]


def write_news(output_dir: Path, ticker: str, headlines: list[Headline]) -> Path:
    payload = {"ticker": ticker, "headlines": [asdict(item) for item in headlines]}
    path = _path(output_dir, ticker, "news.json")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload), encoding="utf-8")
    _copy("news", ticker, path, payload, output_dir)
    return path


def read_news(output_dir: Path, ticker: str) -> dict:
    path = _path(output_dir, ticker, "news.json")
    return json.loads(path.read_text(encoding="utf-8"))


def write_record(output_dir: Path, row: ClassificationRow, last_run: dict | None = None) -> Path | None:
    """Copy a finished row. A failed load is skipped, and nothing is recalculated."""
    if row.error:
        return None
    payload = {
        "ticker": row.ticker,
        "name": row.name,
        "category": row.category,
        "flags": list(row.flags),
        "scores": row.scores.model_dump() if row.scores else None,
        "formula_version": row.scores.formula_version if row.scores else None,
        "research": _research_view(row),
        "issuer": row.issuer.model_dump() if row.issuer else None,
        "business": row.business.model_dump() if row.business else None,
        "growth": row.growth.model_dump() if row.growth else None,
        "review": row.review.model_dump() if row.review else None,
        "report": row.report.model_dump() if row.report else None,
        "inputs": row.inputs,
        "trace": list(row.trace),
        "confidence": row.confidence,
        "category_label": row.category_label,
        "peg": row.peg,
        "pegy": row.pegy,
        "pegy_band": row.pegy_band,
        "state": row.state.value if row.state is not None else None,
        "block_reason": row.block_reason,
        "claims": [item.model_dump() for item in row.claims],
        "research_confidence": row.research_confidence,
        "forensic": row.forensic.model_dump() if row.forensic else None,
        "classification_note": row.classification_note,
        "fund": row.fund.model_dump() if row.fund else None,
        "weight": row.weight,
        "sector": row.sector,
        "country": row.country,
        "industry_decision": row.industry_decision.model_dump() if row.industry_decision else None,
        "active_style": row.active_style,
        "styles": [item.model_dump() for item in row.styles],
        "agent_ids": [item.model_dump() for item in row.agent_ids],
        "statements": _existing(output_dir, row.ticker, "statements.json"),
        "news": _existing(output_dir, row.ticker, "news.json"),
        "evidence": write_evidence(output_dir, row),
        "last_run": last_run if last_run is not None else _prior_last_run(output_dir, row.ticker),
    }
    path = _path(output_dir, row.ticker, "record.json")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload), encoding="utf-8")
    _copy("record", row.ticker, path, payload, output_dir)
    return path


def read_record(output_dir: Path, ticker: str) -> dict:
    path = _path(output_dir, ticker, "record.json")
    return json.loads(path.read_text(encoding="utf-8"))


def read_json(output_dir: Path, ticker: str, name: str) -> dict | None:
    """Read one company file. A missing file stays missing."""
    path = _path(output_dir, ticker, name)
    if not path.exists():
        return None
    payload = json.loads(path.read_text(encoding="utf-8"))
    return payload if isinstance(payload, dict) else None


def stamp_last_run(output_dir: Path, ticker: str, last_run: dict) -> None:
    """Replace the run snapshot on a record that already exists."""
    path = _path(output_dir, ticker, "record.json")
    if not path.exists():
        return
    payload = json.loads(path.read_text(encoding="utf-8"))
    payload["last_run"] = last_run
    path.write_text(json.dumps(payload), encoding="utf-8")
    _copy("record", ticker, path, payload, output_dir)


def _prior_last_run(output_dir: Path, ticker: str) -> dict | None:
    path = _path(output_dir, ticker, "record.json")
    if not path.exists():
        return None
    payload = json.loads(path.read_text(encoding="utf-8"))
    last_run = payload.get("last_run") if isinstance(payload, dict) else None
    return last_run if isinstance(last_run, dict) else None


def write_evidence(output_dir: Path, row: ClassificationRow) -> str | None:
    """Store the accepted quotes. A row with no research file is skipped."""
    if row.research is None:
        return None
    payload = {
        "ticker": row.ticker,
        "source": row.research.source,
        "period_end": row.research.period_end,
        "quotes": [item.model_dump() for item in row.research.quotes],
        "claims": [item.model_dump() for item in row.claims],
        "half_year_note": row.research.half_year_note,
        "presentation_note": row.research.presentation_note,
    }
    path = _path(output_dir, row.ticker, "evidence.json")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload), encoding="utf-8")
    _copy("evidence", row.ticker, path, payload, output_dir)
    return path.relative_to(output_dir).as_posix()


def _research_view(row: ClassificationRow) -> dict | None:
    if row.research is None:
        return None
    return {
        "status": row.research.status,
        "note": row.research.note,
        "headlines": list(row.research.headlines),
        "source": row.research.source,
        "period_end": row.research.period_end,
        "quotes": [item.model_dump() for item in row.research.quotes],
        "half_year_note": row.research.half_year_note,
        "presentation_note": row.research.presentation_note,
    }


def _existing(output_dir: Path, ticker: str, name: str) -> str | None:
    path = _path(output_dir, ticker, name)
    if not path.exists():
        return None
    return path.relative_to(output_dir).as_posix()


def headlines_from_payload(payload: object) -> list[Headline]:
    if not isinstance(payload, list):
        return []
    found: list[Headline] = []
    for item in payload:
        if not isinstance(item, dict):
            continue
        content = item.get("content") if isinstance(item.get("content"), dict) else item
        title = _text(content.get("title") or item.get("title"))
        if not title:
            continue
        provider = content.get("provider")
        publisher = None
        if isinstance(provider, dict):
            publisher = _text(provider.get("displayName"))
        publisher = publisher or _text(content.get("publisher") or item.get("publisher"))
        link = _link(content.get("canonicalUrl")) or _link(content.get("clickThroughUrl"))
        link = link or _text(content.get("link") or item.get("link"))
        published = _text(content.get("pubDate")) or _epoch(item.get("providerPublishTime"))
        found.append(Headline(title=title, publisher=publisher, link=link, published=published))
    return found


def _yahoo_news(ticker: str) -> list:
    import yfinance as yf

    news = yf.Ticker(ticker).news
    return list(news or [])


def _copy(kind: str, key: str, path: Path, payload: object, root: Path) -> None:
    from quantive.db import copy_saved

    copy_saved(kind, key, path, payload, root)


def _path(output_dir: Path, ticker: str, name: str) -> Path:
    safe = ticker.replace("/", "_").replace("\\", "_")
    return output_dir / "companies" / safe / name


def _text(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    stripped = " ".join(value.split())
    return stripped or None


def _link(value: object) -> str | None:
    if isinstance(value, dict):
        return _text(value.get("url"))
    return _text(value)


def _epoch(value: object) -> str | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    try:
        moment = datetime.fromtimestamp(value, tz=timezone.utc)
    except (OverflowError, OSError, ValueError):
        return None
    return moment.date().isoformat()
