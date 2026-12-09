import Link from "next/link";

import { PageFrame } from "../components/page-frame";
import { SiteHeader } from "../components/site-header";
import { primaryButtonClass } from "../components/ui/button";

export default function NotFound() {
  return (
    <PageFrame>
      <SiteHeader />
      <p className="mt-5 text-sm text-bad">bash: page: No such file or directory</p>
      <Link href="/" className={`${primaryButtonClass} mt-4 inline-block`}>
        cd ~
      </Link>
    </PageFrame>
  );
}
