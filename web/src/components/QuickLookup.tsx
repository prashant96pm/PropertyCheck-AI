"use client";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { Loader2 } from "lucide-react";
import { api } from "@/lib/api";
import { ErrorNote } from "./ui";

type Cov = { state_code: string; state: string; districts: string[]; ror_name: string; live: boolean; available: boolean };

export default function QuickLookup({ compact = false }: { compact?: boolean }) {
  const router = useRouter();
  const [cov, setCov] = useState<Cov[]>([]);
  const [f, setF] = useState({ state: "KA", district: "", village: "", survey_no: "", taluk: "" });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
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
        <label className="label">State</label>
        <select className="input" value={f.state} onChange={(e) => setF({ ...f, state: e.target.value, district: cov.find((s) => s.state_code === e.target.value)?.districts[0] || "" })}>
          {cov.map((s) => <option key={s.state_code} value={s.state_code}>{s.state}</option>)}
        </select>
      </div>
      <div>
        <label className="label">District</label>
        <select className="input" value={f.district} onChange={(e) => setF({ ...f, district: e.target.value })}>
          {st?.districts.map((d) => <option key={d}>{d}</option>)}
        </select>
      </div>
      <div><label className="label">Village / locality</label><input className="input" required minLength={2} value={f.village} onChange={(e) => setF({ ...f, village: e.target.value })} placeholder="e.g. Hebbal" /></div>
      <div><label className="label">Survey / gut / khasra no.</label><input className="input" required value={f.survey_no} onChange={(e) => setF({ ...f, survey_no: e.target.value })} placeholder="e.g. 42/1" /></div>
      <div className={compact ? "" : "sm:col-span-2"}>
        <button className="btn-primary w-full" disabled={busy || !f.district || (st && !st.available)}>{busy ? <><Loader2 className="h-4 w-4 animate-spin" /> Retrieving records…</> : `Retrieve EC, ${st?.ror_name || "RoR"} & more`}</button>
      </div>
      {st && !st.available && <p className={`text-xs text-red-700 ${compact ? "sm:col-span-5" : "sm:col-span-2"}`}>No live land-record source is connected for {st.state} yet.</p>}
      {st && st.available && !st.live && <p className={`text-xs text-orange-700 ${compact ? "sm:col-span-5" : "sm:col-span-2"}`}>No live source is configured for {st.state}, so results will be labelled sample data.</p>}
      <div className={compact ? "sm:col-span-5" : "sm:col-span-2"}><ErrorNote error={error} /></div>
    </form>
  );
}
