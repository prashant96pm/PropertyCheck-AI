"use client";
import { useCallback, useEffect, useState } from "react";
import { api, fmtDate } from "@/lib/api";
import { useAuth } from "@/components/auth";
import { Bars, GradeBars, PageHeader, Spinner, Stat } from "@/components/ui";

export default function AdminPage() {
  const { user } = useAuth();
  const [tab, setTab] = useState("overview");
  const [s, setS] = useState<any>(null);
  const [users, setUsers] = useState<any[]>([]);
  const [orgs, setOrgs] = useState<any[]>([]);
  const [audit, setAudit] = useState<any[]>([]);
  const [q, setQ] = useState("");
  const load = useCallback(() => {
    api("/admin/stats").then(setS);
    api(`/admin/users${q ? `?q=${encodeURIComponent(q)}` : ""}`).then(setUsers);
    api("/admin/organizations").then(setOrgs);
    api("/admin/audit?limit=200").then(setAudit);
  }, [q]);
  useEffect(() => {
    if (user?.role === "admin") load();
  }, [load, user]);
  if (user?.role !== "admin") return <p className="text-sm text-slate-500">Admins only.</p>;
  if (!s) return <Spinner />;

  return (
    <>
      <PageHeader title="Administration" subtitle={`AI backend: ${s.ai_backend}`} />
      <div className="mb-5 flex gap-2">{["overview", "users", "organisations", "audit", "connectors"].map((t) => <button key={t} className={tab === t ? "btn-primary" : "btn-secondary"} onClick={() => setTab(t)}>{t}</button>)}</div>
      {tab === "overview" && (
        <>
          <div className="grid gap-4 sm:grid-cols-4 lg:grid-cols-8">
            {["users", "organizations", "properties", "assessments", "reports", "documents", "conversations", "api_calls"].map((k) => <Stat key={k} label={k.replace("_", " ")} value={s[k]} />)}
          </div>
          <div className="mt-6 grid gap-6 lg:grid-cols-3">
            <div className="card p-5"><h3 className="mb-3 text-sm font-semibold">Assessments by grade</h3><GradeBars counts={s.grades} /></div>
            <div className="card p-5"><h3 className="mb-3 text-sm font-semibold">Properties by state</h3><Bars data={s.properties_by_state.slice(0, 12).map((x: any) => ({ label: x.state, value: x.count }))} /></div>
            <div className="card p-5"><h3 className="mb-3 text-sm font-semibold">Activity (14 days)</h3><Bars data={s.activity_daily.map((x: any) => ({ label: x.date, value: x.count }))} /></div>
          </div>
        </>
      )}
      {tab === "users" && (
        <div className="card overflow-x-auto">
          <div className="p-3"><input className="input max-w-sm" placeholder="Search name or email" value={q} onChange={(e) => setQ(e.target.value)} /></div>
          <table className="w-full"><thead className="bg-slate-50"><tr><th className="th">User</th><th className="th">Role</th><th className="th">Active</th><th className="th">Last login</th></tr></thead>
            <tbody className="divide-y divide-slate-100">{users.map((u) => (
              <tr key={u.id}><td className="td">{u.name}<div className="text-xs text-slate-500">{u.email}</div></td>
                <td className="td"><select className="input w-auto py-1 text-xs" value={u.role} onChange={async (e) => { await api(`/admin/users/${u.id}`, { method: "PATCH", body: { role: e.target.value } }); load(); }}>
                  {["user", "analyst", "org_admin", "admin"].map((r) => <option key={r}>{r}</option>)}</select></td>
                <td className="td"><input type="checkbox" checked={u.is_active} onChange={async (e) => { await api(`/admin/users/${u.id}`, { method: "PATCH", body: { is_active: e.target.checked } }).catch(() => {}); load(); }} /></td>
                <td className="td text-xs">{fmtDate(u.last_login_at)}</td></tr>
            ))}</tbody></table>
        </div>
      )}
      {tab === "organisations" && (
        <div className="card overflow-x-auto">
          <table className="w-full"><thead className="bg-slate-50"><tr><th className="th">Organisation</th><th className="th">Type</th><th className="th">Members</th><th className="th">Plan</th><th className="th">Monthly quota</th></tr></thead>
            <tbody className="divide-y divide-slate-100">{orgs.map((o) => (
              <tr key={o.id}><td className="td">{o.name}</td><td className="td">{o.org_type}</td><td className="td">{o.members}</td>
                <td className="td"><select className="input w-auto py-1 text-xs" value={o.plan} onChange={async (e) => { await api(`/admin/organizations/${o.id}`, { method: "PATCH", body: { plan: e.target.value } }); load(); }}>
                  {["free", "trial", "business", "enterprise", "government"].map((p) => <option key={p}>{p}</option>)}</select></td>
                <td className="td">{o.monthly_quota.toLocaleString("en-IN")}</td></tr>
            ))}</tbody></table>
        </div>
      )}
      {tab === "audit" && (
        <div className="card overflow-x-auto">
          <table className="w-full"><thead className="bg-slate-50"><tr><th className="th">Time</th><th className="th">Action</th><th className="th">Actor</th><th className="th">Target</th><th className="th">Details</th></tr></thead>
            <tbody className="divide-y divide-slate-100">{audit.map((a) => (
              <tr key={a.id}><td className="td text-xs">{new Date(a.created_at).toLocaleString("en-IN")}</td><td className="td font-mono text-xs">{a.action}</td><td className="td text-xs">{a.actor_id}</td><td className="td text-xs">{a.target}</td><td className="td text-xs">{JSON.stringify(a.meta)}</td></tr>
            ))}</tbody></table>
        </div>
      )}
      {tab === "connectors" && (
        <div className="grid gap-4 md:grid-cols-2">
          {s.connectors.map((c: any) => (
            <div key={c.id} className="card p-5 text-sm">
              <p className="font-semibold">{c.name}</p>
              <p className="mt-1 text-slate-600">{c.configured ? "Configured" : "Not configured"}{c.is_mock ? " · serves synthetic sample data" : ""}</p>
              {c.note && <p className="mt-1 text-xs text-slate-500">{c.note}</p>}
              {c.missing_settings?.length > 0 && <p className="mt-1 text-xs text-orange-700">Missing: {c.missing_settings.join(", ")}</p>}
              {c.datasets && <p className="mt-1 text-xs text-slate-500">Covers: {c.datasets.join(", ")}</p>}
              {c.states && <p className="mt-1 text-xs text-slate-500">States: {c.states.join(", ") || "none"}</p>}
            </div>
          ))}
          <div className="card p-5 text-sm text-slate-600 md:col-span-2">
            To go live for a state, configure Surepass (SUREPASS_API_TOKEN, SUREPASS_LAND_RECORD_PATH, SUREPASS_LAND_STATES, optionally SUREPASS_ECOURTS_PATH) or a partner API (PARTNER_API_BASE_URL, PARTNER_API_KEY, PARTNER_API_STATES). Set SAMPLE_DATA_ENABLED=false to stop serving sample data. See docs/07-integrations.md.
          </div>
        </div>
      )}
    </>
  );
}
