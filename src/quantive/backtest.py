"""Compare a past label with the current one. Current statements are refused."""

import json
from datetime import date
from pathlib import Path

from quantive.assemble import build_features
from quantive.classify import classify
from quantive.data.provider import AsOfNotSupported
from quantive.models import ClassificationRow

BLOCKED = (
    "This provider only has current statements. "
    "A past as_of needs a point-in-time source, or the backtest would use restated numbers."
)
PROBE = date(2019, 1, 1)


def run_backtest(provider, fx, rows: list[ClassificationRow], output_dir: Path) -> str:
    """Write backtest.json. A provider without point_in_time is not asked for a past date."""
    if provider is None or not getattr(provider, "point_in_time", False):
        return _write(output_dir, {"status": "blocked", "look_ahead": "refused", "reason": BLOCKED})
    compared: list[dict] = []
    for row in rows:
        if row.error:
            continue
        try:
            raw = provider.snapshot(row.ticker, as_of=PROBE)
        except AsOfNotSupported as exc:
            return _write(
                output_dir,
                {"status": "blocked", "look_ahead": "refused", "reason": str(exc)},
            )
        rate = None
        if raw.market_cap is not None and fx is not None:
            rate = fx.eur_per_unit(raw.currency)
        past = classify(build_features(raw, rate))
        compared.append(
            {
                "ticker": row.ticker,
                "as_of": PROBE.isoformat(),
                "category_then": past.category.value,
                "category_now": row.category,
            }
        )
    return _write(
        output_dir,
        {
            "status": "compared",
            "look_ahead": "point_in_time",
            "reason": "Labels are compared. This does not measure returns.",
            "rows": compared,
        },
    )


def _write(output_dir: Path, payload: dict) -> str:
    path = output_dir / "backtest.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload), encoding="utf-8")
    from quantive.db import copy_saved

    copy_saved("backtest", "current", path, payload, output_dir)
    return str(payload["reason"])
