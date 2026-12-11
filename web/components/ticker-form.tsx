import Link from "next/link";

import { LogLine } from "../lib/lookup";
import { CommandField } from "./ui/command-field";

export function TickerForm({
  tickers,
  history,
  choosing,
  busy,
  progress,
  strategy,
  source,
  onChange,
  onClassify,
  onSample,
}: {
  tickers: string;
  history: LogLine[];
  choosing: boolean;
  busy: boolean;
  progress: string | null;
  strategy: string;
  source: string;
  onChange: (value: string) => void;
  onClassify: () => void;
  onSample: () => void;
}) {
  const shown = history.slice(-30);
  const hints = busy
    ? [{ command: "running", detail: progress ?? "wait for this line to finish" }]
    : [
        {
          command: "<return>",
          detail: choosing ? "type a number from the list" : "look up this name",
        },
        { command: "sample", detail: "load the European sample" },
        { command: "strategies", detail: `${strategy} is plugged in` },
        { command: "sources", detail: `${source} is plugged in` },
      ];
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
            <li key={`${index}-${line.text}`} className="min-w-0">
              {line.kind === "command" ? <span className="text-brass">quantive@fund:~$ </span> : null}
              <span className="whitespace-pre-wrap text-paper">{line.text}</span>
            </li>
          ))}
        </ol>
      ) : null}
      <CommandField
        id="tickers"
        value={tickers}
        onChange={onChange}
        placeholder={choosing ? "1" : "ENEL.MI"}
        busy={busy}
      />
      <ul aria-label="Commands" className="grid">
        {hints.map((hint) => (
          <li key={hint.command}>
            <CommandHint
              command={hint.command}
              detail={hint.detail}
              busy={busy}
              onSample={onSample}
            />
          </li>
        ))}
      </ul>
    </form>
  );
}

function CommandHint({
  command,
  detail,
  busy,
  onSample,
}: {
  command: string;
  detail: string;
  busy: boolean;
  onSample: () => void;
}) {
  const className =
    "group grid min-h-11 w-full grid-cols-[11ch_minmax(0,1fr)] items-center gap-x-3 border-0 bg-transparent p-0 text-left text-sm text-inherit no-underline";
  const body = (
    <>
      <span className="text-signal">{command}</span>
      <span className="text-muted group-hover:text-paper">{detail}</span>
    </>
  );
  if (busy) {
    return (
      <p className={className}>
        <span className="text-brass">{command}</span>
        <span className="text-muted">{detail}</span>
      </p>
    );
  }
  if (command === "strategies" || command === "sources") {
    return (
      <Link href={command === "sources" ? "/sources" : "/strategies"} className={`${className} cursor-pointer`}>
        {body}
      </Link>
    );
  }
  if (command === "sample") {
    return (
      <button type="button" onClick={onSample} className={`${className} cursor-pointer`}>
        {body}
      </button>
    );
  }
  return (
    <button type="submit" className={`${className} cursor-pointer`}>
      {body}
    </button>
  );
}
