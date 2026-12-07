import Link from "next/link";

export function SiteHeader({ runId, page = "classify" }: { runId?: string | null; page?: "classify" | "flow" }) {
  return (
    <>
      <header className="flex flex-wrap items-baseline justify-between gap-x-6 gap-y-1 border-b border-rule pb-3">
        <div className="flex items-baseline gap-3">
          <h1 className="text-sm tracking-[0.22em]">QUANTIVE</h1>
          <nav className="flex gap-3 text-[0.7rem] tracking-[0.16em] uppercase">
            <Link href="/" className={page === "classify" ? "text-signal" : "text-muted hover:text-signal"}>
              Classify
            </Link>
            <Link href="/flow" className={page === "flow" ? "text-signal" : "text-muted hover:text-signal"}>
              Flow
            </Link>
          </nav>
        </div>
        <p className="text-[0.7rem] tracking-[0.14em] text-brass uppercase">
          Developed Europe{runId ? ` · run ${runId}` : ""}
        </p>
      </header>
      <p className="mt-2 text-[0.7rem] tracking-[0.12em] text-muted uppercase">
        Rules engine · statement score · quoted evidence · review
      </p>
    </>
  );
}
