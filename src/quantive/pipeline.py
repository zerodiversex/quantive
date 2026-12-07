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
) -> RunRecord:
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
    )
    ctx.registry = DEFAULT.freeze()
    manage(run, _workers(ctx, run))
    if ctx.saved:
        snapshot = _last_run(run)
        for row in ctx.rows:
            if not row.error:
                stamp_last_run(ctx.output_dir, row.ticker, snapshot)
    return run.finish()


def _workers(ctx: RunContext, run: Run) -> dict:
    def resolve() -> str:
        require_current(ctx.as_of)
        if not ctx.tickers:
            raise StopRun("No tickers.")
        return f"{len(ctx.tickers)} tickers"

    def load() -> str:
        ctx.loaded = _load_all(ctx)
        ctx.rows = [_row_from_loaded(ticker, item) for ticker, item in zip(ctx.tickers, ctx.loaded)]
        failures = sum(1 for item in ctx.loaded if item[0] == "error")
        return f"{len(ctx.loaded) - failures} statements, {failures} failed"

    def normalize() -> str:
        ready = 0
        for row in ctx.rows:
            if row.state == RecordState.blocked:
                continue
            row.state = RecordState.normalized
            ready += 1
        return f"{ready} normalized"

    def gate() -> str:
        blocked = 0
        for row in ctx.rows:
            apply_gate(row)
            if row.state == RecordState.blocked:
                blocked += 1
        return f"{blocked} blocked"

    def research() -> str:
        reader = ctx.reader or EsefReader(ctx.output_dir / "cache")
        _attach_research(ctx.rows, reader, ctx.examiner, ctx.log, ctx.specialist, ctx.registry)
        _save_dossier(ctx)
        return _research_detail(ctx.rows)

    def classify_rows() -> str:
        labeled = 0
        for row, item in zip(ctx.rows, ctx.loaded):
            if _classify_item(row, item, ctx.registry):
                labeled += 1
        return f"{labeled} labels"

    def score() -> str:
        _attach_scores(ctx.rows, ctx.log, ctx.registry)
        return _score_detail(ctx.rows)

    def story() -> str:
        told = _attach_stories(ctx.rows, ctx.narrator or write_story, ctx.log, ctx.max_workers, ctx.registry)
        ctx.rows = told
        run.add_rows(told)
        return _story_detail(told)

    def review() -> str:
        _review_all(ctx.rows)
        _red_team_all(ctx.rows, ctx.reviewer, ctx.registry)
        _retry_material(ctx)
        again = [row for row in ctx.rows if row.retries]
        _review_all(again)
        _red_team_all(again, ctx.reviewer, ctx.registry)
        flagged = sum(1 for row in ctx.rows if row.review is not None and row.review.status == "flagged")
        for row in ctx.rows:
            if row.state != RecordState.blocked and row.review is not None:
                row.state = RecordState.challenged
        return f"{flagged} flagged"

    def report() -> str:
        written = 0
        for row in ctx.rows:
            row.report = write_report(row)
            if row.state == RecordState.challenged and publishable(row):
                row.state = RecordState.published
            if row.report.sections:
                written += 1
        run.add_rows(ctx.rows)
        return f"{written} reports"

    def save() -> str:
        write_table([row.model_dump() for row in ctx.rows], ctx.output_dir)
        snapshot = _last_run(run)
        for row in ctx.rows:
            write_record(ctx.output_dir, row, last_run=snapshot)
        ctx.saved = True
        return str(ctx.output_dir / "classifications.csv")

    def screen() -> str:
        lines = rank_rows(ctx.rows)
        write_screen(ctx.output_dir, lines)
        run.record.screen = lines
        return f"{len(lines)} ranked"

    def decide() -> str:
        initiated = 0
        for row in ctx.rows:
            commit_decision(row, complete=ctx.committee, registry=ctx.registry)
            if row.state == RecordState.published and publishable(row):
                row.state = RecordState.decided
            if row.fund.action == "initiate":
                initiated += 1
            write_record(ctx.output_dir, row, last_run=_last_run(run))
        run.add_rows(ctx.rows)
        return f"{initiated} initiate"

    def book() -> str:
        record = build_book(ctx.rows)
        write_book(ctx.output_dir, record)
        run.record.book = record
        for row in ctx.rows:
            write_record(ctx.output_dir, row, last_run=_last_run(run))
        run.add_rows(ctx.rows)
        return f"{record.status} cash {record.cash:.2f}"

    def backtest() -> str:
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


