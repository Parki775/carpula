import type { Metadata } from "next";
import { StatusPage } from "@/components/StatusPage";

export const metadata: Metadata = {
  title: "Carpula · Status",
  description: "Carpula's two health numbers: API error rate and the AI agent's C5 pass rate.",
};

export default function Page() {
  return <StatusPage />;
}
