"""Allowed fund actions. The category is read and is not treated as a buy signal."""

from quantive.models import ClassificationRow, RecordState
from quantive.playbook import playbook_of

_GROWTH = frozenset({"fast_grower", "stalwart"})
_BLOCKS = frozenset({"going_concern", "audit_warning"})


def allowed_actions(row: ClassificationRow) -> list[str]:
    """Actions the committee may choose. Initiate is absent when the gate says so."""
    if row.state == RecordState.blocked or row.error:
        return ["pass"]
    if not row.category or row.category == "unclassified":
        return ["pass"]
    if _blocked_claim(row):
        return ["pass"]
    actions = ["pass", "watch"]
    if row.scores is None or row.scores.valuation.score is None:
        return actions
    if (row.active_style or "lynch") != "lynch":
        if row.category == "setup":
            return ["pass", "watch", "initiate"]
        return actions
    playbook = playbook_of(row)
    formula = row.scores.valuation.formula
    if playbook == "bank":
        if formula.startswith("Bank:"):
            return ["pass", "watch", "initiate"]
        return actions
    if row.category in _GROWTH and (row.pegy is None or row.pegy_band in {None, "poor"}):
        return actions
    return ["pass", "watch", "initiate"]


def _blocked_claim(row: ClassificationRow) -> bool:
    if row.research is None:
        return False
    return any(quote.kind in _BLOCKS for quote in row.research.quotes)
