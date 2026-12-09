import { CompanyRecord } from "../types";
import { Metrics } from "../ui/metrics";
import { INPUT_LABELS, inputValue } from "./facts";
import { Gap, Prose, Section } from "./section";

export function Overview({ company }: { company: CompanyRecord }) {
  const inputs = company.inputs || {};
  const currency = company.statements?.currency || company.issuer?.currency;
  const pegy = company.pegy == null ? null : `${company.pegy.toFixed(2)}${company.pegy_band ? ` ${company.pegy_band}` : ""}`;
  const draft = company.story?.draft;
  const quote = company.research?.quotes?.find((item) => item.kind === "management_target");
  const likes = company.story?.story || company.story?.headline || company.story?.note || "No story is on the record.";
  const concerns = company.review?.bear_note || (company.review?.status === "clear" ? "No review check fired." : "No review note is on the record.");
  const needs = quote?.quote || company.growth?.guidance || "No accepted management target is on the record.";
  const emphasis = company.emphasis.map((key) => [INPUT_LABELS[key] || key, inputValue(key, inputs, currency)] as [string, string]);
  return (
    <Section id="overview" title="Overview">
      <div>
        <p className="text-[0.65rem] tracking-[0.12em] text-brass uppercase">
          {company.active_style ? `${company.active_style} classification` : "Peter Lynch classification"}
          {company.statements?.pulled_on ? ` · statements ${company.statements.pulled_on}` : ""}
        </p>
        <p className="mt-2 text-sm">
          <span className="text-signal">{company.category_label || "Unclassified"}</span>
          {company.confidence ? <span className="text-brass">{` · ${company.confidence} classification confidence`}</span> : null}
          {company.research_confidence ? (
            <span className="text-muted">{` · ${company.research_confidence} research confidence`}</span>
          ) : null}
          {pegy ? <span className="text-brass">{` · PEGY ${pegy}`}</span> : null}
          {company.flags.length ? <span className="text-bad">{` · ${company.flags.join(", ")}`}</span> : null}
        </p>
        {company.styles?.length ? (
          <ul className="mt-3 grid gap-2 sm:grid-cols-3">
            {company.styles.map((item) => (
              <li key={item.style} className="border border-rule px-2 py-2">
                <p className="text-[0.65rem] tracking-[0.12em] text-brass uppercase">
                  {item.label}
                  {item.style === company.active_style ? " · active" : ""}
                </p>
                <p className="mt-1 text-xs text-paper">{item.verdict_label || item.verdict || "No verdict"}</p>
                {item.score != null ? <p className="mt-1 text-xs text-muted">{`Score ${item.score.toFixed(1)}`}</p> : null}
                {item.gaps?.length ? <p className="mt-1 text-xs text-muted">{item.gaps[0]}</p> : null}
              </li>
            ))}
          </ul>
        ) : null}
        {company.industry_decision ? (
          <p className="mt-1 text-xs text-muted">
            {`${company.industry_decision.playbook} · ${company.industry_decision.industry} · ${company.industry_decision.sub_industry}${
              company.industry_decision.metrics?.length ? ` · ${company.industry_decision.metrics.join(", ")}` : ""
            }`}
          </p>
        ) : null}
        {!company.category ? (
          <Gap>Unclassified. The snapshot has no growth rate and no balance-sheet signal.</Gap>
        ) : null}
        {draft ? <p className="mt-1 text-xs text-muted">{`Story draft: ${draft}.`}</p> : null}
        {company.classification_note ? <p className="mt-2 text-xs text-muted">{company.classification_note}</p> : null}
        {company.trace.length ? (
          <ol className="mt-3 list-decimal space-y-1 pl-5 text-xs text-muted">
            {company.trace.map((line) => (
              <li key={line}>{line}</li>
            ))}
          </ol>
        ) : (
          <Gap>No classification trace is on the record.</Gap>
        )}
      </div>
      <div className="grid gap-4 lg:grid-cols-3">
        <Prose label="What we like" tone="good">{likes}</Prose>
        <Prose label="What concerns us" tone="bad">{concerns}</Prose>
        <Prose label="What needs to happen" tone="brass">{needs}</Prose>
      </div>
      {company.scores ? (
        <div className="grid gap-4 lg:grid-cols-3">
          <Evidence label="Business quality" lines={company.scores.quality.evidence} />
          <Evidence label="Financial health" lines={company.scores.financials.evidence} />
          <Evidence label="Valuation" lines={company.scores.valuation.evidence} />
        </div>
      ) : null}
      {emphasis.length ? <Metrics rows={emphasis} /> : <Gap>No category metrics are selected.</Gap>}
    </Section>
  );
}

function Evidence({ label, lines }: { label: string; lines: string[] }) {
  return (
    <div>
      <p className="text-[0.65rem] tracking-[0.12em] text-brass uppercase">{label}</p>
      {lines.length ? (
        <ul className="mt-1 list-disc space-y-1 pl-4 text-xs text-muted">
          {lines.map((line) => (
            <li key={line}>{line}</li>
          ))}
        </ul>
      ) : (
        <Gap>No evidence line is stored.</Gap>
      )}
    </div>
  );
}
