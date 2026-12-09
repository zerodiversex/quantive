export type PluggedStrategy = {
  id: string;
  label: string;
};

const KEY = "quantive.strategy";
const FALLBACK: PluggedStrategy = { id: "lynch", label: "Lynch" };

export function readPlugged(): PluggedStrategy {
  if (typeof window === "undefined") return FALLBACK;
  try {
    const raw = window.localStorage.getItem(KEY);
    if (!raw) return FALLBACK;
    const parsed = JSON.parse(raw) as Partial<PluggedStrategy>;
    if (typeof parsed.id === "string" && parsed.id && typeof parsed.label === "string" && parsed.label) {
      return { id: parsed.id, label: parsed.label };
    }
  } catch {
    return FALLBACK;
  }
  return FALLBACK;
}

export function writePlugged(strategy: PluggedStrategy): void {
  window.localStorage.setItem(KEY, JSON.stringify(strategy));
}
