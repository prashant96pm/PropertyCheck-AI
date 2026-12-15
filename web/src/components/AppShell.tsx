"use client";
import clsx from "clsx";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import {
  Bell, Bot, Building2, Code2, FileSearch, FileText, Globe2, LayoutDashboard, LogOut, Menu, Search, Shield, Upload, Eye, Layers,
} from "lucide-react";
import { useAuth } from "./auth";
import { Spinner } from "./ui";
import { Logo } from "./Logo";

const ORG_LABEL: Record<string, string> = {
  bank: "Bank workspace", nbfc: "NBFC workspace", legal: "Legal workspace", government: "Government workspace", developer: "Developer workspace", enterprise: "Enterprise workspace",
};

export default function AppShell({ children }: { children: React.ReactNode }) {
  const { user, loading, logout } = useAuth();
  const pathname = usePathname();
  const router = useRouter();
  const [open, setOpen] = useState(false);

  useEffect(() => {
    if (!loading && !user) router.replace(`/login?next=${encodeURIComponent(pathname)}`);
  }, [loading, user, router, pathname]);
  useEffect(() => {
    setOpen(false);
  }, [pathname]);

  if (loading || !user) return <Spinner label="Checking your session…" />;

  const org = user.organization;
  const nav = [
    { href: "/dashboard", label: "Dashboard", icon: LayoutDashboard },
    { href: "/search", label: "Property search", icon: Search },
    { href: "/assistant", label: "Ask Atlas (AI)", icon: Bot },
    { href: "/documents", label: "Document intelligence", icon: Upload },
    { href: "/reports", label: "Reports", icon: FileText },
    { href: "/watchlist", label: "Watchlist & alerts", icon: Eye },
    { href: "/coverage", label: "State coverage", icon: Globe2 },
    ...(org ? [
      { href: "/org", label: ORG_LABEL[org.org_type] || "Workspace", icon: Building2 },
      { href: "/org/bulk", label: "Bulk verification", icon: Layers },
      { href: "/developers", label: "API & webhooks", icon: Code2 },
    ] : []),
    ...(user.role === "admin" ? [{ href: "/admin", label: "Admin", icon: Shield }] : []),
  ];

  const sidebar = (
    <nav className="flex h-full flex-col gap-1 p-3">
      <Link href="/dashboard" className="mb-4 px-2 py-1"><Logo /></Link>
      {nav.map(({ href, label, icon: Icon }) => {
        const active = pathname === href || (href !== "/org" && pathname.startsWith(href + "/")) || (href === "/search" && pathname.startsWith("/properties"));
        return (
          <Link key={href} href={href} className={clsx("flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition",
            active ? "bg-brand-50 text-brand-800" : "text-slate-600 hover:bg-slate-100 hover:text-slate-900")}>
            <Icon className="h-4 w-4" /> {label}
          </Link>
        );
      })}
      <div className="mt-auto border-t border-slate-200 pt-3">
        <div className="px-3 text-sm font-medium text-slate-800">{user.name}</div>
        <div className="px-3 text-xs text-slate-500">{org ? `${org.name} · ${user.role.replace("_", " ")}` : user.role === "admin" ? "Platform admin" : "Individual"}</div>
        <button onClick={logout} className="btn-ghost mt-2 w-full justify-start"><LogOut className="h-4 w-4" /> Sign out</button>
      </div>
    </nav>
  );

  return (
    <div className="min-h-screen lg:grid lg:grid-cols-[260px_1fr]">
      <aside className="hidden border-r border-slate-200 bg-white lg:block lg:sticky lg:top-0 lg:h-screen">{sidebar}</aside>
      {open && (
        <div className="fixed inset-0 z-[1000] lg:hidden">
          <div className="absolute inset-0 bg-slate-900/40" onClick={() => setOpen(false)} />
          <aside className="absolute left-0 top-0 h-full w-72 bg-white shadow-xl">{sidebar}</aside>
        </div>
      )}
      <div className="min-w-0">
        <header className="sticky top-0 z-[500] flex items-center gap-3 border-b border-slate-200 bg-white/90 px-4 py-3 backdrop-blur lg:px-8">
          <button className="btn-ghost px-2 lg:hidden" onClick={() => setOpen(true)} aria-label="Open menu"><Menu className="h-5 w-5" /></button>
          <form action="/search" className="relative max-w-md flex-1">
            <FileSearch className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
            <input name="q" placeholder="Search owner, survey no, village, address…" className="input pl-9" />
          </form>
          <Link href="/watchlist" className="btn-ghost px-2" aria-label="Notifications"><Bell className="h-5 w-5" /></Link>
          <Link href="/assistant" className="btn-primary hidden sm:inline-flex"><Bot className="h-4 w-4" /> Ask Atlas</Link>
        </header>
        <main className="mx-auto max-w-7xl px-4 py-6 lg:px-8">{children}</main>
      </div>
    </div>
  );
}

