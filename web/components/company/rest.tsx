import { CompanyRecord } from "../types";
import { Metrics } from "../ui/metrics";
import { INPUT_LABELS, inputValue } from "./facts";
import { Gap, Prose, Section } from "./section";
import { filingClass, runStatusClass, thesisClass } from "./tone";

export function Business({ company }: { company: CompanyRecord }) {
  const business = company.business;
  const currency = company.statements?.currency || company.issuer?.currency;
  return (
    <Section id="business" title="Business quality">
      {business ? (
        <div className="grid gap-4">
          <Prose label="Sells">{business.sells}</Prose>
          <Prose label="Customers">{business.customers}</Prose>
          <Prose label="Moat">{business.moat}</Prose>
          {company.forensic ? <Prose label="Earnings quality">{company.forensic.earnings_quality}</Prose> : null}
          {business.risks.length ? (
            <ul className="list-disc space-y-1 pl-4 text-sm">
              {business.risks.map((risk) => (
                <li key={risk}>{risk}</li>
              ))}
            </ul>
          ) : null}
        </div>
      ) : (
        <Gap>No business read is on the record.</Gap>
      )}
      <Metrics
        rows={[
          [INPUT_LABELS.held_percent_insiders, inputValue("held_percent_insiders", company.inputs, currency)],
          [INPUT_LABELS.held_percent_institutions, inputValue("held_percent_institutions", company.inputs, currency)],
        ]}
      />
      <Gap>Segment mix and country revenue are not on the record.</Gap>
    </Section>
  );
}

export function Growth({ company }: { company: CompanyRecord }) {
  const currency = company.statements?.currency || company.issuer?.currency;
  const quote = company.research?.quotes?.find((item) => item.kind === "management_target");
  return (
    <Section id="growth" title="Growth">
      <Metrics
        rows={["revenue_cagr_3y", "revenue_cagr_5y", "eps_cagr_3y", "eps_cagr_5y"].map(
          (key) => [INPUT_LABELS[key], inputValue(key, company.inputs, currency)] as [string, string],
        )}
      />
      <Prose label="Statement history">{company.growth?.historical || "No growth read is on the record."}</Prose>
      <Prose label="Management guidance">{quote?.quote || company.growth?.guidance || "No accepted management target is on the record."}</Prose>
      <Gap>Analyst consensus is not on the record.</Gap>
      <Gap>A 2026–2030 model is not on the record.</Gap>
    </Section>
  );
}

export function Risks({ company }: { company: CompanyRecord }) {
  const flagged = company.thesis.filter((line) => line.status === "flagged");
  return (
    <Section id="risks" title="Risks">
      {flagged.length ? (
        <ul className="space-y-2 text-sm">
          {flagged.map((line) => (
            <li key={line.id}>
              <span className="text-[0.65rem] tracking-[0.12em] text-bad uppercase">{line.label}</span>
              {line.evidence ? <p className="mt-1 text-xs text-muted">{line.evidence}</p> : null}
            </li>
          ))}
        </ul>
      ) : (
        <Gap>No review check fired.</Gap>
      )}
      <Gap>No catalyst calendar is on the record.</Gap>
    </Section>
  );
}

export function Thesis({ company }: { company: CompanyRecord }) {
  return (
    <Section id="thesis" title="Thesis tracker">
      {company.thesis.length ? (
        <ul>
          {company.thesis.map((line) => (
            <li key={line.id} className="flex flex-wrap items-baseline justify-between gap-3 border-b border-rule py-2 text-sm">
              <span>{line.label}</span>
              <span className={`text-[0.65rem] tracking-[0.12em] uppercase ${thesisClass(line.status)}`}>{line.status}</span>
              {line.evidence ? <p className="w-full text-xs text-muted">{line.evidence}</p> : null}
            </li>
          ))}
        </ul>
      ) : (
        <Gap>No thesis checks are on the record.</Gap>
      )}
    </Section>
  );
}

export function Sources({ company }: { company: CompanyRecord }) {
  const research = company.research;
  const quotes = research?.quotes ?? [];
  const headlines = headlineRows(company);
  return (
    <Section id="sources" title="Sources">
      <p className="text-xs">
        <span className={filingClass(research?.status)}>Filing {research?.status || "not stored"}</span>
        {research?.source ? <span className="text-brass">{` · ${research.source}`}</span> : null}
        {research?.period_end ? <span className="text-signal">{` · ${research.period_end}`}</span> : null}
        {company.formula_version ? <span className="text-muted">{` · formula ${company.formula_version}`}</span> : null}
      </p>
      {research?.note ? <p className="text-sm">{research.note}</p> : null}
      {quotes.length ? (
        <ul className="space-y-2 text-xs text-paper">
          {quotes.map((item) => (
            <li key={`${item.source}-${item.quote}`}>
              {item.quote} <span className="text-brass">({item.kind} · {item.source}{item.period_end ? ` · ${item.period_end}` : ""})</span>
            </li>
          ))}
        </ul>
      ) : (
        <Gap>No accepted quote is on the record.</Gap>
      )}
      {research?.half_year_note ? <Gap>{research.half_year_note}</Gap> : null}
      {research?.presentation_note ? <Gap>{research.presentation_note}</Gap> : null}
      {headlines.length ? (
        <ul className="space-y-1 text-xs">
          {headlines.map((item) => (
            <li key={item.title}>
              {item.link ? (
                <a href={item.link} className="text-signal hover:underline">
                  {item.title}
                </a>
              ) : (
                item.title
              )}
              {item.publisher ? <span className="text-muted"> · {item.publisher}</span> : null}
            </li>
          ))}
        </ul>
      ) : null}
      <Gap>Quote page numbers are not on the record. Research confidence is the filing status, not a second score.</Gap>
    </Section>
  );
}

export function History({ company }: { company: CompanyRecord }) {
  const run = company.last_run;
  return (
    <Section id="history" title="Research history">
      {company.formula_version ? <Gap>{`Formula ${company.formula_version}.`}</Gap> : null}
      {run ? (
        <div>
          <p className="text-xs">
            <span className="text-signal">Run {run.id}</span>
            {run.created_at ? <span className="text-muted">{` · ${run.created_at}`}</span> : null}
          </p>
          <ol className="mt-2">
            {run.todos.map((item, index) => (
              <li key={item.id} className="flex flex-wrap items-baseline gap-3 border-b border-rule py-1.5 text-xs">
                <span className="w-6 text-muted">{String(index + 1).padStart(2, "0")}</span>
                <span className={`w-24 shrink-0 tracking-[0.12em] uppercase ${runStatusClass(item.status)}`}>
                  {item.status.replace("_", " ")}
                </span>
                <span>{item.title}</span>
                {item.detail ? <span className="text-muted">{item.detail}</span> : null}
              </li>
            ))}
          </ol>
        </div>
      ) : (
        <Gap>The run was not stored on this save.</Gap>
      )}
      {company.report?.sections?.length ? (
        <div className="grid gap-4">
          {company.report.sections.map((section) => (
            <Prose key={section.title} label={section.title}>
              {section.body}
            </Prose>
          ))}
        </div>
      ) : null}
    </Section>
  );
}

function headlineRows(company: CompanyRecord): { title: string; publisher?: string | null; link?: string | null }[] {
  const fromNews = (company.news?.headlines ?? []).flatMap((item) =>
    item.title ? [{ title: item.title, publisher: item.publisher, link: item.link }] : [],
  );
  if (fromNews.length) return fromNews;
  return (company.research?.headlines ?? []).map((title) => ({ title }));
}
