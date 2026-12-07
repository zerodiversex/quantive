import { CompanyRecord } from "../types";
import { PageFrame } from "../page-frame";
import { CompanyHeader } from "./header";
import { CompanyTabs } from "./nav";

export function CompanyView({ company }: { company: CompanyRecord }) {
  return (
    <PageFrame>
      <CompanyHeader company={company} />
      <CompanyTabs company={company} />
    </PageFrame>
  );
}
