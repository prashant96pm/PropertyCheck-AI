"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { Logo } from "@/components/Logo";
import { LanguageSelect } from "@/components/LanguageSelect";
import { loc, msg, useT } from "@/lib/i18n";

// Connector names as the server reports them, marked for translation.
msg("Surepass (licensed aggregator)");
msg("Authorised partner API");
msg("Mock data (synthetic, clearly labelled)");

export default function CoveragePage() {
  const { t } = useT();
  const [d, setD] = useState<any>(null);
  useEffect(() => {
    fetch("/api/meta/coverage").then((r) => r.json()).then(setD);
  }, []);
  return (
    <div className="mx-auto max-w-6xl px-4 py-8">
      <div className="mb-6 flex flex-wrap items-center justify-between gap-3">
        <Link href="/dashboard"><Logo /></Link>
        <div className="flex items-center gap-2"><LanguageSelect /><Link href="/dashboard" className="btn-secondary">{t("Back to app")}</Link></div>
      </div>
      <h1 className="text-2xl font-semibold">{t("State-wise coverage")}</h1>
      <p className="mt-1 max-w-3xl text-sm text-slate-600">
        {t("Each state keeps land records in its own system. A state is live only when an authorised integration (a state partner API, an API Setu issuer integration or a licensed provider) is configured. Otherwise it is not connected or, on demo deployments, serves clearly labelled sample data.")}
      </p>
      {d && (
        <>
          <div className="mt-4 flex flex-wrap gap-2 text-xs">
            {d.connectors.map((c: any) => (
              <span key={c.id} className="rounded-full bg-slate-100 px-3 py-1">{t(c.name)}: {c.configured ? t("configured") : t("not configured")}{c.states?.length ? ` (${c.states.map(loc).join(", ")})` : ""}</span>
            ))}
          </div>
          <div className="card mt-6 overflow-x-auto">
            <table className="w-full">
              <thead className="bg-slate-50"><tr><th className="th">{t("State")}</th><th className="th">{t("Record of rights")}</th><th className="th">{t("Municipal record")}</th><th className="th">{t("Official systems")}</th><th className="th">{t("Districts (demo)")}</th><th className="th">{t("Status")}</th></tr></thead>
              <tbody className="divide-y divide-slate-100">
                {d.states.map((s: any) => (
                  <tr key={s.state_code}>
                    <td className="td font-medium">{loc(s.state)}</td><td className="td">{loc(s.ror_name)}</td><td className="td">{loc(s.urban_record)}</td>
                    <td className="td text-xs">{loc(s.revenue_portal)}<br />{loc(s.registration_portal)}</td>
                    <td className="td text-xs">{s.districts.map(loc).join(", ")}</td>
                    <td className="td">{s.live ? <span className="rounded bg-green-100 px-2 py-0.5 text-xs font-semibold text-green-800">{t("Live")}</span> : s.available ? <span className="rounded bg-orange-100 px-2 py-0.5 text-xs font-semibold text-orange-800">{t("Sample data")}</span> : <span className="rounded bg-slate-100 px-2 py-0.5 text-xs font-semibold text-slate-600">{t("Not connected")}</span>}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </div>
  );
}
