from quantive.classify import classify
from quantive.features import FeatureSnapshot


def snapshot(**overrides) -> FeatureSnapshot:
    base = dict(
        ticker="TEST.PA",
        name="Example",
        industry="Household & Personal Products",
        annual_years=4,
        eps_cagr_3y=0.11,
        revenue_cagr_3y=0.09,
        eps_latest=4.0,
        operating_income_latest=500.0,
        revenue_latest=5_000.0,
        earnings_cv=0.15,
        market_cap_eur=20_000_000_000,
        fx_missing=False,
        currency="EUR",
        dividend_yield=0.025,
        trailing_pe=18.0,
        price_to_book=3.0,
        net_cash_to_market_cap=0.05,
        payout_ratio=0.4,
    )
    base.update(overrides)
    return FeatureSnapshot(**base)


def test_slow_grower_utility_with_a_covered_dividend():
    result = classify(
        snapshot(
            industry="Utilities - Regulated Electric",
            eps_cagr_3y=0.03,
            revenue_cagr_3y=0.02,
            dividend_yield=0.045,
            trailing_pe=14.0,
            price_to_book=1.4,
            net_cash_to_market_cap=-0.3,
        )
    )
    assert result.category.value == "slow_grower"
    assert result.confidence == "high"
    assert "dividend_uncovered" not in result.flags


def test_large_company_growing_like_a_stalwart():
    result = classify(snapshot(eps_cagr_3y=0.11, revenue_cagr_3y=0.09))
    assert result.category.value == "stalwart"
    assert result.confidence == "high"


def test_small_fast_grower():
    result = classify(
        snapshot(
            industry="Apparel Retail",
            eps_cagr_3y=0.22,
            revenue_cagr_3y=0.18,
            market_cap_eur=2_000_000_000,
            dividend_yield=0.0,
            trailing_pe=18.0,
        )
    )
    assert result.category.value == "fast_grower"
    assert "no_longer_small" not in result.flags
    assert "hot_growth" not in result.flags
    assert result.confidence == "high"


def test_large_fast_grower_is_flagged_no_longer_small():
    result = classify(
        snapshot(
            industry="Apparel Retail",
            eps_cagr_3y=0.22,
            revenue_cagr_3y=0.18,
            market_cap_eur=50_000_000_000,
            dividend_yield=0.0,
        )
    )
    assert result.category.value == "fast_grower"
    assert "no_longer_small" in result.flags


def test_hot_growth_is_still_a_fast_grower():
    result = classify(
        snapshot(
            industry="Apparel Retail",
            eps_cagr_3y=0.28,
            revenue_cagr_3y=0.2,
            market_cap_eur=3_000_000_000,
            dividend_yield=0.0,
        )
    )
    assert result.category.value == "fast_grower"
    assert "hot_growth" in result.flags


def test_retailer_is_not_called_a_cyclical():
    result = classify(
        snapshot(
            industry="Restaurants",
            eps_cagr_3y=0.24,
            revenue_cagr_3y=0.2,
            market_cap_eur=4_000_000_000,
            dividend_yield=0.0,
        )
    )
    assert result.category.value == "fast_grower"


def test_profitable_automaker_is_a_cyclical():
    result = classify(
        snapshot(
            industry="Auto Manufacturers",
            eps_cagr_3y=0.15,
            revenue_cagr_3y=0.12,
            earnings_cv=0.8,
            eps_latest=6.0,
            operating_income_latest=800.0,
        )
    )
    assert result.category.value == "cyclical"
    assert result.confidence == "high"
    assert "fallen_cyclical" not in result.flags


def test_losing_automaker_is_a_turnaround():
    result = classify(
        snapshot(
            industry="Auto Manufacturers",
            eps_latest=-2.0,
            operating_income_latest=-400.0,
            revenue_latest=8_000.0,
            eps_cagr_3y=None,
            dividend_yield=0.01,
        )
    )
    assert result.category.value == "turnaround"
    assert "fallen_cyclical" in result.flags
    assert "dividend_uncovered" in result.flags
    assert result.pegy is None


def test_chemical_company_with_hot_growth_stays_cyclical():
    result = classify(
        snapshot(
            industry="Chemicals",
            eps_cagr_3y=0.30,
            revenue_cagr_3y=0.22,
            earnings_cv=0.7,
            market_cap_eur=40_000_000_000,
        )
    )
    assert result.category.value == "cyclical"
    assert "looks_like_fast_grower" in result.flags
    assert result.confidence == "high"


