import Link from "next/link";

import { billions, formatRatio, formatScore, percent } from "./format";
import { Inputs, Row, ScorePart, Scores } from "./types";
import { Metrics } from "./ui/metrics";
import { Notice } from "./ui/notice";
import { confidenceClass, scoreClass } from "./company/tone";
import { bandClass, Tag } from "./ui/tag";

export function Book({
  rows,
  total,
  categories,
  filter,
  onFilter,
  openTicker,
  onToggle,
}: {
  rows: Row[];
  total: number;
  categories: [string, string][];
  filter: string;
  onFilter: (value: string) => void;
  openTicker: string | null;
  onToggle: (ticker: string) => void;
}) {
  return (
    <section className="mt-6">
      <div className="mb-2 flex flex-wrap items-end justify-between gap-3">
        <h2 className="text-sm tracking-[0.14em] text-brass">
          # listings {rows.length}/{total}
        </h2>
        <label className="flex items-center gap-2 text-[0.7rem] tracking-[0.14em] text-brass uppercase">
          Category
          <select
            className="min-h-11 border border-rule bg-panel px-2 text-base tracking-normal text-paper normal-case focus:border-brass sm:text-xs"
            value={filter}
            onChange={(event) => onFilter(event.target.value)}
          >
            <option value="all">All</option>
            {categories.map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </label>
      </div>
      <div className="min-w-0 overflow-x-auto border border-rule">
        <table className="w-full min-w-[56rem] border-collapse text-left text-xs">
          <thead className="tracking-[0.12em] text-muted uppercase">
            <tr className="border-b border-rule">
              <th className="px-3 py-2 font-medium">Listing</th>
              <th className="px-3 py-2 font-medium">Category</th>
              <th className="px-3 py-2 font-medium">Confidence</th>
              <th className="px-3 py-2 text-right font-medium">Quality</th>
              <th className="px-3 py-2 text-right font-medium">Financials</th>
              <th className="px-3 py-2 text-right font-medium">Valuation</th>
              <th className="px-3 py-2 text-right font-medium">PEGY</th>
              <th className="px-3 py-2 text-right font-medium">PEG</th>
              <th className="px-3 py-2 font-medium">Flags</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <ListingRow
                key={row.ticker}
                row={row}
                open={openTicker === row.ticker}
                onToggle={() => onToggle(row.ticker)}
              />
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}

function snippet(row: Row): string | null {
  const text = row.story?.headline || row.story?.note;
  if (!text || text.includes("API_KEY")) return null;
  return text;
}

function ListingRow({ row, open, onToggle }: { row: Row; open: boolean; onToggle: () => void }) {
  return (
    <>
      <tr className={`border-b border-rule ${open ? "bg-panel" : "hover:bg-row"}`}>
        <td className="px-3 py-2">
          <div className="grid text-left">
            <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
              {row.error ? (
                <strong className="tracking-wide text-bad">{row.ticker}</strong>
              ) : (
                <Link
                  href={`/companies/${encodeURIComponent(row.ticker)}`}
                  className="font-semibold tracking-wide text-signal underline decoration-rule underline-offset-2 hover:decoration-signal"
                >
                  {row.ticker}
                </Link>
              )}
              {row.error ? null : (
                <Link
                  href={`/companies/${encodeURIComponent(row.ticker)}`}
                  className="text-[0.65rem] tracking-[0.14em] text-brass uppercase hover:text-signal"
                >
                  Open
                </Link>
              )}
            </div>
            <button type="button" className="mt-0.5 text-left" aria-expanded={open} onClick={onToggle}>
              <span className="text-[0.7rem] font-normal text-muted">
                {row.name || (row.error ? "No statement" : "Trace")}
              </span>
              {snippet(row) ? (
                <span className="mt-1 block max-w-[16rem] truncate text-[0.7rem] font-normal text-muted">{snippet(row)}</span>
              ) : null}
            </button>
          </div>
        </td>
        <td className="px-3 py-2">
          {row.error ? "Error" : <Tag tone={row.category}>{row.category_label || "Unclassified"}</Tag>}
        </td>
        <td className={`px-3 py-2 ${confidenceClass(row.confidence)}`}>{row.confidence || "—"}</td>
        <td className={`px-3 py-2 text-right tabular-nums ${scoreClass(row.scores?.quality.score)}`}>
          {formatScore(row.scores?.quality.score)}
        </td>
        <td className={`px-3 py-2 text-right tabular-nums ${scoreClass(row.scores?.financials.score)}`}>
          {formatScore(row.scores?.financials.score)}
        </td>
        <td className={`px-3 py-2 text-right tabular-nums ${scoreClass(row.scores?.valuation.score)}`}>
          {formatScore(row.scores?.valuation.score)}
        </td>
        <td className="px-3 py-2 text-right tabular-nums">
          <span className={row.pegy == null ? "text-muted" : "text-signal"}>{formatRatio(row.pegy)}</span>
          {row.pegy_band ? <span className={`ml-2 ${bandClass(row.pegy_band)}`}>{row.pegy_band}</span> : null}
        </td>
        <td className={`px-3 py-2 text-right tabular-nums ${row.peg == null ? "text-muted" : "text-signal"}`}>
          {formatRatio(row.peg)}
        </td>
        <td className={`px-3 py-2 ${row.flags.length ? "text-bad" : "text-muted"}`}>
          {row.flags.length ? row.flags.join(", ") : "—"}
        </td>
      </tr>
      {open ? (
        <tr className="border-b border-rule bg-panel">
          <td className="px-3 py-4" colSpan={9}>
            {row.error ? <Notice>{row.error}</Notice> : <Detail row={row} />}
          </td>
        </tr>
      ) : null}
    </>
  );
}

function Detail({ row }: { row: Row }) {
  const inputs = row.inputs || {};
  const story = row.story;
  const filing = filingNote(row);
  return (
    <div className="grid gap-6">
      {story?.status === "written" ? (
        <div className="max-w-3xl font-sans">
          <p className="font-mono text-[0.7rem] tracking-[0.14em] text-signal uppercase">
            Story · {story.model}
            {story.draft ? ` · ${story.draft}` : ""}
          </p>
          <p className="mt-2 text-sm leading-6">{story.story}</p>
          {story.split ? <p className="mt-2 text-sm leading-6 text-muted">{story.split}</p> : null}
        </div>
      ) : story?.note ? (
        <p className="text-sm text-muted">{story.note}</p>
      ) : null}
      {row.report?.sections?.length ? (
        <div className="grid max-w-3xl gap-4">
          <p className="font-mono text-[0.7rem] tracking-[0.14em] text-signal uppercase">Research report</p>
          {row.report.sections.map((section) => (
            <div key={section.title}>
              <p className="text-[0.65rem] tracking-[0.12em] text-brass uppercase">{section.title}</p>
              <p className="mt-1 text-sm leading-6">{section.body}</p>
            </div>
          ))}
        </div>
      ) : null}
      {row.review?.bear_note ? <Notice tone="brass">{row.review.bear_note}</Notice> : null}
      {row.scores ? <ScoreList scores={row.scores} /> : null}
      {filing ? <Notice tone="brass">{filing}</Notice> : null}
      {row.research?.quotes?.length ? (
        <div>
          <p className="text-[0.65rem] tracking-[0.12em] text-brass uppercase">Evidence</p>
          <ul className="mt-1 space-y-1 text-xs text-muted">
            {row.research.quotes.map((item) => (
              <li key={`${item.source}-${item.quote}`}>
                {item.quote} <span className="text-brass">({item.source})</span>
              </li>
            ))}
          </ul>
        </div>
      ) : null}
      {row.research?.headlines?.length ? (
        <div>
          <p className="text-[0.65rem] tracking-[0.12em] text-brass uppercase">News</p>
          <ul className="mt-1 space-y-1 text-xs text-muted">
            {row.research.headlines.map((title) => (
              <li key={title}>{title}</li>
            ))}
          </ul>
        </div>
      ) : null}
      {row.research?.news_note ? <p className="text-xs text-brass">{row.research.news_note}</p> : null}
      <div className="grid gap-6 border-t border-rule pt-4 lg:grid-cols-[18rem_1fr]">
        <Metrics rows={facts(inputs)} />
        <div>
          {inputs.fx_missing ? (
            <p className="mb-3 text-xs text-brass">The euro rate was missing, so size flags were left off.</p>
          ) : null}
          <ol className="list-decimal space-y-2 pl-5 text-xs">
            {row.trace.map((line) => (
              <li key={line}>{line}</li>
            ))}
          </ol>
        </div>
      </div>
    </div>
  );
}

function filingNote(row: Row): string | null {
  const research = row.research;
  if (!research) return null;
  if (research.status === "waiting" || research.status === "missing") return research.note;
  if (research.status === "read" && row.scores?.quality.score == null) return research.note;
  return null;
}

function ScoreList({ scores }: { scores: Scores }) {
  const parts: [string, ScorePart][] = [
    ["Quality", scores.quality],
    ["Financials", scores.financials],
    ["Valuation", scores.valuation],
  ];
  return (
    <div className="grid gap-4 lg:grid-cols-3">
      {parts.map(([label, part]) => (
        <div key={label}>
          <p className="text-[0.65rem] tracking-[0.12em] text-brass uppercase">
            {label} <span className={scoreClass(part.score)}>{formatScore(part.score)}</span>
          </p>
          <p className="mt-1 text-xs">{part.formula}</p>
          {label === "Valuation" && scores.scenarios ? (
            <p className="mt-1 text-xs">
              <span className="text-good">Bull {formatRatio(scores.scenarios.bull)}</span>
              <span className="text-muted"> · </span>
              <span className="text-brass">Base {formatRatio(scores.scenarios.base)}</span>
              <span className="text-muted"> · </span>
              <span className="text-bad">Bear {formatRatio(scores.scenarios.bear)}</span>
            </p>
          ) : null}
          {label === "Financials" && scores.formula_version ? (
            <p className="mt-1 text-[0.65rem] tracking-[0.08em] text-brass uppercase">
              Formula {scores.formula_version}
            </p>
          ) : null}
          <ul className="mt-1 list-disc space-y-1 pl-4 text-xs text-muted">
            {part.evidence.map((line) => (
              <li key={line}>{line}</li>
            ))}
          </ul>
        </div>
      ))}
    </div>
  );
}

function facts(inputs: Inputs): [string, string][] {
  return [
    ["Industry", inputs.industry || "—"],
    ["Earnings growth, 3y", percent(inputs.eps_cagr_3y)],
    ["Earnings growth, 5y", percent(inputs.eps_cagr_5y)],
    ["Revenue growth, 3y", percent(inputs.revenue_cagr_3y)],
    ["FCF / EBITDA", percent(inputs.fcf_to_ebitda)],
    ["ROIC", percent(inputs.roic)],
    ["Net debt", inputs.net_debt == null ? "—" : formatRatio(inputs.net_debt)],
    ["Dividend yield", percent(inputs.dividend_yield)],
    ["Trailing P/E", formatRatio(inputs.trailing_pe)],
    ["Price / book", formatRatio(inputs.price_to_book)],
    ["Market cap", billions(inputs.market_cap_eur)],
    ["Net cash / market cap", percent(inputs.net_cash_to_market_cap)],
    ["Payout", percent(inputs.payout_ratio)],
    ["Annual years", inputs.annual_years == null ? "—" : String(inputs.annual_years)],
  ];
}
