"use client";
import clsx from "clsx";
import { useRouter } from "next/navigation";
import { useEffect, useMemo, useState } from "react";
import { ArrowLeft, Check, FileCheck2, FileClock, FileSearch, FileText, Landmark, Loader2, Map, ScrollText, ShieldCheck } from "lucide-react";
import { api } from "@/lib/api";
import { loc, useT } from "@/lib/i18n";
import { ErrorNote } from "./ui";
import PlaceFinder from "./PlaceFinder";

type Cov = { state_code: string; state: string; districts: string[]; ror_name: string; urban_record: string; live: boolean; available: boolean };

/** Document types offered first, the way users think about it ("I need an EC"). `ror` takes the state's own name. */
const DOCS = [
  { key: "FULL", label: "Full 30-year title check", hint: "All documents, title chain, risk verdict", icon: ShieldCheck },
  { key: "EC", label: "Encumbrance Certificate (EC)", hint: "Registered sales, mortgages and charges", icon: Landmark },
  { key: "ROR", label: "Record of Rights", hint: "RTC / Pahani, 7/12, Patta, Khatauni, Jamabandi…", icon: ScrollText },
  { key: "KHATA", label: "Khata / property card", hint: "Municipal property record and tax", icon: FileText },
  { key: "SALE_DEED", label: "Sale deed", hint: "Certified copy of the latest registered deed", icon: FileCheck2 },
  { key: "MUTATION", label: "Mutation extract", hint: "Change of name in revenue records", icon: FileClock },
  { key: "SURVEY_SKETCH", label: "Survey sketch", hint: "Parcel boundaries and dimensions", icon: Map },
] as const;

const STEPS = ["Document", "State", "District", "Land details"] as const;

