import json
from datetime import date
from pathlib import Path

import httpx


class FxRates:
    """Euros per one unit of listing currency. Rates are cached for the day."""

    def __init__(self, root: Path, getter=None) -> None:
        self.root = root
        self._getter = getter or frankfurter_rate

    def eur_per_unit(self, currency: str | None, day: date | None = None) -> float | None:
        if currency is None:
            return None
        code = _fx_code(currency)
        if code is None:
            return None
        if code == "EUR":
            return 1.0
        day = day or date.today()
        cached = self._read(code, day)
        if cached is not None:
            return cached
        try:
            rate = float(self._getter(code))
        except Exception:
            return None
        self._write(code, day, rate)
        return rate

    def _read(self, code: str, day: date) -> float | None:
        path = self.root / f"{code}_{day.isoformat()}.json"
        if not path.exists():
            return None
        payload = json.loads(path.read_text(encoding="utf-8"))
        return float(payload["eur_per_unit"])

    def _write(self, code: str, day: date, rate: float) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        path = self.root / f"{code}_{day.isoformat()}.json"
        path.write_text(json.dumps({"eur_per_unit": rate}), encoding="utf-8")


def frankfurter_rate(currency: str) -> float:
    response = httpx.get(
        "https://api.frankfurter.app/latest",
        params={"from": currency, "to": "EUR"},
        timeout=15,
    )
    response.raise_for_status()
    return float(response.json()["rates"]["EUR"])


def _fx_code(currency: str) -> str | None:
    raw = currency.strip()
    text = raw.upper()
    # Yahoo sometimes labels London prices in pence. Its market cap is in pounds.
    if text in {"GBP", "GBX"} or raw in {"GBp", "GBX"}:
        return "GBP"
    if len(text) == 3 and text.isalpha():
        return text
    return None
