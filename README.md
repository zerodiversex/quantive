# Quantive

One company record. Two outputs. Research says what a developed European listing is, how complete the evidence is, and what the category valuation says. The fund says whether that listing may be bought and what weight the book may assign. A Lynch category is not a buy signal.

Categories and growth bands are the ones in *One Up on Wall Street*. The first universe is EU listings plus London and Zurich, using the local ticker (`SAP.DE`, `OR.PA`, `SHEL.L`), not the US ADR. The page is Next.js.

## Run

Python is a uv project. The API is FastAPI. Postgres is SQLModel on SQLAlchemy, and Alembic applies the schema when the API starts. A run still reads the saved files.

```powershell
uv sync
uv run pytest
uv run fastapi dev src/quantive/api.py
```

In another terminal, from the Next.js app:

```powershell
cd web
npm run dev
```

Open http://localhost:3000. The page proxies `/quantive-api` to the API on port 8000.

```powershell
uv run quantive --sample
uv run quantive SAP.DE BMW.DE --out data
```

The manager walks a fixed state list. It can allow one red-team retry. It does not pick a category, a fair value, or a position. `GET /tools` lists the typed tools. A later caller uses those tools. It does not replace `classify()`.

Claude Sonnet 5.5 (`claude-sonnet-5-5`) writes the two-minute story and may fill a specialist section. A draft that cites a figure or a claim that is not on the record is dropped. The call needs `ANTHROPIC_API_KEY` in the environment or in `.env`. Without the key, the specialist sections are filled from accepted quotes and stored ratios.

## What a row means

The first matching rule wins. The label is `classify()` on the normalized snapshot after the specialist sections. The fund action is a later field.

- **Blocked.** The quality gate failed: fewer than four annual years, or a bank, insurer, REIT, or holding company. No category and no valuation.
- **Unclassified.** The gate passed and no rule fits.
- **Turnaround.** The latest year lost money and revenue is still positive. A cyclical industry is noted as `fallen_cyclical`.
- **Cyclical.** Autos, parts, airlines, steel, aluminum, copper, commodity chemicals, tires, oil and gas, homebuilders, or defense. Restaurants and retailers are not included.
- **Asset play.** Growth is not the story, and the stock is cheap against book or net cash.
- **Fast grower.** Three-year earnings growth of at least 20%, with revenue growing too. About €40 billion or more adds `no_longer_small`. Above 25% adds `hot_growth`.
- **Stalwart.** Earnings growth of roughly 8–18% and a market cap of about €5 billion or more.
- **Slow grower.** Growth under about 6% and a dividend.

PEGY is `P/E / (three-year earnings growth % + dividend yield %)`. A missing yield counts as zero. 0.50 is attractive, about 0.67 is okay, above 1 is poor. Blank PEGY is not attractive. The mandate reads PEGY only for fast growers and stalwarts. It does not assign the category.

Classification confidence is only about the label. Research confidence is about the filing and the three sections. Investment conviction is only the committee’s, and it is not a weight.

## Done

The straight research run is in place, and the fund steps sit after the screen: mandate, committee, and book. Weights obey the caps in `book.py`. A known event that hits a stored kill-criterion marks the decision stale and leaves the weight unchanged. `STATUS.md` is the short map.

## Up next

Nothing further in this build. A later change starts from the schema in `src/quantive/models.py` and does not add the items under Not doing.

## Not doing

- Point-in-time statement history, Swiss filings, and consensus forecasts.
- Bank, insurer, REIT, and holding-company valuation models. A later bank score, if one is added, uses European capital and bad-loan figures, not the 1992 US savings-and-loan cutoffs from *Beating the Street*.
- A quant-validation agent, headline classification, and agents that call each other.
- A second PEGY formula, or a model that sets a category, a fair value, or a weight.
- Grossing the book up to 100% when fewer than eight names are initiated.

Yahoo supplies current statements only. A past `as_of` raises, so a backtest cannot quietly use restated numbers. The yield is the stated yield, not the yield after withholding tax.

*Learn to Earn* does not add a category or a ratio. *Beating the Street* applies the same method and is not a second classifier.
