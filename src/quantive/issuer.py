"""Listing identity. An ISIN is stored only when the statement source provides one."""

from quantive.filings import ticker_suffix
from quantive.models import Issuer

EXCHANGES = {
    "DE": "Xetra",
    "F": "Frankfurt",
    "PA": "Euronext Paris",
    "MI": "Borsa Italiana",
    "AS": "Euronext Amsterdam",
    "BR": "Euronext Brussels",
    "MC": "BME",
    "LS": "Euronext Lisbon",
    "VI": "Vienna",
    "IR": "Euronext Dublin",
    "HE": "Nasdaq Helsinki",
    "ST": "Nasdaq Stockholm",
    "CO": "Nasdaq Copenhagen",
    "OL": "Oslo Bors",
    "SW": "SIX",
    "L": "London",
    "PR": "Prague",
    "WA": "Warsaw",
    "AT": "Athens",
    "BD": "Budapest",
}


COUNTRIES = {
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
    "SW": "CH",
    "L": "GB",
    "PR": "CZ",
    "WA": "PL",
    "AT": "GR",
    "BD": "HU",
}


def listing_country(ticker: str) -> str | None:
    return COUNTRIES.get(ticker_suffix(ticker))


def listing_identity(ticker: str, currency: str | None = None, isin: str | None = None) -> Issuer:
    suffix = ticker_suffix(ticker)
    return Issuer(
        ticker=ticker,
        isin=isin.strip() if isinstance(isin, str) and isin.strip() else None,
        exchange=EXCHANGES.get(suffix),
        currency=currency,
    )
