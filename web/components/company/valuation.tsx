import { formatRatio } from "../format";
import { CompanyRecord } from "../types";
import { Metrics } from "../ui/metrics";
import { bandClass } from "../ui/tag";
import { Gap, Section } from "./section";

function Scenario({ label, value, tone }: { label: string; value: string; tone: string }) {
  return (
    <div className="flex items-baseline justify-between gap-4 border-b border-rule py-1">
      <dt className="text-[0.65rem] tracking-[0.12em] text-muted uppercase">{label}</dt>
      <dd className={`tabular-nums ${value === "—" ? "text-muted" : tone}`}>{value}</dd>
    </div>
  );
}

export function Valuation({ company }: { company: CompanyRecord }) {
  const scenarios = company.scores?.scenarios;
  const band = company.pegy_band;
  return (
    <Section id="valuation" title="Valuation">
      <p className="text-xs text-muted">
        Category {company.category_label || "unclassified"}. These are the stored valuation figures.
      </p>
      <Metrics
        rows={[
          ["Trailing P/E", formatRatio(company.inputs?.trailing_pe)],
          ["PEG", formatRatio(company.peg)],
          ["PEGY", band ? `${formatRatio(company.pegy)} ${band}` : formatRatio(company.pegy)],
          ["Price / book", formatRatio(company.inputs?.price_to_book)],
        ]}
      />
      {band ? <p className={`text-xs uppercase tracking-[0.12em] ${bandClass(band)}`}>PEGY {band}</p> : null}
      {scenarios ? (
        <div>
          <p className="text-sm">{scenarios.formula}</p>
          <dl className="mt-2 grid gap-1">
            <Scenario label="Bear" value={formatRatio(scenarios.bear)} tone="text-bad" />
            <Scenario label="Base" value={formatRatio(scenarios.base)} tone="text-brass" />
            <Scenario label="Bull" value={formatRatio(scenarios.bull)} tone="text-good" />
          </dl>
          {scenarios.evidence.length ? (
            <ul className="mt-2 list-disc space-y-1 pl-4 text-xs text-muted">
              {scenarios.evidence.map((line) => (
                <li key={line}>{line}</li>
              ))}
            </ul>
          ) : null}
        </div>
      ) : (
        <Gap>This category has no price case on the record.</Gap>
      )}
      <Gap>Forward P/E, peer multiples, DCF, and NAV are not on the record.</Gap>
    </Section>
  );
}
