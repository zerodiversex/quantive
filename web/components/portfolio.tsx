import Link from "next/link";

import { BookRecord } from "./types";
import { actionClass } from "./company/tone";

export function Portfolio({ book }: { book: BookRecord | null }) {
  if (!book) return null;
  const held = book.lines.filter((line) => line.weight > 0);
  return (
    <section className="mt-4">
      <h2 className="text-[0.7rem] tracking-[0.14em] text-brass"># book</h2>
      <p className="mt-2 text-xs text-muted">
        {book.status === "under_diversified" ? "Under diversified. Weights were not grossed up." : "Caps held."} Cash{" "}
        {(book.cash * 100).toFixed(2)}%.
      </p>
      {held.length ? (
        <ol className="mt-2 space-y-1 text-xs">
          {held.map((line) => (
            <li key={line.ticker}>
              <Link href={`/companies/${encodeURIComponent(line.ticker)}`} className="text-signal hover:underline">
                {line.ticker}
              </Link>{" "}
              <span className="text-brass">· {line.category || "no category"}</span>{" "}
              <span className={actionClass(line.action)}>· {line.action || "no action"}</span>{" "}
              <span className="tabular-nums">{(line.weight * 100).toFixed(2)}%</span>
              {line.note ? <span className="text-muted">{` · ${line.note}`}</span> : null}
            </li>
          ))}
        </ol>
      ) : (
        <p className="mt-2 text-xs text-muted">No initiation has a weight.</p>
      )}
    </section>
  );
}
