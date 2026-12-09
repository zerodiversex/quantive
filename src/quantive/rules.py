"""Lynch thresholds. Edit numbers here; control flow stays in classify()."""

MIN_ANNUAL_YEARS = 4

# Growth bands from One Up on Wall Street. Decimals, so 0.12 is 12%.
SLOW_MAX = 0.06
STALWART_MIN = 0.08
STALWART_MAX = 0.18
FAST_MIN = 0.20
HOT_GROWTH = 0.25

# A fast grower also has to be growing sales. Without that, the earnings pace is not the label.
FAST_MIN_REVENUE_GROWTH = 0.10
SHARP_GROWTH_RATIO = 2.0

# Latest-year growth this far below the three-year rate cuts the rate PEGY and the label use.
SLOWDOWN_GAP = 0.10

# Today's European scale, in euros. His "multibillion" examples are not 1989 dollars.
STALWART_MIN_MARKET_CAP_EUR = 5_000_000_000
NO_LONGER_SMALL_EUR = 40_000_000_000

# A token yield is ordinary on European large caps. 3% is the confident slow-grower line.
GENEROUS_YIELD = 0.03

# Asset play is a balance-sheet label, and only when growth is not the story.
ASSET_GROWTH_MAX = STALWART_MIN
ASSET_PB_MAX = 1.0
ASSET_PB_STRICT = 0.6
ASSET_NET_CASH_RATIO = 0.25

# Volatile earnings label an unmapped industry as cyclical. A mapped stable industry keeps its growth label.
EARNINGS_CV_HIGH = 0.5

# PEGY at or under 0.5 is his "2 or better". 2/3 is his worked "1.5 is okay", inverted.
PEGY_ATTRACTIVE = 0.5
PEGY_OKAY = 2 / 3

# Yahoo industry strings, compared after lowercasing and dash normalization.
# Retail, restaurants, and specialty chemicals stay off this list on purpose.
CYCLICAL_EXACT = frozenset(
    {
        "auto manufacturers",
        "auto parts",
        "airlines",
        "steel",
        "aluminum",
        "aluminium",
        "copper",
        "chemicals",
        "oil & gas e&p",
        "oil & gas integrated",
        "oil & gas refining & marketing",
        "oil & gas midstream",
        "residential construction",
        "aerospace & defense",
        "tires & rubber",
    }
)

CYCLICAL_KEYWORDS = (
    "auto manufacturer",
    "auto part",
    "airline",
    "steel",
    "aluminum",
    "aluminium",
    "copper",
    "tire",
    "homebuild",
    "residential construction",
    "aerospace & defense",
    "aerospace and defense",
    "semiconductor",
    "shipping",
    "marine",
    "paper",
    "mining",
    "construction",
)

# Named industries that are not cyclicals. Unknown stays unknown.
STABLE_KEYWORDS = (
    "retail",
    "restaurant",
    "software",
    "utility",
    "utilities",
    "beverage",
    "tobacco",
    "household",
    "personal product",
    "packaged food",
    "drug",
    "biotech",
    "medical",
    "telecom",
    "internet",
    "apparel",
    "confection",
)

# Equipment and services firms are not the commodity producers he called cyclicals.
CYCLICAL_EXCLUSIONS = (
    "oil & gas equipment",
    "oil and gas equipment",
    "specialty chemical",
)


def normalize_industry(industry: str | None) -> str:
    text = (industry or "").strip().lower()
    return text.replace("—", "-").replace("–", "-")


def industry_class(industry: str | None) -> str:
    """One of cyclical, stable, financial, reit, holding, or unknown."""
    name = normalize_industry(industry)
    if not name:
        return "unknown"
    if "bank" in name or "insurance" in name:
        return "financial"
    if "reit" in name:
        return "reit"
    if "holding company" in name or name == "holding companies":
        return "holding"
    if any(part in name for part in CYCLICAL_EXCLUSIONS):
        return "stable"
    if _cyclical_name(name):
        return "cyclical"
    if any(part in name for part in STABLE_KEYWORDS):
        return "stable"
    return "unknown"


