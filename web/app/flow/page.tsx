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
        One company record, left to right. The order is the manager&apos;s list. Click a step or an agent for a sample
        answer from one made-up listing. A slot can later take another registered agent. The model does not pick the
        next step.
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
