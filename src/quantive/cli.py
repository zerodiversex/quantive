import argparse
from pathlib import Path

from quantive.data.fx import FxRates
from quantive.pipeline import run_classification
from quantive.universe import SAMPLE_TICKERS


def _part(part: dict | None) -> str:
    if not part or part.get("score") is None:
        return "-"
    return f"{part['score']:.1f}"


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Classify listings. The default style is Lynch.")
    parser.add_argument("tickers", nargs="*", help="Local tickers, for example SAP.DE BMW.DE")
    parser.add_argument("--sample", action="store_true", help="Use the built-in European sample")
    parser.add_argument("--out", default="data", help="Directory for the label table")
    parser.add_argument("--screen", action="store_true", help="Classify and score only. Skip model drafts.")
    parser.add_argument("--style", default="lynch", help="Active style: lynch, canslim, or minervini")
    parser.add_argument("--source", default="yahoo", help="Statement source. The default is Yahoo.")
    parser.add_argument("--source-key", default="", help="API key or connector address for the plugged source.")
    args = parser.parse_args(argv)
    tickers = list(SAMPLE_TICKERS) if args.sample else list(args.tickers)
    if not tickers:
        parser.error("Pass tickers, or use --sample.")
    from quantive.db import sync_catalog

    sync_catalog()
    output_dir = Path(args.out)
    fx = FxRates(output_dir / "cache" / "fx")
    run = run_classification(
        tickers,
        None,
        fx,
        output_dir,
        depth="screen" if args.screen else "dossier",
        style=args.style,
        source=args.source,
        source_key=args.source_key,
    )
    print(f"run {run.id}")
    for todo in run.todos:
        detail = f"\t{todo.detail}" if todo.detail else ""
        print(f"{todo.status.value}\t{todo.title}{detail}")
    rows = [row.model_dump() for row in run.rows]
    for row in rows:
        if row.get("error"):
            print(f"{row['ticker']}\terror\t{row['error']}")
            continue
        flags = ",".join(row.get("flags") or []) or "-"
        pegy = row.get("pegy")
        pegy_text = "-" if pegy is None else f"{pegy:.2f}"
        scores = row.get("scores") or {}
        print(
            f"{row['ticker']}\t{row.get('category_label')}\t{row.get('confidence')}\t"
            f"PEGY {pegy_text}\t{flags}\t"
            f"Q {_part(scores.get('quality'))} F {_part(scores.get('financials'))} "
            f"V {_part(scores.get('valuation'))}"
        )
        story = row.get("story") or {}
        line = story.get("headline") or story.get("note")
        if line:
            print(f"\t{line}")


if __name__ == "__main__":
    main()
