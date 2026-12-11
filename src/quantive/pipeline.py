import json
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

import pandas as pd

from quantive.agents import (
    DEFAULT,
    apply_red_team,
    commit_decision,
    commit_specialists,
    commit_story,
    open_engine,
    publishable,
    record,
)
from quantive.assemble import build_features
from quantive.backtest import run_backtest
from quantive.book import build_book, write_book
from quantive.claims import claims_from_quotes
from quantive.data.provider import AsOfNotSupported, require_current
from quantive.data.sources import SOURCES, UnknownSource
from quantive.dossier import NEWS_FAILED, fetch_headlines, stamp_last_run, write_news, write_record, write_statements
from quantive.filings import EsefReader
from quantive.gate import apply_gate
from quantive.issuer import listing_country, listing_identity
from quantive.manager import StopRun, manage
from quantive.models import ClassificationRow, RecordState, RunRecord
from quantive.report import write_report
from quantive.research import attach_filing
from quantive.review import review_row
from quantive.runs import Run
from quantive.screen import rank_rows, write_screen
from quantive.specialists import other_categories
from quantive.story import write_story


def parse_tickers(values: list[str]) -> list[str]:
    found: list[str] = []
    for value in values:
        for part in value.replace(";", ",").replace("\n", ",").split(","):
            token = part.strip().upper()
            if token:
                found.append(token)
    ordered: list[str] = []
    seen: set[str] = set()
    for ticker in found:
        if ticker not in seen:
            seen.add(ticker)
            ordered.append(ticker)
    return ordered


@dataclass
class RunContext:
    tickers: list[str]
    provider: object
    fx: object
    output_dir: Path
    as_of: date | None
    max_workers: int
    narrator: object
    reader: object
    examiner: object
    news: object
    log: object
    specialist: object = None
    committee: object = None
    reviewer: object = None
    registry: object = None
    industry: object = None
    depth: str = "dossier"
    style: str = "lynch"
    source: str = "yahoo"
    source_key: str = ""
    sources: object = None
    loaded: list = field(default_factory=list)
    rows: list[ClassificationRow] = field(default_factory=list)
    saved: bool = False


def _last_run(run: Run) -> dict:
    return {
        "id": run.record.id,
        "created_at": run.record.created_at.isoformat(),
        "todos": [todo.model_dump(mode="json") for todo in run.record.todos],
    }


def run_classification(
    tickers: list[str],
    provider,
    fx,
    output_dir: Path,
    as_of: date | None = None,
    max_workers: int = 4,
    narrator=None,
    reader=None,
    examiner=None,
    news=None,
    specialist=None,
    committee=None,
    reviewer=None,
    industry=None,
    depth: str = "dossier",
    style: str = "lynch",
    source: str = "yahoo",
    source_key: str = "",
    sources=None,
) -> RunRecord:
    run, ctx = open_classification(
        tickers,
        provider,
        fx,
        output_dir,
        as_of=as_of,
        max_workers=max_workers,
        narrator=narrator,
        reader=reader,
        examiner=examiner,
        news=news,
        specialist=specialist,
        committee=committee,
        reviewer=reviewer,
        industry=industry,
        depth=depth,
        style=style,
        source=source,
        source_key=source_key,
        sources=sources,
    )
    return finish_classification(run, ctx)


def open_classification(
    tickers: list[str],
    provider,
    fx,
    output_dir: Path,
    as_of: date | None = None,
    max_workers: int = 4,
    narrator=None,
    reader=None,
    examiner=None,
    news=None,
    specialist=None,
    committee=None,
    reviewer=None,
    industry=None,
    depth: str = "dossier",
    style: str = "lynch",
    source: str = "yahoo",
    source_key: str = "",
    sources=None,
) -> tuple[Run, RunContext]:
    """Create the run and write it before the first step, so a poll can see it."""
    if style not in DEFAULT.styles:
        known = ", ".join(DEFAULT.styles)
        raise ValueError(f"Unknown style: {style}. Known styles: {known}.")
    ordered = parse_tickers(tickers)
    run = Run(output_dir, ordered)
    ctx = RunContext(
        tickers=ordered,
        provider=provider,
        fx=fx,
        output_dir=output_dir,
        as_of=as_of,
        max_workers=max_workers,
        narrator=narrator,
        reader=reader,
        examiner=examiner,
        news=news,
        log=run.log,
        specialist=specialist,
        committee=committee,
        reviewer=reviewer,
        industry=industry,
        depth=depth if depth in {"screen", "dossier"} else "dossier",
        style=style,
        source=source,
        source_key=source_key,
        sources=sources,
    )
    ctx.registry = DEFAULT.freeze()
    run.save()
    return run, ctx


