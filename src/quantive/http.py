"""HTTP handlers. The app in api.py binds these to routes."""

import inspect
import threading
from collections.abc import Callable
from typing import NoReturn

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from quantive.data.fx import FxRates
from quantive.data.provider import AsOfNotSupported
from quantive.data.sources import SOURCES
from quantive.company import load_company
from quantive.dossier import read_record, write_record
from quantive.events import UnknownEvent, apply_event, chain_for
from quantive import lookup as listings
from quantive.lookup import lookup_line
from quantive.models import ClassificationRow, RunRecord, StepStatus, ToolDescription
from quantive.pipeline import finish_classification, open_classification, parse_tickers, run_classification
from quantive.tools import tool_catalog
from quantive.universe import SAMPLE_TICKERS

MAX_TICKERS = 30


class ClassifyRequest(BaseModel):
    tickers: list[str] = Field(default_factory=list)
    depth: str = "dossier"
    style: str = "lynch"
    source: str = "yahoo"
    source_key: str = ""


class OneRequest(BaseModel):
    ticker: str
    depth: str = "dossier"
    style: str = "lynch"
    source: str = "yahoo"
    source_key: str = ""


class StartedRun(BaseModel):
    id: str


class EventRequest(BaseModel):
    ticker: str
    event: str


class LookupRequest(BaseModel):
    text: str = ""


class LookupCandidate(BaseModel):
    symbol: str
    name: str
    exchange: str


class LookupGroup(BaseModel):
    input: str
    status: str
    candidates: list[LookupCandidate]


class LookupResponse(BaseModel):
    groups: list[LookupGroup]


def bind(app: FastAPI, handler: Callable) -> Callable:
    """Give a handler the app. FastAPI still sees only the request arguments."""
    signature = inspect.signature(handler)
    exposed = [param for name, param in signature.parameters.items() if name != "app"]

    def route(*args, **kwargs):
        return handler(app, *args, **kwargs)

    route.__name__ = handler.__name__
    route.__signature__ = signature.replace(parameters=exposed)
    return route


def health() -> dict[str, str]:
    return {"status": "ok"}


def database() -> dict[str, str | bool]:
    from quantive.db import ping

    try:
        return ping()
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Database is unavailable.") from exc


def sample() -> dict[str, list[str]]:
    return {"tickers": list(SAMPLE_TICKERS)}


def lookup(app: FastAPI, body: LookupRequest) -> LookupResponse:
    """Search listings for a typed line. This does not open a run."""
    try:
        groups = lookup_line(body.text, **_cached_lookup(app))
    except ValueError as exc:
        raise_client_error(exc)
    return LookupResponse(
        groups=[
            LookupGroup(
                input=group.input,
                status=group.status,
                candidates=[
                    LookupCandidate(symbol=item.symbol, name=item.name, exchange=item.exchange)
                    for item in group.candidates
                ],
            )
            for group in groups
        ]
    )


def _cached_lookup(app: FastAPI) -> dict:
    args = _lookup_args(app)
    cache = listings.ListingCache(
        app.state.output_dir / "cache" / "listings",
        output_dir=app.state.output_dir,
    )
    args["searcher"] = cache.searches(args.get("searcher") or listings.yahoo_search)
    args["quoter"] = cache.quotes(args.get("quoter") or listings.quote_symbol)
    return args


def _lookup_args(app: FastAPI) -> dict:
    args = {}
    for name in ("searcher", "quoter", "rewriter"):
        value = getattr(app.state, name, None)
        if value is not None:
            args[name] = value
    return args


def styles() -> list[dict]:
    from quantive.agents import DEFAULT
    from quantive.agents.spec import PROFILE_SLOTS

    listed = []
    for style in DEFAULT.styles.values():
        classify = DEFAULT.agents["classify"][style.classify]
        valuation = DEFAULT.agents["valuation"][style.valuation]
        slots = [_slot_view(DEFAULT, style, slot) for slot in PROFILE_SLOTS]
        listed.append(
            {
                "id": style.id,
                "label": style.label,
                "classify_steps": list(classify.steps),
                "valuation_steps": list(valuation.steps),
                "slots": slots,
            }
        )
    return listed


def _slot_view(registry, style, slot: str) -> dict:
    if slot == "classify":
        agent_id = style.classify
    elif slot == "valuation":
        agent_id = style.valuation
    else:
        agent_id = style.draft_id(slot) or registry.routes[slot]["default"]
    spec = registry.agents[slot][agent_id]
    prompt = None
    if spec.prompts is not None and spec.prompt_name:
        prompt = {
            "file": spec.prompt_name,
            "system": spec.prompts.system,
            "base": spec.prompts.base,
            "rewrite": spec.prompts.rewrite,
        }
    return {
        "slot": slot,
        "agent_id": spec.id,
        "steps": list(spec.steps),
        "model": spec.model,
        "tools": list(spec.tools),
        "prompt": prompt,
    }


