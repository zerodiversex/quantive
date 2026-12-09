"""A playbook that is named and not yet scored. Industrial ratios are not borrowed."""

from quantive.models import ScorePart


def score(playbook: str) -> ScorePart:
    formula = f"{playbook.capitalize()}: the valuation model is not fitted."
    return ScorePart(
        score=None,
        formula=formula,
        evidence=["The model is not fitted. Industrial debt ratios are not used."],
        source="none",
    )


def financials(playbook: str) -> ScorePart:
    formula = f"{playbook.capitalize()}: the financial-health model is not fitted."
    return ScorePart(
        score=None,
        formula=formula,
        evidence=["The model is not fitted. Industrial debt ratios are not used."],
        source="none",
    )