def finish_classification(run: Run, ctx: RunContext) -> RunRecord:
    manage(run, _workers(ctx, run))
    if ctx.saved:
        snapshot = _last_run(run)
        for row in ctx.rows:
            if not row.error:
                stamp_last_run(ctx.output_dir, row.ticker, snapshot)
    return run.finish()


def _workers(ctx: RunContext, run: Run) -> dict:
    def resolve() -> str:
        from quantive.lookup import ListingCache, Unconfirmed, confirm_tickers, quote_symbol

        run.note("Confirming each listing")
        require_current(ctx.as_of)
        if not ctx.tickers:
            raise StopRun("No tickers.")
        cache = ListingCache(ctx.output_dir / "cache" / "listings", output_dir=ctx.output_dir)
        try:
            found = confirm_tickers(ctx.tickers, quoter=cache.quotes(quote_symbol))
        except Unconfirmed as exc:
            raise StopRun(str(exc)) from exc
        return ", ".join(f"{item.symbol} {item.name}" for item in found)

    def load() -> str:
        listed = ", ".join(ctx.tickers) or "none"
        run.note(f"{listed} · Statements · loading the current report")
        try:
            ctx.provider = _provider_for(ctx)
        except UnknownSource as exc:
            raise StopRun(str(exc)) from exc
        ctx.loaded = _load_all(ctx)
        ctx.rows = [_row_from_loaded(ticker, item, ctx.style) for ticker, item in zip(ctx.tickers, ctx.loaded)]
        failures = sum(1 for item in ctx.loaded if item[0] == "error")
        return f"{len(ctx.loaded) - failures} statements, {failures} failed"

    def normalize() -> str:
        ready = 0
        for row, item in zip(ctx.rows, ctx.loaded):
            if row.state == RecordState.blocked:
                continue
            if item and item[0] == "ok":
                run.note(f"{row.ticker} · Industry · naming the industry")
                _assign_industry(ctx, row, item[1])
            row.state = RecordState.normalized
            ready += 1
        return f"{ready} normalized"

    def gate() -> str:
        run.note("Checking data quality")
        blocked = 0
        for row in ctx.rows:
            apply_gate(row)
            if row.state == RecordState.blocked:
                blocked += 1
        return f"{blocked} blocked"

    def research() -> str:
        if ctx.depth == "screen":
            return "Skipped. Screen run."
        reader = ctx.reader or EsefReader(ctx.output_dir / "cache")
        _attach_research(ctx.rows, reader, ctx.examiner, ctx.log, ctx.specialist, ctx.registry, run.note)
        run.note("Saving the filing notes")
        _save_dossier(ctx)
        return _research_detail(ctx.rows)

    def classify_rows() -> str:
        label = _style_label(ctx)
        labeled = 0
        for row, item in zip(ctx.rows, ctx.loaded):
            row.active_style = ctx.style
            run.note(f"{row.ticker} · {label} · reading the category")
            if _isolate(row, lambda row=row, item=item: _classify_item(row, item, ctx.registry)):
                labeled += 1
        return f"{labeled} labels"

    def score() -> str:
        label = _style_label(ctx)
        _attach_scores(
            ctx.rows,
            ctx.log,
            ctx.registry,
            lambda row: run.note(f"{row.ticker} · {label} · writing the score"),
        )
        return _score_detail(ctx.rows)

    def story() -> str:
        if ctx.depth == "screen":
            run.add_rows(ctx.rows)
            return "Skipped. Screen run."
        told = _attach_stories(
            ctx.rows,
            ctx.narrator or write_story,
            ctx.log,
            ctx.max_workers,
            ctx.registry,
            lambda ticker: run.note(f"{ticker} · Story · writing the two-minute story"),
        )
        ctx.rows = told
        run.add_rows(told)
        return _story_detail(told)

    def review() -> str:
        if ctx.depth == "screen":
            return "Skipped. Screen run."
        _review_all(ctx.rows, lambda row: run.note(f"{row.ticker} · Review · checking the scores"))
        _red_team_all(
            ctx.rows,
            ctx.reviewer,
            ctx.registry,
            lambda row: run.note(f"{row.ticker} · Review · challenging the thesis"),
        )
        _retry_material(ctx, run)
        again = [row for row in ctx.rows if row.retries]
        _review_all(again, lambda row: run.note(f"{row.ticker} · Review · checking the scores"))
        _red_team_all(
            again,
            ctx.reviewer,
            ctx.registry,
            lambda row: run.note(f"{row.ticker} · Review · challenging the thesis"),
        )
        flagged = sum(1 for row in ctx.rows if row.review is not None and row.review.status == "flagged")
        for row in ctx.rows:
            if row.state != RecordState.blocked and row.review is not None and not row.error:
                row.state = RecordState.challenged
        return f"{flagged} flagged"

    def report() -> str:
        if ctx.depth == "screen":
            return "Skipped. Screen run."
        written = 0
        for row in ctx.rows:
            if row.error:
                continue
            run.note(f"{row.ticker} · Report · writing the research report")
            try:
                row.report = write_report(row)
            except AsOfNotSupported:
                raise
            except Exception as exc:
                row.error = str(exc)
                continue
            if row.state == RecordState.challenged and publishable(row):
                row.state = RecordState.published
            if row.report.sections:
                written += 1
        run.add_rows(ctx.rows)
        return f"{written} reports"

    def save() -> str:
        run.note("Saving the label table")
        write_table([row.model_dump() for row in ctx.rows], ctx.output_dir)
        snapshot = _last_run(run)
        for row in ctx.rows:
            write_record(ctx.output_dir, row, last_run=snapshot)
        ctx.saved = True
        return str(ctx.output_dir / "classifications.csv")

    def screen() -> str:
        run.note("Ranking the screen")
        lines = rank_rows(ctx.rows)
        write_screen(ctx.output_dir, lines)
        run.record.screen = lines
        run.add_rows(ctx.rows)
        return f"{len(lines)} ranked"

    def decide() -> str:
        if ctx.depth == "screen":
            return "Skipped. Screen run."
        initiated = 0
        for row in ctx.rows:
            if row.error:
                continue
            run.note(f"{row.ticker} · Committee · choosing the action")
            try:
                commit_decision(row, complete=ctx.committee, registry=ctx.registry)
            except AsOfNotSupported:
                raise
            except Exception as exc:
                row.error = str(exc)
                continue
            if row.state == RecordState.published and publishable(row):
                row.state = RecordState.decided
            if row.fund is not None and row.fund.action == "initiate":
                initiated += 1
            write_record(ctx.output_dir, row, last_run=_last_run(run))
        run.add_rows(ctx.rows)
        return f"{initiated} initiate"

    def book() -> str:
        if ctx.depth == "screen":
            return "Skipped. Screen run."
        run.note("Allocating the book")
        record = build_book(ctx.rows)
        write_book(ctx.output_dir, record)
        run.record.book = record
        for row in ctx.rows:
            write_record(ctx.output_dir, row, last_run=_last_run(run))
        run.add_rows(ctx.rows)
        return f"{record.status} cash {record.cash:.2f}"

    def backtest() -> str:
        run.note("Checking point-in-time data")
        return run_backtest(ctx.provider, ctx.fx, ctx.rows, ctx.output_dir)

    return {
        "resolve": resolve,
        "load": load,
        "normalize": normalize,
        "gate": gate,
        "research": research,
        "classify": classify_rows,
        "score": score,
        "story": story,
        "review": review,
        "report": report,
        "save": save,
        "screen": screen,
        "decide": decide,
        "book": book,
        "backtest": backtest,
    }


