from quantive.data.statements import RawFinancials
from quantive.features import FeatureSnapshot
from quantive.rules import growth_rate_for_pegy, industry_class


def build_features(raw: RawFinancials, eur_per_unit: float | None) -> FeatureSnapshot:
    eps = list(raw.diluted_eps or [])
    revenue = list(raw.total_revenue or [])
    operating = list(raw.operating_income or [])
    market_cap_eur = None
    fx_missing = False
    if raw.market_cap is not None:
        if eur_per_unit is None:
            fx_missing = True
        else:
            market_cap_eur = raw.market_cap * eur_per_unit

    debt = _obligations(raw)
    net_cash = None
    net_cash_ratio = None
    if raw.cash is not None and debt is not None:
        net_cash = raw.cash - debt
        if raw.market_cap not in (None, 0):
            net_cash_ratio = net_cash / raw.market_cap

    price_to_book = raw.price_to_book
    if price_to_book is None and raw.equity not in (None, 0) and raw.market_cap not in (None, 0):
        price_to_book = raw.market_cap / raw.equity

    debt_to_equity = None
    if debt is not None and raw.equity not in (None, 0):
        debt_to_equity = debt / raw.equity

    payout = None
    latest_net = (raw.net_income or [None])[0]
    if raw.dividends_paid is not None and latest_net not in (None, 0) and latest_net > 0:
        payout = raw.dividends_paid / latest_net

    revenue_latest = revenue[0] if revenue else None
    operating_latest = operating[0] if operating else None
    margin = None
    if operating_latest is not None and revenue_latest not in (None, 0):
        margin = operating_latest / revenue_latest
    eps_cagr_3y = _cagr(eps, years=3)
    revenue_cagr_3y = _cagr(revenue, years=3)
    eps_growth_latest = _yoy(eps)
    roic, roic_note = _roic(raw, debt)
    ebitda = _latest(raw.ebitda)
    net_debt = _net_debt(raw.cash, debt)
    inventory_days = None
    if raw.inventory is not None and revenue_latest not in (None, 0) and revenue_latest > 0:
        inventory_days = raw.inventory / revenue_latest * 365
    net_debt_to_ebitda = None
    if net_debt is not None and ebitda not in (None, 0):
        net_debt_to_ebitda = net_debt / ebitda

    return FeatureSnapshot(
        ticker=raw.ticker,
        name=raw.name,
        industry=raw.industry,
        sector=raw.sector,
        annual_years=max(len(eps), len(revenue)),
        eps_cagr_3y=eps_cagr_3y,
        revenue_cagr_3y=revenue_cagr_3y,
        eps_cagr_5y=_cagr(eps, years=5),
        revenue_cagr_5y=_cagr(revenue, years=5),
        eps_growth_latest=eps_growth_latest,
        revenue_growth_latest=_yoy(revenue),
        growth_rate_used=growth_rate_for_pegy(eps_cagr_3y, revenue_cagr_3y, eps_growth_latest),
        industry_class=industry_class(raw.industry),
        price=_price(raw, eps),
        eps_latest=eps[0] if eps else None,
        operating_income_latest=operating_latest,
        revenue_latest=revenue_latest,
        earnings_cv=_coefficient_of_variation(operating),
        market_cap_eur=market_cap_eur,
        fx_missing=fx_missing,
        currency=raw.currency,
        dividend_yield=raw.dividend_yield,
        trailing_pe=raw.trailing_pe,
        price_to_book=price_to_book,
        net_cash_to_market_cap=net_cash_ratio,
        payout_ratio=payout,
        debt_to_equity=debt_to_equity,
        total_cash=raw.cash,
        total_debt=debt,
        equity=raw.equity,
        operating_margin=margin,
        inventory=raw.inventory,
        receivables=raw.receivables,
        eps_history=eps,
        revenue_history=revenue,
        operating_income_history=operating,
        free_cash_flow=_latest(raw.free_cash_flow),
        ebitda=ebitda,
        fcf_to_ebitda=_fcf_to_ebitda(raw),
        net_debt=net_debt,
        shares=_latest_positive(raw.shares),
        share_change=_share_change(raw.shares),
        roic=roic,
        roic_note=roic_note,
        debt_history=list(raw.debt_history or []),
        lease_liabilities=raw.lease_liabilities,
        minority_interest=raw.minority_interest,
        project_finance_debt=raw.project_finance_debt,
        debt_note=_debt_note(raw),
        held_percent_institutions=raw.held_percent_institutions,
        held_percent_insiders=raw.held_percent_insiders,
        net_debt_to_ebitda=net_debt_to_ebitda,
        inventory_days=inventory_days,
        tangible_equity=raw.tangible_equity,
        net_income_latest=latest_net,
    )


