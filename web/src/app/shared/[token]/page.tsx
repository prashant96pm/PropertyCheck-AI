"use client";
import { useParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import { Download } from "lucide-react";
import { fmtDate, inr } from "@/lib/api";
import { GradeBadge, MockBanner, Spinner } from "@/components/ui";
import { Logo } from "@/components/Logo";
import { LanguageSelect } from "@/components/LanguageSelect";
import { loc, useT } from "@/lib/i18n";
import { factorDetail, localSummary } from "@/lib/report-text";

const VERDICT_LABEL: Record<string, string> = { CLEAR: "Go", CONDITIONAL: "Go with conditions", NOT_RECOMMENDED: "No-go" };

function Shared() {
  const { token } = useParams<{ token: string }>();
  const { t, tf, tx, has, lang } = useT();
  const [d, setD] = useState<any>(null);
  const [err, setErr] = useState(false);
  useEffect(() => {
    fetch(`/api/shared/${token}`).then(async (r) => (r.ok ? setD(await r.json()) : setErr(true)));
  }, [token]);
  if (err) return <p className="p-10 text-center text-slate-600">{t("This link has expired or was revoked.")}</p>;
  if (!d) return <Spinner />;
  const s = d.snapshot, p = s.property, a = s.assessment;
  return (
    <div className="mx-auto max-w-4xl space-y-6 px-4 py-8">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Logo />
        <div className="flex items-center gap-2">
          <LanguageSelect />
          <a className="btn-primary" href={`/api/shared/${token}/pdf?lang=${lang}`}><Download className="h-4 w-4" /> {t("Download PDF")}</a>
        </div>
      </div>
      {p.is_mock && <MockBanner />}
      <div className="card p-6">
        <p className="text-xs text-slate-500">{t("Verification report")} · {fmtDate(s.generated_at)}</p>
        <h1 className="mt-1 text-xl font-semibold">{loc(p.address)}</h1>
        <div className="mt-3 flex items-center gap-3"><GradeBadge grade={a.grade} score={a.score} /><span className="text-sm font-medium">{t(VERDICT_LABEL[a.verdict] || a.verdict)}</span></div>
        <p className="mt-3 text-sm text-slate-700">{localSummary(a, tx, tf, has)}</p>
      </div>
      <div className="card p-6">
        <h2 className="font-semibold">{t("Risk factors ({n})", { n: a.factors.length })}</h2>
        <ul className="mt-2 space-y-1 text-sm">
          {a.factors.map((f: any, i: number) => (
            <li key={i}><b className="text-xs uppercase">{tx(`severity.${f.severity}`, undefined, f.severity)}</b> {tf(f.code, f.title)}: {factorDetail(tx, f.code, f.params, f.detail)}</li>
          ))}
        </ul>
      </div>
      <div className="card overflow-x-auto p-6">
        <h2 className="font-semibold">{t("Title chain")}</h2>
        <table className="mt-2 w-full">
          <thead className="bg-slate-50"><tr><th className="th">{t("Date")}</th><th className="th">{t("Type")}</th><th className="th">{t("From → To")}</th><th className="th">{t("Deed")}</th><th className="th">{t("Consideration")}</th></tr></thead>
          <tbody className="divide-y divide-slate-100">{s.transfers.map((x: any) => <tr key={x.seq}><td className="td">{x.transfer_date}</td><td className="td">{x.transfer_type}</td><td className="td">{x.from_party} → {x.to_party}</td><td className="td">{x.deed_no}</td><td className="td">{inr(x.consideration_inr)}</td></tr>)}</tbody>
        </table>
      </div>
      <p className="text-center text-xs text-slate-500">{t("Information only. Not a legal opinion or certified copy.")}</p>
    </div>
  );
}

export default function Page() {
  return <Suspense fallback={<Spinner />}><Shared /></Suspense>;
}