def _provider_for(ctx: RunContext):
    """Use an injected provider, or build the plugged source card."""
    if ctx.provider is not None:
        return ctx.provider
    catalog = SOURCES if ctx.sources is None else ctx.sources
    return catalog.build(ctx.source, ctx.output_dir, key=ctx.source_key)


def _load_all(ctx: RunContext) -> list:
    loaded: list = [None] * len(ctx.tickers)
    workers = max(1, min(ctx.max_workers, len(ctx.tickers)))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {
            pool.submit(_fetch, ctx.provider, ctx.fx, ticker, ctx.as_of, ctx.log): index
            for index, ticker in enumerate(ctx.tickers)
        }
        for future in as_completed(futures):
            loaded[futures[future]] = future.result()
    return loaded


def _row_from_loaded(ticker: str, item, style: str = "lynch") -> ClassificationRow:
    if item[0] == "error":
        row = ClassificationRow.model_validate(_error_row(ticker, item[1]))
        row.state = RecordState.blocked
        row.block_reason = item[1]
        row.active_style = style
        return row
    raw = item[1]
    snapshot = build_features(raw, item[2])
    row = ClassificationRow(
        ticker=raw.ticker,
        name=snapshot.name,
        inputs=snapshot.public_inputs(),
        state=RecordState.ingested,
        sector=snapshot.sector,
        country=listing_country(raw.ticker),
        active_style=style,
    )
    row.issuer = listing_identity(raw.ticker, raw.currency, raw.isin)
    return row


