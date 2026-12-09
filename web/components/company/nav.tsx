import { CompanyRecord } from "../types";
import { Business, Growth, History, Risks, Sources, Thesis } from "./rest";
import { Financials } from "./financials";
import { Overview } from "./overview";
import { Valuation } from "./valuation";

const TABS = [
  ["overview", "Overview"],
  ["financials", "Financials"],
  ["valuation", "Valuation"],
  ["business", "Business"],
  ["growth", "Growth"],
  ["risks", "Risks"],
  ["thesis", "Thesis tracker"],
  ["sources", "Sources"],
  ["history", "Research history"],
] as const;

export function CompanyTabs({ company }: { company: CompanyRecord }) {
  return (
    <div className="company-tabs">
      <nav aria-label="Company research" className="shell-bleed sticky top-0 z-10 mt-4 overflow-x-auto border-y border-rule bg-background">
        <div className="flex w-max gap-1">
          {TABS.map(([id, label]) => (
            <a
              key={id}
              id={id}
              href={`#${id}`}
              className="company-tab inline-flex min-h-11 items-center px-2 text-[0.7rem] tracking-[0.12em] uppercase hover:text-signal"
            >
              {label}
            </a>
          ))}
        </div>
      </nav>
      <div className="company-panel company-panel-overview">
        <Overview company={company} />
      </div>
      <div className="company-panel company-panel-financials">
        <Financials company={company} />
      </div>
      <div className="company-panel company-panel-valuation">
        <Valuation company={company} />
      </div>
      <div className="company-panel company-panel-business">
        <Business company={company} />
      </div>
      <div className="company-panel company-panel-growth">
        <Growth company={company} />
      </div>
      <div className="company-panel company-panel-risks">
        <Risks company={company} />
      </div>
      <div className="company-panel company-panel-thesis">
        <Thesis company={company} />
      </div>
      <div className="company-panel company-panel-sources">
        <Sources company={company} />
      </div>
      <div className="company-panel company-panel-history">
        <History company={company} />
      </div>
    </div>
  );
}
