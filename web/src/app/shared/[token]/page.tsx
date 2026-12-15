"use client";
import { useParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import { Download } from "lucide-react";
import { fmtDate, inr } from "@/lib/api";
import { GradeBadge, MockBanner, Spinner } from "@/components/ui";
import { Logo } from "@/components/Logo";

function Shared() {
  const { token } = useParams<{ token: string }>();
  const [d, setD] = useState<any>(null);
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => {
    fetch(`/api/shared/${token}`).then(async (r) => (r.ok ? setD(await r.json()) : setErr("This link has expired or was revoked.")));
  }, [token]);
  if (err) return <p className="p-10 text-center text-slate-600">{err}</p>;
  if (!d) return <Spinner />;
  const s = d.snapshot, p = s.property, a = s.assessment;
  return (
    <div className="mx-auto max-w-4xl space-y-6 px-4 py-8">
      <div className="flex items-center justify-between"><Logo /><a className="btn-primary" href={`/api/shared/${token}/pdf`}><Download className="h-4 w-4" /> Download PDF</a></div>
      {p.is_mock && <MockBanner />}
      <div className="card p-6">
        <p className="text-xs text-slate-500">Verification report · {fmtDate(s.generated_at)}</p>
        <h1 className="mt-1 text-xl font-semibold">{p.address}</h1>
        <div className="mt-3 flex items-center gap-3"><GradeBadge grade={a.grade} score={a.score} /><span className="text-sm font-medium">{a.verdict.replace("_", " ")}</span></div>
        <p className="mt-3 text-sm text-slate-700">{a.summary}</p>
      </div>
      <div className="card p-6">
        <h2 className="font-semibold">Risk factors</h2>
        <ul className="mt-2 space-y-1 text-sm">{a.factors.map((f: any, i: number) => <li key={i}><b className="uppercase text-xs">{f.severity}</b> {f.title}: {f.detail}</li>)}</ul>
      </div>
      <div className="card overflow-x-auto p-6">
        <h2 className="font-semibold">Title chain</h2>
        <table className="mt-2 w-full"><thead className="bg-slate-50"><tr><th className="th">Date</th><th className="th">Type</th><th className="th">From → To</th><th className="th">Deed</th><th className="th">Consideration</th></tr></thead>
          <tbody className="divide-y divide-slate-100">{s.transfers.map((t: any) => <tr key={t.seq}><td className="td">{t.transfer_date}</td><td className="td">{t.transfer_type}</td><td className="td">{t.from_party} → {t.to_party}</td><td className="td">{t.deed_no}</td><td className="td">{inr(t.consideration_inr)}</td></tr>)}</tbody></table>
      </div>
      <p className="text-center text-xs text-slate-500">Information only. Not a legal opinion or certified copy.</p>
    </div>
  );
}

export default function Page() {
  return <Suspense fallback={<Spinner />}><Shared /></Suspense>;
}
