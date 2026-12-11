import Link from "next/link";

export function SiteHeader({
  runId,
  page = "classify",
}: {
  runId?: string | null;
  page?: "classify" | "flow" | "strategies" | "sources";
}) {
  const cwd = page === "classify" ? "~" : `~/${page}`;
  return (
    <header className="border-b border-rule pb-3">
      <p className="min-w-0 break-all text-sm">
        <span className="text-brass">quantive</span>
        <span className="text-muted">@fund</span>
        <span className="text-signal">:{cwd}</span>
        <span className="text-paper">$</span>
        {runId ? <span className="text-muted">{`  # run ${runId}`}</span> : null}
      </p>
      <nav className="mt-2 flex flex-wrap gap-x-4 text-xs">
        <PromptLink href="/" active={page === "classify"} label="classify" />
        <PromptLink href="/strategies" active={page === "strategies"} label="strategies" />
        <PromptLink href="/sources" active={page === "sources"} label="sources" />
        <PromptLink href="/flow" active={page === "flow"} label="flow" />
      </nav>
    </header>
  );
}

function PromptLink({ href, active, label }: { href: string; active: boolean; label: string }) {
  return (
    <Link href={href} className={`inline-flex min-h-11 items-center ${active ? "text-signal" : "text-muted hover:text-signal"}`}>
      {active ? `./${label}` : label}
    </Link>
  );
}
