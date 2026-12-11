"""One ESEF annual report from filings.xbrl.org. The model does not browse."""

from __future__ import annotations

import html
import json
import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import httpx

from quantive.models import ClassificationRow

INDEX_URL = "https://filings.xbrl.org/api/filings"
ORIGIN = "https://filings.xbrl.org"
TEXT_LIMIT = 60_000
CACHE_SCHEMA = 1

# Yahoo suffixes for developed Europe. Swiss listings are not in this index.
SUFFIX_COUNTRY = {
    "DE": "DE",
    "F": "DE",
    "PA": "FR",
    "MI": "IT",
    "AS": "NL",
    "BR": "BE",
    "MC": "ES",
    "LS": "PT",
    "VI": "AT",
    "IR": "IE",
    "HE": "FI",
    "ST": "SE",
    "CO": "DK",
    "OL": "NO",
    "PR": "CZ",
    "WA": "PL",
    "AT": "GR",
    "BD": "HU",
    "L": "GB",
}

_SKIP = frozenset(
    {
        "AG",
        "SA",
        "SE",
        "PLC",
        "NV",
        "SPA",
        "SRL",
        "GMBH",
        "THE",
        "AND",
        "GROUP",
        "HOLDING",
        "HOLDINGS",
        "COMPANY",
        "CORP",
        "CORPORATION",
        "INC",
        "LTD",
        "LIMITED",
        "SOCIETE",
        "SOCIÉTÉ",
        "ANONYME",
        "AKTIEBOLAG",
        "AKTIENGESELLSCHAFT",
        "OYJ",
        "ASA",
        "AB",
        "PUBL",
        "SCA",
        "REIT",
    }
)


class FilingMissing(Exception):
    """The index was asked and no single report could be used."""


@dataclass(frozen=True)
class FilingText:
    text: str
    period_end: str
    entity: str


def ticker_suffix(ticker: str) -> str:
    if "." not in ticker:
        return ""
    return ticker.rsplit(".", 1)[-1].upper()


def outside_index_note(ticker: str) -> str | None:
    """A reason to skip the index. None means the suffix has a country code."""
    suffix = ticker_suffix(ticker)
    if suffix == "SW":
        return "Swiss listings are outside this index."
    if suffix not in SUFFIX_COUNTRY:
        return "This listing is outside the ESEF index."
    return None


def distinctive_token(name: str) -> str | None:
    """The longest real word in the company name. Legal suffixes are ignored."""
    cleaned = name.replace("'", "").replace("’", "").replace("`", "")
    words = re.findall(r"[A-Za-zÀ-ÖØ-öø-ÿ]{3,}", cleaned)
    kept = [word for word in words if word.upper() not in _SKIP]
    if not kept:
        return None
    return max(kept, key=len)


class EsefReader:
    """Look up one inline annual report and return a bounded text excerpt."""

    def __init__(self, cache_dir: Path | None = None, get=None, today=None) -> None:
        self.cache_dir = cache_dir
        self._get = get or _download
        self._today = today or date.today

    def __call__(self, row: ClassificationRow) -> FilingText:
        country = SUFFIX_COUNTRY.get(ticker_suffix(row.ticker))
        token = distinctive_token(row.name or "")
        if not country or not token:
            raise FilingMissing("No ESEF filing was searched.")
        payload = self._search(country, token)
        entity_name, filing = _one_entity(payload, token, country, self._today())
        period_end = filing["attributes"]["period_end"]
        cached = self._load(row.ticker, period_end)
        if cached is not None:
            return cached
        report = filing["attributes"].get("report_url")
        if not report:
            raise FilingMissing(f"No ESEF filing matched {token} in {country}.")
        try:
            response = self._get(_absolute(report))
            response.raise_for_status()
            text = html_to_text(response.text)
        except FilingMissing:
            raise
        except Exception as exc:
            raise FilingMissing("The filing could not be read.") from exc
        if not text:
            raise FilingMissing("The filing could not be read.")
        found = FilingText(text=text, period_end=period_end, entity=entity_name)
        self._store(row.ticker, found)
        return found

    def half_year(self, row: ClassificationRow) -> FilingText:
        """The latest filing whose period month is not the annual period month."""
        country = SUFFIX_COUNTRY.get(ticker_suffix(row.ticker))
        token = distinctive_token(row.name or "")
        if not country or not token:
            raise FilingMissing("No half-year report was in the index.")
        payload = self._search(country, token)
        entity_name, filings = _entity_filings(payload, token, country, self._today())
        annual = max(filings, key=lambda item: (item.get("attributes") or {}).get("period_end") or "")
        annual_end = (annual.get("attributes") or {}).get("period_end") or ""
        annual_month = annual_end[5:7]
        candidates = []
        for filing in filings:
            period = (filing.get("attributes") or {}).get("period_end") or ""
            if len(period) < 7 or period[5:7] == annual_month:
                continue
            candidates.append(filing)
        if not candidates:
            raise FilingMissing("No half-year report was in the index.")
        filing = max(candidates, key=lambda item: (item.get("attributes") or {}).get("period_end") or "")
        period_end = filing["attributes"]["period_end"]
        cached = self._load(row.ticker, period_end)
        if cached is not None:
            return cached
        report = filing["attributes"].get("report_url")
        if not report:
            raise FilingMissing("No half-year report was in the index.")
        try:
            response = self._get(_absolute(report))
            response.raise_for_status()
            text = html_to_text(response.text)
        except FilingMissing:
            raise
        except Exception as exc:
            raise FilingMissing("The half-year report could not be read.") from exc
        if not text:
            raise FilingMissing("The half-year report could not be read.")
        found = FilingText(text=text, period_end=period_end, entity=entity_name)
        self._store(row.ticker, found)
        return found

    def _search(self, country: str, token: str) -> dict:
        queries = [token]
        titled = token[:1].upper() + token[1:].lower()
        if titled not in queries:
            queries.append(titled)
        last: dict = {"data": [], "included": []}
        for query in queries:
            params = {
                "filter": json.dumps(
                    [
                        {"name": "country", "op": "eq", "val": country},
                        {"name": "entity.name", "op": "contains", "val": query},
                    ]
                ),
                "include": "entity",
                "sort": "-period_end",
                "page[size]": "20",
            }
            try:
                response = self._get(INDEX_URL, params)
                response.raise_for_status()
                last = response.json()
            except FilingMissing:
                raise
            except Exception as exc:
                raise FilingMissing("The filing index did not respond.") from exc
            if isinstance(last, dict) and last.get("data"):
                return last
        return last if isinstance(last, dict) else {"data": [], "included": []}

    def _load(self, ticker: str, period_end: str) -> FilingText | None:
        path = self._path(ticker, period_end)
        if path is None or not path.exists():
            return None
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return None
        if payload.get("schema") != CACHE_SCHEMA or not payload.get("text"):
            return None
        return FilingText(
            text=payload["text"],
            period_end=period_end,
            entity=payload.get("entity") or "",
        )

    def _store(self, ticker: str, found: FilingText) -> None:
        path = self._path(ticker, found.period_end)
        if path is None:
            return
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "schema": CACHE_SCHEMA,
            "text": found.text,
            "entity": found.entity,
            "period_end": found.period_end,
        }
        path.write_text(json.dumps(payload), encoding="utf-8")

    def _path(self, ticker: str, period_end: str) -> Path | None:
        if self.cache_dir is None:
            return None
        safe = ticker.replace("/", "_").replace("\\", "_")
        return self.cache_dir / "filings" / safe / f"{period_end}.json"


