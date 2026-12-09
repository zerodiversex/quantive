import Link from "next/link";

import { Button, TextButton } from "./ui/button";
import { CommandField } from "./ui/command-field";

export function TickerForm({
  tickers,
  history,
  busy,
  strategy,
  onChange,
  onClassify,
  onSample,
}: {
  tickers: string;
  history: string[];
  busy: boolean;
  strategy: string;
  onChange: (value: string) => void;
  onClassify: () => void;
  onSample: () => void;
}) {
  const shown = history.slice(-12);
  return (
    <form
      className="mt-4 grid gap-3"
      onSubmit={(event) => {
        event.preventDefault();
        onClassify();
      }}
    >
      {shown.length > 0 ? (
        <ol className="grid gap-1 text-sm">
          {shown.map((line, index) => (
            <li key={`${index}-${line}`} className="min-w-0 break-all">
              <span className="text-brass">quantive@fund:~$ </span>
              <span className="text-paper">{line}</span>
            </li>
          ))}
        </ol>
      ) : null}
      <CommandField id="tickers" value={tickers} onChange={onChange} placeholder="ENEL.MI" busy={busy} />
      <div className="flex flex-wrap items-center gap-4">
        <Button type="submit" disabled={busy}>
          {busy ? "running…" : "enter"}
        </Button>
        <TextButton type="button" onClick={onSample} disabled={busy}>
          sample
        </TextButton>
        <p className="text-xs text-muted">
          <Link href="/strategies" className="text-signal hover:underline">
            {strategy}
          </Link>
        </p>
      </div>
    </form>
  );
}
