"use client";
import clsx from "clsx";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import {
  Bell, Bot, Building2, Code2, FileSearch, FileText, Globe2, LayoutDashboard, LogOut, Menu, Search, Shield, Upload, Eye, Layers, FilePlus2, UserCog,
} from "lucide-react";
import { useAuth } from "./auth";
import { Spinner } from "./ui";
import { Logo } from "./Logo";
import { isLang, loc, msg, useT, type Lang } from "@/lib/i18n";
import { LanguageSelect } from "@/components/LanguageSelect";
import { api } from "@/lib/api";

const ROLE_LABEL: Record<string, string> = { user: msg("User"), analyst: msg("Analyst"), org_admin: msg("Organisation admin"), admin: msg("Platform admin") };

const ORG_LABEL: Record<string, string> = {
  bank: "Bank workspace", nbfc: "NBFC workspace", legal: "Legal workspace", government: "Government workspace", developer: "Developer workspace", enterprise: "Enterprise workspace",
};

export default function AppShell({ children }: { children: React.ReactNode }) {
  const { user, loading, logout } = useAuth();
  const pathname = usePathname();
  const router = useRouter();
  const [open, setOpen] = useState(false);
  const { t, setLang } = useT();

  useEffect(() => {
    if (!loading && !user) router.replace(`/login?next=${encodeURIComponent(pathname)}`);
  }, [loading, user, router, pathname]);
  useEffect(() => {
    setOpen(false);
  }, [pathname]);

  useEffect(() => {
    const pref = user?.preferred_language;
    if (isLang(pref) && !localStorage.getItem("pc_lang")) setLang(pref);
  }, [user?.preferred_language, setLang]);
  const saveLang = (l: Lang) => api("/auth/me", { method: "PATCH", body: { preferred_language: l } }).catch(() => {});

  if (loading || !user) return <Spinner label={t("Checking your session…")} />;

  const org = user.organization;
  const nav = [
    { href: "/dashboard", label: t("Dashboard"), icon: LayoutDashboard },
    { href: "/lookup", label: t("Get land records"), icon: FilePlus2 },
    { href: "/search", label: t("Property search"), icon: Search },
    { href: "/assistant", label: t("Ask BhuVani (AI)"), icon: Bot },
    { href: "/documents", label: t("Document intelligence"), icon: Upload },
    { href: "/reports", label: t("Reports"), icon: FileText },
    { href: "/watchlist", label: t("Watchlist & alerts"), icon: Eye },
    { href: "/coverage", label: t("State coverage"), icon: Globe2 },
    ...(org ? [
      { href: "/org", label: t(ORG_LABEL[org.org_type] || "Workspace"), icon: Building2 },
      { href: "/org/bulk", label: t("Bulk verification"), icon: Layers },
      { href: "/developers", label: t("API & webhooks"), icon: Code2 },
    ] : []),
    ...(user.role === "admin" ? [{ href: "/admin", label: t("Admin"), icon: Shield }] : []),
  ];

  const sidebar = (
    <nav aria-label={t("Main navigation")} className="flex h-full flex-col gap-1 p-3">
      <Link href="/dashboard" className="mb-4 px-2 py-1"><Logo /></Link>
      {nav.map(({ href, label, icon: Icon }) => {
        const active = pathname === href || (href !== "/org" && pathname.startsWith(href + "/")) || (href === "/search" && pathname.startsWith("/properties"));
        return (
          <Link key={href} href={href} aria-current={active ? "page" : undefined} className={clsx("flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition",
            active ? "bg-brand-50 text-brand-800" : "text-slate-600 hover:bg-slate-100 hover:text-slate-900")}>
            <Icon className="h-4 w-4" /> {label}
          </Link>
        );
      })}
      <div className="mt-auto border-t border-slate-200 pt-3">
        <Link href="/account" className="block rounded px-3 text-sm font-medium text-slate-800 hover:underline">{user.name}</Link>
        <div className="px-3 text-xs text-slate-500">{org ? `${loc(org.name)} · ${t(ROLE_LABEL[user.role] ?? user.role)}` : user.role === "admin" ? t("Platform admin") : t("Individual")}</div>
        <Link href="/account" aria-current={pathname === "/account" ? "page" : undefined} className="btn-ghost mt-2 w-full justify-start"><UserCog className="h-4 w-4" /> {t("Account")}</Link>
        <button onClick={logout} className="btn-ghost w-full justify-start"><LogOut className="h-4 w-4" /> {t("Sign out")}</button>
        <div className="mt-2 flex flex-wrap gap-x-3 gap-y-1 whitespace-nowrap px-3 text-[11px] text-slate-500">
          <Link href="/privacy" className="hover:text-slate-800">{t("Privacy policy")}</Link>
          <Link href="/terms" className="hover:text-slate-800">{t("Terms of use")}</Link>
          <Link href="/contact" className="hover:text-slate-800">{t("Contact us")}</Link>
        </div>
      </div>
    </nav>
  );

  return (
    <div className="min-h-screen lg:grid lg:grid-cols-[260px_1fr]">
      <a href="#main" className="sr-only focus:not-sr-only focus:fixed focus:left-3 focus:top-3 focus:z-[2000] focus:rounded-lg focus:bg-white focus:px-3 focus:py-2 focus:text-sm focus:font-medium focus:shadow">{t("Skip to content")}</a>
      <aside className="hidden border-r border-slate-200 bg-white lg:block lg:sticky lg:top-0 lg:h-screen">{sidebar}</aside>
      {open && (
        <div className="fixed inset-0 z-[1000] lg:hidden">
          <div className="absolute inset-0 bg-slate-900/40" onClick={() => setOpen(false)} />
          <aside className="absolute left-0 top-0 h-full w-72 bg-white shadow-xl">{sidebar}</aside>
        </div>
      )}
      <div className="min-w-0">
        <header className="sticky top-0 z-[500] flex items-center gap-3 border-b border-slate-200 bg-white/90 px-4 py-3 backdrop-blur lg:px-8">
          <button className="btn-ghost px-2 lg:hidden" onClick={() => setOpen(true)} aria-label={t("Menu")}><Menu className="h-5 w-5" /></button>
          <form action="/search" role="search" className="relative max-w-md flex-1">
            <FileSearch className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-500" />
            <input name="q" placeholder={t("Search owner, survey no, village, address…")} aria-label={t("Search owner, survey no, village, address…")} className="input pl-9" />
          </form>
          <LanguageSelect onChange={saveLang} />
          <Link href="/watchlist" className="btn-ghost px-2" aria-label={t("Notifications")}><Bell className="h-5 w-5" /></Link>
          <Link href="/assistant" className="btn-primary hidden sm:inline-flex"><Bot className="h-4 w-4" /> {t("Ask BhuVani")}</Link>
        </header>
        <main id="main" tabIndex={-1} className="mx-auto max-w-7xl px-4 py-6 outline-none lg:px-8">{children}</main>
      </div>
    </div>
  );
}

