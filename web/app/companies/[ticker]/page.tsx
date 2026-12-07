import { notFound } from "next/navigation";

import { CompanyView } from "../../../components/company/view";
import { loadCompany } from "../../../services/api";

export default async function CompanyPage({ params }: { params: Promise<{ ticker: string }> }) {
  const { ticker } = await params;
  const company = await loadCompany(ticker);
  if (!company) notFound();
  return <CompanyView company={company} />;
}
