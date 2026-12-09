import { Todo } from "../types";

export function StatusList({
  title,
  aside,
  items,
}: {
  title: string;
  aside?: string;
  items: Todo[];
}) {
  return (
    <section className="mt-6 border-t border-rule pt-3">
      <div className="mb-2 flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="text-[0.7rem] tracking-[0.16em] text-brass">{title}</h2>
        {aside ? <p className="text-[0.7rem] text-muted">{aside}</p> : null}
      </div>
      <StatusItems items={items} />
    </section>
  );
}

export function StatusItems({ items }: { items: Todo[] }) {
  return (
    <ol aria-live="polite">
      {items.map((item, index) => (
        <li key={item.id} className="flex min-w-0 flex-wrap items-baseline gap-x-3 gap-y-1 border-b border-rule py-1.5 text-xs">
          <span className="w-6 shrink-0 text-muted">{String(index + 1).padStart(2, "0")}</span>
          <span className={`w-14 shrink-0 ${statusClass(item.status)}`}>{mark(item.status)}</span>
          <span className="min-w-0">{item.title}</span>
          {item.detail ? <span className="min-w-0 break-words text-muted">{item.detail}</span> : null}
        </li>
      ))}
    </ol>
  );
}

function mark(status: string) {
  if (status === "completed") return "[ ok ]";
  if (status === "failed") return "[fail]";
  if (status === "in_progress") return "[ .. ]";
  return "[    ]";
}

function statusClass(status: string) {
  if (status === "completed") return "text-good";
  if (status === "failed") return "text-bad";
  if (status === "in_progress") return "text-brass";
  return "text-muted";
}
