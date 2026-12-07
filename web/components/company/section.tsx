import { ReactNode } from "react";

export function Section({ id, title, children }: { id: string; title: string; children: ReactNode }) {
  return (
    <section id={`panel-${id}`} className="mt-6 scroll-mt-14 border-t border-rule pt-4">
      <h2 className="text-[0.7rem] tracking-[0.16em] text-signal uppercase">
        <span className="text-brass">&gt; </span>
        {title}
      </h2>
      <div className="mt-3 grid gap-4">{children}</div>
    </section>
  );
}

export function Gap({ children }: { children: string }) {
  return <p className="text-xs text-muted">{children}</p>;
}

export function Prose({ label, children, tone = "brass" }: { label: string; children: string; tone?: "brass" | "good" | "bad" | "signal" }) {
  const labelClass =
    tone === "good" ? "text-good" : tone === "bad" ? "text-bad" : tone === "signal" ? "text-signal" : "text-brass";
  return (
    <div>
      <p className={`text-[0.65rem] tracking-[0.12em] uppercase ${labelClass}`}>{label}</p>
      <p className="mt-1 text-sm leading-6 text-paper">{children}</p>
    </div>
  );
}
