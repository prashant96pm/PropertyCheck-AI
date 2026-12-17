import type { Metadata } from "next";
import { PublicPage } from "@/components/PublicPage";
import { LegalDoc, TERMS } from "@/components/legal/LegalDoc";

export const metadata: Metadata = {
  title: "Terms of use",
  description: "The terms for using PropertyCheck AI: what the service is, accuracy of records, acceptable use and liability.",
  alternates: { canonical: "/terms" },
};

export default function Page() {
  return <PublicPage><LegalDoc doc={TERMS} kind="terms" /></PublicPage>;
}
