"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { Logo } from "@/components/Logo";
import { LanguageSelect } from "@/components/LanguageSelect";
import { useAuth } from "@/components/auth";
import { useT } from "@/lib/i18n";

/** Operator details from the server (SITE_* settings). Values are null until the operator sets them. */
export type SiteInfo = {
  operator: string | null; contact_email: string | null; grievance_officer: string | null; grievance_email: string | null;
  address: string | null; jurisdiction: string | null; ai_enabled: boolean; sample_data: boolean; google_sign_in: boolean;
};

export function useSite() {
  const [site, setSite] = useState<SiteInfo | null>(null);
  useEffect(() => {
    fetch("/api/meta/site").then((r) => (r.ok ? r.json() : null)).then(setSite).catch(() => setSite(null));
  }, []);
  return site;
}

export function SiteFooter() {
  const { t } = useT();
  return (
    <footer className="border-t border-slate-200 py-8 text-xs text-slate-500">
      <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-3 px-6">
        <span>© {2026} PropertyCheck AI. {t("Information only, not legal advice.")}</span>
        <nav aria-label={t("Site links")} className="flex flex-wrap gap-4">
          <Link href="/privacy" className="hover:text-slate-800">{t("Privacy policy")}</Link>
          <Link href="/terms" className="hover:text-slate-800">{t("Terms of use")}</Link>
          <Link href="/contact" className="hover:text-slate-800">{t("Contact us")}</Link>
          <Link href="/coverage" className="hover:text-slate-800">{t("State coverage")}</Link>
        </nav>
      </div>
    </footer>
  );
}

/** Frame for public pages (legal, contact): logo, language picker, and a way into the app. */
export function PublicPage({ children }: { children: React.ReactNode }) {
  const { t } = useT();
  const { user } = useAuth();
  return (
    <div className="flex min-h-screen flex-col bg-white">
      <header className="mx-auto flex w-full max-w-7xl items-center justify-between px-6 py-5">
        <Link href="/" aria-label={t("Home")}><Logo /></Link>
        <div className="flex items-center gap-2">
          <LanguageSelect />
          {user ? <Link href="/dashboard" className="btn-secondary">{t("Back to app")}</Link> : <Link href="/login" className="btn-secondary">{t("Sign in")}</Link>}
        </div>
      </header>
      <main id="main" className="mx-auto w-full max-w-3xl flex-1 px-6 pb-16 pt-4">{children}</main>
      <SiteFooter />
    </div>
  );
}
