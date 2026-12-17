"use client";
import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { Download, Loader2, Upload } from "lucide-react";
import { api, fmtDate } from "@/lib/api";
import { ErrorNote, GradeBadge, PageHeader } from "@/components/ui";
import { msg, useT } from "@/lib/i18n";

const SAMPLE = "state,district,village,survey_no,claimed_owner,reference\nKarnataka,Bengaluru Urban,Hebbal,42/1,,LN-1001\nMaharashtra,Pune,Wagholi,118,,LN-1002\nTamil Nadu,Chennai,Sholinganallur,77/2,,LN-1003\n";

const JOB_STATUS: Record<string, string> = { queued: msg("Queued"), running: msg("Running"), completed: msg("Completed"), failed: msg("Failed") };

export default function BulkPage() {
  const { t, tx } = useT();
  const jobStatus = (s: string) => t(JOB_STATUS[s] || s);
  const [jobs, setJobs] = useState<any[]>([]);
  const [job, setJob] = useState<any>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const load = useCallback(() => api("/org/bulk").then(setJobs), []);
  useEffect(() => {
    load();
  }, [load]);
  useEffect(() => {
    if (!job || job.status === "completed" || job.status === "failed") return;
    const t = setTimeout(async () => setJob(await api(`/org/bulk/${job.id}`)), 1000);
    return () => clearTimeout(t);
  }, [job]);
  useEffect(() => {
    if (job?.status === "completed") load();
  }, [job?.status, load]);

  async function upload(f: File | undefined) {
    if (!f) return;
    setBusy(true);
    setError(null);
    try {
      const fd = new FormData();
      fd.append("file", f);
      const j = await api("/org/bulk", { method: "POST", form: fd });
      setJob(await api(`/org/bulk/${j.id}`));
    } catch (e: any) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <PageHeader title="Bulk verification" subtitle="Upload a CSV of parcels. Each row is retrieved, risk-scored and optionally owner-verified. Up to 1,000 rows per job." />
      <div className="grid gap-6 lg:grid-cols-[1fr_1.4fr]">
        <div className="space-y-4">
          <label className="card flex cursor-pointer flex-col items-center p-8 text-center hover:bg-slate-50">
            {busy ? <Loader2 className="h-6 w-6 animate-spin text-brand-700" /> : <Upload className="h-6 w-6 text-brand-700" />}
            <p className="mt-2 text-sm font-medium">{t("Upload CSV")}</p>
            <p className="text-xs text-slate-500">{t("Columns: {cols}", { cols: "state, district, village, survey_no (+ claimed_owner, reference)" })}</p>
            <input type="file" accept=".csv,text/csv" className="sr-only" onChange={(e) => upload(e.target.files?.[0])} />
          </label>
          <a className="btn-secondary w-full" href={`data:text/csv;charset=utf-8,${encodeURIComponent(SAMPLE)}`} download="propertycheck-bulk-template.csv"><Download className="h-4 w-4" /> {t("Download template")}</a>
          <ErrorNote error={error} />
          <div className="card">
            <div className="border-b border-slate-100 px-4 py-2 text-sm font-semibold">{t("Recent jobs")}</div>
            <ul className="divide-y divide-slate-100">
              {jobs.map((j) => (
                <li key={j.id}><button className="w-full px-4 py-2 text-left text-sm hover:bg-slate-50" onClick={async () => setJob(await api(`/org/bulk/${j.id}`))}>
                  {fmtDate(j.created_at)} · {jobStatus(j.status)} · {j.processed}/{j.total}{j.failed ? ` · ${t("{n} failed", { n: j.failed })}` : ""}
                </button></li>
              ))}
            </ul>
          </div>
        </div>
        <div className="card overflow-x-auto">
          {!job ? <p className="p-6 text-sm text-slate-500">{t("Upload a file or pick a job to see results.")}</p> : (
            <>
              <div className="flex items-center justify-between border-b border-slate-100 px-4 py-3">
                <div>
                  <p className="text-sm font-semibold">{t("Job {id}", { id: job.id })}</p>
                  <div className="mt-1 h-2 w-56 rounded bg-slate-100"><div className="h-2 rounded bg-brand-600" style={{ width: `${(job.processed / Math.max(1, job.total)) * 100}%` }} /></div>
                  <p className="mt-1 text-xs text-slate-500">{jobStatus(job.status)} · {job.processed}/{job.total}</p>
                </div>
                {job.status === "completed" && <a className="btn-secondary text-xs" href={`/api/org/bulk/${job.id}/results.csv`}><Download className="h-3 w-3" /> {t("Results CSV")}</a>}
              </div>
              <table className="w-full">
                <thead className="bg-slate-50"><tr><th className="th">#</th><th className="th">{t("Ref")}</th><th className="th">{t("Owner of record")}</th><th className="th">{t("Ownership")}</th><th className="th">{t("Risk")}</th></tr></thead>
                <tbody className="divide-y divide-slate-100">
                  {(job.results || []).map((r: any) => (
                    <tr key={r.row}>
                      <td className="td">{r.row}</td><td className="td">{r.reference || "-"}</td>
                      <td className="td">{r.status === "ok" ? <Link className="text-brand-700" href={`/properties/${r.property_id}`}>{r.owner_of_record}</Link> : <span className="text-red-700">{r.error}</span>}</td>
                      <td className="td">{r.ownership ? tx(`verify.${r.ownership}`, undefined, r.ownership) : "-"}</td>
                      <td className="td">{r.grade && <GradeBadge grade={r.grade} score={r.risk_score} />}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </>
          )}
        </div>
      </div>
    </>
  );
}
