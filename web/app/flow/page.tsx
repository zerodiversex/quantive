import type { Metadata } from "next";

import { FlowChart } from "../../components/flow-chart";
import { PageFrame } from "../../components/page-frame";
import { SiteHeader } from "../../components/site-header";

export const metadata: Metadata = {
  title: "Flow · Quantive",
  description: "The fixed research walk and the agent slots that can be replaced.",
};

export default function FlowPage() {
  return (
    <PageFrame>
      <SiteHeader page="flow" />
      <p className="mt-4 max-w-3xl text-xs leading-5 text-stone">
        # The research walk is fixed. A run follows it with the strategy plugged in on ./strategies and the source
        plugged in on ./sources. Click a step for a sample answer from one made-up listing.
      </p>
      <div className="mt-3 flex flex-wrap gap-3 text-[0.65rem] tracking-[0.12em] uppercase">
        <span className="border border-rule px-1.5 py-0.5 text-muted">Fixed</span>
        <span className="border border-signal px-1.5 py-0.5 text-signal">Engine slot</span>
        <span className="border border-brass px-1.5 py-0.5 text-brass">Draft slot</span>
      </div>
      <FlowChart />
    </PageFrame>
  );
}
