"use client";
import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { Copy, Download, Link2, Link2Off } from "lucide-react";
import { api, fmtDate } from "@/lib/api";
import { Empty, GradeBadge, MockBadge, PageHeader, Spinner } from "@/components/ui";
import { loc, useT } from "@/lib/i18n";

const VERDICT_LABEL: Record<string, string> = { CLEAR: "Go", CONDITIONAL: "Go with conditions", NOT_RECOMMENDED: "No-go" };

export default function ReportsPage() {
  const { t, lang } = useT();
  const [rows, setRows] = useState<any[] | null>(null);
  const [copied, setCopied] = useState<string | null>(null);
  const load = useCallback(() => api("/reports").then(setRows), []);
  useEffect(() => {
    load();
  }, [load]);
  if (!rows) return <Spinner />;
  const link = (token: string) => `${window.location.origin}/shared/${token}`;
  return (
    <>
      <PageHeader title="Verification reports" subtitle="PDF reports with verdict, risk factors, title chain, encumbrances and litigation. Share a read-only link with a lender or lawyer." />
      {rows.length === 0 ? <Empty title="No reports yet">{t("Open a property and choose “Verification report”.")}</Empty> : (
        <div className="card overflow-x-auto">
          <table className="w-full">
            <thead className="bg-slate-50"><tr><th className="th">{t("Property")}</th><th className="th">{t("Verdict")}</th><th className="th">{t("Generated")}</th><th className="th">{t("Actions")}</th></tr></thead>
            <tbody className="divide-y divide-slate-100">
              {rows.map((r) => (
                <tr key={r.id}>
                  <td className="td"><Link className="font-medium" href={`/properties/${r.property_id}`}>{loc(r.address)}</Link>{r.is_mock && <MockBadge className="ml-2" />}</td>
                  <td className="td"><GradeBadge grade={r.grade} score={r.score} /><div className="text-xs text-slate-500">{r.verdict ? t(VERDICT_LABEL[r.verdict] || r.verdict) : null}</div></td>
                  <td className="td">{fmtDate(r.created_at)}</td>
                  <td className="td">
                    <div className="flex flex-wrap gap-2">
                      <a className="btn-secondary px-3 py-1 text-xs" href={`/api/reports/${r.id}/pdf?lang=${lang}`} target="_blank"><Download className="h-3 w-3" /> PDF</a>
                      {lang !== "en" && <a className="btn-ghost px-3 py-1 text-xs" href={`/api/reports/${r.id}/pdf?lang=en`} target="_blank">{t("PDF in English")}</a>}
                      {r.share_token ? (
                        <>
                          <button className="btn-secondary px-3 py-1 text-xs" onClick={() => { navigator.clipboard.writeText(link(r.share_token)); setCopied(r.id); }}><Copy className="h-3 w-3" /> {copied === r.id ? t("Copied") : t("Copy link")}</button>
                          <button className="btn-ghost px-3 py-1 text-xs" onClick={async () => { await api(`/reports/${r.id}/share`, { method: "DELETE" }); load(); }}><Link2Off className="h-3 w-3" /> {t("Revoke")}</button>
                        </>
                      ) : (
                        <button className="btn-secondary px-3 py-1 text-xs" onClick={async () => { await api(`/reports/${r.id}/share`, { method: "POST" }); load(); }}><Link2 className="h-3 w-3" /> {t("Share link")}</button>
                      )}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  );
}
