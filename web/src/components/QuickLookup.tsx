"use client";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { Loader2 } from "lucide-react";
import { api } from "@/lib/api";
import { ErrorNote } from "./ui";
import { loc, useT } from "@/lib/i18n";

type Cov = { state_code: string; state: string; districts: string[]; ror_name: string; live: boolean; available: boolean };

export default function QuickLookup({ compact = false }: { compact?: boolean }) {
  const router = useRouter();
  const [cov, setCov] = useState<Cov[]>([]);
  const [f, setF] = useState({ state: "KA", district: "", village: "", survey_no: "", taluk: "" });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const { t } = useT();
  useEffect(() => {
    api("/meta/coverage").then((c) => {
      setCov(c.states);
      const ka = c.states.find((s: Cov) => s.state_code === "KA");
      setF((x) => ({ ...x, district: ka?.districts[0] || "" }));
    });
  }, []);
  const st = cov.find((s) => s.state_code === f.state);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const r = await api("/properties/retrieve", { method: "POST", body: { ...f, taluk: f.taluk || null } });
      await api(`/properties/${r.property.id}/assess`, { method: "POST" });
      router.push(`/properties/${r.property.id}`);
    } catch (err: any) {
      setError(err.message);
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} className={compact ? "grid gap-3 sm:grid-cols-5 items-end" : "grid gap-3 sm:grid-cols-2"}>
      <div>
        <label className="label" htmlFor="ql-1">{t("State")}</label>
        <select id="ql-1" className="input" value={f.state} onChange={(e) => setF({ ...f, state: e.target.value, district: cov.find((s) => s.state_code === e.target.value)?.districts[0] || "" })}>
          {cov.map((s) => <option key={s.state_code} value={s.state_code}>{loc(s.state)}</option>)}
        </select>
      </div>
      <div>
        <label className="label" htmlFor="ql-2">{t("District")}</label>
        <select id="ql-2" className="input" value={f.district} onChange={(e) => setF({ ...f, district: e.target.value })}>
          {st?.districts.map((d) => <option key={d}>{d}</option>)}
        </select>
      </div>
      <div><label className="label" htmlFor="ql-3">{t("Village / locality")}</label><input id="ql-3" className="input" required minLength={2} value={f.village} onChange={(e) => setF({ ...f, village: e.target.value })} placeholder={t("e.g. {name}", { name: loc("Hebbal") })} /></div>
      <div><label className="label" htmlFor="ql-4">{t("Survey / gut / khasra no.")}</label><input id="ql-4" className="input" required value={f.survey_no} onChange={(e) => setF({ ...f, survey_no: e.target.value })} placeholder={t("e.g. {name}", { name: "42/1" })} /></div>
      <div className={compact ? "" : "sm:col-span-2"}>
        <button className="btn-primary w-full" disabled={busy || !f.district || (st && !st.available)}>{busy ? <><Loader2 className="h-4 w-4 animate-spin" /> {t("Retrieving records…")}</> : t("Retrieve EC, {ror} & more", { ror: st?.ror_name ? loc(st.ror_name) : "RoR" })}</button>
      </div>
      {st && !st.available && <p className={`text-xs text-red-700 ${compact ? "sm:col-span-5" : "sm:col-span-2"}`}>{t("No live land-record source is connected for {state} yet.", { state: loc(st.state) })}</p>}
      {st && st.available && !st.live && <p className={`text-xs text-orange-700 ${compact ? "sm:col-span-5" : "sm:col-span-2"}`}>{t("No live source is configured for {state}, so results will be labelled sample data.", { state: loc(st.state) })}</p>}
      <div className={compact ? "sm:col-span-5" : "sm:col-span-2"}><ErrorNote error={error} /></div>
    </form>
  );
}
