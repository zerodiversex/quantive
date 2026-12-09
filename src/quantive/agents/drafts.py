"""Six draft slots. Each one writes its own section and nothing the engines own."""

from __future__ import annotations

from quantive.agents.registry import (
    capture_sections,
    drifted,
    record,
    restore,
    restore_sections,
    take,
)
from quantive.agents.spec import FORBIDDEN_OUTPUT_FIELDS, AgentSpec, RegistrationError
from quantive.committee import decide_row
from quantive.models import (
    BusinessOutput,
    BusinessRead,
    ClassificationRow,
    CommitteeOutput,
    ForensicOutput,
    IndustryOutput,
    ForensicRead,
    GrowthOutput,
    GrowthRead,
    RedTeamOutput,
    Story,
)
from quantive.reads import business_from_row, growth_from_row
from quantive.specialists import apply_specialists, forensic_from_record, record_problems
from quantive.story import StoryUnavailable, anthropic_json, read_api_key, write_story

_SKILLS = {
    "business": (
        "Describe what the company sells from the accepted claims. "
        "Do not assign a Lynch category, a ratio, a fair value, PEGY, an action, or a weight."
    ),
    "forensic": (
        "Interpret earnings quality from the stored metrics and the claims. "
        "Do not recompute a ratio or assign a category, a fair value, PEGY, an action, or a weight."
    ),
    "growth": (
        "Describe historical growth from the stored figures and the claims. "
        "Do not assign a Lynch category, a fair value, PEGY, an action, or a weight."
    ),
    "story": (
        "Explain the category that is already on the record. "
        "Do not assign a different category, a fair value, PEGY, an action, or a weight."
    ),
    "review": (
        "Challenge the thesis. You may mark the challenge material. "
        "Do not change the category, a ratio, classification confidence, PEGY, an action, or a weight."
    ),
    "committee": (
        "Choose one action from the allowed list. The category is not the action. "
        "Do not assign a category, a ratio, a fair value, PEGY, or a weight."
    ),
    "industry": (
        "Name the playbook, the industry, and the sub-industry from the supplied description. "
        "Do not assign a Lynch category, a ratio, a fair value, PEGY, an action, or a weight."
    ),
}


_OUTPUTS = {
    "business": BusinessOutput,
    "forensic": ForensicOutput,
    "growth": GrowthOutput,
    "story": Story,
    "review": RedTeamOutput,
    "committee": CommitteeOutput,
    "industry": IndustryOutput,
}


def register_drafts(registry) -> None:
    for model in _OUTPUTS.values():
        extra = FORBIDDEN_OUTPUT_FIELDS & set(model.model_fields)
        if extra:
            raise RegistrationError(f"{model.__name__} carries {sorted(extra)}.")
    for slot, steps in (
        (
            "business",
            (
                "identify_business_model",
                "identify_customers",
                "assess_competitive_advantage",
                "identify_business_risks",
            ),
        ),
        ("forensic", ("read_stored_ratios", "note_adjustments", "flag_claim_kinds")),
        ("growth", ("read_historical_growth", "read_guidance", "compare_execution")),
        ("story", ("read_the_record", "write_the_story")),
        ("review", ("read_the_checks", "challenge_the_thesis")),
        ("committee", ("read_the_mandate", "choose_the_action")),
        (
            "industry",
            ("read_the_description", "name_the_industry", "name_the_sub_industry", "choose_the_metrics"),
        ),
    ):
        registry.register(
            AgentSpec(
                id=f"{slot}_v1",
                slot=slot,
                kind="draft",
                steps=steps,
                skill=_SKILLS[slot],
                tools=(),
                runner=_RUNNERS[slot],
            )
        )
        registry.add_route(slot, "default", f"{slot}_v1")


def commit_specialists(row: ClassificationRow, complete=None, registry=None) -> None:
    from quantive.agents import resolve

    specs = [resolve(slot, row, registry) for slot in ("business", "forensic", "growth")]
    before = take(row)
    scores = row.scores.model_copy(deep=True) if row.scores is not None else None
    saved = capture_sections(row)

    def apply(caller) -> None:
        if all(spec.id == f"{spec.slot}_v1" for spec in specs):
            apply_specialists(row, complete=caller)
            return
        for spec in specs:
            spec.runner(row, caller)

    try:
        apply(complete)
    except Exception:
        restore(row, before, scores)
        restore_sections(row, saved)
        _fallback_specialists(row, specs, before, scores, saved)
        return
    if drifted(row, before):
        restore(row, before, scores)
        restore_sections(row, saved)
        _fallback_specialists(row, specs, before, scores, saved)
        return
    for spec in specs:
        section = getattr(row, spec.slot)
        runner = "model" if section is not None and getattr(section, "source", "") == "model" else "python_fallback"
        record(row, spec, runner)


