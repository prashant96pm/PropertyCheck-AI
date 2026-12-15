"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { Logo } from "@/components/Logo";

export default function CoveragePage() {
  const [d, setD] = useState<any>(null);
  useEffect(() => {
    fetch("/api/meta/coverage").then((r) => r.json()).then(setD);
  }, []);
  return (
    <div className="mx-auto max-w-6xl px-4 py-8">
      <div className="mb-6 flex items-center justify-between"><Link href="/dashboard"><Logo /></Link><Link href="/dashboard" className="btn-secondary">Back to app</Link></div>
      <h1 className="text-2xl font-semibold">State-wise coverage</h1>
      <p className="mt-1 max-w-3xl text-sm text-slate-600">
        Each state keeps land records in its own system. A state is <b>live</b> only when an authorised integration (a state partner API, an API Setu issuer
        integration or a licensed provider) is configured. Otherwise it is <b>not connected</b>, or, on demo deployments, serves clearly labelled <b>sample data</b>.
      </p>
      {d && (
        <>
          <div className="mt-4 flex flex-wrap gap-2 text-xs">
            {d.connectors.map((c: any) => (
              <span key={c.id} className="rounded-full bg-slate-100 px-3 py-1">{c.name}: {c.configured ? "configured" : "not configured"}{c.states?.length ? ` (${c.states.join(", ")})` : ""}</span>
            ))}
          </div>
          <div className="card mt-6 overflow-x-auto">
            <table className="w-full">
              <thead className="bg-slate-50"><tr><th className="th">State</th><th className="th">Record of rights</th><th className="th">Municipal record</th><th className="th">Official systems</th><th className="th">Districts (demo)</th><th className="th">Status</th></tr></thead>
              <tbody className="divide-y divide-slate-100">
                {d.states.map((s: any) => (
                  <tr key={s.state_code}>
                    <td className="td font-medium">{s.state}</td><td className="td">{s.ror_name}</td><td className="td">{s.urban_record}</td>
                    <td className="td text-xs">{s.revenue_portal}<br />{s.registration_portal}</td>
                    <td className="td text-xs">{s.districts.join(", ")}</td>
                    <td className="td">{s.live ? <span className="rounded bg-green-100 px-2 py-0.5 text-xs font-semibold text-green-800">Live</span> : s.available ? <span className="rounded bg-orange-100 px-2 py-0.5 text-xs font-semibold text-orange-800">Sample data</span> : <span className="rounded bg-slate-100 px-2 py-0.5 text-xs font-semibold text-slate-600">Not connected</span>}</td>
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