def test_cash_rich_low_growth_company_is_an_asset_play():
    result = classify(
        snapshot(
            industry="Conglomerates",
            eps_cagr_3y=0.02,
            revenue_cagr_3y=0.01,
            price_to_book=0.45,
            net_cash_to_market_cap=0.40,
            dividend_yield=0.01,
            market_cap_eur=2_000_000_000,
        )
    )
    assert result.category.value == "asset_play"
    assert any("Hidden assets" in line for line in result.trace)


def test_missing_history_is_unclassified():
    result = classify(snapshot(annual_years=2, eps_cagr_3y=0.3, revenue_cagr_3y=0.25))
    assert result.category.value == "unclassified"
    assert result.confidence == "low"


def test_pegy_matches_lynchs_worked_example():
    # 12% growth, 3% yield, P/E of 10. He scored (12+3)/10 = 1.5, which is okay.
    # PEGY is the reciprocal: 10/15 = 2/3.
    result = classify(
        snapshot(
            eps_cagr_3y=0.12,
            revenue_cagr_3y=0.12,
            dividend_yield=0.03,
            trailing_pe=10.0,
            eps_latest=5.0,
        )
    )
    assert result.category.value == "stalwart"
    assert result.pegy is not None
    assert abs(result.pegy - (10 / 15)) < 1e-9
    assert result.pegy_band == "okay"
    assert result.peg is not None
    assert abs(result.peg - (10 / 12)) < 1e-9


def test_pegy_is_blank_when_earnings_growth_is_negative():
    result = classify(
        snapshot(
            eps_cagr_3y=-0.05,
            revenue_cagr_3y=-0.02,
            dividend_yield=0.02,
            trailing_pe=10.0,
            eps_latest=1.0,
            price_to_book=1.8,
        )
    )
    assert result.pegy is None
    assert result.category.value == "slow_grower"
    assert result.confidence == "low"


def test_bank_with_stalwart_growth_is_labeled_from_the_numbers():
    result = classify(
        snapshot(
            industry="Banks - Regional",
            eps_cagr_3y=0.12,
            revenue_cagr_3y=0.12,
            dividend_yield=0.04,
            trailing_pe=8.0,
            market_cap_eur=30_000_000_000,
        )
    )
    assert result.category.value == "stalwart"
    assert "financial" in result.flags
    assert result.confidence == "medium"
    assert result.pegy is not None
    assert abs(result.pegy - (8 / 16)) < 1e-9
    assert any("Capital and bad loans" in line for line in result.trace)


def test_a_bank_with_unconfirmed_earnings_is_cyclical():
    result = classify(
        snapshot(
            playbook="bank",
            industry="Banks",
            eps_cagr_3y=0.657,
            revenue_cagr_3y=None,
            trailing_pe=8.3,
            market_cap_eur=48_700_000_000,
            dividend_yield=0.016,
            eps_latest=7.0,
        )
    )
    assert result.category.value == "cyclical"
    assert result.confidence == "low"
    assert "unconfirmed_earnings" in result.flags
    assert "hot_growth" in result.flags
    assert "no_longer_small" in result.flags
    assert "looks_like_fast_grower" in result.flags
    assert result.pegy is not None
    assert result.pegy_band is None
    assert any("not labeled a fast grower" in line for line in result.trace)
    assert any("label is cyclical" in line for line in result.trace)
    assert any("not the buy band" in line for line in result.trace)


def test_a_bank_whose_revenue_confirms_can_still_be_a_fast_grower():
    result = classify(
        snapshot(
            playbook="bank",
            eps_cagr_3y=0.25,
            revenue_cagr_3y=0.20,
            market_cap_eur=2_000_000_000,
            dividend_yield=0.01,
        )
    )
    assert result.category.value == "fast_grower"
    assert result.pegy is not None
    assert result.pegy_band == "fair"


def test_a_reit_and_a_holding_company_use_the_growth_numbers():
    reit = classify(snapshot(industry="REIT - Diversified", eps_cagr_3y=0.12, revenue_cagr_3y=0.12))
    holding = classify(snapshot(industry="Holding Companies", eps_cagr_3y=0.04, dividend_yield=0.04, price_to_book=1.5))
    assert reit.category.value == "stalwart"
    assert "reit" in reit.flags
    assert holding.category.value == "slow_grower"
    assert "holding" in holding.flags


