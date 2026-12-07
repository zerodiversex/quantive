import { BookRecord, CompanyRecord, Row, ScreenLine, ThesisLine, Todo } from "../components/types";

const API = "/quantive-api";

function serverApi(): string {
  // QUANTIVE_API_URL is injected by the Vercel service binding. Do not set it.
  const bound = process.env.QUANTIVE_API_URL || process.env.QUANTIVE_API_ORIGIN || "http://127.0.0.1:8000";
  return bound.replace(/\/$/, "");
}

function companyUrl(ticker: string): string {
  const path = `/companies/${encodeURIComponent(ticker)}`;
  if (typeof window === "undefined") return new URL(path, serverApi()).toString();
  return `${API}${path}`;
}

export async function loadCompany(ticker: string): Promise<CompanyRecord | null> {
  let response: Response;
  try {
    response = await fetch(companyUrl(ticker), { cache: "no-store" });
  } catch {
    throw new Error("The company record did not load.");
  }
  if (response.status === 404) return null;
  const body = await readJson(response);
  if (!response.ok) throw new Error(detail(body, "The company record did not load."));
  return parseCompany(body);
}

export type ClassifyResult = {
  id: string | null;
  rows: Row[];
  todos: Todo[];
  screen: ScreenLine[];
  book: BookRecord | null;
};

export async function fetchSampleTickers(): Promise<string[]> {
  const response = await fetch(`${API}/sample`);
  const body = await readJson(response);
  if (!response.ok) throw new Error(detail(body, "The sample list did not load."));
  if (!isRecord(body) || !isStringList(body.tickers)) {
    throw new Error("The sample list did not load.");
  }
  return body.tickers;
}

export async function classifyTickers(tickers: string[]): Promise<ClassifyResult> {
  const response = await fetch(`${API}/classify`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ tickers }),
  });
  const body = await readJson(response);
  if (!response.ok) throw new Error(detail(body, "Classification failed."));
  return parseResult(body);
}

async function readJson(response: Response): Promise<unknown> {
  const text = await response.text();
  if (!text) return null;
  try {
    return JSON.parse(text) as unknown;
  } catch {
    throw new Error("The classifier did not finish. Try again.");
  }
}

function parseResult(body: unknown): ClassifyResult {
  if (!isRecord(body) || !Array.isArray(body.rows)) throw new Error("Classification failed.");
  return {
    id: typeof body.id === "string" ? body.id : null,
    rows: body.rows.map(parseRow),
    todos: parseTodos(body.todos),
    screen: parseScreen(body.screen),
    book: parseBook(body.book),
  };
}

function parseRow(value: unknown): Row {
  if (!isRecord(value) || typeof value.ticker !== "string") throw new Error("Classification failed.");
  const row = value as Row;
  return {
    ...row,
    ticker: value.ticker,
    flags: strings(value.flags),
    trace: strings(value.trace),
    inputs: isRecord(value.inputs) ? row.inputs : {},
  };
}

function parseTodos(value: unknown): Todo[] {
  if (value == null) return [];
  if (!Array.isArray(value)) throw new Error("Classification failed.");
  return value.map((item) => {
    if (!isRecord(item) || typeof item.id !== "string" || typeof item.title !== "string" || typeof item.status !== "string") {
      throw new Error("Classification failed.");
    }
    return {
      id: item.id,
      title: item.title,
      status: item.status,
      detail: typeof item.detail === "string" ? item.detail : null,
    };
  });
}

function parseScreen(value: unknown): ScreenLine[] {
  if (value == null) return [];
  if (!Array.isArray(value)) throw new Error("Classification failed.");
  return value.map((item) => {
    if (!isRecord(item) || typeof item.ticker !== "string" || typeof item.rank !== "number") {
      throw new Error("Classification failed.");
    }
    return {
      rank: item.rank,
      ticker: item.ticker,
      category: typeof item.category === "string" ? item.category : null,
      valuation: numberOrNull(item.valuation),
      financials: numberOrNull(item.financials),
    };
  });
}

