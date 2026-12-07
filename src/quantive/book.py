"""Position weights. Caps are constants. Nothing in this module reads an agent's requested size."""

import json
from collections import defaultdict
from pathlib import Path

from quantive.models import BookLine, BookRecord, ClassificationRow
from quantive.screen import rank_rows

MAX_NAME = 0.04
MAX_CATEGORY = 0.25
MAX_SECTOR = 0.20
MAX_COUNTRY = 0.30
MAX_UNKNOWN_COUNTRY = 0.10
NO_ADV_CAP = 0.01
MIN_HOLDINGS = 8

_CAPS = {
    "stalwart": 0.04,
    "fast_grower": 0.03,
    "slow_grower": 0.02,
    "cyclical": 0.02,
    "asset_play": 0.02,
    "turnaround": 0.015,
}


def name_cap(row: ClassificationRow) -> float:
    cap = _CAPS.get(row.category or "", 0.0)
    if row.category == "fast_grower" and "hot_growth" in row.flags:
        cap = 0.02
    cap = min(cap, MAX_NAME)
    if not _has_adv(row):
        cap = min(cap, NO_ADV_CAP)
    return cap


def build_book(rows: list[ClassificationRow]) -> BookRecord:
    """Assign weights in screen order. Caps are cut, never loosened."""
    by_ticker = {row.ticker: row for row in rows}
    order = [line.ticker for line in rank_rows(rows)]
    for row in rows:
        if row.ticker not in order:
            order.append(row.ticker)
    category_used: dict[str, float] = defaultdict(float)
    sector_used: dict[str, float] = defaultdict(float)
    country_used: dict[str, float] = defaultdict(float)
    unknown_used = 0.0
    lines: list[BookLine] = []
    for ticker in order:
        row = by_ticker[ticker]
        action = row.fund.action if row.fund is not None else None
        weight = 0.0
        if action == "initiate":
            weight = _room(row, category_used, sector_used, country_used, unknown_used)
            if weight > 0:
                category_used[row.category or ""] += weight
                sector_used[row.sector or "unknown"] += weight
                if row.country:
                    country_used[row.country] += weight
                else:
                    unknown_used += weight
        row.weight = weight
        lines.append(BookLine(ticker=ticker, weight=weight, category=row.category, action=action))
    held = sum(1 for line in lines if line.weight > 0)
    invested = sum(line.weight for line in lines)
    return BookRecord(
        status="under_diversified" if held < MIN_HOLDINGS else "ok",
        cash=round(1 - invested, 10),
        lines=lines,
    )


def write_book(output_dir: Path, book: BookRecord) -> Path:
    path = output_dir / "book.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = book.model_dump()
    path.write_text(json.dumps(payload), encoding="utf-8")
    from quantive.db import copy_saved

    copy_saved("book", "current", path, payload, output_dir)
    return path


def _room(
    row: ClassificationRow,
    category_used: dict[str, float],
    sector_used: dict[str, float],
    country_used: dict[str, float],
    unknown_used: float,
) -> float:
    cap = name_cap(row)
    cap = min(cap, MAX_CATEGORY - category_used[row.category or ""])
    cap = min(cap, MAX_SECTOR - sector_used[row.sector or "unknown"])
    if row.country:
        cap = min(cap, MAX_COUNTRY - country_used[row.country])
    else:
        cap = min(cap, MAX_UNKNOWN_COUNTRY - unknown_used)
    if cap <= 1e-12:
        return 0.0
    return round(cap, 10)


def _has_adv(row: ClassificationRow) -> bool:
    value = (row.inputs or {}).get("average_daily_value")
    return isinstance(value, (int, float)) and not isinstance(value, bool) and value > 0
