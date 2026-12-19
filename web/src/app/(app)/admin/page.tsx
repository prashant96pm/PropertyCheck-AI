"use client";
import { useCallback, useEffect, useState } from "react";
import { api, fmtDate } from "@/lib/api";
import { useAuth } from "@/components/auth";
import { Download } from "lucide-react";
import { Bars, GradeBars, PageHeader, Spinner, Stat } from "@/components/ui";
import Columns from "@/components/Columns";
import { LANGUAGES, loc, msg, useT } from "@/lib/i18n";

const METRICS: [string, string][] = [["lookups", msg("Record lookups")], ["assessments", msg("Risk assessments")], ["reports", msg("Reports")], ["documents", msg("Documents read")],
  ["questions", msg("Questions to BhuVani")], ["api_calls", msg("API calls")], ["signups", msg("Sign-ups")]];
const langName = (c: string, t: (k: string) => string) => (c === "en" ? t("English") : LANGUAGES.find((l) => l.code === c)?.label || c);
const TABS: [string, string][] = [["usage", msg("Usage")], ["overview", msg("Overview")], ["users", msg("Users")], ["organisations", msg("Organisations")], ["audit", msg("Audit log")], ["connectors", msg("Connectors")], ["copies", msg("Official copies")]];
const TOTALS: [string, string][] = [["users", msg("Users")], ["organizations", msg("Organisations")], ["properties", msg("Properties")], ["assessments", msg("Risk assessments")], ["reports", msg("Reports")],
  ["documents", msg("Documents")], ["conversations", msg("AI conversations")], ["api_calls", msg("API calls")]];
const ROLES: [string, string][] = [["user", msg("User")], ["analyst", msg("Analyst")], ["org_admin", msg("Organisation admin")], ["admin", msg("Platform admin")]];
const AI_BACKEND: Record<string, string> = { disabled: msg("not configured") };
const PLANS: [string, string][] = [["free", msg("Free")], ["trial", msg("Trial")], ["business", msg("Business")], ["enterprise", msg("Enterprise")], ["government", msg("Government")]];
const ORG_TYPES: Record<string, string> = { bank: msg("Bank"), nbfc: msg("NBFC / HFC"), legal: msg("Law firm / advocate"), government: msg("Government department"), developer: msg("Real-estate developer"), enterprise: msg("Other enterprise") };
const label = (pairs: [string, string][], k: string) => pairs.find(([v]) => v === k)?.[1] ?? k;