function parseBook(value: unknown): BookRecord | null {
  if (!isRecord(value) || typeof value.status !== "string" || typeof value.cash !== "number" || !Array.isArray(value.lines)) {
    return null;
  }
  const lines = value.lines.flatMap((item) => {
    if (!isRecord(item) || typeof item.ticker !== "string" || typeof item.weight !== "number") return [];
    return [
      {
        ticker: item.ticker,
        weight: item.weight,
        category: typeof item.category === "string" ? item.category : null,
        action: typeof item.action === "string" ? item.action : null,
      },
    ];
  });
  return { status: value.status, cash: value.cash, lines };
}

function strings(value: unknown): string[] {
  if (!Array.isArray(value)) return [];
  return value.filter((item): item is string => typeof item === "string");
}

function numberOrNull(value: unknown): number | null {
  return typeof value === "number" && !Number.isNaN(value) ? value : null;
}

function detail(body: unknown, fallback: string): string {
  if (isRecord(body) && typeof body.detail === "string" && body.detail) return body.detail;
  return fallback;
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null;
}

function isStringList(value: unknown): value is string[] {
  return Array.isArray(value) && value.every((item) => typeof item === "string");
}

function parseCompany(body: unknown): CompanyRecord {
  if (!isRecord(body) || typeof body.ticker !== "string") {
    throw new Error("The company record did not load.");
  }
  const record = body as CompanyRecord;
  return {
    ...record,
    ticker: body.ticker,
    name: typeof body.name === "string" ? body.name : null,
    category: typeof body.category === "string" ? body.category : null,
    category_label: typeof body.category_label === "string" ? body.category_label : null,
    flags: strings(body.flags),
    confidence: typeof body.confidence === "string" ? body.confidence : null,
    peg: numberOrNull(body.peg),
    pegy: numberOrNull(body.pegy),
    pegy_band: typeof body.pegy_band === "string" ? body.pegy_band : null,
    trace: strings(body.trace),
    inputs: isRecord(body.inputs) ? record.inputs : {},
    story: isRecord(body.story) ? record.story : null,
    scores: isRecord(body.scores) ? record.scores : null,
    research: isRecord(body.research) ? record.research : null,
    review: isRecord(body.review) ? record.review : null,
    report: isRecord(body.report) ? record.report : null,
    issuer: isRecord(body.issuer) ? record.issuer : null,
    business: isRecord(body.business) ? record.business : null,
    growth: isRecord(body.growth) ? record.growth : null,
    statements: isRecord(body.statements) ? record.statements : null,
    news: isRecord(body.news) ? record.news : null,
    emphasis: strings(body.emphasis),
    thesis: parseThesis(body.thesis),
    formula_version: typeof body.formula_version === "string" ? body.formula_version : null,
    last_run: parseLastRun(body.last_run),
    state: typeof body.state === "string" ? body.state : null,
    block_reason: typeof body.block_reason === "string" ? body.block_reason : null,
    research_confidence: typeof body.research_confidence === "string" ? body.research_confidence : null,
    classification_note: typeof body.classification_note === "string" ? body.classification_note : null,
    fund: parseFund(body.fund),
    weight: numberOrNull(body.weight),
    forensic: isRecord(body.forensic) ? record.forensic : null,
  };
}

function parseFund(value: unknown): CompanyRecord["fund"] {
  if (!isRecord(value) || typeof value.action !== "string") return null;
  return {
    action: value.action,
    allowed: strings(value.allowed),
    thesis: typeof value.thesis === "string" ? value.thesis : "",
    kill_criteria: strings(value.kill_criteria),
    conviction: typeof value.conviction === "string" ? value.conviction : null,
    status: typeof value.status === "string" ? value.status : undefined,
  };
}

function parseThesis(value: unknown): ThesisLine[] {
  if (!Array.isArray(value)) return [];
  return value.flatMap((item) => {
    if (!isRecord(item) || typeof item.id !== "string" || typeof item.label !== "string" || typeof item.status !== "string") {
      return [];
    }
    return [
      {
        id: item.id,
        label: item.label,
        status: item.status,
        evidence: typeof item.evidence === "string" ? item.evidence : null,
      },
    ];
  });
}

function parseLastRun(value: unknown): CompanyRecord["last_run"] {
  if (!isRecord(value) || typeof value.id !== "string") return null;
  return {
    id: value.id,
    created_at: typeof value.created_at === "string" ? value.created_at : "",
    todos: parseTodos(value.todos),
  };
}
