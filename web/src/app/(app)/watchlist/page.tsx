"use client";
import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { Bell, RefreshCw } from "lucide-react";
import { api, fmtDate } from "@/lib/api";
import { Empty, MockBadge, PageHeader, Spinner } from "@/components/ui";

export default function WatchlistPage() {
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
          <div className="border-b border-slate-100 px-5 py-3 font-semibold">Watched properties</div>
          {items.length === 0 ? <div className="p-5"><Empty title="Not watching anything">Open a property and click Watch.</Empty></div> : (
            <ul className="divide-y divide-slate-100">
              {items.map((w) => (
                <li key={w.id} className="flex items-center justify-between gap-3 px-5 py-3">
                  <div>
                    <Link href={`/properties/${w.property.id}`} className="text-sm font-medium">Sy. No. {w.property.survey_no}, {w.property.village}</Link>
                    <p className="text-xs text-slate-500">{w.property.district}, {w.property.state} · last checked {fmtDate(w.last_checked_at)} {msg[w.property.id] && `· ${msg[w.property.id]}`}</p>
                    {w.last_error && <p className="text-xs text-red-700">Last automatic check failed: {w.last_error}. It will retry on the next run.</p>}
                    {w.property.is_mock && <MockBadge className="mt-1" />}
                  </div>
                  <button className="btn-secondary px-3 py-1 text-xs" onClick={async () => {
                    const r = await api(`/watchlist/${w.property.id}/check`, { method: "POST" });
                    setMsg({ ...msg, [w.property.id]: r.changed ? "changes found" : "no changes" });
                    load();
                  }}><RefreshCw className="h-3 w-3" /> Check now</button>
                </li>
              ))}
            </ul>
          )}
        </div>
        <div className="card">
          <div className="flex items-center justify-between border-b border-slate-100 px-5 py-3">
            <span className="flex items-center gap-2 font-semibold"><Bell className="h-4 w-4" /> Notifications</span>
            {notes.some((n) => !n.read) && <button className="btn-ghost px-2 py-1 text-xs" onClick={async () => { await api("/notifications/read-all", { method: "POST" }); load(); }}>Mark all read</button>}
          </div>
          {notes.length === 0 ? <p className="p-5 text-sm text-slate-500">No alerts yet.</p> : (
            <ul className="divide-y divide-slate-100">
              {notes.map((n) => (
                <li key={n.id} className={`px-5 py-3 ${n.read ? "" : "bg-brand-50/50"}`}>
                  <p className="text-sm font-medium">{n.title}</p><p className="text-xs text-slate-600">{n.body}</p><p className="text-[11px] text-slate-400">{fmtDate(n.created_at)}</p>
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>
    </>
  );
}