def source_catalog() -> list[dict]:
    return [
        {
            "id": card.id,
            "label": card.label,
            "current_only": card.current_only,
            "note": card.note,
            "credential": card.credential,
        }
        for card in SOURCES.cards()
    ]


def tools() -> list[ToolDescription]:
    return tool_catalog()


def company(app: FastAPI, ticker: str) -> dict:
    payload = load_company(app.state.output_dir, ticker)
    if payload is None:
        raise HTTPException(status_code=404, detail="No saved record for that ticker.")
    return payload


def read_run(app: FastAPI, run_id: str) -> RunRecord:
    path = app.state.output_dir / "runs" / f"{run_id}.json"
    if not path.exists():
        raise HTTPException(status_code=404, detail="Run not found.")
    return RunRecord.model_validate_json(path.read_text(encoding="utf-8"))


def classify_run(app: FastAPI, body: ClassifyRequest) -> RunRecord:
    try:
        return run_classification(**classification_args(app, body))
    except (ValueError, AsOfNotSupported) as exc:
        raise_client_error(exc)


def start_one(app: FastAPI, body: OneRequest) -> StartedRun:
    """Run the same walk for a single listing. A list still goes through start_run."""
    found = parse_tickers(body.ticker.replace(";", " ").replace(",", " ").split())
    if len(found) != 1:
        raise HTTPException(
            status_code=400,
            detail="Provide one ticker. Post a list to /classify, or call this route once per name.",
        )
    return start_run(
        app,
        ClassifyRequest(
            tickers=found,
            depth=body.depth,
            style=body.style,
            source=body.source,
            source_key=body.source_key,
        ),
    )


def start_run(app: FastAPI, body: ClassifyRequest) -> StartedRun:
    try:
        run, ctx = open_classification(**classification_args(app, body))
    except (ValueError, AsOfNotSupported) as exc:
        raise_client_error(exc)
    threading.Thread(
        target=walk,
        args=(run, ctx),
        name=f"quantive-{run.record.id}",
        daemon=True,
    ).start()
    return StartedRun(id=run.record.id)


def apply_saved_event(app: FastAPI, body: EventRequest) -> dict:
    ticker = parse_tickers([body.ticker])
    if len(ticker) != 1:
        raise HTTPException(status_code=400, detail="Provide one ticker.")
    try:
        chain_for(body.event)
    except UnknownEvent as exc:
        raise HTTPException(status_code=400, detail=f"Unknown event: {body.event}.") from exc
    path = app.state.output_dir / "companies" / ticker[0] / "record.json"
    if not path.exists():
        raise HTTPException(status_code=404, detail="No saved record for that ticker.")
    payload = read_record(app.state.output_dir, ticker[0])
    known = set(ClassificationRow.model_fields)
    row = ClassificationRow.model_validate({key: value for key, value in payload.items() if key in known})
    updated, deferred = apply_event(row, body.event)
    write_record(app.state.output_dir, updated)
    return {
        "ticker": updated.ticker,
        "event": body.event,
        "chain": list(chain_for(body.event)),
        "deferred": deferred,
        "category": updated.category,
        "confidence": updated.confidence,
        "state": updated.state.value if updated.state else None,
        "weight": updated.weight,
        "review": updated.review.model_dump() if updated.review else None,
    }


def classification_args(app: FastAPI, body: ClassifyRequest) -> dict:
    """The inputs both classify routes pass into the walk."""
    return {
        "tickers": tickers(body),
        "provider": app.state.provider,
        "fx": fx(app),
        "output_dir": app.state.output_dir,
        "narrator": app.state.narrator,
        "reader": app.state.reader,
        "examiner": app.state.examiner,
        "news": app.state.news,
        "depth": body.depth,
        "style": body.style,
        "source": body.source,
        "source_key": body.source_key,
    }


def raise_client_error(exc: ValueError | AsOfNotSupported) -> NoReturn:
    raise HTTPException(status_code=400, detail=str(exc)) from exc


def tickers(body: ClassifyRequest) -> list[str]:
    found = parse_tickers(body.tickers)
    if not found:
        raise HTTPException(status_code=400, detail="Provide at least one ticker.")
    if len(found) > MAX_TICKERS:
        raise HTTPException(
            status_code=400,
            detail=f"Classify up to {MAX_TICKERS} tickers at a time.",
        )
    return found


def walk(run, ctx) -> None:
    """Finish a run started for the page. The page reads the file while this walks."""
    try:
        finish_classification(run, ctx)
    except AsOfNotSupported:
        return
    except Exception as exc:
        if run.record.status == StepStatus.failed:
            return
        run.record.status = StepStatus.failed
        for todo in run.record.todos:
            if todo.status == StepStatus.in_progress and not todo.detail:
                todo.detail = str(exc)
                break
        run.save()


def fx(app: FastAPI):
    if app.state.fx is not None:
        return app.state.fx
    return FxRates(app.state.output_dir / "cache" / "fx")
