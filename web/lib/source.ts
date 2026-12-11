export type PluggedSource = {
  id: string;
  label: string;
};

const KEY = "quantive.source";
const FALLBACK: PluggedSource = { id: "yahoo", label: "Yahoo" };

export function readSource(): PluggedSource {
  if (typeof window === "undefined") return FALLBACK;
  try {
    const raw = window.localStorage.getItem(KEY);
    if (!raw) return FALLBACK;
    const parsed = JSON.parse(raw) as Partial<PluggedSource>;
    if (typeof parsed.id === "string" && parsed.id && typeof parsed.label === "string" && parsed.label) {
      return { id: parsed.id, label: parsed.label };
    }
  } catch {
    return FALLBACK;
  }
  return FALLBACK;
}

export function writeSource(source: PluggedSource): void {
  window.localStorage.setItem(KEY, JSON.stringify(source));
}

const SECRETS = "quantive.source.keys";

export function readSecret(sourceId: string): string {
  if (typeof window === "undefined" || !sourceId) return "";
  try {
    const raw = window.localStorage.getItem(SECRETS);
    if (!raw) return "";
    const parsed = JSON.parse(raw) as Record<string, unknown>;
    const value = parsed[sourceId];
    return typeof value === "string" ? value : "";
  } catch {
    return "";
  }
}

export function writeSecret(sourceId: string, value: string): void {
  const current = readSecrets();
  const next = value.trim();
  if (next) current[sourceId] = next;
  else delete current[sourceId];
  window.localStorage.setItem(SECRETS, JSON.stringify(current));
}

function readSecrets(): Record<string, string> {
  try {
    const raw = window.localStorage.getItem(SECRETS);
    if (!raw) return {};
    const parsed = JSON.parse(raw) as Record<string, unknown>;
    const found: Record<string, string> = {};
    for (const [key, value] of Object.entries(parsed)) {
      if (typeof value === "string" && value) found[key] = value;
    }
    return found;
  } catch {
    return {};
  }
}