def test_earnings_that_diverge_from_revenue_are_not_a_fast_grower():
    result = classify(
        snapshot(
            industry="Apparel Retail",
            eps_cagr_3y=0.30,
            revenue_cagr_3y=0.04,
            market_cap_eur=2_000_000_000,
            dividend_yield=0.0,
        )
    )
    assert result.category.value == "unclassified"
    assert result.confidence == "low"
    assert "unconfirmed_earnings" in result.flags
    assert "earnings_revenue_diverge" in result.flags
    assert result.peg is not None
    assert abs(result.peg - (18 / 30)) < 1e-9
    assert result.pegy is not None
    assert abs(result.pegy - (18 / 30)) < 1e-9
    assert result.pegy_band == "okay"


def test_missing_revenue_does_not_make_an_operating_company_a_fast_grower():
    result = classify(
        snapshot(
            industry="Apparel Retail",
            eps_cagr_3y=0.657,
            revenue_cagr_3y=None,
            trailing_pe=8.3,
            market_cap_eur=2_000_000_000,
            dividend_yield=0.016,
            eps_latest=7.0,
        )
    )
    assert result.category.value == "unclassified"
    assert "unconfirmed_earnings" in result.flags
    assert result.pegy is not None
    assert result.pegy_band is None
    assert any("not a buy band" in line for line in result.trace)


def test_small_moderate_grower_stays_a_stalwart_below_the_size_floor():
    result = classify(
        snapshot(
            eps_cagr_3y=0.12,
            revenue_cagr_3y=0.12,
            market_cap_eur=800_000_000,
        )
    )
    assert result.category.value == "stalwart"
    assert result.confidence == "low"
    assert "moderate_growth_small" in result.flags


def test_pegy_uses_earnings_growth_when_revenue_is_lower():
    result = classify(
        snapshot(
            eps_cagr_3y=0.12,
            revenue_cagr_3y=0.08,
            dividend_yield=0.03,
            trailing_pe=10.0,
            eps_latest=5.0,
        )
    )
    assert result.category.value == "stalwart"
    assert result.peg is not None
    assert abs(result.peg - (10 / 12)) < 1e-9
    assert result.pegy is not None
    assert abs(result.pegy - (10 / 15)) < 1e-9
    assert result.inputs["growth_rate_used"] == 0.12


def test_unknown_industry_with_volatile_earnings_is_cyclical():
    result = classify(
        snapshot(
            industry="Widgets",
            eps_cagr_3y=0.22,
            revenue_cagr_3y=0.18,
            earnings_cv=0.8,
            dividend_yield=0.0,
        )
    )
    assert result.category.value == "cyclical"
    assert "looks_like_fast_grower" in result.flags


def test_a_stable_industry_keeps_its_growth_label_when_earnings_are_volatile():
    result = classify(
        snapshot(
            industry="Household & Personal Products",
            eps_cagr_3y=0.12,
            revenue_cagr_3y=0.10,
            earnings_cv=0.8,
        )
    )
    assert result.category.value == "stalwart"
    assert "volatile_earnings" in result.flags


def test_boundary_growth_lowers_confidence():
    result = classify(snapshot(eps_cagr_3y=0.07, revenue_cagr_3y=0.06, dividend_yield=0.03))
    assert result.category.value == "stalwart"
    assert result.confidence == "medium"


def test_uncovered_dividend_is_flagged():
    result = classify(
        snapshot(
            industry="Utilities - Regulated Electric",
            eps_cagr_3y=0.03,
            revenue_cagr_3y=0.02,
            dividend_yield=0.05,
            payout_ratio=1.4,
            price_to_book=1.5,
        )
    )
    assert result.category.value == "slow_grower"
    assert "dividend_uncovered" in result.flags
    assert result.confidence == "medium"


def test_specialty_chemicals_are_not_forced_into_cyclicals():
    result = classify(
        snapshot(
            industry="Specialty Chemicals",
            eps_cagr_3y=0.12,
            revenue_cagr_3y=0.1,
        )
    )
    assert result.category.value == "stalwart"
