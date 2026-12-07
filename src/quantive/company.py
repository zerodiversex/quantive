"""Assemble one company page from the folder already on disk. This does not write."""

from pathlib import Path

from quantive.dossier import read_json, read_record
from quantive.pipeline import parse_tickers
from quantive.review import thesis_tracker
from quantive.score import emphasis_for


def load_company(output_dir: Path, ticker: str) -> dict | None:
    """Return the saved record with statements and news inlined. A missing record is None."""
    key = _key(ticker)
    if key is None:
        return None
    folder = output_dir / "companies" / key
    if not (folder / "record.json").exists():
        return None
    record = read_record(output_dir, key)
    record["statements"] = read_json(output_dir, key, "statements.json")
    record["news"] = read_json(output_dir, key, "news.json")
    record["emphasis"] = list(emphasis_for(record.get("category") if isinstance(record.get("category"), str) else None))
    record["thesis"] = thesis_tracker(record)
    return record


def _key(ticker: str) -> str | None:
    parsed = parse_tickers([ticker])
    if len(parsed) != 1:
        return None
    safe = parsed[0].replace("/", "_").replace("\\", "_")
    if not safe or safe in {".", ".."} or ".." in safe:
        return None
    return safe
