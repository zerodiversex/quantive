import { PageFrame } from "../components/page-frame";
import { SiteHeader } from "../components/site-header";

export default function Loading() {
  return (
    <PageFrame>
      <SiteHeader />
      <div className="mt-5 grid gap-3" aria-busy="true" aria-live="polite">
        <div className="h-3 w-16 animate-pulse bg-rule" />
        <div className="min-h-28 animate-pulse border border-rule bg-panel" />
        <div className="flex flex-wrap items-center gap-4">
          <div className="h-8 w-28 animate-pulse bg-rule" />
          <p className="text-xs text-muted">Loading the classifier.</p>
        </div>
      </div>
    </PageFrame>
  );
}
