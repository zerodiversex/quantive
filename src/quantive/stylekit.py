"""Letter checks shared by styles that are not Lynch.

A missing input is a gap. It is not a pass. PEGY is not computed here.
"""

from __future__ import annotations

from dataclasses import dataclass, fields

from quantive.features import FeatureSnapshot
from quantive.models import FORMULA_VERSION, ClassificationRow, CompanyScores, ScorePart, StyleRead
from quantive.valuation.common import SOURCE, clamp, num


@dataclass
class Letter:
    code: str
    name: str
    status: str
    evidence: str


@dataclass
class StyleLabel:
    category: str
    category_label: str
    flags: list[str]
    confidence: str
    trace: list[str]
    gaps: list[str]
    inputs: dict
    letters: list[Letter]

    def as_dict(self) -> dict[str, object]:
        return {
            "ticker": "",
            "name": None,
            "category": self.category,
            "category_label": self.category_label,
            "flags": list(self.flags),
            "confidence": self.confidence,
            "peg": None,
            "pegy": None,
            "pegy_band": None,
            "trace": list(self.trace),
            "inputs": self.inputs,
            "error": None,
        }


def snapshot_from_row(row: ClassificationRow) -> FeatureSnapshot:
    known = {item.name for item in fields(FeatureSnapshot)}
    payload = {key: value for key, value in (row.inputs or {}).items() if key in known}
    payload["ticker"] = row.ticker
    return FeatureSnapshot(**payload)


def judge(letters: list[Letter], title: str) -> StyleLabel:
    fails = [item for item in letters if item.status == "fail"]
    gaps = [item for item in letters if item.status == "gap"]
    passes = [item for item in letters if item.status == "pass"]
    if fails:
        verdict, confidence = "no_setup", "medium" if passes else "low"
    elif gaps or not passes:
        verdict, confidence = "incomplete", "low"
    else:
        verdict, confidence = "setup", "high"
    labels = {"setup": f"{title} setup", "no_setup": f"{title} no setup", "incomplete": f"{title} incomplete"}
    return StyleLabel(
        category=verdict,
        category_label=labels[verdict],
        flags=[item.code for item in fails],
        confidence=confidence,
        trace=[item.evidence for item in letters],
        gaps=[item.evidence for item in gaps],
        inputs={},
        letters=list(letters),
    )


def letter_scores(label: StyleLabel, formula: str, aside: str) -> CompanyScores:
    evidence = list(label.trace)
    if label.category == "incomplete":
        valuation = ScorePart(score=None, formula=formula, evidence=evidence, source="none")
    else:
        points = 5 + len([item for item in label.letters if item.status == "pass"])
        points -= 2 * len([item for item in label.letters if item.status == "fail"])
        valuation = ScorePart(score=clamp(points), formula=formula, evidence=evidence, source=SOURCE)
    financials = ScorePart(
        score=None,
        formula=aside,
        evidence=[aside],
        source="none",
    )
    quality = ScorePart(
        score=None,
        formula="Business quality is read from a filing.",
        evidence=["No filing is attached."],
        source="none",
    )
    return CompanyScores(
        quality=quality,
        financials=financials,
        valuation=valuation,
        formula_version=FORMULA_VERSION,
        scenarios=None,
    )


def read_from_primary(row: ClassificationRow, style_id: str, label: str, steps: list[str]) -> StyleRead:
    valuation = row.scores.valuation if row.scores is not None else None
    return StyleRead(
        style=style_id,
        label=label,
        verdict=row.category,
        verdict_label=row.category_label,
        score=valuation.score if valuation is not None else None,
        formula=valuation.formula if valuation is not None else "",
        evidence=list(valuation.evidence) if valuation is not None else list(row.trace),
        gaps=[line for line in row.trace if line.startswith("Gap.")],
        steps=list(steps),
    )


def _bool_letter(code: str, name: str, value: bool | None, missing: str) -> Letter:
    if value is None:
        return Letter(code, name, "gap", f"Gap. {missing}")
    if value:
        return Letter(code, name, "pass", f"{name}: pass.")
    return Letter(code, name, "fail", f"{name}: fail.")


def _threshold(code: str, name: str, value: float | None, floor: float, missing: str, detail: str) -> Letter:
    number = num(value)
    if number is None:
        return Letter(code, name, "gap", f"Gap. {missing}")
    if number >= floor:
        return Letter(code, name, "pass", f"{name}: pass. {detail}")
    return Letter(code, name, "fail", f"{name}: fail. {detail}")


def finish(snapshot: FeatureSnapshot, letters: list[Letter], title: str) -> StyleLabel:
    label = judge(letters, title)
    label.inputs = snapshot.public_inputs()
    return label
