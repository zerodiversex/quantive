import { compact, formatRatio, money, percent } from "../format";
import { Inputs } from "../types";

const PERCENT = new Set([
  "eps_cagr_3y",
  "eps_cagr_5y",
  "revenue_cagr_3y",
  "revenue_cagr_5y",
  "dividend_yield",
  "operating_margin",
  "fcf_to_ebitda",
  "roic",
  "share_change",
  "payout_ratio",
  "net_cash_to_market_cap",
  "held_percent_insiders",
  "held_percent_institutions",
]);

const MONEY = new Set([
  "free_cash_flow",
  "net_debt",
  "total_cash",
  "total_debt",
  "revenue_latest",
  "inventory",
]);

const RATIO = new Set(["trailing_pe", "price_to_book", "earnings_cv", "debt_to_equity"]);

export const INPUT_LABELS: Record<string, string> = {
  dividend_yield: "Dividend yield",
  payout_ratio: "Payout",
  free_cash_flow: "Free cash flow",
  net_debt: "Net debt",
  trailing_pe: "Trailing P/E",
  eps_cagr_3y: "Earnings growth, 3y",
  eps_cagr_5y: "Earnings growth, 5y",
  revenue_cagr_3y: "Revenue growth, 3y",
  revenue_cagr_5y: "Revenue growth, 5y",
  roic: "ROIC",
  operating_margin: "Operating margin",
  fcf_to_ebitda: "FCF / EBITDA",
  share_change: "Share change",
  earnings_cv: "Earnings variation",
  inventory: "Inventory",
  inventory_days: "Inventory days",
  debt_to_equity: "Debt / equity",
  total_cash: "Cash",
  total_debt: "Total debt",
  price_to_book: "Price / book",
  net_cash_to_market_cap: "Net cash / market cap",
  revenue_latest: "Revenue",
  market_cap_eur: "Market cap",
  held_percent_insiders: "Insiders",
  held_percent_institutions: "Institutions",
};

export function inputValue(key: string, inputs: Inputs, currency?: string | null): string {
  if (key === "debt_note") return inputs.debt_note || "—";
  const value = inputs[key as keyof Inputs];
  if (typeof value === "boolean") return value ? "Yes" : "No";
  if (typeof value !== "number") return "—";
  if (key === "market_cap_eur") return money(value, "EUR");
  if (PERCENT.has(key)) return percent(value);
  if (MONEY.has(key)) return money(value, currency);
  if (RATIO.has(key)) return formatRatio(value);
  return compact(value);
}
