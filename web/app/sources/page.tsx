import type { Metadata } from "next";

import { Sources } from "../../components/sources";

export const metadata: Metadata = {
  title: "Sources · Quantive",
  description: "Plug one statement source. A run loads statements from that source.",
};

export default function SourcesPage() {
  return <Sources />;
}
