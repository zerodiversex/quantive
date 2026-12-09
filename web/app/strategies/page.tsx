import type { Metadata } from "next";

import { Strategies } from "../../components/strategies";

export const metadata: Metadata = {
  title: "Strategies · Quantive",
  description: "Plug one research strategy. A run follows that strategy.",
};

export default function StrategiesPage() {
  return <Strategies />;
}
