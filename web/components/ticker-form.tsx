import { Button, TextButton } from "./ui/button";
import { CommandField } from "./ui/command-field";

export function TickerForm({
  tickers,
  busy,
  onChange,
  onClassify,
  onSample,
}: {
  tickers: string;
  busy: boolean;
  onChange: (value: string) => void;
  onClassify: () => void;
  onSample: () => void;
}) {
  return (
    <div className="mt-5 grid gap-3">
      <CommandField id="tickers" label="Tickers" value={tickers} onChange={onChange} placeholder="SAP.DE" />
      <div className="flex flex-wrap items-center gap-4">
        <Button type="button" onClick={onClassify} disabled={busy}>
          {busy ? "Classifying…" : "Classify"}
        </Button>
        <TextButton type="button" onClick={onSample} disabled={busy}>
          European sample
        </TextButton>
        <p className="text-xs text-muted">Local listing, up to 30. First pull asks Yahoo.</p>
      </div>
    </div>
  );
}
