"use client";
import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { AlertTriangle, Briefcase, Code2, FileCheck2, Layers } from "lucide-react";
import { api, fmtDate, inrShort } from "@/lib/api";
import { Bars, Empty, GradeBadge, GradeBars, MockBadge, PageHeader, Spinner, Stat } from "@/components/ui";

const COPY: Record<string, { title: string; sub: string; caseLabel: string; amount: boolean }> = {
  bank: { title: "Lending workspace", sub: "Collateral title verification for loan applications and portfolio risk.", caseLabel: "Loan applications", amount: true },
  nbfc: { title: "Lending workspace", sub: "Collateral title verification for loan applications and portfolio risk.", caseLabel: "Loan applications", amount: true },
  legal: { title: "Legal workspace", sub: "Matters and title opinions with source-cited findings.", caseLabel: "Matters", amount: false },
  government: { title: "Government workspace", sub: "Reviews, dispute hotspots and record-quality signals by district.", caseLabel: "Reviews", amount: false },
  developer: { title: "Acquisition workspace", sub: "Land diligence across sellers and parcels.", caseLabel: "Acquisitions", amount: true },
  enterprise: { title: "Enterprise workspace", sub: "Property diligence for your teams.", caseLabel: "Cases", amount: true },
};
const STATUSES = ["open", "under_review", "on_hold", "approved", "rejected", "disbursed", "closed"];

export default function OrgPage() {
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
      <PageHeader title={`${d.org.name}`} subtitle={`${c.title}. ${c.sub}`} actions={<>
        <Link href="/org/bulk" className="btn-secondary"><Layers className="h-4 w-4" /> Bulk verify</Link>
        <Link href="/developers" className="btn-secondary"><Code2 className="h-4 w-4" /> API</Link>
        <Link href="/search" className="btn-primary"><FileCheck2 className="h-4 w-4" /> New check</Link>
      </>} />
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-5">
        <Stat label={c.caseLabel} value={d.totals.cases} icon={Briefcase} />
        <Stat label="Open / under review" value={d.totals.open_cases} />
        <Stat label="Verifications (30 days)" value={d.totals.verifications_30d} />
        <Stat label="API calls (30 days)" value={d.totals.api_calls_30d} />
        {c.amount ? <Stat label="High-risk exposure" value={inrShort(d.totals.high_risk_exposure_inr)} hint="HIGH + CRITICAL cases" icon={AlertTriangle} /> : <Stat label="Plan" value={d.org.plan} />}
      </div>
      <div className="mt-6 grid gap-6 lg:grid-cols-3">
        <div className="card p-5"><h3 className="mb-3 text-sm font-semibold">Cases by risk grade</h3><GradeBars counts={d.by_grade} /></div>
        <div className="card p-5"><h3 className="mb-3 text-sm font-semibold">Cases by state</h3><Bars data={d.by_state.map((s: any) => ({ label: s.state, value: s.count }))} /></div>
        <div className="card p-5"><h3 className="mb-3 text-sm font-semibold">Cases by status</h3><Bars data={Object.entries(d.by_status).map(([k, v]) => ({ label: k.replace("_", " "), value: v as number }))} /></div>
      </div>

      {gov && (
        <div className="card mt-6 overflow-x-auto">
          <div className="border-b border-slate-100 px-5 py-3 font-semibold">District risk hotspots (all assessed parcels)</div>
          <table className="w-full"><thead className="bg-slate-50"><tr><th className="th">District</th><th className="th">Parcels assessed</th><th className="th">Average risk</th><th className="th">High / critical</th></tr></thead>
            <tbody className="divide-y divide-slate-100">{gov.slice(0, 15).map((g) => <tr key={g.state + g.district}><td className="td">{g.district}, {g.state}</td><td className="td">{g.parcels_assessed}</td><td className="td">{g.avg_risk}</td><td className="td">{g.high_risk}</td></tr>)}</tbody></table>
        </div>
      )}

      <div className="card mt-6 overflow-x-auto">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 px-5 py-3">
          <span className="font-semibold">{c.caseLabel}</span>
          <select className="input w-auto" value={filter} onChange={(e) => setFilter(e.target.value)}>
            <option value="">All statuses</option>{STATUSES.map((s) => <option key={s} value={s}>{s.replace("_", " ")}</option>)}
          </select>
        </div>
        {cases.length === 0 ? <div className="p-5"><Empty title="No cases yet">Open a property and use “Add to case”.</Empty></div> : (
          <table className="w-full">
            <thead className="bg-slate-50"><tr><th className="th">Reference</th><th className="th">Applicant / client</th><th className="th">Property</th>{c.amount && <th className="th">Amount</th>}<th className="th">Risk</th><th className="th">Status</th><th className="th">Updated</th></tr></thead>
            <tbody className="divide-y divide-slate-100">
              {cases.map((x) => (
                <tr key={x.id}>
                  <td className="td font-mono text-xs">{x.reference}</td>
                  <td className="td">{x.applicant_name}</td>
                  <td className="td"><Link className="text-brand-700" href={`/properties/${x.property_id}`}>Sy. {x.property.survey_no}, {x.property.village}</Link><div className="text-xs text-slate-500">{x.property.district}, {x.property.state}</div>{x.property.is_mock && <MockBadge className="mt-1" />}</td>
                  {c.amount && <td className="td">{inrShort(x.amount_inr)}</td>}
                  <td className="td"><GradeBadge grade={x.risk_grade} /></td>
                  <td className="td">
                    <select className="input w-auto py-1 text-xs" value={x.status} onChange={async (e) => { await api(`/org/cases/${x.id}`, { method: "PATCH", body: { status: e.target.value } }); load(); }}>
                      {STATUSES.map((s) => <option key={s} value={s}>{s.replace("_", " ")}</option>)}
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
