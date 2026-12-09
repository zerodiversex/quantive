import { ReactNode } from "react";

export function PageFrame({ children }: { children: ReactNode }) {
  return (
    <main className="shell">
      <div className="mb-4 flex items-center gap-2 border border-rule bg-panel px-3 py-1.5 text-[0.7rem] tracking-[0.14em] text-muted">
        <span className="text-bad">●</span>
        <span className="text-brass">●</span>
        <span className="text-good">●</span>
        <span className="ml-2">quantive — tty1</span>
      </div>
      {children}
    </main>
  );
}
