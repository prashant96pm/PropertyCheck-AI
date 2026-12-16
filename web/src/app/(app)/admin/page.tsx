"use client";
import { useCallback, useEffect, useState } from "react";
import { api, fmtDate } from "@/lib/api";
import { useAuth } from "@/components/auth";
import { Download } from "lucide-react";
import { Bars, GradeBars, PageHeader, Spinner, Stat } from "@/components/ui";
import Columns from "@/components/Columns";
import { LANGUAGES } from "@/lib/i18n";

const METRICS: [string, string][] = [["lookups", "Record lookups"], ["assessments", "Risk assessments"], ["reports", "Reports"], ["documents", "Documents read"],
  ["questions", "Questions to BhuVani"], ["api_calls", "API calls"], ["signups", "Sign-ups"]];
const langName = (c: string) => LANGUAGES.find((l) => l.code === c)?.label || c;

export default function AdminPage() {
  const { user } = useAuth();
  const [tab, setTab] = useState("usage");
  const [days, setDays] = useState(30);
  const [metric, setMetric] = useState("lookups");
  const [usage, setUsage] = useState<any>(null);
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
    if (user?.role === "admin") api(`/admin/usage?days=${days}`).then(setUsage);
  }, [days, user]);
  useEffect(() => {
    if (user?.role === "admin") load();
  }, [load, user]);
  if (user?.role !== "admin") return <p className="text-sm text-slate-500">Admins only.</p>;
  if (!s) return <Spinner />;

  return (
    <>
      <PageHeader title="Administration" subtitle={`AI backend: ${s.ai_backend}`} />
      <div role="tablist" aria-label="Admin sections" className="mb-5 flex flex-wrap gap-2">{["usage", "overview", "users", "organisations", "audit", "connectors"].map((t) => (
        <button key={t} role="tab" aria-selected={tab === t} className={tab === t ? "btn-primary capitalize" : "btn-secondary capitalize"} onClick={() => setTab(t)}>{t}</button>))}</div>
      {tab === "usage" && (!usage ? <Spinner /> : (
        <div className="space-y-6">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <p className="text-sm text-slate-600">Activity in the last {usage.days} days. Dates are in UTC.</p>
            <div className="flex items-center gap-2">
              <label htmlFor="usage-days" className="text-xs text-slate-600">Window</label>
              <select id="usage-days" className="input w-auto py-1.5 text-sm" value={days} onChange={(e) => setDays(Number(e.target.value))}>
                {[7, 30, 90].map((d) => <option key={d} value={d}>{d} days</option>)}
              </select>
              <a className="btn-secondary" href={`/api/admin/users.csv?days=${days}`}><Download className="h-4 w-4" /> Users CSV</a>
            </div>
          </div>
          <div className="grid gap-4 sm:grid-cols-4">
            <Stat label="Active today" value={usage.active_users.day} hint="signed in within 24 hours" />
            <Stat label="Active this week" value={usage.active_users.week} hint="signed in within 7 days" />
            <Stat label="Active this month" value={usage.active_users.month} hint="signed in within 30 days" />
            <Stat label="All users" value={usage.active_users.total} hint={`${usage.sign_in.google_only} use Google sign-in only`} />
          </div>
          <div className="grid gap-4 sm:grid-cols-4 lg:grid-cols-7">
            {METRICS.map(([k, l]) => <Stat key={k} label={l} value={usage.totals[k].toLocaleString("en-IN")} />)}
          </div>
          <div className="card p-5">
            <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
              <h3 className="text-sm font-semibold">Daily trend</h3>
              <select aria-label="Metric" className="input w-auto py-1.5 text-sm" value={metric} onChange={(e) => setMetric(e.target.value)}>
                {METRICS.map(([k, l]) => <option key={k} value={k}>{l}</option>)}
              </select>
            </div>
            <Columns label={METRICS.find(([k]) => k === metric)![1]} data={usage.daily.map((d: any) => ({ date: d.date, value: d[metric] }))} />
          </div>
          <div className="grid gap-6 lg:grid-cols-[1.6fr_1fr]">
            <div className="card overflow-x-auto">
              <h3 className="border-b border-slate-100 px-5 py-3 text-sm font-semibold">Most active users</h3>
              {usage.top_users.length === 0 ? <p className="p-5 text-sm text-slate-500">No activity in this window.</p> : (
                <table className="w-full"><thead className="bg-slate-50"><tr><th className="th">User</th><th className="th text-right">Lookups</th><th className="th text-right">Reports</th><th className="th text-right">Documents</th><th className="th text-right">Questions</th><th className="th text-right">Owner checks</th></tr></thead>
                  <tbody className="divide-y divide-slate-100">{usage.top_users.map((u: any) => (
                    <tr key={u.id}><td className="td">{u.name}<div className="text-xs text-slate-500">{u.email}</div></td>
                      {["lookups", "reports", "documents", "questions", "owner_checks"].map((k) => <td key={k} className="td text-right tabular-nums">{u[k]}</td>)}</tr>
                  ))}</tbody></table>
              )}
            </div>
            <div className="card p-5">
              <h3 className="mb-3 text-sm font-semibold">Users by language</h3>
              <Bars data={Object.entries(usage.languages).sort((a: any, b: any) => b[1] - a[1]).map(([c, n]: any) => ({ label: langName(c), value: n }))} />
            </div>
          </div>
          <div className="card overflow-x-auto">
            <h3 className="border-b border-slate-100 px-5 py-3 text-sm font-semibold">Organisation quota this month</h3>
            <table className="w-full"><thead className="bg-slate-50"><tr><th className="th">Organisation</th><th className="th">Plan</th><th className="th text-right">Lookups</th><th className="th text-right">API calls</th><th className="th">Used of quota</th></tr></thead>
              <tbody className="divide-y divide-slate-100">{usage.organizations.map((o: any) => {
                const pct = o.pct ?? 0;
                const tone = pct >= 100 ? "bg-red-600" : pct >= 80 ? "bg-amber-500" : "bg-brand-700";
                return (
                  <tr key={o.id}><td className="td">{o.name}</td><td className="td text-xs capitalize">{o.plan}</td>
                    <td className="td text-right tabular-nums">{o.lookups.toLocaleString("en-IN")}</td><td className="td text-right tabular-nums">{o.api_calls.toLocaleString("en-IN")}</td>
                    <td className="td min-w-[14rem]">
                      <div className="flex items-center gap-2">
                        <div className="h-2 flex-1 rounded-full bg-slate-100"><div className={`h-2 rounded-full ${tone}`} style={{ width: `${Math.min(100, pct)}%` }} /></div>
                        <span className="w-40 text-xs tabular-nums text-slate-700">{o.used.toLocaleString("en-IN")} / {o.monthly_quota.toLocaleString("en-IN")} ({pct}%){pct >= 100 ? " · over" : pct >= 80 ? " · near limit" : ""}</span>
                      </div>
                    </td></tr>
                );
              })}</tbody></table>
            <p className="border-t border-slate-100 px-5 py-2 text-xs text-slate-500">Counts record lookups by members plus public API calls since the 1st of this month. Quotas are shown, not yet enforced.</p>
          </div>
        </div>
      ))}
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
          <div className="p-3"><input className="input max-w-sm" aria-label="Search name or email" placeholder="Search name or email" value={q} onChange={(e) => setQ(e.target.value)} /></div>
          <table className="w-full"><thead className="bg-slate-50"><tr><th className="th">User</th><th className="th">Organisation</th><th className="th">Language</th><th className="th">Role</th><th className="th">Active</th><th className="th text-right">Activity (30 days)</th><th className="th">Last login</th></tr></thead>
            <tbody className="divide-y divide-slate-100">{users.map((u) => (
              <tr key={u.id}><td className="td">{u.name}<div className="text-xs text-slate-500">{u.email}{u.google_only ? " · Google" : ""}</div></td>
                <td className="td text-xs">{u.org_name || "-"}</td><td className="td text-xs">{langName(u.preferred_language)}</td>
                <td className="td"><select aria-label={`Role for ${u.name}`} className="input w-auto py-1 text-xs" value={u.role} onChange={async (e) => { await api(`/admin/users/${u.id}`, { method: "PATCH", body: { role: e.target.value } }); load(); }}>
                  {["user", "analyst", "org_admin", "admin"].map((r) => <option key={r}>{r}</option>)}</select></td>
                <td className="td"><input type="checkbox" aria-label={`${u.name} is active`} checked={u.is_active} onChange={async (e) => { await api(`/admin/users/${u.id}`, { method: "PATCH", body: { is_active: e.target.checked } }).catch(() => {}); load(); }} /></td>
                <td className="td text-right text-xs tabular-nums" title="lookups / reports / documents / questions / owner checks">{Object.values(u.usage_30d || {}).reduce((a: number, b: any) => a + b, 0)}</td>
                <td className="td text-xs">{fmtDate(u.last_login_at)}</td></tr>
            ))}</tbody></table>
        </div>
      )}
      {tab === "organisations" && (
        <div className="card overflow-x-auto">
          <table className="w-full"><thead className="bg-slate-50"><tr><th className="th">Organisation</th><th className="th">Type</th><th className="th">Members</th><th className="th">Plan</th><th className="th">Monthly quota</th></tr></thead>
            <tbody className="divide-y divide-slate-100">{orgs.map((o) => (
              <tr key={o.id}><td className="td">{o.name}</td><td className="td">{o.org_type}</td><td className="td">{o.members}</td>
                <td className="td"><select aria-label={`Plan for ${o.name}`} className="input w-auto py-1 text-xs" value={o.plan} onChange={async (e) => { await api(`/admin/organizations/${o.id}`, { method: "PATCH", body: { plan: e.target.value } }); load(); }}>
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
