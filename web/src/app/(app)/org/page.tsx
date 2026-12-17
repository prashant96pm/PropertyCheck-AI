"use client";
import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { AlertTriangle, Briefcase, Code2, FileCheck2, Layers } from "lucide-react";
import { api, fmtDate, inrShort } from "@/lib/api";
import { Bars, Empty, GradeBadge, GradeBars, MockBadge, PageHeader, Spinner, Stat } from "@/components/ui";
import { loc, msg, useT } from "@/lib/i18n";

const COPY: Record<string, { title: string; sub: string; caseLabel: string; amount: boolean }> = {
  bank: { title: msg("Lending workspace"), sub: msg("Collateral title verification for loan applications and portfolio risk."), caseLabel: msg("Loan applications"), amount: true },
  nbfc: { title: msg("Lending workspace"), sub: msg("Collateral title verification for loan applications and portfolio risk."), caseLabel: msg("Loan applications"), amount: true },
  legal: { title: msg("Legal workspace"), sub: msg("Matters and title opinions with source-cited findings."), caseLabel: msg("Matters"), amount: false },
  government: { title: msg("Government workspace"), sub: msg("Reviews, dispute hotspots and record-quality signals by district."), caseLabel: msg("Reviews"), amount: false },
  developer: { title: msg("Acquisition workspace"), sub: msg("Land diligence across sellers and parcels."), caseLabel: msg("Acquisitions"), amount: true },
  enterprise: { title: msg("Enterprise workspace"), sub: msg("Property diligence for your teams."), caseLabel: msg("Cases"), amount: true },
};
const STATUSES = ["open", "under_review", "on_hold", "approved", "rejected", "disbursed", "closed"];
const STATUS_LABEL: Record<string, string> = {
  open: msg("Open"), under_review: msg("Under review"), on_hold: msg("On hold"), approved: msg("Approved"), rejected: msg("Rejected"), disbursed: msg("Disbursed"), closed: msg("Closed"),
};