def _row_from_loaded(ticker: str, item) -> ClassificationRow:
    if item[0] == "error":
        row = ClassificationRow.model_validate(_error_row(ticker, item[1]))
        row.state = RecordState.blocked
        row.block_reason = item[1]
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
    )
    row.issuer = listing_identity(raw.ticker, raw.currency, raw.isin)
    return row


def _classify_item(row: ClassificationRow, item, registry=None) -> bool:
    if row.state == RecordState.blocked or row.error or not item or item[0] != "ok":
        return False
    spec = open_engine("classify", row, registry)
    if spec is None:
        return False
    labeled = spec.runner(build_features(item[1], item[2])).as_dict()
    row.category = labeled["category"]
    row.category_label = labeled["category_label"]
    row.flags = list(labeled["flags"])
    row.confidence = labeled["confidence"]
    row.peg = labeled["peg"]
    row.pegy = labeled["pegy"]
    row.pegy_band = labeled["pegy_band"]
    row.trace = list(labeled["trace"])
    row.inputs = labeled["inputs"]
    row.classification_note = other_categories(row.category)
    row.state = RecordState.classified
    record(row, spec, "lynch" if spec.id == "lynch_v1" else spec.id)
    return True


def _review_all(rows: list[ClassificationRow]) -> None:
    for row in rows:
        review_row(row)


def _red_team_all(rows: list[ClassificationRow], reviewer, registry=None) -> None:
    for row in rows:
        apply_red_team(row, complete=reviewer, registry=registry)


def _retry_material(ctx: RunContext) -> None:
    """One return to the specialist sections. A second challenge does not retry."""
    reader = ctx.reader or EsefReader(ctx.output_dir / "cache")
    for row, item in zip(ctx.rows, ctx.loaded):
        if not row.material or row.retries or row.state == RecordState.blocked:
            continue
        row.retries = 1
        attach_filing(row, reader, ctx.examiner)
        _finish_research(row, ctx.specialist, ctx.registry)
        if _classify_item(row, item, ctx.registry):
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
        serializable.append(item)
    frame = pd.DataFrame(serializable)
    csv_path = output_dir / "classifications.csv"
    frame.to_csv(csv_path, index=False)
    frame.to_parquet(output_dir / "classifications.parquet", index=False)
    from quantive.db import copy_saved

    copy_saved("classifications", "current", csv_path, rows, output_dir)


def _attach_scores(rows: list[ClassificationRow], log, registry=None) -> None:
    for row in rows:
        _score_one(row, log, registry)


def _score_one(row: ClassificationRow, log, registry=None) -> None:
    if row.state != RecordState.classified or row.error or not row.category:
        return
    spec = open_engine("score", row, registry)
    if spec is None:
        return
    row.scores = spec.runner(row)
    if row.filing_quality is not None:
        row.scores.quality = row.filing_quality
    row.state = RecordState.valued
    record(row, spec, "lynch" if spec.id == "lynch_v1" else spec.id)
    if log is not None and row.scores is not None:
        log.info(
            "ticker=%s financials=%s valuation=%s",
            row.ticker,
            _score_value(row.scores.financials.score),
            _score_value(row.scores.valuation.score),
        )


def _score_detail(rows: list[ClassificationRow]) -> str:
    scored = sum(1 for row in rows if row.scores is not None)
    return f"{scored} scored"


def _attach_research(rows: list[ClassificationRow], reader, examiner, log, specialist=None, registry=None) -> None:
    for row in rows:
        if row.error or row.state == RecordState.blocked:
            continue
        attach_filing(row, reader, examiner)
        _finish_research(row, specialist, registry)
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


def _attach_stories(rows: list[ClassificationRow], narrator, log, max_workers: int, registry=None) -> list[ClassificationRow]:
    if not rows:
        return []
    told: list[ClassificationRow | None] = [None] * len(rows)
    workers = max(1, min(max_workers, len(rows)))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {
            pool.submit(_with_story, row, narrator, log, registry): index for index, row in enumerate(rows)
        }
        for future in as_completed(futures):
            told[futures[future]] = future.result()
    return [row for row in told if row is not None]


def _with_story(row: ClassificationRow, narrator, log, registry=None) -> ClassificationRow:
    return commit_story(row, narrator, log, registry)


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
    row = spec.runner(build_features(raw, rate)).as_dict()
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
