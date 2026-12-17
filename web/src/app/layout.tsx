import type { Metadata, Viewport } from "next";
import { Inter } from "next/font/google";
import { AuthProvider } from "@/components/auth";
import { I18nProvider } from "@/lib/i18n";
import "./globals.css";

const inter = Inter({ subsets: ["latin"], variable: "--font-inter" });

const description = "Search land records across India, trace 30-year title chains, score legal risk and fraud, and ask an AI property assistant.";

export const metadata: Metadata = {
  // SITE_URL is set at build time (deploy configs pass the public domain); it makes share-preview URLs absolute.
  metadataBase: new URL(process.env.SITE_URL || "http://localhost:3000"),
  title: { default: "PropertyCheck AI: property intelligence for India", template: "%s · PropertyCheck AI" },
  description,
  applicationName: "PropertyCheck AI",
  keywords: ["land records", "property verification", "encumbrance certificate", "title search", "RTC", "7/12", "patta", "khata", "India"],
  openGraph: { type: "website", siteName: "PropertyCheck AI", title: "PropertyCheck AI: property intelligence for India", description, locale: "en_IN" },
  twitter: { card: "summary_large_image", title: "PropertyCheck AI", description },
};

export const viewport: Viewport = { themeColor: "#0f766e" };

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className={inter.variable}>
      <body>
        <I18nProvider><AuthProvider>{children}</AuthProvider></I18nProvider>
      </body>
    </html>
  );
}