export default function OrgPage() {
  const { t } = useT();
  const statusName = (s: string) => t(STATUS_LABEL[s] || s.replace("_", " "));
  const [d, setD] = useState<any>(null);
  const [cases, setCases] = useState<any[]>([]);
  const [gov, setGov] = useState<any[] | null>(null);
  const [filter, setFilter] = useState("");
  const load = useCallback(async () => {
    const dash = await api("/org/dashboard");
    setD(dash);
    setCases(await api(`/org/cases${filter ? `?status=${filter}` : ""}`));
    if (dash.org.org_type === "government") setGov(await api("/org/government/insights"));
  }, [filter]);
  useEffect(() => {
    load();
  }, [load]);
  if (!d) return <Spinner />;
  const c = COPY[d.org.org_type] || COPY.enterprise;

  return (
    <>
      <PageHeader title={loc(d.org.name)} subtitle={`${t(c.title)}. ${t(c.sub)}`} actions={<>
        <Link href="/org/bulk" className="btn-secondary"><Layers className="h-4 w-4" /> {t("Bulk verify")}</Link>
        <Link href="/developers" className="btn-secondary"><Code2 className="h-4 w-4" /> API</Link>
        <Link href="/search" className="btn-primary"><FileCheck2 className="h-4 w-4" /> {t("New check")}</Link>
      </>} />
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-5">
        <Stat label={t(c.caseLabel)} value={d.totals.cases} icon={Briefcase} />
        <Stat label={t("Open / under review")} value={d.totals.open_cases} />
        <Stat label={t("Verifications (30 days)")} value={d.totals.verifications_30d} />
        <Stat label={t("API calls (30 days)")} value={d.totals.api_calls_30d} />
        {c.amount ? <Stat label={t("High-risk exposure")} value={inrShort(d.totals.high_risk_exposure_inr)} hint={t("HIGH + CRITICAL cases")} icon={AlertTriangle} /> : <Stat label={t("Plan")} value={d.org.plan} />}
      </div>
      <div className="mt-6 grid gap-6 lg:grid-cols-3">
        <div className="card p-5"><h3 className="mb-3 text-sm font-semibold">{t("Cases by risk grade")}</h3><GradeBars counts={d.by_grade} /></div>
        <div className="card p-5"><h3 className="mb-3 text-sm font-semibold">{t("Cases by state")}</h3><Bars data={d.by_state.map((s: any) => ({ label: loc(s.state), value: s.count }))} /></div>
        <div className="card p-5"><h3 className="mb-3 text-sm font-semibold">{t("Cases by status")}</h3><Bars data={Object.entries(d.by_status).map(([k, v]) => ({ label: statusName(k), value: v as number }))} /></div>
      </div>

      {gov && (
        <div className="card mt-6 overflow-x-auto">
          <div className="border-b border-slate-100 px-5 py-3 font-semibold">{t("District risk hotspots (all assessed parcels)")}</div>
          <table className="w-full"><thead className="bg-slate-50"><tr><th className="th">{t("District")}</th><th className="th">{t("Parcels assessed")}</th><th className="th">{t("Average risk")}</th><th className="th">{t("High / critical")}</th></tr></thead>
            <tbody className="divide-y divide-slate-100">{gov.slice(0, 15).map((g) => <tr key={g.state + g.district}><td className="td">{loc(g.district)}, {loc(g.state)}</td><td className="td">{g.parcels_assessed}</td><td className="td">{g.avg_risk}</td><td className="td">{g.high_risk}</td></tr>)}</tbody></table>
        </div>
      )}

      <div className="card mt-6 overflow-x-auto">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 px-5 py-3">
          <span className="font-semibold">{t(c.caseLabel)}</span>
          <select aria-label={t("Filter by status")} className="input w-auto" value={filter} onChange={(e) => setFilter(e.target.value)}>
            <option value="">{t("All statuses")}</option>{STATUSES.map((s) => <option key={s} value={s}>{statusName(s)}</option>)}
          </select>
        </div>
        {cases.length === 0 ? <div className="p-5"><Empty title={t("No cases yet")}>{t("Open a property and use “Add to case”.")}</Empty></div> : (
          <table className="w-full">
            <thead className="bg-slate-50"><tr><th className="th">{t("Reference")}</th><th className="th">{t("Applicant / client")}</th><th className="th">{t("Property")}</th>{c.amount && <th className="th">{t("Amount")}</th>}<th className="th">{t("Risk")}</th><th className="th">{t("Status")}</th><th className="th">{t("Updated")}</th></tr></thead>
            <tbody className="divide-y divide-slate-100">
              {cases.map((x) => (
                <tr key={x.id}>
                  <td className="td font-mono text-xs">{x.reference}</td>
                  <td className="td">{loc(x.applicant_name)}</td>
                  <td className="td"><Link className="text-brand-700" href={`/properties/${x.property_id}`}>{t("Sy. No. {n}", { n: x.property.survey_no })}, {loc(x.property.village)}</Link><div className="text-xs text-slate-500">{loc(x.property.district)}, {loc(x.property.state)}</div>{x.property.is_mock && <MockBadge className="mt-1" />}</td>
                  {c.amount && <td className="td">{inrShort(x.amount_inr)}</td>}
                  <td className="td"><GradeBadge grade={x.risk_grade} /></td>
                  <td className="td">
                    <select aria-label={t("Status")} className="input w-auto py-1 text-xs" value={x.status} onChange={async (e) => { await api(`/org/cases/${x.id}`, { method: "PATCH", body: { status: e.target.value } }); load(); }}>
                      {STATUSES.map((s) => <option key={s} value={s}>{statusName(s)}</option>)}
                    </select>
                  </td>
                  <td className="td text-xs">{fmtDate(x.updated_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </>
  );
}