export default function LookupWizard({ initial }: { initial?: { survey_no?: string; village?: string } }) {
  const router = useRouter();
  const { t } = useT();
  const [cov, setCov] = useState<Cov[]>([]);
  const [step, setStep] = useState(0);
  const [doc, setDoc] = useState<string>("FULL");
  const [state, setState] = useState<string>("");
  const [district, setDistrict] = useState("");
  const [filter, setFilter] = useState("");
  const [f, setF] = useState({ taluk: "", village: initial?.village || "", survey_no: initial?.survey_no || "", khata_no: "" });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api("/meta/coverage").then((c) => setCov(c.states));
    const d = new URLSearchParams(window.location.search).get("doc");
    if (d && DOCS.some((x) => x.key === d)) {
      setDoc(d);
      setStep(1);
    }
  }, []);
  useEffect(() => {
    setF((x) => ({ ...x, village: initial?.village || x.village, survey_no: initial?.survey_no || x.survey_no }));
  }, [initial?.village, initial?.survey_no]);
  const st = cov.find((s) => s.state_code === state);
  const states = useMemo(() => cov.filter((s) => s.state.toLowerCase().includes(filter.toLowerCase()) || loc(s.state).includes(filter)), [cov, filter]);
  const docLabel = (key: string) => (key === "ROR" && st ? loc(st.ror_name) : key === "KHATA" && st ? loc(st.urban_record) : t(DOCS.find((d) => d.key === key)!.label));

  async function retrieve(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const r = await api("/properties/retrieve", { method: "POST", body: { state, district, village: f.village, survey_no: f.survey_no, taluk: f.taluk || null, khata_no: f.khata_no || null } });
      await api(`/properties/${r.property.id}/assess`, { method: "POST" });
      router.push(`/properties/${r.property.id}?doc=${doc}`);
    } catch (err: any) {
      setError(err.message);
      setBusy(false);
    }
  }

  return (
    <div className="card overflow-hidden">
      {/* Stepper */}
      <ol className="flex border-b border-slate-100 text-xs font-medium">
        {STEPS.map((s, i) => (
          <li key={s} className={clsx("flex flex-1 items-center gap-2 px-3 py-3 sm:px-4", i === step ? "text-brand-800" : i < step ? "text-slate-600" : "text-slate-500")}>
            <span className={clsx("grid h-6 w-6 shrink-0 place-items-center rounded-full text-[11px]", i < step ? "bg-brand-700 text-white" : i === step ? "bg-brand-100 text-brand-800 ring-1 ring-brand-300" : "bg-slate-100")}>
              {i < step ? <Check className="h-3.5 w-3.5" /> : i + 1}
            </span>
            <span className="hidden truncate sm:inline">{t(s)}</span>
          </li>
        ))}
      </ol>

      <div className="p-4 sm:p-6">
        {step > 0 && (
          <button className="btn-ghost -ml-3 mb-3 text-xs" onClick={() => setStep(step - 1)}><ArrowLeft className="h-3.5 w-3.5" /> {t("Back")}</button>
        )}
        {step > 0 && (
          <p className="mb-4 flex flex-wrap gap-2 text-xs">
            <span className="rounded-full bg-brand-50 px-2.5 py-1 font-medium text-brand-800">{docLabel(doc)}</span>
            {st && step > 1 && <span className="rounded-full bg-slate-100 px-2.5 py-1 text-slate-700">{loc(st.state)}</span>}
            {district && step > 2 && <span className="rounded-full bg-slate-100 px-2.5 py-1 text-slate-700">{district}</span>}
          </p>
        )}

        {step === 0 && (
          <>
            <h2 className="mb-4 text-lg font-semibold">{t("Which document do you need?")}</h2>
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
              {DOCS.map(({ key, label, hint, icon: Icon }) => (
                <button key={key} onClick={() => { setDoc(key); setStep(1); }}
                  className={clsx("flex items-start gap-3 rounded-xl border p-4 text-left transition hover:border-brand-400 hover:bg-brand-50/50",
                    key === "FULL" ? "border-brand-300 bg-brand-50/60 sm:col-span-2 lg:col-span-3" : "border-slate-200")}>
                  <Icon className="mt-0.5 h-5 w-5 shrink-0 text-brand-700" />
                  <span><span className="block text-sm font-semibold text-slate-900">{t(label)}</span><span className="text-xs text-slate-500">{t(hint)}</span></span>
                </button>
              ))}
            </div>
          </>
        )}

        {step === 1 && (
          <>
            <h2 className="mb-3 text-lg font-semibold">{t("Select state")}</h2>
            <input className="input mb-4" placeholder={t("Type to filter states…")} value={filter} onChange={(e) => setFilter(e.target.value)} />
            <div className="grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-4">
              {states.map((s) => (
                <button key={s.state_code} disabled={!s.available} onClick={() => { setState(s.state_code); setDistrict(""); setStep(2); }}
                  className="rounded-lg border border-slate-200 px-3 py-2.5 text-left text-sm hover:border-brand-400 hover:bg-brand-50/50 disabled:cursor-not-allowed disabled:opacity-50">
                  <span className="block font-medium">{loc(s.state)}</span>
                  <span className={clsx("text-[11px]", s.live ? "text-green-700" : s.available ? "text-orange-700" : "text-slate-500")}>
                    {s.live ? t("Live") : s.available ? t("SAMPLE DATA") : t("Not connected")}
                  </span>
                </button>
              ))}
            </div>
          </>
        )}

        {step === 2 && st && (
          <>
            <h2 className="mb-4 text-lg font-semibold">{t("Select district")}</h2>
            <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
              {st.districts.map((d) => (
                <button key={d} onClick={() => { setDistrict(d); setStep(3); }}
                  className="rounded-lg border border-slate-200 px-3 py-2.5 text-left text-sm font-medium hover:border-brand-400 hover:bg-brand-50/50">{d}</button>
              ))}
            </div>
          </>
        )}

        {step === 3 && st && (
          <form onSubmit={retrieve} className="grid gap-4 sm:grid-cols-2">
            <h2 className="text-lg font-semibold sm:col-span-2">{t("Enter land details")}</h2>
            <PlaceFinder key={state} state={state} district={district} initial={f.village}
              onPlace={(p) => {
                setF((x) => ({ ...x, village: p.village || x.village, taluk: p.taluk || x.taluk }));
                const d = p.district && st.districts.find((n) => n.toLowerCase() === p.district!.toLowerCase());
                if (d) setDistrict(d);
              }}
              onSurvey={(n) => setF((x) => ({ ...x, survey_no: n }))} />
            <div><label className="label" htmlFor="lw-1">{t("Taluk / hobli / mandal (optional)")}</label><input id="lw-1" className="input" value={f.taluk} onChange={(e) => setF({ ...f, taluk: e.target.value })} /></div>
            <div><label className="label" htmlFor="lw-2">{t("Village / locality")}</label><input id="lw-2" className="input" required minLength={2} value={f.village} onChange={(e) => setF({ ...f, village: e.target.value })} placeholder={t("e.g. {name}", { name: loc("Hebbal") })} /></div>
            <div><label className="label" htmlFor="lw-3">{t("Survey / gut / khasra no.")}</label><input id="lw-3" className="input" required value={f.survey_no} onChange={(e) => setF({ ...f, survey_no: e.target.value })} placeholder={t("e.g. {name}", { name: "42/1" })} /></div>
            <div><label className="label" htmlFor="lw-4">{t("Khata / patta no. (optional)")}</label><input id="lw-4" className="input" value={f.khata_no} onChange={(e) => setF({ ...f, khata_no: e.target.value })} /></div>
            <div className="sm:col-span-2">
              <button className="btn-primary w-full py-3" disabled={busy}>
                {busy ? <><Loader2 className="h-4 w-4 animate-spin" /> {t("Retrieving records…")}</> : <><FileSearch className="h-4 w-4" /> {t("Get {doc}", { doc: docLabel(doc) })}</>}
              </button>
              {!st.live && <p className="mt-2 text-xs text-orange-700">{t("No live source is configured for {state}, so results will be labelled sample data.", { state: loc(st.state) })}</p>}
            </div>
            <div className="sm:col-span-2"><ErrorNote error={error} /></div>
          </form>
        )}
      </div>
    </div>
  );
}
