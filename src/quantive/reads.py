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
    sells_text = sells or "Not in the accepted quotes."
    selected = list(row.industry_decision.metrics) if row.industry_decision is not None else []
    if "take_rate" in selected and not _quote(quotes, "take_rate"):
        sells_text = sells_text + " What is earned per transaction is not in the accepted claims."
    return BusinessRead(
        status="written" if quotes else "empty",
        sells=sells_text,
        customers=customers or "Not in the accepted quotes.",
        moat="No moat evidence was accepted.",
        risks=risks,
        claim_ids=_ids(row, {"single_business", "many_businesses", "customer_concentration"}),
        draft="fallback",
    )


def growth_from_row(row: ClassificationRow) -> GrowthRead:
    quotes = _quotes(row)
    target = _quote(quotes, "management_target")
    historical = _historical(row.inputs or {})
    cycle = _cycle_line(row)
    if cycle:
        historical = historical + " " + cycle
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
        draft="fallback",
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


def _cycle_line(row: ClassificationRow) -> str | None:
    decision = row.industry_decision
    if decision is None or decision.end_market not in {"cyclical", "mixed"}:
        return None
    inputs = row.inputs or {}
    operating = inputs.get("operating_income_history") or []
    revenue = inputs.get("revenue_history") or []
    margins: list[float] = []
    for profit, sales in zip(operating, revenue):
        if not isinstance(profit, (int, float)) or isinstance(profit, bool):
            continue
        if not isinstance(sales, (int, float)) or isinstance(sales, bool) or sales == 0:
            continue
        if profit <= 0 or sales <= 0:
            continue
        margins.append(profit / sales)
    if len(margins) < 3:
        return "Mid-cycle operating margin is not on the statement."
    mid = sum(margins) / len(margins)
    latest = margins[0]
    if latest > mid:
        place = "above"
    elif latest < mid:
        place = "below"
    else:
        place = "in line with"
    return f"The latest operating margin is {place} the mid-cycle margin of {mid:.1%}."


def _percent(value: object) -> str | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return f"{value:.1%}"
