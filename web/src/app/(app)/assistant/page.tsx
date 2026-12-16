"use client";
import clsx from "clsx";
import { useCallback, useEffect, useState } from "react";
import { Brain, MessageSquarePlus, Trash2 } from "lucide-react";
import { api, fmtDate } from "@/lib/api";
import ChatPanel from "@/components/ChatPanel";
import { PageHeader } from "@/components/ui";
import { useT } from "@/lib/i18n";

export default function AssistantPage() {
  const { t } = useT();
  const [convs, setConvs] = useState<any[]>([]);
  const [active, setActive] = useState<string | null>(null);
  const [memory, setMemory] = useState<any[]>([]);
  const [key, setKey] = useState(0);
  const [question, setQuestion] = useState<string | undefined>();
  useEffect(() => {
    const q = new URLSearchParams(window.location.search).get("q");
    if (q) {
      setQuestion(q);
      window.history.replaceState(null, "", "/assistant");
    }
  }, []);
  const load = useCallback(() => {
    api("/assistant/conversations").then(setConvs);
    api("/assistant/memory").then(setMemory);
  }, []);
  useEffect(() => {
    load();
  }, [load]);
  const activeConv = convs.find((c) => c.id === active);

  return (
    <>
      <PageHeader title="Ask BhuVani" subtitle="Your AI property assistant. It reads the records, cites them and remembers your properties across conversations." />
      <div className="grid gap-6 lg:grid-cols-[17rem_1fr_17rem]">
        <div className="card self-start">
          <button className="btn-ghost w-full justify-start border-b border-slate-100" onClick={() => { setActive(null); setKey((k) => k + 1); }}><MessageSquarePlus className="h-4 w-4" /> {t("New conversation")}</button>
          <ul className="max-h-[480px] overflow-y-auto">
            {convs.map((c) => (
              <li key={c.id} className={clsx("group flex items-center", active === c.id && "bg-brand-50")}>
                <button className="flex-1 truncate px-4 py-2.5 text-left text-sm" onClick={() => setActive(c.id)}>
                  {c.title}<div className="text-[11px] text-slate-500">{fmtDate(c.updated_at)}{c.property_id ? " · property" : ""}</div>
                </button>
                <button className="px-2 text-slate-500 opacity-0 group-hover:opacity-100 focus:opacity-100" aria-label={t("Delete")} onClick={async () => { await api(`/assistant/conversations/${c.id}`, { method: "DELETE" }); if (active === c.id) setActive(null); load(); }}><Trash2 className="h-4 w-4" /></button>
              </li>
            ))}
          </ul>
        </div>
        <ChatPanel key={active || `new-${key}`} conversationId={active} propertyId={activeConv?.property_id} onConversation={(id) => { setActive(id); load(); }} height={620} initialQuestion={active ? undefined : question} />
        <div className="card self-start p-4">
          <h3 className="flex items-center gap-2 text-sm font-semibold"><Brain className="h-4 w-4 text-brand-700" /> {t("What BhuVani remembers")}</h3>
          {memory.length === 0 ? <p className="mt-2 text-xs text-slate-500">{t("Nothing yet. Say “remember that…” or share your goals and BhuVani will save them.")}</p> : (
            <ul className="mt-2 space-y-2">
              {memory.map((m) => (
                <li key={m.id} className="group flex items-start gap-2 text-xs text-slate-700">
                  <span className="flex-1">{m.fact}</span>
                  <button className="text-slate-500 opacity-0 group-hover:opacity-100 focus:opacity-100" aria-label={t("Forget")} onClick={async () => { await api(`/assistant/memory/${m.id}`, { method: "DELETE" }); load(); }}><Trash2 className="h-3 w-3" /></button>
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>
    </>
  );
}