def _assign_industry(ctx: RunContext, row: ClassificationRow, raw) -> None:
    from quantive.agents import resolve
    from quantive.industry_agent import assign_industry
    from quantive.playbook import prior_decision

    spec = resolve("industry", row, ctx.registry)
    stored = prior_decision(ctx.output_dir, row.ticker)
    assign_industry(row, raw, stored=stored, complete=ctx.industry, spec=spec)


def _classify_item(row: ClassificationRow, item, registry=None) -> bool:
    if row.state == RecordState.blocked or row.error or not item or item[0] != "ok":
        return False
    spec = _spec_for(row, registry, "classify")
    if spec is None:
        return False
    from quantive.playbook import note_filing, stamp_snapshot

    snapshot = stamp_snapshot(build_features(item[1], item[2]), row.industry_decision)
    labeled = spec.runner(snapshot, steps=spec.steps).as_dict()
    row.category = labeled["category"]
    row.category_label = labeled["category_label"]
    row.flags = list(labeled["flags"])
    row.confidence = labeled["confidence"]
    row.peg = labeled["peg"]
    row.pegy = labeled["pegy"]
    row.pegy_band = labeled["pegy_band"]
    row.trace = list(labeled["trace"])
    row.inputs = labeled["inputs"]
    if (row.active_style or "lynch") == "lynch":
        row.classification_note = other_categories(row.category)
    else:
        row.classification_note = " ".join(row.trace)
    row.state = RecordState.classified
    note_filing(row)
    record(row, spec, "lynch" if spec.id == "lynch_v1" else spec.id)
    return True


def _isolate(row: ClassificationRow, fn):
    """One ticker's failure stays on that row. A past as_of still stops the task."""
    try:
        return fn()
    except AsOfNotSupported:
        raise
    except Exception as exc:
        row.error = str(exc)
        return None


def _review_all(rows: list[ClassificationRow], note=None) -> None:
    for row in rows:
        if row.error:
            continue
        if note is not None:
            note(row)
        _isolate(row, lambda row=row: review_row(row))


def _red_team_all(rows: list[ClassificationRow], reviewer, registry=None, note=None) -> None:
    for row in rows:
        if row.error:
            continue
        if note is not None:
            note(row)
        _isolate(row, lambda row=row: apply_red_team(row, complete=reviewer, registry=registry))


def _retry_material(ctx: RunContext, run: Run | None = None) -> None:
    """One return to the specialist sections. A second challenge does not retry."""
    reader = ctx.reader or EsefReader(ctx.output_dir / "cache")
    label = _style_label(ctx)
    for row, item in zip(ctx.rows, ctx.loaded):
        if not row.material or row.retries or row.state == RecordState.blocked:
            continue
        row.retries = 1
        if run is not None:
            run.note(f"{row.ticker} · Filing examiner · reading the annual report")
        attach_filing(row, reader, ctx.examiner)
        if run is not None:
            run.note(f"{row.ticker} · Business, forensic, growth · reading the company")
        _finish_research(row, ctx.specialist, ctx.registry)
        if run is not None:
            run.note(f"{row.ticker} · {label} · reading the category")
        if _classify_item(row, item, ctx.registry):
            if run is not None:
                run.note(f"{row.ticker} · {label} · writing the score")
            _score_one(row, ctx.log, ctx.registry)


