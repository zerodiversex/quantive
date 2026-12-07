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
        <h2 className="text-[0.7rem] tracking-[0.16em] text-brass uppercase">{title}</h2>
        {aside ? <p className="text-[0.7rem] text-muted">{aside}</p> : null}
      </div>
      <ol>
        {items.map((item, index) => (
          <li key={item.id} className="flex flex-wrap items-baseline gap-3 border-b border-rule py-1.5 text-xs">
            <span className="w-6 text-muted">{String(index + 1).padStart(2, "0")}</span>
            <span className={`w-24 shrink-0 tracking-[0.12em] uppercase ${statusClass(item.status)}`}>
              {item.status.replace("_", " ")}
            </span>
            <span>{item.title}</span>
            {item.detail ? <span className="text-muted">{item.detail}</span> : null}
          </li>
        ))}
      </ol>
    </section>
  );
}

function statusClass(status: string) {
  if (status === "completed") return "text-good";
  if (status === "failed") return "text-bad";
  if (status === "in_progress") return "text-brass";
  return "text-muted";
}
