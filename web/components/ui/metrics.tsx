export function Metrics({ rows, valueClass = "text-signal" }: { rows: [string, string][]; valueClass?: string }) {
  return (
    <dl className="grid content-start gap-1">
      {rows.map(([label, value]) => (
        <div key={label} className="flex items-baseline justify-between gap-4 border-b border-rule py-1">
          <dt className="text-[0.65rem] tracking-[0.12em] text-muted uppercase">{label}</dt>
          <dd className={`tabular-nums ${value === "—" ? "text-muted" : valueClass}`}>{value}</dd>
        </div>
      ))}
    </dl>
  );
}
