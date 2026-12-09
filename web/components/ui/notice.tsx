export function Notice({ tone = "bad", children }: { tone?: "bad" | "brass"; children: string }) {
  const frame =
    tone === "bad"
      ? "mt-4 border border-bad px-3 py-2 text-sm text-bad"
      : "border border-rule px-3 py-2 text-xs text-brass";
  const prefix = tone === "bad" ? "stderr: " : "# ";
  return (
    <p className={frame}>
      {prefix}
      {children}
    </p>
  );
}
