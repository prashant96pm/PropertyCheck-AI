"use client";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { MapPin, Search as SearchIcon } from "lucide-react";
import { api, sqmToSqft } from "@/lib/api";
import type { Property } from "@/lib/types";
import { Empty, ErrorNote, GradeBadge, MockBadge, PageHeader, Spinner } from "@/components/ui";
import QuickLookup from "@/components/QuickLookup";
import PropertyMap from "@/components/MapLazy";
import { loc, useT } from "@/lib/i18n";

export default function SearchPage() {
  const params = useSearchParams();
  const router = useRouter();
  const [f, setF] = useState({ q: params.get("q") || "", state: "", district: "", owner: "", survey_no: "" });
  const [states, setStates] = useState<{ state_code: string; state: string }[]>([]);
  const [res, setRes] = useState<{ total: number; items: Property[] } | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [radius, setRadius] = useState<{ lat: number; lng: number } | null>(null);
  const { t } = useT();

  const run = useCallback(async (filters = f, near = radius) => {
    setLoading(true);
    setError(null);
    const qs = new URLSearchParams(Object.entries(filters).filter(([, v]) => v) as [string, string][]);
    if (near) {
      qs.set("lat", String(near.lat));
      qs.set("lng", String(near.lng));
      qs.set("radius_m", "20000");
    }
    qs.set("limit", "50");
    try {
      setRes(await api(`/properties/search?${qs}`));
    } catch (e: any) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  }, [f, radius]);

  useEffect(() => {
    api("/meta/coverage").then((c) => setStates(c.states));
    const q = params.get("q") || "";
    const next = { ...f, q };
    setF(next);
    run(next, null);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [params]);

  function nearMe() {
    navigator.geolocation?.getCurrentPosition(
      (pos) => {
        const near = { lat: pos.coords.latitude, lng: pos.coords.longitude };
        setRadius(near);
        run(f, near);
      },
      () => setError(t("Location permission denied")),
    );
  }

  return (
    <>
      <PageHeader title="Property search" subtitle="Search indexed parcels across India, or retrieve a new parcel by its survey details." />
      <div className="card mb-6 p-5">
        <h2 className="mb-3 text-sm font-semibold text-slate-700">{t("Retrieve records for a parcel")}</h2>
        <QuickLookup compact />
      </div>
      <form className="card mb-4 grid gap-3 p-4 sm:grid-cols-6" onSubmit={(e) => { e.preventDefault(); setRadius(null); run(f, null); router.replace(f.q ? `/search?q=${encodeURIComponent(f.q)}` : "/search"); }}>
        <input className="input sm:col-span-2" placeholder={t("Address, village, owner, survey no…")} aria-label={t("Search text")} value={f.q} onChange={(e) => setF({ ...f, q: e.target.value })} />
        <select className="input" aria-label={t("State")} value={f.state} onChange={(e) => setF({ ...f, state: e.target.value })}>
          <option value="">{t("All states")}</option>
          {states.map((s) => <option key={s.state_code} value={s.state_code}>{loc(s.state)}</option>)}
        </select>
        <input className="input" placeholder={t("Owner name (fuzzy)")} aria-label={t("Owner name")} value={f.owner} onChange={(e) => setF({ ...f, owner: e.target.value })} />
        <input className="input" placeholder={t("Survey no.")} aria-label={t("Survey no.")} value={f.survey_no} onChange={(e) => setF({ ...f, survey_no: e.target.value })} />
        <div className="flex gap-2">
          <button className="btn-primary flex-1"><SearchIcon className="h-4 w-4" /> {t("Search")}</button>
          <button type="button" className="btn-secondary px-3" title={t("Parcels within 20 km of you")} aria-label={t("Parcels within 20 km of you")} onClick={nearMe}><MapPin className="h-4 w-4" /></button>
        </div>
      </form>
      <ErrorNote error={error} />
      {loading && <Spinner />}
      {res && !loading && (
        <div className="grid gap-6 xl:grid-cols-[1.3fr_1fr]">
          <div className="card overflow-x-auto">
            <div className="border-b border-slate-100 px-4 py-2 text-xs text-slate-500">{radius ? t("{n} results within 20 km", { n: res.total }) : t("{n} results", { n: res.total })}</div>
            {res.items.length === 0 ? <div className="p-4"><Empty title="No indexed parcels match">{t("Retrieve the parcel above using its survey details.")}</Empty></div> : (
              <table className="w-full">
                <thead className="bg-slate-50"><tr><th className="th">{t("Parcel")}</th><th className="th">{t("Owner of record")}</th><th className="th">{t("Area")}</th><th className="th">{t("Risk")}</th></tr></thead>
                <tbody className="divide-y divide-slate-100">
                  {res.items.map((p) => (
                    <tr key={p.id} className="cursor-pointer hover:bg-slate-50" onClick={() => router.push(`/properties/${p.id}`)}>
                      <td className="td">
                        <Link href={`/properties/${p.id}`} className="font-medium text-slate-900">{t("Sy. No. {n}", { n: p.survey_no })}, {loc(p.village)}</Link>
                        <div className="text-xs text-slate-500">{loc(p.district)}, {loc(p.state)}</div>
                        {p.is_mock && <MockBadge className="mt-1" />}
                      </td>
                      <td className="td">{loc(p.current_owner)}</td>
                      <td className="td whitespace-nowrap">{t("{n} sq.ft", { n: sqmToSqft(p.area_sqm) })}</td>
                      <td className="td"><GradeBadge grade={p.risk?.grade} score={p.risk?.score} /></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>
          <div className="xl:sticky xl:top-20 xl:self-start"><p className="mb-2 flex items-center gap-1 text-xs text-slate-500"><MapPin className="h-3.5 w-3.5" /> {t("Click the map to drop a pin and see parcels within 20 km.")}</p>
            <PropertyMap properties={res.items} height={520} onSelect={(id) => router.push(`/properties/${id}`)} pin={radius}
              onPin={(near) => { setRadius(near); run(f, near); }} /></div>
        </div>
      )}
    </>
  );
}
