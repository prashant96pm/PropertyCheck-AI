"use client";
import { useCallback, useEffect, useState } from "react";
import { KeyRound, Trash2, Webhook } from "lucide-react";
import { api, fmtDate } from "@/lib/api";
import { useAuth } from "@/components/auth";
import { ErrorNote, PageHeader } from "@/components/ui";
import { useT } from "@/lib/i18n";

const SCOPES = ["records:read", "risk:read", "verify:write", "bulk:write", "reports:write"];

export default function DevelopersPage() {
  const { t } = useT();
  const { user } = useAuth();
  const isAdmin = user?.role === "org_admin" || user?.role === "admin";
  const [keys, setKeys] = useState<any[]>([]);
  const [hooks, setHooks] = useState<any[]>([]);
  const [newKey, setNewKey] = useState<string | null>(null);
  const [secret, setSecret] = useState<string | null>(null);
  const [form, setForm] = useState({ name: "", environment: "sandbox", scopes: SCOPES.slice(0, 3) });
  const [url, setUrl] = useState("");
  const [error, setError] = useState<string | null>(null);
  const load = useCallback(() => {
    api("/org/api-keys").then(setKeys);
    api("/org/webhooks").then(setHooks);
  }, []);
  useEffect(() => {
    load();
  }, [load]);

  const curl = `curl -X POST ${typeof window !== "undefined" ? window.location.origin : ""}/api/v1/risk \\
  -H "X-API-Key: $PROPERTYCHECK_KEY" -H "Content-Type: application/json" \\
  -d '{"state":"Karnataka","district":"Bengaluru Urban","village":"Hebbal","survey_no":"42/1"}'`;

  return (
    <>
      <PageHeader title="API & webhooks" subtitle="Integrate verification into your loan origination, case management or GIS systems." actions={<a className="btn-secondary" href="/api/docs" target="_blank">{t("OpenAPI reference")}</a>} />
      <ErrorNote error={error} />
      <div className="grid gap-6 lg:grid-cols-2">
        <div className="card p-5">
          <h3 className="flex items-center gap-2 font-semibold"><KeyRound className="h-4 w-4" /> {t("API keys")}</h3>
          {isAdmin && (
            <form className="mt-3 space-y-2" onSubmit={async (e) => {
              e.preventDefault();
              setError(null);
              try {
                const r = await api("/org/api-keys", { method: "POST", body: form });
                setNewKey(r.key);
                setForm({ ...form, name: "" });
                load();
              } catch (err: any) { setError(err.message); }
            }}>
              <div className="flex gap-2">
                <input className="input" required minLength={2} aria-label={t("Key name")} placeholder={t("Key name, e.g. {example}", { example: "LOS production" })} value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />
                <select aria-label={t("Environment")} className="input w-32" value={form.environment} onChange={(e) => setForm({ ...form, environment: e.target.value })}><option value="sandbox">{t("sandbox")}</option><option value="live">{t("live")}</option></select>
              </div>
              <div className="flex flex-wrap gap-3 text-xs">
                {SCOPES.map((s) => (
                  <label key={s} className="flex items-center gap-1">
                    <input type="checkbox" checked={form.scopes.includes(s)} onChange={(e) => setForm({ ...form, scopes: e.target.checked ? [...form.scopes, s] : form.scopes.filter((x) => x !== s) })} /> {s}
                  </label>
                ))}
              </div>
              <button className="btn-primary">{t("Create key")}</button>
            </form>
          )}
          {newKey && <div className="mt-3 rounded-lg bg-amber-50 p-3 text-xs"><b>{t("Copy this key now. It won't be shown again.")}</b><code className="mt-1 block break-all">{newKey}</code></div>}
          <ul className="mt-4 divide-y divide-slate-100">
            {keys.map((k) => (
              <li key={k.id} className="flex items-center justify-between py-2 text-sm">
                <div><b>{k.name}</b> <code className="text-xs text-slate-500">{k.prefix}…</code>{k.revoked && <span className="ml-2 text-xs text-red-700">{t("revoked")}</span>}
                  <div className="text-xs text-slate-500">{t(k.environment)} · {k.scopes.join(", ")} · {t("last used {date}", { date: fmtDate(k.last_used_at) })}</div></div>
                {isAdmin && !k.revoked && <button className="btn-ghost px-2" aria-label={t("Revoke")} onClick={async () => { await api(`/org/api-keys/${k.id}`, { method: "DELETE" }); load(); }}><Trash2 className="h-4 w-4" /></button>}
              </li>
            ))}
          </ul>
        </div>
        <div className="card p-5">
          <h3 className="flex items-center gap-2 font-semibold"><Webhook className="h-4 w-4" /> {t("Webhooks")}</h3>
          <p className="mt-1 text-xs text-slate-500">{t("Events: {events}. Payloads are signed with HMAC-SHA256 in the {header} header.", { events: "bulk_job.completed, verification.completed, watch.changed", header: "X-PropertyCheck-Signature" })}</p>
          {isAdmin && (
            <form className="mt-3 flex gap-2" onSubmit={async (e) => {
              e.preventDefault();
              try { const r = await api("/org/webhooks", { method: "POST", body: { url } }); setSecret(r.secret); setUrl(""); load(); } catch (err: any) { setError(err.message); }
            }}>
              <input className="input" type="url" required aria-label={t("Webhook URL")} placeholder="https://your-system.example/webhooks/propertycheck" value={url} onChange={(e) => setUrl(e.target.value)} />
              <button className="btn-primary">{t("Add")}</button>
            </form>
          )}
          {secret && <div className="mt-3 rounded-lg bg-amber-50 p-3 text-xs"><b>{t("Signing secret (copy it now):")}</b> <code className="break-all">{secret}</code></div>}
          <ul className="mt-4 divide-y divide-slate-100">
            {hooks.map((h) => (
              <li key={h.id} className="flex items-center justify-between py-2 text-sm">
                <div className="min-w-0"><p className="truncate">{h.url}</p><p className="text-xs text-slate-500">{h.events.join(", ")} · {h.last_status ? t("last response {status}", { status: h.last_status }) : t("never sent")}</p></div>
                {isAdmin && <button className="btn-ghost px-2" aria-label={t("Delete")} onClick={async () => { await api(`/org/webhooks/${h.id}`, { method: "DELETE" }); load(); }}><Trash2 className="h-4 w-4" /></button>}
              </li>
            ))}
          </ul>
        </div>
      </div>
      <div className="card mt-6 p-5">
        <h3 className="font-semibold">{t("Quick start")}</h3>
        <pre className="mt-3 overflow-x-auto rounded-lg bg-slate-900 p-4 text-xs text-slate-100">{curl}</pre>
        <div className="mt-4 grid gap-2 text-sm sm:grid-cols-2">
          {[["POST /api/v1/records/retrieve", t("Records with provenance"), "records:read"], ["POST /api/v1/title-chain", t("30-year chain, encumbrances, litigation"), "records:read"],
            ["POST /api/v1/risk", t("Risk score, verdict, factors, fraud signals"), "risk:read"], ["POST /api/v1/verify-owner", t("Ownership match across sources"), "verify:write"],
            ["POST /api/v1/reports", t("PDF report and share link"), "reports:write"], ["POST /api/v1/bulk · GET /api/v1/bulk/{id}", t("Up to 1,000 parcels per job"), "bulk:write"],
            ["GET /api/v1/coverage", t("States, documents and live or sample status"), ""]].map(([a, b, scope]) => (
            <div key={a} className="rounded-lg border border-slate-200 p-3"><code className="text-xs text-brand-800">{a}</code><p className="text-xs text-slate-500">{b}{scope && <> (<code>{scope}</code>)</>}</p></div>
          ))}
        </div>
        <p className="mt-3 text-xs text-slate-500">{t("Every response includes {field}. Treat {value} results as sample data only.", { field: "is_mock", value: "is_mock=true" })}</p>
      </div>
    </>
  );
}
