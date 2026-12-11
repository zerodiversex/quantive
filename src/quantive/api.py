from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from quantive.http import (
    LookupResponse,
    StartedRun,
    apply_saved_event,
    bind,
    classify_run,
    company,
    database,
    health,
    lookup,
    read_run,
    sample,
    start_one,
    start_run,
    source_catalog,
    styles,
    tools,
)
from quantive.models import RunRecord, ToolDescription


@asynccontextmanager
async def _lifespan(app: FastAPI):
    from quantive.db import sync_catalog

    del app
    sync_catalog()
    yield


def create_app(
    provider=None,
    fx=None,
    output_dir: Path | None = None,
    narrator=None,
    reader=None,
    examiner=None,
    news=None,
) -> FastAPI:
    app = FastAPI(title="Quantive", version="0.1.0", lifespan=_lifespan)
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

    app.get("/health")(health)
    app.get("/db")(database)
    app.get("/sample")(sample)
    app.post("/lookup", response_model=LookupResponse)(bind(app, lookup))
    app.get("/styles")(styles)
    app.get("/sources")(source_catalog)
    app.get("/tools", response_model=list[ToolDescription])(tools)
    app.get("/companies/{ticker}")(bind(app, company))
    app.get("/runs/{run_id}", response_model=RunRecord)(bind(app, read_run))
    app.post("/classify", response_model=RunRecord)(bind(app, classify_run))
    app.post("/classify/start", response_model=StartedRun)(bind(app, start_run))
    app.post("/classify/one", response_model=StartedRun)(bind(app, start_one))
    app.post("/events")(bind(app, apply_saved_event))
    return app


app = create_app()
