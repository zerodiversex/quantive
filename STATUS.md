# Status

Quantive keeps one company record and two outputs. Research writes the Lynch category, the scores, and the evidence. The fund writes the action and the weight. A Lynch category is not a buy signal. `classify()` does not write an action. The committee does not write a category.

## Done

- One company record with eleven states, evidence claims, and separate research and fund fields.
- Resolve, load, normalize, quality gate, filing read, three specialist sections, then `classify()`, then the category valuation.
- A material red-team flag retries the specialist sections once. The second review does not retry. Research confidence may fall. Classification confidence and the category stay.
- Mandate gate, committee, and book. Weights follow the caps in `book.py`. Fewer than eight initiations are not grossed up.
- A known event that hits a stored kill-criterion marks the decision stale, runs the short chain, and leaves the weight unchanged.
- The company page shows the fund action apart from the Lynch category. The home screen shows the book.
- PEGY uses the three-year historical EPS CAGR plus the stated dividend yield. A missing yield counts as zero. A blank PEGY is not attractive. The mandate reads it only for fast growers and stalwarts.
- Banks, insurers, REITs, and holding companies fail the quality gate. They are not classified and they are not initiated.
- A backtest is written, and it refuses a provider that only has current statements.
- Three layers. The manager walks a fixed task list. A registry holds two engines, Lynch classify and Lynch valuation, and six draft agents: business, forensic, growth, story, review, and committee. The filing examiner, the quality gate, the mandate, the book, and the event router stay outside the registry. Valuation may route by category. Classify always uses the general Lynch path. A draft schema cannot carry a category, PEGY, or a weight, and a payload that includes one is dropped. Each draft is a JSON card with a system prompt, a base prompt, and a rewrite prompt. An engine card names a Python runner and has no prompt. Each run freezes its registry. A run record stores the attempt, the steps, and whether the slot completed or failed. A failed slot is not published. The quality gate still blocks classify and valuation.

## Up next

Nothing further in this build. A later valuation method is a new engine registration and one category route.

## Not doing

- Point-in-time statement history. The backtest keeps refusing current statements.
- Swiss filings.
- Bank, insurer, REIT, and holding-company valuation models.
- Consensus forecasts. A management target is kept only when a filing quote is accepted.
- A quant-validation agent.
- Classifying a company from headlines.
- Agents calling each other.
- A model choosing the next agent. The registry is a table, not a planner.
- A second PEGY formula.
- The committee or the research writer setting a category, a fair value, or a weight.
- Grossing weights up when the book has fewer than eight initiations.
