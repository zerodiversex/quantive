from datetime import date
from typing import Protocol

from quantive.data.statements import RawFinancials


class AsOfNotSupported(Exception):
    """Current statements cannot answer a historical as-of date."""


class FundamentalsProvider(Protocol):
    def snapshot(self, ticker: str, as_of: date | None = None) -> RawFinancials:
        """Return statements known on as_of. None means the latest pull."""


def require_current(as_of: date | None, today: date | None = None) -> None:
    if as_of is None:
        return
    current = today or date.today()
    if as_of != current:
        raise AsOfNotSupported(
            "This provider only has current statements. "
            "A past as_of needs a point-in-time source, or the backtest would use restated numbers."
        )
