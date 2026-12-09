export type Inputs = {
  industry?: string | null;
  eps_cagr_3y?: number | null;
  revenue_cagr_3y?: number | null;
  eps_cagr_5y?: number | null;
  revenue_cagr_5y?: number | null;
  dividend_yield?: number | null;
  trailing_pe?: number | null;
  price_to_book?: number | null;
  market_cap_eur?: number | null;
  net_cash_to_market_cap?: number | null;
  net_debt?: number | null;
  free_cash_flow?: number | null;
  fcf_to_ebitda?: number | null;
  roic?: number | null;
  shares?: number | null;
  annual_years?: number | null;
  payout_ratio?: number | null;
  fx_missing?: boolean;
  revenue_latest?: number | null;
  operating_margin?: number | null;
  earnings_cv?: number | null;
  total_cash?: number | null;
  total_debt?: number | null;
  share_change?: number | null;
  inventory?: number | null;
  inventory_days?: number | null;
  debt_to_equity?: number | null;
  held_percent_insiders?: number | null;
  held_percent_institutions?: number | null;
  debt_note?: string | null;
  currency?: string | null;
};

export type Todo = {
  id: string;
  title: string;
  status: string;
  detail: string | null;
};

export type ScorePart = {
  score: number | null;
  formula: string;
  evidence: string[];
  source: string;
};

export type Scenarios = {
  bull: number | null;
  base: number | null;
  bear: number | null;
  formula: string;
  evidence: string[];
};

export type Scores = {
  quality: ScorePart;
  financials: ScorePart;
  valuation: ScorePart;
  formula_version?: string;
  scenarios?: Scenarios | null;
};

export type Quote = {
  kind: string;
  quote: string;
  source: string;
  period_end?: string | null;
};

export type Research = {
  status: string;
  note: string;
  headlines?: string[];
  news_note?: string | null;
  source?: string | null;
  period_end?: string | null;
  quotes?: Quote[];
  half_year_note?: string | null;
  presentation_note?: string | null;
};

export type Review = {
  status: string;
  checks: string[];
  bear_note: string | null;
  confidence_before: string | null;
  confidence_after: string | null;
};

export type ReportSection = {
  title: string;
  body: string;
};

export type Report = {
  sections: ReportSection[];
};

export type ScreenLine = {
  rank: number;
  ticker: string;
  category: string | null;
  valuation: number | null;
  financials: number | null;
  pegy?: number | null;
  pegy_band?: string | null;
};

export type Story = {
  status: string;
  model: string | null;
  headline: string | null;
  story: string | null;
  split: string | null;
  note: string | null;
  draft?: string | null;
};

export type ThesisLine = {
  id: string;
  label: string;
  status: string;
  evidence: string | null;
};

export type Statements = {
  pulled_on?: string | null;
  currency?: string | null;
  diluted_eps?: (number | null)[];
  total_revenue?: (number | null)[];
  operating_income?: (number | null)[];
  net_income?: (number | null)[];
  free_cash_flow?: (number | null)[];
  ebitda?: (number | null)[];
  shares?: (number | null)[];
  debt_history?: (number | null)[];
  cash?: number | null;
  total_debt?: number | null;
  equity?: number | null;
  lease_liabilities?: number | null;
  minority_interest?: number | null;
  project_finance_debt?: number | null;
};

export type Issuer = {
  ticker?: string;
  isin?: string | null;
  exchange?: string | null;
  currency?: string | null;
};

export type Business = {
  status: string;
  sells: string;
  customers: string;
  moat: string;
  risks: string[];
};

export type Growth = {
  status: string;
  historical: string;
  guidance: string;
  execution: string;
};

export type LastRun = {
  id: string;
  created_at: string;
  todos: Todo[];
};

export type FundDecision = {
  action: string;
  allowed: string[];
  thesis: string;
  kill_criteria: string[];
  conviction: string | null;
  status?: string;
};

export type BookLine = {
  ticker: string;
  weight: number;
  category: string | null;
  action: string | null;
  note?: string | null;
};

export type BookRecord = {
  status: string;
  cash: number;
  lines: BookLine[];
};

export type CompanyRecord = {
  ticker: string;
  name: string | null;
  category: string | null;
  category_label: string | null;
  flags: string[];
  confidence: string | null;
  peg: number | null;
  pegy: number | null;
  pegy_band: string | null;
  trace: string[];
  inputs: Inputs;
  story: Story | null;
  scores: Scores | null;
  research: Research | null;
  review: Review | null;
  report: Report | null;
  issuer: Issuer | null;
  business: Business | null;
  growth: Growth | null;
  statements: Statements | null;
  news: { headlines?: { title?: string; publisher?: string | null; link?: string | null }[] } | null;
  emphasis: string[];
  thesis: ThesisLine[];
  formula_version: string | null;
  last_run: LastRun | null;
  state?: string | null;
  block_reason?: string | null;
  research_confidence?: string | null;
  classification_note?: string | null;
  fund?: FundDecision | null;
  weight?: number | null;
  forensic?: { earnings_quality: string; flags: string[]; metric_keys: string[] } | null;
  industry_decision?: {
    playbook: string;
    industry: string;
    sub_industry: string;
    end_market: string;
    metrics?: string[];
  } | null;
  active_style?: string | null;
  styles?: {
    style: string;
    label: string;
    verdict: string | null;
    verdict_label: string | null;
    score: number | null;
    formula: string;
    evidence: string[];
    gaps: string[];
  }[];
};

export type Row = {
  ticker: string;
  name: string | null;
  category: string | null;
  category_label: string | null;
  flags: string[];
  confidence: string | null;
  peg: number | null;
  pegy: number | null;
  pegy_band: string | null;
  trace: string[];
  inputs: Inputs;
  error: string | null;
  story: Story | null;
  scores: Scores | null;
  research: Research | null;
  review?: Review | null;
  report?: Report | null;
  state?: string | null;
  research_confidence?: string | null;
  fund?: FundDecision | null;
  weight?: number | null;
};
