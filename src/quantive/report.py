"""The published note. Every sentence comes from the row that was already saved."""

from quantive.models import ClassificationRow, ReportSection, ResearchReport

TITLES = (
    "Company overview",
    "Peter Lynch category",
    "Business quality",
    "Historical financial performance",
    "Growth outlook",
    "Financial health",
    "Valuation",
    "Bull base and bear",
    "Red flags",
    "Lynch score",
    "Final research conclusion",
)


def write_report(row: ClassificationRow) -> ResearchReport:
    if row.error or not row.category:
        return ResearchReport(
            sections=[ReportSection(title="Company overview", body=row.error or "No classification was saved.")]
        )
    sections = [
        ReportSection(title=title, body=body)
        for title, body in zip(TITLES, _bodies(row), strict=True)
    ]
    return ResearchReport(sections=sections)


def _bodies(row: ClassificationRow) -> list[str]:
    business = row.business
    growth = row.growth
    scores = row.scores
    review = row.review
    label = row.category_label or row.category
    overview = _overview(row)
    category = (
        f"The category is {label}. Confidence is {row.confidence or 'not set'}. "
        "The rules wrote the category."
    )
    quality = business.sells if business else "No business read is on the record."
    if business and business.risks:
        quality = f"{quality} Risks from the filing: {'; '.join(business.risks)}."
    history = growth.historical if growth else "No growth read is on the record."
    outlook = growth.guidance if growth else "No growth read is on the record."
    if growth:
        outlook = f"{outlook} {growth.execution}"
    health = _part(scores.financials) if scores else "No financial score is on the record."
    valuation = _part(scores.valuation) if scores else "No valuation score is on the record."
    cases = _cases(row)
    flags = review.bear_note if review and review.bear_note else "The review found no contradiction."
    lynch = _lynch(row)
    conclusion = (
        f"The category remains {label}. "
        + (
            "The review flagged a contradiction."
            if review and review.status == "flagged"
            else "The review found no contradiction."
        )
    )
    return [overview, category, quality, history, outlook, health, valuation, cases, flags, lynch, conclusion]


def _overview(row: ClassificationRow) -> str:
    name = row.name or row.ticker
    exchange = row.issuer.exchange if row.issuer and row.issuer.exchange else None
    industry = (row.inputs or {}).get("industry")
    listing = f"{name} ({row.ticker})"
    if exchange:
        listing = f"{listing} is listed on {exchange}."
    else:
        listing = f"{listing}."
    if isinstance(industry, str) and industry:
        listing = f"{listing} Industry: {industry}."
    return listing


def _part(part) -> str:
    lines = [part.formula, *part.evidence]
    return " ".join(line for line in lines if line)


def _cases(row: ClassificationRow) -> str:
    scenarios = row.scores.scenarios if row.scores else None
    if scenarios is None:
        return "Bull, base, and bear prices were not computed. The inputs for that formula are missing."
    bull = _shown(scenarios.bull)
    base = _shown(scenarios.base)
    bear = _shown(scenarios.bear)
    extra = " ".join(scenarios.evidence)
    return f"{scenarios.formula} Bull {bull}. Base {base}. Bear {bear}. {extra}".strip()


def _lynch(row: ClassificationRow) -> str:
    if row.scores is None:
        return "No scores are on the record."
    version = row.scores.formula_version
    return (
        f"Formula version {version}. "
        f"Quality {_shown(row.scores.quality.score)}. "
        f"Financials {_shown(row.scores.financials.score)}. "
        f"Valuation {_shown(row.scores.valuation.score)}."
    )


def _shown(value: float | None) -> str:
    if value is None:
        return "is blank"
    return f"{value:.4g}" if abs(value) >= 100 or (value != 0 and abs(value) < 0.01) else f"{value:.2f}"
