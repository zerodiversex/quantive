"""Two schema-bound reads over accepted quotes. Neither sees the other's draft."""

from quantive.models import BusinessRead, ClassificationRow, EvidenceQuote, GrowthRead


def business_from_row(row: ClassificationRow) -> BusinessRead:
    quotes = _quotes(row)
    sells = _quote(quotes, "single_business") or _quote(quotes, "many_businesses")
    customers = _quote(quotes, "customer_concentration")
    risks = [
        item.quote
        for item in quotes
        if item.kind in {"going_concern", "audit_warning", "customer_concentration", "working_capital_warning"}
    ]
    return BusinessRead(
        status="written" if quotes else "empty",
        sells=sells or "Not in the accepted quotes.",
        customers=customers or "Not in the accepted quotes.",
        moat="No moat evidence was accepted.",
        risks=risks,
        claim_ids=_ids(row, {"single_business", "many_businesses", "customer_concentration"}),
    )


def growth_from_row(row: ClassificationRow) -> GrowthRead:
    quotes = _quotes(row)
    target = _quote(quotes, "management_target")
    historical = _historical(row.inputs or {})
    if target:
        guidance = target
        execution = "Not compared. The filing quote is not a result in the statements."
    else:
        guidance = "No management target was accepted from the filing."
        execution = "No prior target is on the record."
    return GrowthRead(
        status="written",
        historical=historical,
        guidance=guidance,
        execution=execution,
        claim_ids=_ids(row, {"management_target"}),
    )


def _quotes(row: ClassificationRow) -> list[EvidenceQuote]:
    if row.research is None:
        return []
    return list(row.research.quotes)


def _ids(row: ClassificationRow, kinds: set[str]) -> list[str]:
    quotes = _quotes(row)
    return [
        claim.claim_id
        for claim, quote in zip(row.claims, quotes)
        if quote.kind in kinds and claim.verified
    ]


def _quote(quotes: list[EvidenceQuote], kind: str) -> str | None:
    for item in quotes:
        if item.kind == kind:
            return item.quote
    return None


def _historical(inputs: dict) -> str:
    three = _percent(inputs.get("eps_cagr_3y"))
    five = _percent(inputs.get("eps_cagr_5y"))
    revenue = _percent(inputs.get("revenue_cagr_3y"))
    parts = []
    if three is None:
        parts.append("Three-year earnings growth is not on the statement.")
    else:
        parts.append(f"Three-year earnings growth is {three}.")
    if five is None:
        parts.append("Five-year earnings growth is not on the statement.")
    else:
        parts.append(f"Five-year earnings growth is {five}.")
    if revenue is not None:
        parts.append(f"Three-year revenue growth is {revenue}.")
    return " ".join(parts)


def _percent(value: object) -> str | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return f"{value:.1%}"
