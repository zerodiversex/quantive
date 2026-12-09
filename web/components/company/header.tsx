import Link from "next/link";

import { money } from "../format";
import { CompanyRecord } from "../types";
import { Tag } from "../ui/tag";
import { inputValue } from "./facts";
import { actionClass, confidenceClass, flowClass, reviewClass, scoreClass } from "./tone";

export function CompanyHeader({ company }: { company: CompanyRecord }) {
  const inputs = company.inputs || {};
  const currency = company.statements?.currency || company.issuer?.currency || inputs.currency;
  const identity = [company.ticker, company.issuer?.exchange, currency, company.issuer?.isin].filter(Boolean);
  return (
    <header className="grid gap-4">
      <p className="text-sm">
        <span className="text-brass">quantive</span>
        <span className="text-muted">@fund</span>
        <span className="text-signal">:~/companies/{company.ticker}</span>
        <span className="text-paper">$ cat record</span>
      </p>
      <nav className="flex flex-wrap gap-4 text-xs">
        <Link href="/" className="inline-flex min-h-11 items-center text-muted hover:text-signal">
          classify
        </Link>
        <Link href="/strategies" className="inline-flex min-h-11 items-center text-muted hover:text-signal">
          strategies
        </Link>
        <Link href="/flow" className="inline-flex min-h-11 items-center text-muted hover:text-signal">
          flow
        </Link>
      </nav>
      <div className="flex flex-wrap items-end justify-between gap-3 border-b border-rule pb-3">
        <div>
          <h1 className="text-lg tracking-[0.08em] break-words">{company.name || company.ticker}</h1>
          <p className="mt-1 text-[0.7rem] tracking-[0.12em] text-muted uppercase">{identity.join(" · ")}</p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Tag tone={company.category}>{company.category_label || "Unclassified"}</Tag>
          <p className="text-[0.7rem] tracking-[0.12em] uppercase">
            <span className={confidenceClass(company.confidence)}>{company.confidence || "unset"} classification</span>
            {company.review?.status ? (
              <span className={reviewClass(company.review.status)}>{` · review ${company.review.status}`}</span>
            ) : null}
          </p>
        </div>
      </div>
      <dl className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        <Fact label="Market cap" value={inputValue("market_cap_eur", inputs)} tone="text-signal" />
        <Fact label="Revenue" value={money(inputs.revenue_latest, currency)} tone="text-signal" />
        <Fact label="Net debt" value={money(inputs.net_debt, currency)} tone={flowClass(inputs.net_debt == null ? null : -inputs.net_debt)} />
        <Fact label="Free cash flow" value={money(inputs.free_cash_flow, currency)} tone={flowClass(inputs.free_cash_flow)} />
      </dl>
      {company.scores ? (
        <div className="grid gap-3 sm:grid-cols-3">
          <Score label="Business quality" value={company.scores.quality.score} formula={company.scores.quality.formula} />
          <Score label="Financial health" value={company.scores.financials.score} formula={company.scores.financials.formula} />
          <Score label="Valuation" value={company.scores.valuation.score} formula={company.scores.valuation.formula} />
        </div>
      ) : null}
      <FundDecision company={company} />
    </header>
  );
}

function FundDecision({ company }: { company: CompanyRecord }) {
  const fund = company.fund;
  const weight = company.weight == null ? "—" : `${(company.weight * 100).toFixed(2)}%`;
  return (
      <section className="border border-rule px-3 py-3">
      <p className="text-[0.65rem] tracking-[0.12em] text-brass"># fund</p>
      <p className="mt-2 text-sm">
        <span className={actionClass(fund?.action)}>{fund?.action || "no action"}</span>
        {fund?.conviction ? <span className="text-muted">{` · ${fund.conviction} conviction`}</span> : null}
        <span className="text-signal">{` · weight ${weight}`}</span>
      </p>
      {company.state === "blocked" && company.block_reason ? <p className="mt-1 text-xs text-bad">{company.block_reason}</p> : null}
      {company.state === "stale" ? <p className="mt-1 text-xs text-brass">The decision is stale. The weight was left unchanged.</p> : null}
      {fund?.kill_criteria?.length ? (
        <p className="mt-2 text-xs text-muted">Kill criteria: {fund.kill_criteria.join(", ")}</p>
      ) : null}
      {fund?.thesis ? <p className="mt-2 text-sm leading-6">{fund.thesis}</p> : null}
    </section>
  );
}

function Fact({ label, value, tone }: { label: string; value: string; tone: string }) {
  return (
    <div className="border border-rule px-3 py-2">
      <dt className="text-[0.65rem] tracking-[0.12em] text-muted uppercase">{label}</dt>
      <dd className={`mt-1 text-sm tabular-nums ${value === "—" ? "text-muted" : tone}`}>{value}</dd>
    </div>
  );
}

function Score({ label, value, formula }: { label: string; value: number | null; formula: string }) {
  const text = value == null || Number.isNaN(value) ? "—" : value.toFixed(1);
  return (
    <div className="border border-rule px-3 py-2">
      <p className="text-[0.65rem] tracking-[0.12em] text-brass uppercase">{label}</p>
      <p className={`mt-1 text-lg tabular-nums ${scoreClass(value)}`}>
        {text}
        <span className="ml-1 text-xs text-muted">/10</span>
      </p>
      <p className="mt-1 text-xs text-muted">{formula}</p>
    </div>
  );
}