def _fallback_specialists(row, specs, before, scores, saved) -> None:
    try:
        apply_specialists(row, complete=None)
    except Exception:
        restore(row, before, scores)
        restore_sections(row, saved)
        for spec in specs:
            record(row, spec, "python_fallback", status="failed")
        return
    for spec in specs:
        record(row, spec, "python_fallback")


def commit_story(row: ClassificationRow, narrator, log=None, registry=None) -> ClassificationRow:
    from quantive.agents import resolve

    spec = resolve("story", row, registry)
    before = take(row)
    scores = row.scores.model_copy(deep=True) if row.scores is not None else None
    caller = narrator or spec.runner
    try:
        story = caller(row)
        if not isinstance(story, Story):
            story = Story.model_validate(story)
    except Exception as exc:
        story = Story(status="unavailable", note=str(exc))
        if log is not None:
            log.warning("ticker=%s story=unavailable error=%s", row.ticker, exc)
    row.story = story
    if drifted(row, before):
        restore(row, before, scores)
        row.story = Story(status="skipped", note="The draft was dropped.", draft="fallback")
        record(row, spec, "python_fallback")
    else:
        record(row, spec, "model" if story.status == "written" else "python_fallback")
    if log is not None and row.story.status != "unavailable":
        log.info("ticker=%s story=%s model=%s", row.ticker, row.story.status, row.story.model or "-")
    return row


def commit_decision(row: ClassificationRow, complete=None, registry=None):
    from quantive.agents import resolve

    spec = resolve("decide", row, registry)
    before = take(row)
    scores = row.scores.model_copy(deep=True) if row.scores is not None else None
    saved_fund = row.fund.model_copy(deep=True) if row.fund is not None else None
    if spec.id == "committee_v1":
        row.fund = decide_row(row, complete=complete)
    else:
        row.fund = spec.runner(row, complete)
    if drifted(row, before):
        restore(row, before, scores)
        row.fund = saved_fund if saved_fund is not None else decide_row(row)
        record(row, spec, "python_fallback")
        return row.fund
    runner = "model" if row.fund is not None and row.fund.source == "model" else "python_fallback"
    record(row, spec, runner)
    return row.fund


def apply_red_team(row: ClassificationRow, complete=None, registry=None) -> None:
    """Challenge the thesis. The Python checks have already written the review."""
    from quantive.agents import resolve

    spec = resolve("review", row, registry)
    before = take(row)
    scores = row.scores.model_copy(deep=True) if row.scores is not None else None
    saved_review = row.review.model_copy(deep=True) if row.review is not None else None
    saved_material = row.material
    caller = complete if complete is not None else _live_red_team()
    kept = False
    if caller is not None and row.error is None and row.scores is not None:
        try:
            raw = caller(_prompt(row))
            if isinstance(raw, dict) and FORBIDDEN_OUTPUT_FIELDS & set(raw):
                raise ValueError("The draft carries an engine-owned field.")
            draft = RedTeamOutput.model_validate(raw)
        except (StoryUnavailable, TypeError, ValueError):
            draft = None
        except Exception:
            draft = None
        if draft is not None and _accepted(draft, row) and row.review is not None:
            note = (draft.bear_note or "").strip()
            if note:
                row.review.bear_note = note
            if draft.material:
                row.material = True
            kept = True
    if drifted(row, before):
        restore(row, before, scores)
        row.review = saved_review
        row.material = saved_material
        kept = False
    record(row, spec, "model" if kept else "python_fallback")


def _accepted(draft: RedTeamOutput, row: ClassificationRow) -> bool:
    note = draft.bear_note or ""
    if note and record_problems(note, row):
        return False
    return True


def _review_prompts():
    from quantive.agents.load import PROMPTS, read_prompt_file

    return read_prompt_file(PROMPTS / "review_v1.md")


def _prompt(row: ClassificationRow) -> str:
    from quantive.agents import resolve

    checks = list(row.review.checks) if row.review is not None else []
    story = row.story.story if row.story is not None else ""
    spec = resolve("review", row)
    prompts = spec.prompts if spec.prompts is not None else _review_prompts()
    base = prompts.base
    playbook = row.industry_decision.playbook if row.industry_decision is not None else ""
    sub = row.industry_decision.sub_industry if row.industry_decision is not None else ""
    return (
        base + "\n"
        f"playbook: {playbook}\n"
        f"sub_industry: {sub}\n"
        f"category_label: {row.category_label}\n"
        f"checks: {checks}\n"
        f"story: {story}"
    )


def _live_red_team():
    key = read_api_key()
    if not key:
        return None

    def complete(prompt: str) -> dict:
        from quantive.agents import resolve
        from quantive.story import STORY_MODEL

        spec = resolve("review", ClassificationRow(ticker="card"))
        prompts = spec.prompts if spec.prompts is not None else _review_prompts()
        return anthropic_json(prompts.system, RedTeamOutput, prompt, api_key=key, name=spec.model or STORY_MODEL)

    return complete


