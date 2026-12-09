import { PageFrame } from "../../../components/page-frame";
import { SiteHeader } from "../../../components/site-header";

export default function Loading() {
  return (
    <PageFrame>
      <SiteHeader />
      <p className="mt-4 text-xs text-muted"># loading record</p>
    </PageFrame>
  );
}
