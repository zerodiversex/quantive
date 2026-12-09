export function CommandField({
  id,
  value,
  onChange,
  placeholder,
  busy,
}: {
  id: string;
  value: string;
  onChange: (value: string) => void;
  placeholder?: string;
  busy?: boolean;
}) {
  return (
    <div className="command border border-rule bg-panel">
      <label htmlFor={id} className="flex min-w-0 flex-col gap-1 px-3 py-2 sm:flex-row sm:items-baseline sm:gap-2">
        <span className="shrink-0 text-brass">quantive@fund:~$</span>
        <input
          id={id}
          className="shell-input min-h-11 w-full min-w-0 bg-transparent text-base text-paper outline-none sm:min-h-0 sm:text-sm"
          value={value}
          onChange={(event) => onChange(event.target.value)}
          spellCheck={false}
          autoCapitalize="off"
          autoCorrect="off"
          disabled={busy}
          placeholder={placeholder}
        />
      </label>
    </div>
  );
}
