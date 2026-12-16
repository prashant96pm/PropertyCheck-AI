"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { Bot, Building2, Eye, FileText, MessageSquare, Search, Upload } from "lucide-react";
import { api } from "@/lib/api";
import { useAuth } from "@/components/auth";
import { Empty, GradeBadge, MockBadge, PageHeader, Spinner, Stat } from "@/components/ui";
import QuickLookup from "@/components/QuickLookup";
import { useT } from "@/lib/i18n";

export default function Dashboard() {
  const { user } = useAuth();
  const [d, setD] = useState<any>(null);
  const { t } = useT();
  useEffect(() => {
    api("/dashboard").then(setD);
  }, []);
  if (!d) return <Spinner />;
  return (
    <>
      <PageHeader title={t("Welcome, {name}", { name: user?.name.split(" ")[0] })} subtitle={t("Check a property, review your recent verifications or ask Atlas.")} />
      {user?.organization && (
        <Link href="/org" className="mb-6 flex items-center justify-between rounded-xl bg-brand-800 px-5 py-4 text-white">
          <span className="flex items-center gap-3"><Building2 className="h-5 w-5" /> {t("Open the {org} workspace", { org: user.organization.name })}</span>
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
      <div className="mt-6 grid gap-6 lg:grid-cols-[1fr_1.2fr]">
        <div className="card p-5">
          <h2 className="mb-3 font-semibold">{t("Quick property lookup")}</h2>
          <QuickLookup />
        </div>
        <div className="card p-5">
          <h2 className="mb-3 font-semibold">{t("Recently checked")}</h2>
          {d.recent.length === 0 ? (
            <Empty title={t("No properties checked yet")}>Use the quick lookup or <Link className="text-brand-700" href="/search">search</Link> to start.</Empty>
          ) : (
            <ul className="divide-y divide-slate-100">
              {d.recent.map((p: any) => (
                <li key={p.id}>
                  <Link href={`/properties/${p.id}`} className="flex items-center justify-between gap-3 py-3 hover:bg-slate-50">
                    <div className="min-w-0">
                      <p className="truncate text-sm font-medium">Sy. No. {p.survey_no}, {p.village}</p>
                      <p className="truncate text-xs text-slate-500">{p.district}, {p.state} · {p.current_owner}</p>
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