def write_table(rows: list[dict], output_dir: Path) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    serializable = []
    for row in rows:
        item = dict(row)
        item["flags"] = json.dumps(item.get("flags") or [])
        item["trace"] = json.dumps(item.get("trace") or [])
        item["inputs"] = json.dumps(item.get("inputs") or {}, default=str)
        item["story"] = json.dumps(item.get("story") or {}, default=str)
        item["scores"] = json.dumps(item.get("scores"), default=str)
        item["research"] = json.dumps(item.get("research"), default=str)
        item["issuer"] = json.dumps(item.get("issuer"), default=str)
        item["business"] = json.dumps(item.get("business"), default=str)
        item["growth"] = json.dumps(item.get("growth"), default=str)
        item["review"] = json.dumps(item.get("review"), default=str)
        item["report"] = json.dumps(item.get("report"), default=str)
        item["claims"] = json.dumps(item.get("claims") or [], default=str)
        item["forensic"] = json.dumps(item.get("forensic"), default=str)
        item["fund"] = json.dumps(item.get("fund"), default=str)
        item["filing_quality"] = json.dumps(item.get("filing_quality"), default=str)
        item["industry_decision"] = json.dumps(item.get("industry_decision"), default=str)
        item["styles"] = json.dumps(item.get("styles") or [], default=str)
        item["agent_ids"] = json.dumps(item.get("agent_ids") or [], default=str)
        serializable.append(item)
    frame = pd.DataFrame(serializable)
    csv_path = output_dir / "classifications.csv"
    frame.to_csv(csv_path, index=False)
    frame.to_parquet(output_dir / "classifications.parquet", index=False)
    from quantive.db import copy_saved

    copy_saved("classifications", "current", csv_path, rows, output_dir)


def _attach_scores(rows: list[ClassificationRow], log, registry=None, note=None) -> None:
    for row in rows:
        if note is not None:
            note(row)
        _isolate(row, lambda row=row: _score_one(row, log, registry))


def _score_one(row: ClassificationRow, log, registry=None) -> None:
    if row.state != RecordState.classified or row.error or not row.category:
        return
    spec = _spec_for(row, registry, "score")
    if spec is None:
        return
    row.scores = spec.runner(row)
    if row.filing_quality is not None:
        row.scores.quality = row.filing_quality
    row.state = RecordState.valued
    record(row, spec, "lynch" if spec.id == "lynch_v1" else spec.id)
    _fill_styles(row, registry)
    if log is not None and row.scores is not None:
        log.info(
            "ticker=%s financials=%s valuation=%s",
            row.ticker,
            _score_value(row.scores.financials.score),
            _score_value(row.scores.valuation.score),
        )


def _spec_for(row: ClassificationRow, registry, kind: str):
    """Lynch still routes by statement shape. Every other style uses its own engines."""
    style = row.active_style or "lynch"
    callsite = "classify" if kind == "classify" else "score"
    if style == "lynch":
        return open_engine(callsite, row, registry)
    if row.state == RecordState.blocked or row.block_reason or row.error:
        return None
    reg = DEFAULT if registry is None else registry
    chosen = reg.styles.get(style)
    if chosen is None:
        return None
    agent_id = chosen.classify if kind == "classify" else chosen.valuation
    slot = "classify" if kind == "classify" else "valuation"
    return reg.agents[slot][agent_id]


def _fill_styles(row: ClassificationRow, registry) -> None:
    """Store the strategy that ran. The other registered strategies stay unused."""
    from quantive.stylekit import read_from_primary

    reg = DEFAULT if registry is None else registry
    active = row.active_style or "lynch"
    style = reg.styles.get(active)
    if style is None:
        row.styles = []
        return
    spec = reg.agents["classify"][style.classify]
    row.styles = [read_from_primary(row, style.id, style.label, list(spec.steps))]


def _score_detail(rows: list[ClassificationRow]) -> str:
    scored = sum(1 for row in rows if row.scores is not None)
    return f"{scored} scored"


def _attach_research(rows: list[ClassificationRow], reader, examiner, log, specialist=None, registry=None, note=None) -> None:
    for row in rows:
        if row.error or row.state == RecordState.blocked:
            continue
        try:
            if note is not None:
                note(f"{row.ticker} · Filing examiner · reading the annual report")
            attach_filing(row, reader, examiner)
            if note is not None:
                note(f"{row.ticker} · Business, forensic, growth · reading the company")
            _finish_research(row, specialist, registry)
        except AsOfNotSupported:
            raise
        except Exception as exc:
            row.error = str(exc)
            continue
        if log is not None and row.research is not None:
            quality = row.filing_quality.score if row.filing_quality is not None else None
            log.info(
                "ticker=%s research=%s quality=%s",
                row.ticker,
                row.research.status,
                _score_value(quality),
            )


