import Link from "next/link";

import { PageFrame } from "../components/page-frame";
import { SiteHeader } from "../components/site-header";
import { primaryButtonClass } from "../components/ui/button";

export default function NotFound() {
  return (
    <PageFrame>
      <SiteHeader />
      <p className="mt-5 text-[0.7rem] tracking-[0.16em] text-bad uppercase">404</p>
      <p className="mt-2 max-w-md text-sm">This address is not a Quantive page.</p>
      <Link href="/" className={`${primaryButtonClass} mt-4 inline-block`}>
        Back to classify
      </Link>
    </PageFrame>
  );
}
