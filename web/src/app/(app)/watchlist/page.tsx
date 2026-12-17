"use client";
import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { Bell, RefreshCw } from "lucide-react";
import { api, fmtDate } from "@/lib/api";
import { Empty, MockBadge, PageHeader, Spinner } from "@/components/ui";
import { loc, useT } from "@/lib/i18n";

type Change = { code: string; params: Record<string, string | number>; text?: string };
type Alert = { title: string; body: string; data?: { title?: { params?: Record<string, string | number> }; changes?: Change[] } | null };

/** An alert in the reader's language, built from its change codes. English, and alerts from before
 * codes were stored, show the server's text. Names and deed numbers are shown as recorded. */
function useAlertText() {
  const { lang, tx } = useT();
  return (n: Alert): { title: string; body: string } => {
    if (lang === "en" || !n.data?.changes) return { title: n.title, body: n.body };
    const one = (c: Change) => {
      const p: Record<string, string | number> = Object.fromEntries(Object.entries(c.params).map(([k, v]) => [k, typeof v === "string" && k !== "kind" && !k.endsWith("grade") ? loc(v) : v]));
      if (c.code === "OWNER_CHANGED") for (const k of ["from", "to"]) p[k] = p[k] || tx("alert.unknown", undefined, "unknown");
      if (p.kind) p.kind = tx(`kind.${p.kind}`, undefined, String(p.kind));
      for (const g of ["from_grade", "to_grade"]) if (p[g]) p[g] = tx(`grade.${p[g]}`, undefined, String(p[g]));
      return tx(`alert.${c.code}`, p, c.text ?? "");
    };
    const tp = n.data.title?.params;
    return { title: tx("alert.title", tp && { ...tp, village: loc(String(tp.village ?? "")) }, n.title), body: n.data.changes.map(one).join(" ") };
  };
}

export default function WatchlistPage() {
  const { t } = useT();
  const alertText = useAlertText();
  const [items, setItems] = useState<any[] | null>(null);
  const [notes, setNotes] = useState<any[]>([]);
  const [msg, setMsg] = useState<Record<string, string>>({});
  const load = useCallback(() => {
    api("/watchlist").then(setItems);
    api("/notifications").then(setNotes);
  }, []);
  useEffect(() => {
    load();
  }, [load]);
  if (!items) return <Spinner />;
  return (
    <>
      <PageHeader title="Watchlist & alerts" subtitle="Get notified when the owner, encumbrances or court cases on a watched property change." />
      <div className="grid gap-6 lg:grid-cols-[1.3fr_1fr]">
        <div className="card">
          <div className="border-b border-slate-100 px-5 py-3 font-semibold">{t("Watched properties")}</div>
          {items.length === 0 ? <div className="p-5"><Empty title="Not watching anything">{t("Open a property and click Watch.")}</Empty></div> : (
            <ul className="divide-y divide-slate-100">
              {items.map((w) => (
                <li key={w.id} className="flex items-center justify-between gap-3 px-5 py-3">
                  <div>
                    <Link href={`/properties/${w.property.id}`} className="text-sm font-medium">{t("Sy. No. {n}", { n: w.property.survey_no })}, {loc(w.property.village)}</Link>
                    <p className="text-xs text-slate-500">{loc(w.property.district)}, {loc(w.property.state)} · {t("last checked {date}", { date: fmtDate(w.last_checked_at) })} {msg[w.property.id] && `· ${msg[w.property.id]}`}</p>
                    {w.last_error && <p className="text-xs text-red-700">{t("Last automatic check failed: {error}. It will retry on the next run.", { error: w.last_error })}</p>}
                    {w.property.is_mock && <MockBadge className="mt-1" />}
                  </div>
                  <button className="btn-secondary px-3 py-1 text-xs" onClick={async () => {
                    const r = await api(`/watchlist/${w.property.id}/check`, { method: "POST" });
                    setMsg({ ...msg, [w.property.id]: r.changed ? t("changes found") : t("no changes") });
                    load();
                  }}><RefreshCw className="h-3 w-3" /> {t("Check now")}</button>
                </li>
              ))}
            </ul>
          )}
        </div>
        <div className="card">
          <div className="flex items-center justify-between border-b border-slate-100 px-5 py-3">
            <span className="flex items-center gap-2 font-semibold"><Bell className="h-4 w-4" /> {t("Notifications")}</span>
            {notes.some((n) => !n.read) && <button className="btn-ghost px-2 py-1 text-xs" onClick={async () => { await api("/notifications/read-all", { method: "POST" }); load(); }}>{t("Mark all read")}</button>}
          </div>
          {notes.length === 0 ? <p className="p-5 text-sm text-slate-500">{t("No alerts yet.")}</p> : (
            <ul className="divide-y divide-slate-100">
              {notes.map((n) => (
                <li key={n.id} className={`px-5 py-3 ${n.read ? "" : "bg-brand-50/50"}`}>
                  <p className="text-sm font-medium">{alertText(n).title}</p><p className="text-xs text-slate-600">{alertText(n).body}</p><p className="text-[11px] text-slate-500">{fmtDate(n.created_at)}</p>
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>
    </>
  );
}
