from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from quantive.data.cache import JsonCache
from quantive.data.fx import FxRates
from quantive.data.provider import AsOfNotSupported
from quantive.data.yahoo import YahooProvider
from quantive.company import load_company
from quantive.dossier import read_record, write_record
from quantive.events import UnknownEvent, apply_event, chain_for
from quantive.models import ClassificationRow, RunRecord, ToolDescription
from quantive.pipeline import parse_tickers, run_classification
from quantive.tools import tool_catalog
from quantive.universe import SAMPLE_TICKERS

MAX_TICKERS = 30


class ClassifyRequest(BaseModel):
    tickers: list[str] = Field(default_factory=list)


class EventRequest(BaseModel):
    ticker: str
    event: str


def create_app(
    provider=None,
    fx=None,
    output_dir: Path | None = None,
    narrator=None,
    reader=None,
    examiner=None,
    news=None,
) -> FastAPI:
    app = FastAPI(title="Quantive", version="0.1.0")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
        allow_methods=["*"],
        allow_headers=["*"],
    )
    directory = Path(output_dir) if output_dir is not None else Path("data")
    app.state.provider = provider
    app.state.fx = fx
    app.state.output_dir = directory
    app.state.narrator = narrator
    app.state.reader = reader
    app.state.examiner = examiner
    app.state.news = news

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/db")
    def database() -> dict[str, str | bool]:
        from quantive.db import ping

        try:
            return ping()
        except Exception as exc:
            raise HTTPException(status_code=503, detail="Database is unavailable.") from exc

    @app.get("/sample")
    def sample() -> dict[str, list[str]]:
        return {"tickers": list(SAMPLE_TICKERS)}

    @app.get("/tools", response_model=list[ToolDescription])
    def tools() -> list[ToolDescription]:
        return tool_catalog()

    @app.get("/companies/{ticker}")
    def company_route(ticker: str) -> dict:
        payload = load_company(app.state.output_dir, ticker)
        if payload is None:
            raise HTTPException(status_code=404, detail="No saved record for that ticker.")
        return payload

    @app.get("/runs/{run_id}", response_model=RunRecord)
    def read_run(run_id: str) -> RunRecord:
        path = app.state.output_dir / "runs" / f"{run_id}.json"
        if not path.exists():
            raise HTTPException(status_code=404, detail="Run not found.")
        return RunRecord.model_validate_json(path.read_text(encoding="utf-8"))

    @app.post("/classify", response_model=RunRecord)
    def classify_route(body: ClassifyRequest) -> RunRecord:
        tickers = parse_tickers(body.tickers)
        if not tickers:
            raise HTTPException(status_code=400, detail="Provide at least one ticker.")
        if len(tickers) > MAX_TICKERS:
            raise HTTPException(
                status_code=400,
                detail=f"Classify up to {MAX_TICKERS} tickers at a time.",
            )
        try:
            return run_classification(
                tickers,
                _provider(app),
                _fx(app),
                app.state.output_dir,
                narrator=app.state.narrator,
                reader=app.state.reader,
                examiner=app.state.examiner,
                news=app.state.news,
            )
        except AsOfNotSupported as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/events")
    def event_route(body: EventRequest) -> dict:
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

    return app


def _provider(app: FastAPI):
    if app.state.provider is not None:
        return app.state.provider
    cache = JsonCache(app.state.output_dir / "cache")
    return YahooProvider(cache=cache)


def _fx(app: FastAPI):
    if app.state.fx is not None:
        return app.state.fx
    return FxRates(app.state.output_dir / "cache" / "fx")


app = create_app()
