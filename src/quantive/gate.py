"""Data-quality gate. A blocked row is not classified and is not valued."""

from quantive.models import ClassificationRow, RecordState
from quantive.rules import MIN_ANNUAL_YEARS


def block_reason(row: ClassificationRow) -> str | None:
    """Return why the row cannot be classified. None means the gate passed.

    A bank, REIT, or holding company with four annual years passes. The
    industry is a flag on the label, not a reason to skip the numbers.
    """
    if row.error:
        return row.error
    inputs = row.inputs or {}
    years = inputs.get("annual_years")
    if isinstance(years, bool) or not isinstance(years, int) or years < MIN_ANNUAL_YEARS:
        return "Fewer than four annual years."
    return None


def apply_gate(row: ClassificationRow) -> None:
    reason = block_reason(row)
    if reason is None:
        if row.state != RecordState.blocked:
            row.state = RecordState.normalized
        return
    row.state = RecordState.blocked
    row.block_reason = reason
    row.category = None
    row.category_label = None
    row.scores = None
    row.research_confidence = None
