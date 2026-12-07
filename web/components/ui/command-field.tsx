export function CommandField({
  id,
  label,
  value,
  onChange,
  placeholder,
}: {
  id: string;
  label: string;
  value: string;
  onChange: (value: string) => void;
  placeholder?: string;
}) {
  return (
    <div className="grid gap-3">
      <label className="text-[0.7rem] tracking-[0.16em] text-brass uppercase" htmlFor={id}>
        {label}
      </label>
      <div className="command flex border border-rule bg-panel">
        <span className="px-3 py-2 text-signal" aria-hidden="true">
          &gt;
        </span>
        <textarea
          id={id}
          className="min-h-28 w-full resize-y overflow-y-scroll bg-transparent py-2 pr-3 text-sm outline-none"
          value={value}
          onChange={(event) => onChange(event.target.value)}
          rows={5}
          spellCheck={false}
          placeholder={placeholder}
        />
      </div>
    </div>
  );
}
