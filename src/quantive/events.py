"""Map one event to a short chain. A saved row is not reloaded from the market."""

from quantive.models import ClassificationRow, RecordState
from quantive.report import write_report
from quantive.review import review_row
from quantive.score import score_row

KILL_FOR_EVENT = {
    "annual_report": "quality_drop",
    "earnings": "quality_drop",
    "guidance": "review_flag",
    "acquisition": "review_flag",
    "capital_increase": "share_count_increase",
    "debt_refinancing": "debt_increase",
    "insider_transaction": "review_flag",
    "major_contract": "review_flag",
    "management_departure": "review_flag",
    "regulatory": "review_flag",
}

# Steps that can run from the saved row. Load, classify, and research need a new source.
LOCAL = frozenset({"score", "review", "report"})

CHAINS = {
    "annual_report": ("research", "score", "review", "report"),
    "earnings": ("research", "score", "review", "report"),
    "guidance": ("research", "review", "report"),
    "acquisition": ("research", "score", "review", "report"),
    "capital_increase": ("score", "review", "report"),
    "debt_refinancing": ("score", "review", "report"),
    "insider_transaction": ("review", "report"),
    "major_contract": ("research", "review", "report"),
    "management_departure": ("review", "report"),
    "regulatory": ("review", "report"),
}


class UnknownEvent(Exception):
    """The event is not on the chain map."""


def chain_for(event: str) -> tuple[str, ...]:
    found = CHAINS.get(event)
    if found is None:
        raise UnknownEvent(event)
    return found


def apply_event(row: ClassificationRow, event: str, bear=None) -> tuple[ClassificationRow, list[str]]:
    """Run the local steps. The category and the weight are restored."""
    chain = chain_for(event)
    category = row.category
    label = row.category_label
    weight = row.weight
    fund = row.fund
    deferred = [step for step in chain if step not in LOCAL]
    if "score" in chain and not row.error and row.category:
        kept = None
        if row.scores is not None and row.scores.quality.source == "esef filing":
            kept = row.scores.quality
        row.scores = score_row(row)
        if kept is not None:
            row.scores.quality = kept
    if "review" in chain:
        review_row(row, bear=bear)
    if "report" in chain:
        row.report = write_report(row)
    row.category = category
    row.category_label = label
    row.weight = weight
    row.fund = fund
    criterion = KILL_FOR_EVENT.get(event)
    if fund is not None and criterion in fund.kill_criteria:
        row.state = RecordState.stale
    return row, deferred
