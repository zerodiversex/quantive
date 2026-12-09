"""Rank saved rows. This does not rescore them."""

import json
from pathlib import Path

from quantive.models import ClassificationRow, ScreenLine


def rank_rows(rows: list[ClassificationRow]) -> list[ScreenLine]:
    kept = [row for row in rows if not row.error]
    ordered = sorted(kept, key=_key)
    return [
        ScreenLine(
            rank=index,
            ticker=row.ticker,
            category=row.category,
            valuation=row.scores.valuation.score if row.scores else None,
            financials=row.scores.financials.score if row.scores else None,
            pegy=row.pegy,
            pegy_band=row.pegy_band,
        )
        for index, row in enumerate(ordered, start=1)
    ]


def write_screen(output_dir: Path, lines: list[ScreenLine]) -> Path:
    path = output_dir / "screen.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = [line.model_dump() for line in lines]
    path.write_text(json.dumps(payload), encoding="utf-8")
    from quantive.db import copy_saved

    copy_saved("screen", "current", path, payload, output_dir)
    return path


def _key(row: ClassificationRow) -> tuple:
    valuation = row.scores.valuation.score if row.scores else None
    financials = row.scores.financials.score if row.scores else None
    return (valuation is None, -(valuation or 0), financials is None, -(financials or 0), row.ticker)
