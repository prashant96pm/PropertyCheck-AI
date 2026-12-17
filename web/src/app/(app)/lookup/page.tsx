"use client";
import Link from "next/link";
import { useRef, useState } from "react";
import { Camera, Loader2, MapPin } from "lucide-react";
import { api } from "@/lib/api";
import { loc, useT } from "@/lib/i18n";
import LookupWizard from "@/components/LookupWizard";
import { ErrorNote, MockBadge, PageHeader } from "@/components/ui";

export default function LookupPage() {
  const { t } = useT();
  const fileRef = useRef<HTMLInputElement>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [found, setFound] = useState<any>(null);

  async function identify(file: File) {
    setBusy(true);
    setError(null);
    setFound(null);
    try {
      const fd = new FormData();
      fd.append("file", file);
      setFound(await api("/documents/identify", { method: "POST", form: fd }));
    } catch (e: any) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <PageHeader title={t("Get land records")} subtitle={t("Choose the document you need, then tell us where the land is.")} />
      <div className="grid gap-6 lg:grid-cols-[1fr_20rem]">
        <LookupWizard initial={found?.fields ? { survey_no: found.fields.survey_no, village: found.fields.village } : undefined} />
        <div className="space-y-4">
          <div className="card p-5">
            <h3 className="flex items-center gap-2 font-semibold"><Camera className="h-4 w-4 text-brand-700" /> {t("Have an old document?")}</h3>
            <p className="mt-1 text-sm text-slate-600">{t("Upload a photo or scan of an old deed, RTC or tax receipt. We read it and find the matching land.")}</p>
            <input ref={fileRef} type="file" accept="image/*,application/pdf" capture="environment" className="hidden"
              onChange={(e) => e.target.files?.[0] && identify(e.target.files[0])} />
            <button className="btn-secondary mt-3 w-full" disabled={busy} onClick={() => fileRef.current?.click()}>
              {busy ? <><Loader2 className="h-4 w-4 animate-spin" /> {t("Reading document…")}</> : <><Camera className="h-4 w-4" /> {t("Upload photo")}</>}
            </button>
            <ErrorNote error={error} />
            {found && (
              <div className="mt-3 space-y-2 text-sm">
                {!found.readable ? <p className="text-red-700">{t("We couldn't read text in this file. Try a clearer photo.")}</p> : (
                  <>
                    <p className="text-xs text-slate-500">{t("Found in document")}: {[found.fields.survey_no && t("Sy. No. {n}", { n: found.fields.survey_no }), loc(found.fields.village), loc(found.fields.owner || found.fields.purchaser)].filter(Boolean).join(" · ") || "-"}</p>
                    {found.matches.length > 0 ? found.matches.map((p: any) => (
                      <Link key={p.id} href={`/properties/${p.id}`} className="block rounded-lg border border-slate-200 p-3 hover:border-brand-400">
                        <span className="font-medium">{t("Sy. No. {n}", { n: p.survey_no })}, {loc(p.village)}</span>
                        <span className="block text-xs text-slate-500">{loc(p.district)}, {loc(p.state)} · {loc(p.current_owner)}</span>
                        {p.is_mock && <MockBadge className="mt-1" />}
                      </Link>
                    )) : <p className="text-slate-600">{t("No saved property matches yet. We've filled in what we found; pick the document and state to fetch it.")}</p>}
                  </>
                )}
              </div>
            )}
          </div>
          <Link href="/search?pin=1" className="card flex items-start gap-3 p-5 hover:border-brand-300">
            <MapPin className="mt-0.5 h-4 w-4 shrink-0 text-brand-700" />
            <span><span className="block font-semibold">{t("Search on the map")}</span><span className="text-sm text-slate-600">{t("Drop a pin to see checked parcels around it.")}</span></span>
          </Link>
        </div>
      </div>
    </>
  );
}
