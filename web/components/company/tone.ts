export function scoreClass(value: number | null | undefined) {
  if (value == null || Number.isNaN(value)) return "text-muted";
  if (value >= 7) return "text-good";
  if (value >= 4) return "text-brass";
  return "text-bad";
}

export function actionClass(action: string | null | undefined) {
  if (action === "initiate") return "text-good";
  if (action === "watch") return "text-brass";
  if (action === "pass") return "text-bad";
  return "text-muted";
}

export function confidenceClass(value: string | null) {
  if (value === "high") return "text-good";
  if (value === "medium") return "text-brass";
  if (value === "low") return "text-bad";
  return "text-muted";
}

export function reviewClass(status: string | undefined) {
  if (status === "clear") return "text-good";
  if (status === "flagged") return "text-bad";
  return "text-muted";
}

export function thesisClass(status: string) {
  if (status === "flagged") return "text-bad";
  if (status === "not flagged") return "text-good";
  return "text-muted";
}

export function flowClass(value: number | null | undefined) {
  if (value == null || Number.isNaN(value)) return "text-muted";
  if (value > 0) return "text-good";
  if (value < 0) return "text-bad";
  return "text-paper";
}

export function runStatusClass(status: string) {
  if (status === "completed") return "text-good";
  if (status === "failed") return "text-bad";
  if (status === "in_progress") return "text-brass";
  return "text-muted";
}

export function filingClass(status: string | undefined) {
  if (status === "read") return "text-good";
  if (status === "missing" || status === "failed") return "text-bad";
  return "text-brass";
}