def _finish_research(row: ClassificationRow, specialist=None, registry=None) -> None:
    quotes = list(row.research.quotes) if row.research is not None else []
    row.claims = claims_from_quotes(quotes)
    commit_specialists(row, complete=specialist, registry=registry)


def _save_dossier(ctx: RunContext) -> None:
    """Write the loaded series and headlines. This does not touch the category."""
    pulled = ctx.as_of or date.today()
    for ticker, item, row in zip(ctx.tickers, ctx.loaded, ctx.rows):
        if not item or item[0] != "ok":
            continue
        write_statements(ctx.output_dir, item[1], pulled)
        if row.research is None:
            continue
        try:
            headlines = fetch_headlines(ticker, download=ctx.news)
        except Exception:
            row.research.news_note = NEWS_FAILED
            if ctx.log is not None:
                ctx.log.warning("ticker=%s news=failed", ticker)
            continue
        write_news(ctx.output_dir, ticker, headlines)
        row.research.headlines = [line.title for line in headlines]


def _research_detail(rows: list[ClassificationRow]) -> str:
    counts = {"read": 0, "missing": 0, "not_applicable": 0}
    for row in rows:
        if row.research is None or row.research.status not in counts:
            continue
        counts[row.research.status] += 1
    return (
        f"{counts['read']} read, {counts['missing']} missing, "
        f"{counts['not_applicable']} not applicable"
    )


def _score_value(value: float | None) -> str:
    return "-" if value is None else f"{value:.1f}"


def _style_label(ctx: RunContext) -> str:
    style = DEFAULT.styles.get(ctx.style)
    return style.label if style is not None else ctx.style


def _attach_stories(
    rows: list[ClassificationRow],
    narrator,
    log,
    max_workers: int,
    registry=None,
    note=None,
) -> list[ClassificationRow]:
    if not rows:
        return []
    told: list[ClassificationRow | None] = [None] * len(rows)
    workers = max(1, min(max_workers, len(rows)))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {
            pool.submit(_with_story, row, narrator, log, registry, note): index for index, row in enumerate(rows)
        }
        for future in as_completed(futures):
            told[futures[future]] = future.result()
    return [row for row in told if row is not None]


def _with_story(row: ClassificationRow, narrator, log, registry=None, note=None) -> ClassificationRow:
    if note is not None and not row.error:
        note(row.ticker)
    try:
        return commit_story(row, narrator, log, registry)
    except Exception as exc:
        row.error = str(exc)
        return row


def _story_detail(rows: list[ClassificationRow]) -> str:
    key_missing = any(
        row.story and row.story.note == "ANTHROPIC_API_KEY is not set." for row in rows
    )
    written = sum(1 for row in rows if row.story and row.story.status == "written")
    if key_missing and written == 0:
        return "ANTHROPIC_API_KEY is not set."
    counts: dict[str, int] = {}
    for row in rows:
        status = row.story.status if row.story else "skipped"
        counts[status] = counts.get(status, 0) + 1
    return ", ".join(f"{count} {status}" for status, count in counts.items())


def classify_one(provider, fx, ticker: str, as_of: date | None, log=None) -> dict:
    found = _fetch(provider, fx, ticker, as_of, log)
    if found[0] == "error":
        return _error_row(ticker, found[1])
    return _label(found[1], found[2], log)


def _fetch(provider, fx, ticker: str, as_of: date | None, log):
    try:
        raw = provider.snapshot(ticker, as_of)
        rate = fx.eur_per_unit(raw.currency) if raw.market_cap is not None else None
        return ("ok", raw, rate)
    except AsOfNotSupported:
        raise
    except Exception as exc:
        if log is not None:
            log.warning("ticker=%s error=%s", ticker, exc)
        return ("error", str(exc))


def _label(raw, rate, log) -> dict:
    spec = open_engine("classify", ClassificationRow(ticker=raw.ticker))
    row = spec.runner(build_features(raw, rate), steps=spec.steps).as_dict()
    if log is not None:
        log.info("ticker=%s category=%s pegy=%s", row.get("ticker"), row.get("category"), row.get("pegy"))
    return row


def _error_row(ticker: str, message: str) -> dict:
    return {
        "ticker": ticker,
        "name": None,
        "category": None,
        "category_label": None,
        "flags": [],
        "confidence": None,
        "peg": None,
        "pegy": None,
        "pegy_band": None,
        "trace": [],
        "inputs": {},
        "error": message,
    }