export default function AdminPage() {
  const { t } = useT();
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
  const [aiCheck, setAiCheck] = useState<{ ok: boolean; model: string; reply_ms?: number; tool_ms?: number; error?: string } | "running" | null>(null);
  const testGemini = () => {
    setAiCheck("running");
    api("/admin/ai/check", { method: "POST" }).then(setAiCheck).catch((e) => setAiCheck({ ok: false, model: "", error: e.message }));
  };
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
  if (user?.role !== "admin") return <p className="text-sm text-slate-500">{t("Admins only.")}</p>;
  if (!s) return <Spinner />;

  return (
    <>
      <PageHeader title={t("Administration")} subtitle={t("AI backend: {backend}", { backend: t(AI_BACKEND[s.ai_backend] ?? s.ai_backend) })}
        actions={<button className="btn-secondary" disabled={aiCheck === "running"} onClick={testGemini}>{aiCheck === "running" ? t("Testing Gemini…") : t("Test Gemini")}</button>} />
      {aiCheck && aiCheck !== "running" && (
        <p role="status" className={`-mt-3 mb-5 rounded-lg px-3 py-2 text-sm ${aiCheck.ok ? "bg-emerald-50 text-emerald-800" : "bg-amber-50 text-amber-900"}`}>
          {aiCheck.ok ? t("Gemini works ({model}): reply in {ms} ms, tool call in {tool} ms. BhuVani is using it.", { model: aiCheck.model, ms: aiCheck.reply_ms ?? 0, tool: aiCheck.tool_ms ?? 0 })
            : t("Gemini isn't working, so BhuVani uses the rules engine. Reason: {error}", { error: aiCheck.error ?? "" })}
        </p>
      )}
      <div role="tablist" aria-label={t("Admin sections")} className="mb-5 flex flex-wrap gap-2">{TABS.map(([k, l]) => (
        <button key={k} role="tab" aria-selected={tab === k} className={tab === k ? "btn-primary" : "btn-secondary"} onClick={() => setTab(k)}>{t(l)}</button>))}</div>
      {tab === "usage" && (!usage ? <Spinner /> : (
        <div className="space-y-6">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <p className="text-sm text-slate-600">{t("Activity in the last {n} days. Dates are in UTC.", { n: usage.days })}</p>
            <div className="flex items-center gap-2">
              <label htmlFor="usage-days" className="text-xs text-slate-600">{t("Window")}</label>
              <select id="usage-days" className="input w-auto py-1.5 text-sm" value={days} onChange={(e) => setDays(Number(e.target.value))}>
                {[7, 30, 90].map((d) => <option key={d} value={d}>{t("{n} days", { n: d })}</option>)}
              </select>
              <a className="btn-secondary" href={`/api/admin/users.csv?days=${days}`}><Download className="h-4 w-4" /> {t("Users CSV")}</a>
            </div>
          </div>
          <div className="grid gap-4 sm:grid-cols-4">
            <Stat label={t("Active today")} value={usage.active_users.day} hint={t("signed in within 24 hours")} />
            <Stat label={t("Active this week")} value={usage.active_users.week} hint={t("signed in within 7 days")} />
            <Stat label={t("Active this month")} value={usage.active_users.month} hint={t("signed in within 30 days")} />
            <Stat label={t("All users")} value={usage.active_users.total} hint={t("{n} use Google sign-in only", { n: usage.sign_in.google_only })} />
          </div>
          <div className="grid gap-4 sm:grid-cols-4 lg:grid-cols-7">
            {METRICS.map(([k, l]) => <Stat key={k} label={t(l)} value={usage.totals[k].toLocaleString("en-IN")} />)}
          </div>
          <div className="card p-5">
            <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
              <h3 className="text-sm font-semibold">{t("Daily trend")}</h3>
              <select aria-label={t("Metric")} className="input w-auto py-1.5 text-sm" value={metric} onChange={(e) => setMetric(e.target.value)}>
                {METRICS.map(([k, l]) => <option key={k} value={k}>{t(l)}</option>)}
              </select>
            </div>
            <Columns label={t(label(METRICS, metric))} data={usage.daily.map((d: any) => ({ date: d.date, value: d[metric] }))} />
          </div>
          <div className="grid gap-6 lg:grid-cols-[1.6fr_1fr]">
            <div className="card overflow-x-auto">
              <h3 className="border-b border-slate-100 px-5 py-3 text-sm font-semibold">{t("Most active users")}</h3>
              {usage.top_users.length === 0 ? <p className="p-5 text-sm text-slate-500">{t("No activity in this window.")}</p> : (
                <table className="w-full"><thead className="bg-slate-50"><tr><th className="th">{t("User")}</th><th className="th text-right">{t("Lookups")}</th><th className="th text-right">{t("Reports")}</th><th className="th text-right">{t("Documents")}</th><th className="th text-right">{t("Questions")}</th><th className="th text-right">{t("Owner checks")}</th></tr></thead>
                  <tbody className="divide-y divide-slate-100">{usage.top_users.map((u: any) => (
                    <tr key={u.id}><td className="td">{u.name}<div className="text-xs text-slate-500">{u.email}</div></td>
                      {["lookups", "reports", "documents", "questions", "owner_checks"].map((k) => <td key={k} className="td text-right tabular-nums">{u[k]}</td>)}</tr>
                  ))}</tbody></table>
              )}
            </div>
            <div className="card p-5">
              <h3 className="mb-3 text-sm font-semibold">{t("Users by language")}</h3>
              <Bars data={Object.entries(usage.languages).sort((a: any, b: any) => b[1] - a[1]).map(([c, n]: any) => ({ label: langName(c, t), value: n }))} />
            </div>
          </div>
          <div className="card overflow-x-auto">
            <h3 className="border-b border-slate-100 px-5 py-3 text-sm font-semibold">{t("Organisation quota this month")}</h3>
            <table className="w-full"><thead className="bg-slate-50"><tr><th className="th">{t("Organisation")}</th><th className="th">{t("Plan")}</th><th className="th text-right">{t("Lookups")}</th><th className="th text-right">{t("API calls")}</th><th className="th">{t("Used of quota")}</th></tr></thead>
              <tbody className="divide-y divide-slate-100">{usage.organizations.map((o: any) => {
                const pct = o.pct ?? 0;
                const tone = pct >= 100 ? "bg-red-600" : pct >= 80 ? "bg-amber-500" : "bg-brand-700";
                return (
                  <tr key={o.id}><td className="td">{loc(o.name)}</td><td className="td text-xs">{t(label(PLANS, o.plan))}</td>
                    <td className="td text-right tabular-nums">{o.lookups.toLocaleString("en-IN")}</td><td className="td text-right tabular-nums">{o.api_calls.toLocaleString("en-IN")}</td>
                    <td className="td min-w-[14rem]">
                      <div className="flex items-center gap-2">
                        <div className="h-2 flex-1 rounded-full bg-slate-100"><div className={`h-2 rounded-full ${tone}`} style={{ width: `${Math.min(100, pct)}%` }} /></div>
                        <span className="w-40 text-xs tabular-nums text-slate-700">{o.used.toLocaleString("en-IN")} / {o.monthly_quota.toLocaleString("en-IN")} ({pct}%){pct >= 100 ? ` · ${t("over")}` : pct >= 80 ? ` · ${t("near limit")}` : ""}</span>
                      </div>
                    </td></tr>
                );
              })}</tbody></table>
            <p className="border-t border-slate-100 px-5 py-2 text-xs text-slate-500">{t("Counts record lookups by members plus public API calls since the 1st of this month. Quotas are shown, not yet enforced.")}</p>
          </div>
        </div>
      ))}
      {tab === "overview" && (
        <>
          <div className="grid gap-4 sm:grid-cols-4 lg:grid-cols-8">
            {TOTALS.map(([k, l]) => <Stat key={k} label={t(l)} value={s[k]} />)}
          </div>
          <div className="mt-6 grid gap-6 lg:grid-cols-3">
            <div className="card p-5"><h3 className="mb-3 text-sm font-semibold">{t("Assessments by grade")}</h3><GradeBars counts={s.grades} /></div>
            <div className="card p-5"><h3 className="mb-3 text-sm font-semibold">{t("Properties by state")}</h3><Bars data={s.properties_by_state.slice(0, 12).map((x: any) => ({ label: loc(x.state), value: x.count }))} /></div>
            <div className="card p-5"><h3 className="mb-3 text-sm font-semibold">{t("Activity (14 days)")}</h3><Bars data={s.activity_daily.map((x: any) => ({ label: x.date, value: x.count }))} /></div>
          </div>
        </>
      )}
      {tab === "users" && (
        <div className="card overflow-x-auto">
          <div className="p-3"><input className="input max-w-sm" aria-label={t("Search name or email")} placeholder={t("Search name or email")} value={q} onChange={(e) => setQ(e.target.value)} /></div>
          <table className="w-full"><thead className="bg-slate-50"><tr><th className="th">{t("User")}</th><th className="th">{t("Organisation")}</th><th className="th">{t("Language")}</th><th className="th">{t("Role")}</th><th className="th">{t("Active")}</th><th className="th text-right">{t("Activity (30 days)")}</th><th className="th">{t("Last login")}</th></tr></thead>
            <tbody className="divide-y divide-slate-100">{users.map((u) => (
              <tr key={u.id}><td className="td">{u.name}<div className="text-xs text-slate-500">{u.email}{u.google_only ? " · Google" : ""}</div></td>
                <td className="td text-xs">{u.org_name || "-"}</td><td className="td text-xs">{langName(u.preferred_language, t)}</td>
                <td className="td"><select aria-label={t("Role for {name}", { name: u.name })} className="input w-auto py-1 text-xs" value={u.role} onChange={async (e) => { await api(`/admin/users/${u.id}`, { method: "PATCH", body: { role: e.target.value } }); load(); }}>
                  {ROLES.map(([r, l]) => <option key={r} value={r}>{t(l)}</option>)}</select></td>
                <td className="td"><input type="checkbox" aria-label={t("{name} is active", { name: u.name })} checked={u.is_active} onChange={async (e) => { await api(`/admin/users/${u.id}`, { method: "PATCH", body: { is_active: e.target.checked } }).catch(() => {}); load(); }} /></td>
                <td className="td text-right text-xs tabular-nums" title={t("lookups / reports / documents / questions / owner checks")}>{Object.values(u.usage_30d || {}).reduce((a: number, b: any) => a + b, 0)}</td>
                <td className="td text-xs">{fmtDate(u.last_login_at)}</td></tr>
            ))}</tbody></table>
        </div>
      )}
      {tab === "organisations" && (
        <div className="card overflow-x-auto">
          <table className="w-full"><thead className="bg-slate-50"><tr><th className="th">{t("Organisation")}</th><th className="th">{t("Type")}</th><th className="th">{t("Members")}</th><th className="th">{t("Plan")}</th><th className="th">{t("Monthly quota")}</th></tr></thead>
            <tbody className="divide-y divide-slate-100">{orgs.map((o) => (
              <tr key={o.id}><td className="td">{loc(o.name)}</td><td className="td">{t(ORG_TYPES[o.org_type] || o.org_type)}</td><td className="td">{o.members}</td>
                <td className="td"><select aria-label={t("Plan for {name}", { name: loc(o.name) })} className="input w-auto py-1 text-xs" value={o.plan} onChange={async (e) => { await api(`/admin/organizations/${o.id}`, { method: "PATCH", body: { plan: e.target.value } }); load(); }}>
                  {PLANS.map(([p, l]) => <option key={p} value={p}>{t(l)}</option>)}</select></td>
                <td className="td">{o.monthly_quota.toLocaleString("en-IN")}</td></tr>
            ))}</tbody></table>
        </div>
      )}
      {tab === "audit" && (
        <div className="card overflow-x-auto">
          <table className="w-full"><thead className="bg-slate-50"><tr><th className="th">{t("Time")}</th><th className="th">{t("Action")}</th><th className="th">{t("Actor")}</th><th className="th">{t("Target")}</th><th className="th">{t("Details")}</th></tr></thead>
            <tbody className="divide-y divide-slate-100">{audit.map((a) => (
              <tr key={a.id}><td className="td text-xs">{new Date(a.created_at).toLocaleString("en-IN")}</td><td className="td font-mono text-xs">{a.action}</td><td className="td text-xs">{a.actor_id}</td><td className="td text-xs">{a.target}</td><td className="td text-xs">{JSON.stringify(a.meta)}</td></tr>
            ))}</tbody></table>
        </div>
      )}
      {tab === "copies" && <OfficialCopiesAdmin />}
      {tab === "connectors" && (
        <div className="grid gap-4 md:grid-cols-2">
          {s.connectors.map((c: any) => (
            <div key={c.id} className="card p-5 text-sm">
              <p className="font-semibold">{c.name}</p>
              <p className="mt-1 text-slate-600">{c.configured ? t("Configured") : t("Not configured")}{c.is_mock ? ` · ${t("serves synthetic sample data")}` : ""}</p>
              {c.note && <p className="mt-1 text-xs text-slate-500">{c.note}</p>}
              {c.missing_settings?.length > 0 && <p className="mt-1 text-xs text-orange-700">{t("Missing: {list}", { list: c.missing_settings.join(", ") })}</p>}
              {c.datasets && <p className="mt-1 text-xs text-slate-500">{t("Covers: {list}", { list: c.datasets.join(", ") })}</p>}
              {c.states && <p className="mt-1 text-xs text-slate-500">{t("States: {list}", { list: c.states.join(", ") || t("none") })}</p>}
            </div>
          ))}
          <div className="card p-5 text-sm text-slate-600 md:col-span-2">
            {t("To go live for a state, configure Surepass ({surepass}) or a partner API ({partner}). Set {off} to stop serving sample data. See {doc}.", {
              surepass: "SUREPASS_API_TOKEN, SUREPASS_LAND_RECORD_PATH, SUREPASS_LAND_STATES, SUREPASS_ECOURTS_PATH", partner: "PARTNER_API_BASE_URL, PARTNER_API_KEY, PARTNER_API_STATES",
              off: "SAMPLE_DATA_ENABLED=false", doc: "docs/07-integrations.md" })}
          </div>
        </div>
      )}
    </>
  );
}