def is_financial_industry(industry: str | None) -> bool:
    return industry_class(industry) == "financial"


def statement_model(industry: str | None) -> str | None:
    """financial, reit, or holding. None means the industrial ratios still run."""
    kind = industry_class(industry)
    if kind in {"financial", "reit", "holding"}:
        return kind
    return None


def is_cyclical_industry(industry: str | None) -> bool:
    return industry_class(industry) == "cyclical"


def _cyclical_name(name: str) -> bool:
    if name in CYCLICAL_EXACT:
        return True
    if "chemical" in name:
        return True
    if "oil & gas" in name or "oil and gas" in name:
        return True
    return any(part in name for part in CYCLICAL_KEYWORDS)


def category_growth(eps_cagr: float | None, eps_growth_latest: float | None) -> float | None:
    """Three-year earnings growth, cut when the latest year slowed by 10 points or more."""
    if eps_cagr is None:
        return None
    if eps_growth_latest is not None and eps_cagr - eps_growth_latest >= SLOWDOWN_GAP:
        return eps_growth_latest
    return eps_cagr


def growth_rate_for_pegy(
    eps_cagr: float | None,
    revenue_cagr: float | None,
    eps_growth_latest: float | None,
) -> float | None:
    """The single growth rate passed into pegy_ratio. The formula itself does not change."""
    if eps_cagr is None:
        return None
    rate = eps_cagr
    if revenue_cagr is not None:
        rate = min(rate, revenue_cagr)
    if eps_growth_latest is not None and rate - eps_growth_latest >= SLOWDOWN_GAP:
        rate = min(rate, eps_growth_latest)
    return rate


def pegy_ratio(
    trailing_pe: float | None,
    eps_cagr: float | None,
    dividend_yield: float | None,
) -> float | None:
    """P/E divided by growth percent plus yield percent.

    Lynch divided growth-plus-yield by the P/E. Screens invert that, and call
    the result PEGY. A PEGY of 0.5 is his "2 or better".
    """
    if trailing_pe is None or trailing_pe <= 0 or eps_cagr is None:
        return None
    growth_and_yield = (eps_cagr + (dividend_yield or 0.0)) * 100
    if growth_and_yield <= 0:
        return None
    return trailing_pe / growth_and_yield


def peg_ratio(trailing_pe: float | None, eps_cagr: float | None) -> float | None:
    if trailing_pe is None or trailing_pe <= 0 or eps_cagr is None or eps_cagr <= 0:
        return None
    return trailing_pe / (eps_cagr * 100)


def pegy_band(pegy: float | None) -> str | None:
    if pegy is None:
        return None
    if pegy <= PEGY_ATTRACTIVE:
        return "attractive"
    if pegy <= PEGY_OKAY + 1e-9:
        return "okay"
    if pegy <= 1:
        return "fair"
    return "poor"


def sharp_disagreement(eps_cagr: float | None, revenue_cagr: float | None) -> bool:
    if eps_cagr is None or revenue_cagr is None:
        return False
    if eps_cagr >= FAST_MIN and revenue_cagr < FAST_MIN_REVENUE_GROWTH:
        return True
    if eps_cagr > 0.05 and revenue_cagr > 0 and eps_cagr > SHARP_GROWTH_RATIO * revenue_cagr:
        return True
    if revenue_cagr > 0.05 and eps_cagr > 0 and revenue_cagr > SHARP_GROWTH_RATIO * eps_cagr:
        return True
    return False


def revenue_supports_fast_growth(eps_cagr: float | None, revenue_cagr: float | None) -> bool:
    if eps_cagr is None or revenue_cagr is None:
        return False
    if eps_cagr < FAST_MIN or revenue_cagr < FAST_MIN_REVENUE_GROWTH:
        return False
    if revenue_cagr <= 0:
        return False
    return eps_cagr <= SHARP_GROWTH_RATIO * revenue_cagr
