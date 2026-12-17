"use client";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { ArrowRight, Bot, Building2, Eye, FileSearch, FileText, MessageSquare, Search, Send, Upload } from "lucide-react";
import { api } from "@/lib/api";
import { useAuth } from "@/components/auth";
import { Empty, GradeBadge, MockBadge, PageHeader, Spinner, Stat } from "@/components/ui";
import { loc, useT } from "@/lib/i18n";

export default function Dashboard() {
  const { user } = useAuth();
  const [d, setD] = useState<any>(null);
  const { t } = useT();
  const router = useRouter();
  const [q, setQ] = useState("");
  useEffect(() => {
    api("/dashboard").then(setD);
  }, []);
  if (!d) return <Spinner />;
  return (
    <>
      <PageHeader title={t("Welcome, {name}", { name: user?.name.split(" ")[0] })} subtitle={t("Check a property, review your recent verifications or ask BhuVani.")} />
      <form onSubmit={(e) => { e.preventDefault(); if (q.trim()) router.push(`/assistant?q=${encodeURIComponent(q.trim())}`); }}
        className="mb-6 rounded-2xl bg-gradient-to-br from-brand-800 to-brand-700 p-5 text-white sm:p-6">
        <p className="mb-3 flex items-center gap-2 text-sm font-medium text-brand-100"><Bot className="h-4 w-4" /> {t("Ask BhuVani anything about a property")}</p>
        <div className="flex gap-2">
          <input value={q} onChange={(e) => setQ(e.target.value)} className="input flex-1 border-0 py-3 text-slate-900"
            placeholder={t("e.g. Is survey 42/1 in Hebbal, Bengaluru safe to buy?")} />
          <button className="btn rounded-lg bg-white px-4 font-semibold text-brand-800 hover:bg-brand-50" aria-label={t("Ask BhuVani")}><Send className="h-4 w-4" /></button>
        </div>
        <div className="mt-3 flex flex-wrap gap-2 text-xs">
          {["Is this property safe to buy?", "Which states and documents do you cover?", "What is an Encumbrance Certificate and why does it matter?"].map((s) => (
            <button type="button" key={s} onClick={() => router.push(`/assistant?q=${encodeURIComponent(t(s))}`)} className="rounded-full bg-white/10 px-3 py-1 hover:bg-white/20">{t(s)}</button>
          ))}
        </div>
      </form>
      {user?.organization && (
        <Link href="/org" className="mb-6 flex items-center justify-between rounded-xl bg-brand-800 px-5 py-4 text-white">
          <span className="flex items-center gap-3"><Building2 className="h-5 w-5" /> {t("Open the {org} workspace", { org: loc(user.organization.name) })}</span>
          <span className="hidden text-sm text-brand-100 sm:inline">{t("Cases, portfolio risk, bulk checks →")}</span>
        </Link>
      )}
      <div className="grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-6">
        <Stat label={t("Properties checked")} value={d.totals.properties_checked} icon={Search} />
        <Stat label={t("Reports")} value={d.totals.reports} icon={FileText} />
        <Stat label={t("Documents")} value={d.totals.documents} icon={Upload} />
        <Stat label={t("Watching")} value={d.totals.watching} icon={Eye} />
        <Stat label={t("AI conversations")} value={d.totals.conversations} icon={MessageSquare} />
        <Stat label={t("Unread alerts")} value={d.totals.unread_notifications} icon={Bot} />
      </div>
      <div className="mt-6 grid grid-cols-[minmax(0,1fr)] gap-6 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.2fr)]">
        <div className="card min-w-0 p-5">
          <h2 className="mb-1 font-semibold">{t("Get land records")}</h2>
          <p className="mb-4 text-sm text-slate-500">{t("Choose the document you need, then tell us where the land is.")}</p>
          <div className="grid grid-cols-2 gap-2">
            {[["FULL", "Full 30-year title check"], ["EC", "Encumbrance Certificate (EC)"], ["ROR", "Record of Rights"], ["KHATA", "Khata / property card"]].map(([k, l]) => (
              <Link key={k} href={`/lookup?doc=${k}`} className={`rounded-lg border px-3 py-2.5 text-sm font-medium hover:border-brand-400 ${k === "FULL" ? "col-span-2 border-brand-300 bg-brand-50/60 text-brand-900" : "border-slate-200"}`}>
                <FileSearch className="mr-1.5 inline h-4 w-4 text-brand-700" />{t(l)}
              </Link>
            ))}
          </div>
          <Link href="/lookup" className="mt-3 inline-flex items-center gap-1 text-sm font-medium text-brand-700">{t("All documents")} <ArrowRight className="h-4 w-4" /></Link>
        </div>
        <div className="card min-w-0 p-5">
          <h2 className="mb-3 font-semibold">{t("Recently checked")}</h2>
          {d.recent.length === 0 ? (
            <Empty title={t("No properties checked yet")}>{t("Use the quick lookup above to start, or open")} <Link className="text-brand-700" href="/search">{t("Property search")}</Link>.</Empty>
          ) : (
            <ul className="divide-y divide-slate-100">
              {d.recent.map((p: any) => (
                <li key={p.id}>
                  <Link href={`/properties/${p.id}`} className="flex items-center justify-between gap-3 py-3 hover:bg-slate-50">
                    <div className="min-w-0">
                      <p className="truncate text-sm font-medium">{t("Sy. No. {n}", { n: p.survey_no })}, {loc(p.village)}</p>
                      <p className="truncate text-xs text-slate-500">{loc(p.district)}, {loc(p.state)} · {loc(p.current_owner)}</p>
                    </div>
                    <div className="flex shrink-0 items-center gap-2">{p.is_mock && <MockBadge />}<GradeBadge grade={p.risk.grade} score={p.risk.score} /></div>
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>
    </>
  );
}
