import json
from datetime import date
from pathlib import Path

from quantive.data.statements import RawFinancials

CACHE_SCHEMA = 2


class JsonCache:
    def __init__(self, root: Path) -> None:
        self.root = root

    def load(self, ticker: str, day: date) -> RawFinancials | None:
        path = self._path(ticker, day)
        if not path.exists():
            return None
        payload = json.loads(path.read_text(encoding="utf-8"))
        if payload.get("schema") != CACHE_SCHEMA:
            return None
        return RawFinancials.from_dict(payload)

    def store(self, ticker: str, day: date, raw: RawFinancials) -> None:
        path = self._path(ticker, day)
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = raw.to_dict()
        payload["schema"] = CACHE_SCHEMA
        path.write_text(json.dumps(payload), encoding="utf-8")

    def _path(self, ticker: str, day: date) -> Path:
        safe = ticker.replace("/", "_").replace("\\", "_")
        return self.root / safe / f"{day.isoformat()}.json"
