export const FALLBACK_SAMPLE = ["ENEL.MI", "OR.PA", "BMW.DE", "BAS.DE", "SHEL.L", "BNP.PA"];

export const PROMPT_EXAMPLE = "ENEL.MI";

export function sampleLine(tickers: string[] = FALLBACK_SAMPLE): string {
  return tickers.join(", ");
}

export function parseTickers(value: string): string[] {
  return value
    .split(/[\s,;]+/)
    .map((item) => item.trim())
    .filter(Boolean);
}

export function parseCommand(value: string): { batch: boolean; tickers: string[] } {
  const trimmed = value.trim();
  const batch = /^(?:batch|classify\s+--batch)\b/i.test(trimmed);
  const rest = trimmed.replace(/^(?:batch|classify\s+--batch|classify)\b/i, " ");
  return { batch, tickers: parseTickers(rest) };
}
