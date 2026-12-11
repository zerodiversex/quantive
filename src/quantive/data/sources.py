"""Statement sources. A card is a catalog entry. The load step calls the plugged one."""

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from quantive.data.cache import JsonCache
from quantive.data.provider import require_current
from quantive.data.yahoo import YahooProvider


class UnknownSource(LookupError):
    """The run named a source that is not in the catalog."""


Adapter = Callable[[Path], object]


@dataclass(frozen=True)
class SourceCard:
    """One installed source. It has no prompt and no model."""

    id: str
    label: str
    current_only: bool
    adapter: Adapter
    note: str = ""
    credential: str = "none"


class SourceCatalog:
    def __init__(self) -> None:
        self._cards: dict[str, SourceCard] = {}

    def register(self, card: SourceCard) -> None:
        if card.id in self._cards:
            raise ValueError(f"{card.id} is already a source.")
        self._cards[card.id] = card

    def remove(self, source_id: str) -> None:
        self._cards.pop(source_id, None)

    def get(self, source_id: str) -> SourceCard | None:
        return self._cards.get(source_id)

    def cards(self) -> tuple[SourceCard, ...]:
        return tuple(self._cards.values())

    def build(self, source_id: str, output_dir: Path, key: str = ""):
        card = self.get(source_id)
        if card is None:
            known = ", ".join(item.id for item in self.cards()) or "none"
            raise UnknownSource(f"Unknown source: {source_id}. Known sources: {known}.")
        provider = card.adapter(output_dir)
        bind = getattr(provider, "use_key", None)
        if callable(bind):
            bind(key)
        if card.current_only:
            return _CurrentOnly(provider)
        return provider


class _CurrentOnly:
    """The card has no statement history. A past as_of fails before the download."""

    point_in_time = False

    def __init__(self, inner) -> None:
        self._inner = inner

    def snapshot(self, ticker: str, as_of=None):
        require_current(as_of)
        return self._inner.snapshot(ticker, as_of)


def yahoo_adapter(output_dir: Path):
    return YahooProvider(
        cache=JsonCache(output_dir / "cache", kind="yahoo_statements", output_dir=output_dir)
    )


def web_adapter(output_dir: Path):
    from quantive.data.web import WebProvider

    return WebProvider(
        cache=JsonCache(output_dir / "cache" / "web", kind="web_statements", output_dir=output_dir)
    )


def _later(source_id: str, label: str, credential: str, note: str) -> SourceCard:
    """A listed source. The key can be saved now. The statement download comes later."""

    def adapter(output_dir: Path):
        del output_dir
        return LaterProvider(label, credential)

    return SourceCard(
        id=source_id,
        label=label,
        current_only=True,
        adapter=adapter,
        note=note,
        credential=credential,
    )


class LaterProvider:
    def __init__(self, label: str, credential: str) -> None:
        self.label = label
        self.credential = credential
        self._key = ""

    def use_key(self, key: str) -> None:
        self._key = key.strip()

    def snapshot(self, ticker: str, as_of=None):
        del ticker, as_of
        if not self._key:
            if self.credential == "connector":
                raise LookupError(f"{self.label} needs a connector address. Add it on Sources.")
            if self.credential == "user_agent":
                raise LookupError(f"{self.label} needs a name and email. Add them on Sources.")
            raise LookupError(f"{self.label} needs an API key. Add it on Sources.")
        raise LookupError(f"{self.label} is plugged. The statement connector is not installed yet.")


def open_catalog() -> SourceCatalog:
    catalog = SourceCatalog()
    catalog.register(
        SourceCard(
            id="yahoo",
            label="Yahoo",
            current_only=True,
            adapter=yahoo_adapter,
            note="Free. Current statements from Yahoo Finance. A ticker already loaded today is reused. No key.",
            credential="none",
        )
    )
    catalog.register(
        SourceCard(
            id="web",
            label="Web search",
            current_only=True,
            adapter=web_adapter,
            note="Free with ANTHROPIC_API_KEY. Opens the annual report and copies published annual figures. A ticker already fetched today is reused. A figure the page does not state stays blank.",
            credential="none",
        )
    )
    listed = (
        _later(
            "edgar",
            "SEC EDGAR",
            "user_agent",
            "Free. US filings from EDGAR. The field is your name and email, which the SEC requires.",
        ),
        _later(
            "eodhd",
            "EODHD",
            "api_key",
            "Paid. Prices and fundamentals, including European exchanges. Hosted MCP.",
        ),
        _later(
            "fmp",
            "Financial Modeling Prep",
            "api_key",
            "Paid. Statements and filings. Official remote MCP.",
        ),
        _later(
            "datasets",
            "Financial Datasets",
            "api_key",
            "Paid. Annual statements taken from the filing. France is covered.",
        ),
        _later(
            "shamburg",
            "Shamburg",
            "api_key",
            "Paid. ESEF filings from the EU filing systems, in one line-item set.",
        ),
        _later(
            "openbb",
            "OpenBB",
            "connector",
            "Local OpenBB MCP. It exposes the provider you install. It does not host the data.",
        ),
        _later(
            "factset",
            "FactSet",
            "connector",
            "Contract API. Global fundamentals. The connector comes later.",
        ),
        _later(
            "bloomberg",
            "Bloomberg",
            "connector",
            "Contract API. The connector comes later.",
        ),
        _later(
            "lseg",
            "LSEG",
            "connector",
            "Contract API. The connector comes later.",
        ),
    )
    for card in listed:
        catalog.register(card)
    return catalog


SOURCES = open_catalog()
