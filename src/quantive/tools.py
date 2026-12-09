"""Typed tools a later orchestrator can call. The label is still the classify function."""

from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Callable

from pydantic import BaseModel

from quantive.dossier import fetch_headlines, write_news, write_statements
from quantive.models import (
    ClassificationRow,
    ClassifyTickersInput,
    ExplainListingInput,
    FetchNewsInput,
    FetchNewsOutput,
    ParseTickersInput,
    ParseTickersOutput,
    RunRecord,
    SaveStatementsInput,
    SaveStatementsOutput,
    Story,
    ToolDescription,
)
from quantive.pipeline import classify_one, parse_tickers, run_classification
from quantive.story import write_story


@dataclass
class ToolContext:
    provider: object
    fx: object
    output_dir: Path


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    input_model: type[BaseModel]
    output_model: type[BaseModel]
    fn: Callable[[ToolContext, BaseModel], BaseModel]


def _parse(ctx: ToolContext, data: BaseModel) -> ParseTickersOutput:
    payload = ParseTickersInput.model_validate(data)
    return ParseTickersOutput(tickers=parse_tickers([payload.text]))


def _classify_one(ctx: ToolContext, data: BaseModel) -> ClassificationRow:
    payload = ClassifyTickersInput.model_validate(data)
    if len(payload.tickers) != 1:
        raise ValueError("classify_listing takes one ticker.")
    return ClassificationRow.model_validate(
        classify_one(ctx.provider, ctx.fx, payload.tickers[0], None, None)
    )


def _classify_run(ctx: ToolContext, data: BaseModel) -> RunRecord:
    payload = ClassifyTickersInput.model_validate(data)
    return run_classification(payload.tickers, ctx.provider, ctx.fx, ctx.output_dir)


def _explain(ctx: ToolContext, data: BaseModel) -> Story:
    payload = ExplainListingInput.model_validate(data)
    return write_story(payload.row)


def _save_statements(ctx: ToolContext, data: BaseModel) -> SaveStatementsOutput:
    payload = SaveStatementsInput.model_validate(data)
    raw = ctx.provider.snapshot(payload.ticker)
    path = write_statements(ctx.output_dir, raw, date.today())
    return SaveStatementsOutput(ticker=raw.ticker, path=str(path))


def _fetch_news(ctx: ToolContext, data: BaseModel) -> FetchNewsOutput:
    payload = FetchNewsInput.model_validate(data)
    headlines = fetch_headlines(payload.ticker)
    path = write_news(ctx.output_dir, payload.ticker, headlines)
    return FetchNewsOutput(
        ticker=payload.ticker,
        path=str(path),
        headlines=[item.title for item in headlines],
    )


TOOLS: dict[str, Tool] = {
    tool.name: tool
    for tool in (
        Tool(
            name="parse_tickers",
            description="Split a ticker list into local symbols such as SAP.DE.",
            input_model=ParseTickersInput,
            output_model=ParseTickersOutput,
            fn=_parse,
        ),
        Tool(
            name="classify_listing",
            description="Load one listing and return its Lynch category, PEGY, and rule trace.",
            input_model=ClassifyTickersInput,
            output_model=ClassificationRow,
            fn=_classify_one,
        ),
        Tool(
            name="classify_run",
            description="Classify a ticker list, write each two-minute story, and save the label table.",
            input_model=ClassifyTickersInput,
            output_model=RunRecord,
            fn=_classify_run,
        ),
        Tool(
            name="explain_listing",
            description="Write the two-minute story for one finished classification. The category is left unchanged.",
            input_model=ExplainListingInput,
            output_model=Story,
            fn=_explain,
        ),
        Tool(
            name="save_statements",
            description="Save the loaded earnings series for one listing. This does not change the category.",
            input_model=SaveStatementsInput,
            output_model=SaveStatementsOutput,
            fn=_save_statements,
        ),
        Tool(
            name="fetch_news",
            description="Save up to eight headlines for one listing. Headlines are not figures and do not change the category.",
            input_model=FetchNewsInput,
            output_model=FetchNewsOutput,
            fn=_fetch_news,
        ),
    )
}


def tool_catalog() -> list[ToolDescription]:
    return [
        ToolDescription(
            name=tool.name,
            description=tool.description,
            input_schema=tool.input_model.model_json_schema(),
            output_schema=tool.output_model.model_json_schema(),
        )
        for tool in TOOLS.values()
    ]


def call_tool(name: str, payload: dict, ctx: ToolContext) -> BaseModel:
    tool = TOOLS[name]
    parsed = tool.input_model.model_validate(payload)
    result = tool.fn(ctx, parsed)
    return tool.output_model.model_validate(result)
