import type { Metadata } from "next";
import { PublicPage } from "@/components/PublicPage";
import ContactView from "./ContactView";

export const metadata: Metadata = {
  title: "Contact us",
  description: "Contact PropertyCheck AI for support, privacy questions and grievances, or bank and enterprise plans.",
  alternates: { canonical: "/contact" },
};

export default function Page() {
  return <PublicPage><ContactView /></PublicPage>;
}
