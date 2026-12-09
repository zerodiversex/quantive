import Link from "next/link";

import { scoreClass } from "./company/tone";
import { ScreenLine } from "./types";

export function ScreenList({ lines }: { lines: ScreenLine[] }) {
  if (lines.length === 0) return null;
  return (
    <section className="mt-4">
      <h2 className="text-[0.7rem] tracking-[0.14em] text-brass"># screen</h2>
      <ol className="mt-2 space-y-1 text-xs">
        {lines.map((line) => (
          <li key={line.ticker}>
            <span className="text-muted">{line.rank}.</span>{" "}
            <Link href={`/companies/${encodeURIComponent(line.ticker)}`} className="text-signal hover:underline">
              {line.ticker}
            </Link>{" "}
            <span className="text-brass">· {line.category || "no category"}</span>{" "}
            {line.pegy_band ? <span className="text-muted">{`· PEGY ${line.pegy_band} `}</span> : null}
            <span className={scoreClass(line.valuation)}>· valuation {line.valuation ?? "—"}</span>
          </li>
        ))}
      </ol>
    </section>
  );
}
