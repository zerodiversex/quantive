export const FALLBACK_SAMPLE = ["ENEL.MI", "OR.PA", "BMW.DE", "BAS.DE", "SHEL.L", "BNP.PA"];

export function parseTickers(value: string): string[] {
  return value
    .split(/[\s,;]+/)
    .map((item) => item.trim())
    .filter(Boolean);
}