def _latest(series: list[float | None] | None) -> float | None:
    if not series:
        return None
    return series[0]


def _latest_positive(series: list[float | None] | None) -> float | None:
    for value in series or []:
        if value is not None and value > 0:
            return value
    return None


def _share_change(series: list[float | None] | None) -> float | None:
    present = [value for value in (series or []) if value is not None and value > 0]
    if len(present) < 2:
        return None
    return present[0] / present[-1] - 1


def _obligations(raw: RawFinancials) -> float | None:
    """Corporate debt plus lease liabilities. A missing piece is left out, not treated as zero beside a present one."""
    parts = [value for value in (raw.total_debt, raw.lease_liabilities) if value is not None]
    if not parts:
        return None
    return float(sum(parts))


def _net_debt(cash: float | None, debt: float | None) -> float | None:
    if debt is None or cash is None:
        return None
    return debt - cash


def _yoy(series: list[float | None]) -> float | None:
    if len(series) < 2:
        return None
    end = series[0]
    start = series[1]
    if end is None or start is None or start <= 0:
        return None
    return end / start - 1


def _price(raw: RawFinancials, eps: list[float | None]) -> float | None:
    shares = _latest_positive(raw.shares)
    if raw.market_cap not in (None, 0) and shares:
        return raw.market_cap / shares
    latest = eps[0] if eps else None
    if raw.trailing_pe is not None and raw.trailing_pe > 0 and latest is not None and latest > 0:
        return raw.trailing_pe * latest
    return None


def _fcf_to_ebitda(raw: RawFinancials) -> float | None:
    fcf = _latest(raw.free_cash_flow)
    ebitda = _latest(raw.ebitda)
    if fcf is None or ebitda in (None, 0):
        return None
    return fcf / ebitda


def _roic(raw: RawFinancials, debt: float | None) -> tuple[float | None, str | None]:
    """NOPAT over equity plus debt minus cash. The tax rate has to be on the statement."""
    operating = _latest(raw.operating_income)
    pretax = _latest(raw.pretax_income)
    tax = _latest(raw.tax_provision)
    if operating is None or pretax is None or tax is None:
        return None, "ROIC is missing because operating income, pretax income, or tax is not on the statement."
    if pretax <= 0:
        return None, "ROIC is missing because pretax income is not positive."
    rate = tax / pretax
    if rate < 0 or rate > 0.6:
        return None, "ROIC is missing because the implied tax rate is outside 0 to 60 percent."
    if raw.equity is None or debt is None or raw.cash is None:
        return None, "ROIC is missing because equity, debt, or cash is not on the statement."
    invested = raw.equity + debt - raw.cash
    if invested <= 0:
        return None, "ROIC is missing because invested capital is not positive."
    return operating * (1 - rate) / invested, None


def _debt_note(raw: RawFinancials) -> str | None:
    parts: list[str] = []
    if raw.lease_liabilities is not None:
        parts.append(
            f"Lease liabilities are {raw.lease_liabilities:.0f}. "
            "They are included in total debt and net cash."
        )
    if raw.project_finance_debt is not None:
        parts.append(
            f"Project-finance debt is {raw.project_finance_debt:.0f}. "
            "It is not treated as corporate debt."
        )
    if raw.minority_interest is not None:
        parts.append(
            f"Minority interest is {raw.minority_interest:.0f}. It is not added to equity."
        )
    if not parts:
        return None
    return " ".join(parts)


def _cagr(series: list[float | None], years: int = 3) -> float | None:
    if len(series) <= years:
        return None
    end = series[0]
    start = series[years]
    if end is None or start is None or start <= 0 or end <= 0:
        return None
    return (end / start) ** (1 / years) - 1


def _coefficient_of_variation(series: list[float | None]) -> float | None:
    values = [value for value in series if value is not None]
    if len(values) < 3:
        return None
    mean = sum(values) / len(values)
    if mean <= 0:
        return None
    variance = sum((value - mean) ** 2 for value in values) / len(values)
    return variance**0.5 / mean
