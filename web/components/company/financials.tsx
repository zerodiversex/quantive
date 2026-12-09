import { compact } from "../format";
import { CompanyRecord, Statements } from "../types";
import { Metrics } from "../ui/metrics";
import { Gap, Section } from "./section";

const SERIES: [string, keyof Statements][] = [
  ["Revenue", "total_revenue"],
  ["Operating income", "operating_income"],
  ["EBITDA", "ebitda"],
  ["Net income", "net_income"],
  ["EPS", "diluted_eps"],
  ["Free cash flow", "free_cash_flow"],
];

export function Financials({ company }: { company: CompanyRecord }) {
  const statements = company.statements;
  const currency = statements?.currency;
  return (
    <Section id="financials" title="Financials">
      <Gap>
        {statements?.pulled_on
          ? `Saved series, pulled ${statements.pulled_on}${currency ? `, ${currency}` : ""}. Fiscal year labels are not on the record.`
          : "No statement file is on the record."}
      </Gap>
      {statements ? <SeriesTable statements={statements} /> : null}
      <div>
        <p className="text-[0.65rem] tracking-[0.12em] text-brass uppercase">Cash flow</p>
        <Gap>Operating cash flow, acquisitions, dividends, and share issuance are not stored as their own rows.</Gap>
        {statements?.free_cash_flow?.length ? (
          <p className="mt-2 text-xs">Free cash flow, latest first: {statements.free_cash_flow.map((value) => compact(value)).join(" · ")}</p>
        ) : (
          <Gap>Free cash flow is not on the statement file.</Gap>
        )}
      </div>
      {statements ? (
        <Metrics
          rows={[
            ["Cash", compact(statements.cash)],
            ["Total debt", compact(statements.total_debt)],
            ["Equity", compact(statements.equity)],
            ["Lease liabilities", compact(statements.lease_liabilities)],
            ["Minority interest", compact(statements.minority_interest)],
            ["Project-finance debt", compact(statements.project_finance_debt)],
          ]}
        />
      ) : null}
      <div>
        <p className="text-[0.65rem] tracking-[0.12em] text-brass uppercase">Accounting notes</p>
        <p className="mt-1 text-sm">{company.inputs?.debt_note || "No lease, minority, or project-finance note is on the record."}</p>
      </div>
    </Section>
  );
}

function SeriesTable({ statements }: { statements: Statements }) {
  const width = Math.max(0, ...SERIES.map(([, key]) => series(statements[key]).length));
  if (width === 0) return <Gap>No annual series is on the record.</Gap>;
  const headers = Array.from({ length: width }, (_, index) => (index === 0 ? "Latest" : `Prior ${index}`));
  return (
    <div className="min-w-0 overflow-x-auto border border-rule">
      <table className="w-full min-w-[28rem] border-collapse text-left text-xs">
        <thead className="tracking-[0.12em] text-muted uppercase">
          <tr className="border-b border-rule">
            <th className="px-3 py-2 font-medium">Series</th>
            {headers.map((header) => (
              <th key={header} className="px-3 py-2 text-right font-medium">
                {header}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {SERIES.map(([label, key]) => (
            <tr key={label} className="border-b border-rule">
              <th className="px-3 py-2 text-left font-medium">{label}</th>
              {headers.map((_, index) => {
                const value = series(statements[key])[index];
                return (
                  <td key={index} className={`px-3 py-2 text-right tabular-nums ${cellClass(value, index === 0)}`}>
                    {formatCell(label, value)}
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function series(value: Statements[keyof Statements]): (number | null)[] {
  if (!Array.isArray(value)) return [];
  return value.map((item) => (typeof item === "number" ? item : null));
}

function cellClass(value: number | null | undefined, latest: boolean) {
  if (value == null) return "text-muted";
  if (value < 0) return "text-bad";
  return latest ? "text-signal" : "text-paper";
}

function formatCell(label: string, value: number | null | undefined) {
  if (value == null) return "—";
  if (label === "EPS") return value.toFixed(2);
  return compact(value);
}