def merge_output(row: ClassificationRow, callsite: str, payload, registry=None) -> str:
    """Copy only the fields on that slot's schema. An engine-owned key drops the draft."""
    from quantive.agents import resolve

    spec = resolve(callsite, row, registry)
    data = payload.model_dump() if hasattr(payload, "model_dump") else dict(payload)
    if FORBIDDEN_OUTPUT_FIELDS & set(data):
        _write_fallback(row, spec.slot)
        record(row, spec, "python_fallback")
        return "python_fallback"
    model = _OUTPUTS[spec.slot]
    clean = {key: value for key, value in data.items() if key in model.model_fields}
    written = _place(row, spec.slot, clean)
    if not written:
        _write_fallback(row, spec.slot)
        record(row, spec, "python_fallback")
        return "python_fallback"
    record(row, spec, "model")
    return "model"


def commit_pair(row: ClassificationRow, callsite: str, primary, fallback, registry=None) -> str:
    """A working fallback is completed. Both sides failing is failed."""
    from quantive.agents import resolve

    spec = resolve(callsite, row, registry)
    try:
        primary()
    except Exception:
        try:
            fallback()
        except Exception:
            record(row, spec, "python_fallback", status="failed")
            return "failed"
        record(row, spec, "python_fallback")
        return "completed"
    record(row, spec, "model")
    return "completed"


def _place(row: ClassificationRow, slot: str, clean: dict) -> bool:
    try:
        if slot == "business":
            row.business = BusinessRead(source="model", **clean)
        elif slot == "forensic":
            row.forensic = ForensicRead(source="model", **clean)
        elif slot == "growth":
            row.growth = GrowthRead(source="model", **clean)
        elif slot == "story":
            row.story = Story.model_validate(clean)
        elif slot == "review" and row.review is not None:
            note = (clean.get("bear_note") or "").strip()
            if note:
                row.review.bear_note = note
            if clean.get("material"):
                row.material = True
        elif slot == "committee":
            return False
        elif slot == "industry":
            return False
        else:
            return False
    except Exception:
        return False
    return True


def _write_fallback(row: ClassificationRow, slot: str) -> None:
    if slot == "business":
        row.business = business_from_row(row)
    elif slot == "forensic":
        row.forensic = forensic_from_record(row)
    elif slot == "growth":
        row.growth = growth_from_row(row)
    elif slot == "story":
        row.story = Story(status="skipped", note="The draft was dropped.", draft="fallback")
    elif slot == "committee":
        row.fund = decide_row(row)


def commit_mutation(row: ClassificationRow, callsite: str, mutate, registry=None) -> str:
    """Run one draft write. A change to an engine-owned field drops it."""
    from quantive.agents import resolve

    spec = resolve(callsite, row, registry)
    before = take(row)
    scores = row.scores.model_copy(deep=True) if row.scores is not None else None
    saved = capture_sections(row)
    mutate()
    if not drifted(row, before):
        record(row, spec, "model")
        return "model"
    restore(row, before, scores)
    restore_sections(row, saved)
    if spec.slot == "business":
        row.business = business_from_row(row)
    elif spec.slot == "forensic":
        row.forensic = forensic_from_record(row)
    elif spec.slot == "growth":
        row.growth = growth_from_row(row)
    elif spec.slot == "story":
        row.story = Story(status="skipped", note="The draft was dropped.", draft="fallback")
    elif spec.slot == "committee":
        row.fund = decide_row(row)
    record(row, spec, "python_fallback")
    return "python_fallback"


def _run_business(row: ClassificationRow, complete=None) -> None:
    apply_specialists(row, complete=complete)


def _run_forensic(row: ClassificationRow, complete=None) -> None:
    row.forensic = forensic_from_record(row)


def _run_growth(row: ClassificationRow, complete=None) -> None:
    row.growth = growth_from_row(row)


def _run_story(row: ClassificationRow, complete=None) -> Story:
    return write_story(row, complete=complete)


def _run_review(row: ClassificationRow, complete=None) -> None:
    apply_red_team(row, complete=complete)


def _run_committee(row: ClassificationRow, complete=None):
    return decide_row(row, complete=complete)


def _run_industry(row: ClassificationRow, complete=None) -> None:
    from quantive.industry_agent import assign_industry

    assign_industry(row, complete=complete)


_RUNNERS = {
    "business": _run_business,
    "forensic": _run_forensic,
    "growth": _run_growth,
    "story": _run_story,
    "review": _run_review,
    "committee": _run_committee,
    "industry": _run_industry,
}
DRAFT_RUNNERS = _RUNNERS
