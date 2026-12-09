"""Pull named rows out of Yahoo statement frames. Most recent year first."""

from __future__ import annotations

import math
from typing import Any

from quantive.data.statements import RawFinancials


INCOME_FIELDS = {
    "diluted_eps": ("Diluted EPS", "Basic EPS"),
    "total_revenue": ("Total Revenue",),
    "operating_income": ("Operating Income",),
    "net_income": ("Net Income", "Net Income Common Stockholders"),
}

SHARE_ROWS = (
    "Diluted Average Shares",
    "Basic Average Shares",
    "Ordinary Shares Number",
    "Share Issued",
)

BALANCE_FIELDS = {
    "cash": (
        "Cash Cash Equivalents And Short Term Investments",
        "Cash And Cash Equivalents",
    ),
    "total_debt": ("Total Debt",),
    "equity": ("Stockholders Equity", "Common Stock Equity", "Total Equity Gross Minority Interest"),
    "inventory": ("Inventory",),
    "receivables": ("Receivables", "Accounts Receivable"),
}


def statements_from_frames(
    ticker: str,
    info: dict[str, Any] | None,
    income,
    balance,
    cashflow,
    fast: dict[str, Any] | None = None,
) -> RawFinancials:
    info = info or {}
    fast = fast or {}
    income_series = {field: series_from_frame(income, names) for field, names in INCOME_FIELDS.items()}
    balance_latest = {field: latest_from_frame(balance, names) for field, names in BALANCE_FIELDS.items()}
    dividends = latest_from_frame(cashflow, ("Cash Dividends Paid", "Common Stock Dividend Paid"))
    if dividends is not None:
        dividends = abs(dividends)
    shares = series_from_frame(income, SHARE_ROWS)
    if not any(value is not None for value in shares):
        shares = series_from_frame(balance, SHARE_ROWS)
    isin = info.get("isin")
    market_cap = _number(fast.get("market_cap"))
    if market_cap is None:
        market_cap = _number(info.get("marketCap"))
    currency = fast.get("currency") or info.get("currency") or info.get("financialCurrency")
    return RawFinancials(
        ticker=ticker,
        name=info.get("shortName") or info.get("longName"),
        industry=info.get("industry"),
        sector=info.get("sector"),
        currency=None if currency is None else str(currency),
        market_cap=market_cap,
        dividend_yield=_as_yield(info.get("dividendYield") or info.get("trailingAnnualDividendYield")),
        trailing_pe=_number(info.get("trailingPE")),
        price_to_book=_number(info.get("priceToBook")),
        held_percent_institutions=_number(info.get("heldPercentInstitutions")),
        held_percent_insiders=_number(info.get("heldPercentInsiders")),
        diluted_eps=_eps_or_derived(income, balance, income_series["diluted_eps"]),
        total_revenue=income_series["total_revenue"],
        operating_income=income_series["operating_income"],
        net_income=income_series["net_income"],
        cash=balance_latest["cash"],
        total_debt=balance_latest["total_debt"],
        equity=balance_latest["equity"],
        inventory=balance_latest["inventory"],
        receivables=balance_latest["receivables"],
        dividends_paid=dividends,
        isin=None if not isinstance(isin, str) or not isin.strip() else isin.strip(),
        free_cash_flow=_free_cash_flow(cashflow),
        ebitda=_ebitda(income, cashflow),
        shares=shares,
        debt_history=series_from_frame(balance, ("Total Debt",)),
        pretax_income=series_from_frame(income, ("Pretax Income",)),
        tax_provision=series_from_frame(income, ("Tax Provision",)),
        lease_liabilities=latest_from_frame(balance, ("Capital Lease Obligations",)),
        minority_interest=latest_from_frame(balance, ("Minority Interest",)),
        project_finance_debt=latest_from_frame(balance, ("Project Finance Debt",)),
        tangible_equity=_number(info.get("tangibleBookValue")),
        business_summary=_summary(info.get("longBusinessSummary")),
    )


