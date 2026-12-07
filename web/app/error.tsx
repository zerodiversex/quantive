"use client";

import { PageFrame } from "../components/page-frame";
import { SiteHeader } from "../components/site-header";
import { Button } from "../components/ui/button";
import { Notice } from "../components/ui/notice";

export default function Error({
  error,
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  return (
    <PageFrame>
      <SiteHeader />
      <Notice>{error.message || "This page failed to render."}</Notice>
      <div className="mt-4">
        <Button type="button" onClick={() => reset()}>
          Try again
        </Button>
      </div>
    </PageFrame>
  );
}
