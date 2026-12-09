export function Tag({ tone, children }: { tone: string | null; children: string }) {
  return (
    <span className={`inline-block px-1.5 py-0.5 text-[0.65rem] tracking-wide text-ink uppercase ${toneClass(tone)}`}>
      {children}
    </span>
  );
}

function toneClass(tone: string | null) {
  switch (tone) {
    case "fast_grower":
      return "bg-good";
    case "stalwart":
      return "bg-signal";
    case "slow_grower":
      return "bg-stone";
    case "cyclical":
      return "bg-brass";
    case "turnaround":
      return "bg-bad";
    case "asset_play":
      return "bg-lilac";
    case "setup":
      return "bg-good";
    case "no_setup":
      return "bg-bad";
    case "incomplete":
      return "bg-brass";
    default:
      return "bg-muted";
  }
}

export function bandClass(band: string) {
  if (band === "attractive" || band === "okay") return "text-good";
  if (band === "poor") return "text-bad";
  return "text-muted";
}
