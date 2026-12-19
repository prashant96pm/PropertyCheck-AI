"use client";
import { useState } from "react";
import { Check, ListOrdered, Loader2, MapPinned, Search } from "lucide-react";
import { api } from "@/lib/api";
import { useT } from "@/lib/i18n";
import { ErrorNote, MockBadge } from "./ui";

export type Place = { address_id: number; display: string; village: string; taluk: string | null; district: string | null; is_sample: boolean };
type Found = { match: string | null; places: Place[]; message: string | null; survey_list: boolean; is_mock: boolean };
type Option = { value: string; label: string };

/** Looks a village up in the state's official list (a free Landeed lookup) so the search uses the real name. */
export default function PlaceFinder({ state, district, initial, onPlace, onSurvey }: {
  state: string; district: string; initial: string; onPlace: (p: Place) => void; onSurvey: (n: string) => void;
}) {
  const { t } = useT();
  const [q, setQ] = useState(initial);
  const [found, setFound] = useState<Found | null>(null);
  const [chosen, setChosen] = useState<Place | null>(null);
  const [surveys, setSurveys] = useState<Option[] | null>(null);
  const [busy, setBusy] = useState<"find" | "surveys" | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function find() {
    if (q.trim().length < 2) return;
    setBusy("find");
    setError(null);
    setSurveys(null);
    try {
      const query = [q.trim(), district].filter(Boolean).join(", ");
      const r = await api<Found>(`/places/search?state=${state}&q=${encodeURIComponent(query)}`);
      setFound(r);
      if (r.places.length === 1) choose(r.places[0]);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(null);
    }
  }

  function choose(p: Place) {
    setChosen(p);
    setSurveys(null);
    onPlace(p);
  }

  async function loadSurveys() {
    if (!chosen) return;
    setBusy("surveys");
    setError(null);
    try {
      const r = await api<{ options: Option[] }>(`/places/survey-numbers?state=${state}&address_id=${chosen.address_id}`);
      setSurveys(r.options);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(null);
    }
  }

  return (
    <div className="rounded-xl border border-brand-100 bg-brand-50/40 p-4 sm:col-span-2">
      <label className="label flex items-center gap-1.5" htmlFor="pf-q"><MapPinned className="h-4 w-4 text-brand-700" /> {t("Find the village in the official list")}</label>
      <div className="flex gap-2">
        <input id="pf-q" className="input" value={q} onChange={(e) => setQ(e.target.value)} placeholder={t("Village name")}
          onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); find(); } }} />
        <button type="button" className="btn-secondary shrink-0" onClick={find} disabled={busy !== null || q.trim().length < 2}>
          {busy === "find" ? <Loader2 className="h-4 w-4 animate-spin" /> : <Search className="h-4 w-4" />} {t("Search")}
        </button>
      </div>
      <p className="mt-1.5 text-xs text-slate-500">{t("Free lookup in the state's official village list. It doesn't order any document.")}</p>
      <ErrorNote error={error} />

      {found && found.places.length === 0 && (
        <p className="mt-2 text-sm text-slate-600">{t("No matching village. Check the spelling or try a nearby place.")}</p>
      )}
      {found && found.places.length > 1 && (
        <div className="mt-3 flex flex-wrap gap-2">
          {found.places.map((p) => (
            <button type="button" key={p.address_id} onClick={() => choose(p)}
              className={`rounded-lg border px-3 py-1.5 text-left text-sm ${chosen?.address_id === p.address_id ? "border-brand-500 bg-white" : "border-slate-200 bg-white hover:border-brand-400"}`}>
              {p.display}
            </button>
          ))}
        </div>
      )}
      {chosen && (
        <div className="mt-3 space-y-2">
          <p className="flex flex-wrap items-center gap-2 text-sm text-brand-800">
            <Check className="h-4 w-4" /> {t("Selected: {place}", { place: chosen.display.replace(/\s*\(sample\)$/, "") })}
            {found?.is_mock && <MockBadge />}
          </p>
          {found?.survey_list && (
            surveys === null ? (
              <button type="button" className="btn-ghost -ml-3 text-sm" onClick={loadSurveys} disabled={busy !== null}>
                {busy === "surveys" ? <Loader2 className="h-4 w-4 animate-spin" /> : <ListOrdered className="h-4 w-4" />} {t("Show survey numbers")}
              </button>
            ) : (
              <div>
                <p className="text-xs font-medium text-slate-600">{t("Pick a survey number")}</p>
                <div className="mt-1 flex max-h-40 flex-wrap gap-1.5 overflow-y-auto">
                  {surveys.map((o) => (
                    <button type="button" key={o.value} className="rounded-md border border-slate-200 bg-white px-2 py-1 text-xs hover:border-brand-400" onClick={() => onSurvey(o.label || o.value)}>
                      {o.label || o.value}
                    </button>
                  ))}
                </div>
              </div>
            )
          )}
        </div>
      )}
    </div>
  );
}