def html_to_text(raw: str) -> str:
    """Plain text. A heading stays on its own line so the report can be split later."""
    without = re.sub(r"(?is)<(script|style)\b[^>]*>.*?</\1>", " ", raw)
    without = re.sub(r"(?is)<h[1-6]\b[^>]*>(.*?)</h[1-6]>", _heading_line, without)
    without = re.sub(r"(?s)<[^>]+>", " ", without)
    lines = [" ".join(html.unescape(line).split()) for line in without.splitlines()]
    flat = "\n".join(line for line in lines if line)
    return flat[:TEXT_LIMIT]


def _heading_line(match: re.Match) -> str:
    title = " ".join(html.unescape(re.sub(r"(?s)<[^>]+>", " ", match.group(1))).split())
    if not title:
        return " "
    return f"\n\n# {title}\n\n"


def _entity_filings(payload: dict, token: str, country: str, today: date) -> tuple[str, list[dict]]:
    names = {
        item.get("id"): (item.get("attributes") or {}).get("name") or ""
        for item in payload.get("included") or []
        if isinstance(item, dict) and item.get("type") == "entity"
    }
    grouped: dict[str, dict] = {}
    for filing in payload.get("data") or []:
        if not isinstance(filing, dict):
            continue
        attributes = filing.get("attributes") or {}
        period = attributes.get("period_end") or ""
        if not attributes.get("report_url") or not _plausible(period, today):
            continue
        relation = ((filing.get("relationships") or {}).get("entity") or {}).get("data") or {}
        entity_id = relation.get("id")
        name = names.get(entity_id) or ""
        if not entity_id or not _word_in(token, name):
            continue
        bucket = grouped.setdefault(entity_id, {"name": name, "filings": []})
        bucket["filings"].append(filing)
    if len(grouped) == 0:
        raise FilingMissing(f"No ESEF filing matched {token} in {country}.")
    if len(grouped) > 1:
        raise FilingMissing(f"More than one filing entity matched {token}.")
    bucket = next(iter(grouped.values()))
    return bucket["name"], bucket["filings"]


def _one_entity(payload: dict, token: str, country: str, today: date) -> tuple[str, dict]:
    name, filings = _entity_filings(payload, token, country, today)
    filing = max(filings, key=lambda item: (item.get("attributes") or {}).get("period_end") or "")
    return name, filing


def _plausible(period_end: str, today: date) -> bool:
    try:
        year = int(str(period_end)[:4])
    except ValueError:
        return False
    return 1990 <= year <= today.year


def _word_in(token: str, name: str) -> bool:
    return re.search(rf"(?<![\w]){re.escape(token)}(?![\w])", name, re.IGNORECASE) is not None


def _absolute(path: str) -> str:
    if path.startswith("http://") or path.startswith("https://"):
        return path
    if not path.startswith("/"):
        path = "/" + path
    return ORIGIN + path


def _download(url: str, params: dict | None = None) -> httpx.Response:
    headers = {"User-Agent": "Quantive", "Accept": "application/json, text/html"}
    with httpx.Client(timeout=60, headers=headers, follow_redirects=True) as client:
        return client.get(url, params=params)
