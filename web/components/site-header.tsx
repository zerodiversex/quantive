export function SiteHeader({ runId }: { runId?: string | null }) {
  return (
    <>
      <header className="flex flex-wrap items-baseline justify-between gap-x-6 gap-y-1 border-b border-rule pb-3">
        <div className="flex items-baseline gap-3">
          <h1 className="text-sm tracking-[0.22em]">QUANTIVE</h1>
          <span className="text-[0.7rem] tracking-[0.16em] text-signal uppercase">Lynch.classify</span>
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
