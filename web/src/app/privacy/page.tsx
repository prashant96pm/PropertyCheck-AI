import type { Metadata } from "next";
import { PublicPage } from "@/components/PublicPage";
import { LegalDoc, PRIVACY } from "@/components/legal/LegalDoc";

export const metadata: Metadata = {
  title: "Privacy policy",
  description: "What personal data PropertyCheck AI collects, why, how long it is kept, and your rights under India's DPDP Act, 2023.",
  alternates: { canonical: "/privacy" },
};

export default function Page() {
  return <PublicPage><LegalDoc doc={PRIVACY} kind="privacy" /></PublicPage>;
}
