"use client";
import Link from "next/link";
import { PublicPage } from "@/components/PublicPage";
import { useAuth } from "@/components/auth";
import { useT } from "@/lib/i18n";

export default function NotFound() {
  const { t } = useT();
  const { user } = useAuth();
  return (
    <PublicPage>
      <div className="py-16 text-center">
        <p className="text-sm font-semibold text-brand-700">404</p>
        <h1 className="mt-2 text-3xl font-semibold tracking-tight text-slate-900">{t("Page not found")}</h1>
        <p className="mt-3 text-slate-600">{t("The page you are looking for does not exist or has moved.")}</p>
        <div className="mt-8 flex justify-center gap-3">
          <Link href={user ? "/dashboard" : "/"} className="btn-primary">{user ? t("Go to dashboard") : t("Go to home page")}</Link>
          <Link href="/contact" className="btn-secondary">{t("Contact us")}</Link>
        </div>
      </div>
    </PublicPage>
  );
}