def _free_cash_flow(cashflow) -> list[float | None]:
    reported = series_from_frame(cashflow, ("Free Cash Flow",))
    if any(value is not None for value in reported):
        return reported
    operating = _by_year(cashflow, ("Operating Cash Flow", "Cash Flow From Continuing Operating Activities"))
    capex = _by_year(cashflow, ("Capital Expenditure",))
    years = sorted(set(operating) & set(capex), reverse=True)
    derived: list[float | None] = []
    for year in years:
        spent = capex[year]
        if spent is None or operating[year] is None:
            derived.append(None)
        elif spent < 0:
            derived.append(operating[year] + spent)
        else:
            derived.append(operating[year] - spent)
    return derived


def _ebitda(income, cashflow) -> list[float | None]:
    reported = series_from_frame(income, ("EBITDA", "Normalized EBITDA"))
    if any(value is not None for value in reported):
        return reported
    operating = _by_year(income, ("Operating Income",))
    depreciation = _by_year(
        cashflow,
        ("Depreciation And Amortization", "Depreciation Amortization Depletion", "Reconciled Depreciation"),
    )
    years = sorted(set(operating) & set(depreciation), reverse=True)
    derived: list[float | None] = []
    for year in years:
        profit = operating[year]
        charge = depreciation[year]
        if profit is None or charge is None:
            derived.append(None)
        else:
            derived.append(profit + abs(charge))
    return derived


def _by_year(frame, names: tuple[str, ...]) -> dict[int, float | None]:
    found: dict[int, float | None] = {}
    for column, value in _dated(frame, names):
        year = _year(column)
        if year is None:
            continue
        found[year] = value
    return found


def _eps_or_derived(income, balance, reported: list[float | None]) -> list[float | None]:
    """European statements often omit an EPS row. Net income over the share count is the stand-in."""
    if any(value is not None for value in reported):
        return reported
    earnings = _dated(income, ("Net Income Common Stockholders", "Net Income"))
    shares = _dated(income, SHARE_ROWS) or _dated(balance, SHARE_ROWS)
    shares_by_year: dict[int, float] = {}
    for column, value in shares:
        year = _year(column)
        if year is not None and value not in (None, 0):
            shares_by_year[year] = value
    derived: list[float | None] = []
    for column, value in earnings:
        count = shares_by_year.get(_year(column) or -1)
        if value is None or not count:
            derived.append(None)
        else:
            derived.append(value / count)
    return derived


def _dated(frame, names: tuple[str, ...]) -> list[tuple[Any, float | None]]:
    if frame is None or getattr(frame, "empty", True):
        return []
    index = {str(label).strip().lower(): label for label in frame.index}
    row_label = None
    for name in names:
        row_label = index.get(name.lower())
        if row_label is not None:
            break
    if row_label is None:
        return []
    row = frame.loc[row_label]
    return [(column, _number(row[column])) for column in sorted(frame.columns, reverse=True)]


def _year(column: Any) -> int | None:
    year = getattr(column, "year", None)
    if year is None:
        return None
    return int(year)


def series_from_frame(frame, names: tuple[str, ...]) -> list[float | None]:
    if frame is None or getattr(frame, "empty", True):
        return []
    columns = sorted(frame.columns, reverse=True)
    index = {str(label).strip().lower(): label for label in frame.index}
    row_label = None
    for name in names:
        row_label = index.get(name.lower())
        if row_label is not None:
            break
    if row_label is None:
        return []
    row = frame.loc[row_label]
    return [_number(row[column]) for column in columns]


def latest_from_frame(frame, names: tuple[str, ...]) -> float | None:
    values = series_from_frame(frame, names)
    return values[0] if values else None


def _as_yield(value) -> float | None:
    number = _number(value)
    if number is None:
        return None
    # Some Yahoo payloads already use a fraction. Values above 25% are treated as percents.
    if number > 0.25:
        return number / 100
    return number


def _number(value: Any) -> float | None:
    if value is None:
        return None
    try:
        if isinstance(value, str) and not value.strip():
            return None
        number = float(value)
    except (TypeError, ValueError):
        return None
    if math.isnan(number) or math.isinf(number):
        return None
    return number


def _summary(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    text = " ".join(value.split())
    return text or None