const rupees = (paise?: number | null) => (paise == null ? "-" : "₹" + (paise / 100).toLocaleString("en-IN"));
const MODE: Record<string, string> = { live: msg("Live: real searches, charged when found"), mock: msg("Practice: sample files, no charge"), off: msg("Off") };

function OfficialCopiesAdmin() {
  const { t } = useT();
  const [d, setD] = useState<any>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    api("/admin/official-copies").then(setD).catch((e) => setError(e.message));
  }, []);
  if (error) return <p className="text-sm text-red-700">{error}</p>;
  if (!d) return <Spinner />;
  return (
    <div className="space-y-6">
      <p className="text-sm text-slate-600">{t("Official copies come from Landeed. Mode: {mode}.", { mode: t(MODE[d.mode] ?? d.mode) })} {d.states.length > 0 && t("States: {list}.", { list: d.states.join(", ") })}</p>
      {!d.paid_allowed && <p className="rounded-lg bg-orange-50 px-3 py-2 text-sm text-orange-900">{t("Paid requests are off. Every request is answered with example data from Landeed's documentation and nothing is charged.")}</p>}
      {d.wallet_error && <p className="rounded-lg bg-amber-50 px-3 py-2 text-sm text-amber-900">{d.wallet_error}</p>}
      <div className="grid gap-4 sm:grid-cols-4">
        <Stat label={t("Wallet balance")} value={rupees(d.wallet?.balance)} hint={d.wallet ? t("{n} documents left", { n: d.wallet.documents_left }) : undefined} />
        <Stat label={t("Spent today")} value={rupees(d.spent_today_paise)} hint={t("Daily limit {amount}", { amount: rupees(d.daily_budget_paise) })} />
        <Stat label={t("Requests today")} value={d.orders_today} />
        <Stat label={t("Price per document")} value={rupees(d.price_per_document_paise)} hint={t("Refunded unless found")} />
      </div>
      <div className="card overflow-x-auto">
        <h3 className="border-b border-slate-100 px-5 py-3 text-sm font-semibold">{t("Recent requests")}</h3>
        {d.recent.length === 0 ? <p className="p-5 text-sm text-slate-500">{t("No requests yet.")}</p> : (
          <table className="w-full"><thead className="bg-slate-50"><tr><th className="th">{t("Document")}</th><th className="th">{t("Status")}</th><th className="th text-right">{t("Charged")}</th><th className="th">{t("Date")}</th></tr></thead>
            <tbody className="divide-y divide-slate-100">{d.recent.map((o: any) => (
              <tr key={o.id}><td className="td">{o.name}{o.is_mock && <span className="ml-1 text-xs text-orange-700">({t("sample")})</span>}</td>
                <td className="td">{o.outcome || o.status}</td><td className="td text-right tabular-nums">{rupees(o.charged_paise)}</td><td className="td">{fmtDate(o.created_at)}</td></tr>
            ))}</tbody></table>
        )}
      </div>
    </div>
  );
}
