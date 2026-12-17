"use client";
import { useEffect, useRef, useState } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { Bot, Loader2, Send, User as UserIcon } from "lucide-react";
import { api } from "@/lib/api";
import { loc, msg, useT } from "@/lib/i18n";

type Msg = { id: string; role: "user" | "assistant"; content: string; citations?: any[]; tool_calls?: any[] };

const SUGGESTIONS_PROPERTY = [
  "Is this property safe to buy?",
  "Show the 30-year title chain",
  "Are there any active mortgages or loans?",
  "Any court cases on this land?",
  "Who is the owner of record?",
];
const SUGGESTIONS_GENERAL = [
  "Which states and documents do you cover?",
  "What is an Encumbrance Certificate and why does it matter?",
  msg("Karnataka, Bengaluru Urban, village Hebbal, survey no 42/1"),
];

/** Citation labels BhuVani uses besides record names. */
const CITE_KINDS: Record<string, string> = { property: msg("Property"), Deed: msg("Deed"), "Court case": msg("Court case"), "Risk assessment": msg("Risk assessment"), "Ownership verification": msg("Ownership verification") };

const suggestionKeys = new Set([...SUGGESTIONS_PROPERTY, ...SUGGESTIONS_GENERAL]);

export default function ChatPanel({ conversationId, propertyId, onConversation, height = 560, initialQuestion }: {
  conversationId?: string | null; propertyId?: string | null; onConversation?: (id: string) => void; height?: number; initialQuestion?: string;
}) {
  const { t } = useT();
  const [cid, setCid] = useState<string | null>(conversationId || null);
  const [messages, setMessages] = useState<Msg[]>([]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [engine, setEngine] = useState<string>("");
  const endRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    api("/assistant/status").then((s) => setEngine(s.engine)).catch(() => {});
  }, []);
  useEffect(() => {
    setCid(conversationId || null);
    if (conversationId) api(`/assistant/conversations/${conversationId}`).then((c) => setMessages(c.messages));
    else setMessages([]);
  }, [conversationId]);
  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages, busy]);

  const asked = useRef(false);
  useEffect(() => {
    if (initialQuestion && !conversationId && !asked.current) {
      asked.current = true;
      send(initialQuestion);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [initialQuestion]);

  async function send(text: string) {
    if (!text.trim() || busy) return;
    setBusy(true);
    setError(null);
    setInput("");
    setMessages((m) => [...m, { id: "tmp", role: "user", content: text }]);
    try {
      let id = cid;
      let created: string | null = null;
      if (!id) {
        const c = await api("/assistant/conversations", { method: "POST", body: { property_id: propertyId || null } });
        id = c.id;
        setCid(id);
        created = c.id;
      }
      const r = await api(`/assistant/conversations/${id}/messages`, { method: "POST", body: { content: text } });
      setMessages((m) => [...m.filter((x) => x.id !== "tmp"), { id: "u" + r.message.id, role: "user", content: text }, r.message]);
      // Tell the parent only once the reply is saved, so a remount that reloads the conversation includes it.
      if (created) onConversation?.(created);
    } catch (e: any) {
      setError(e.message);
      setMessages((m) => m.filter((x) => x.id !== "tmp"));
    } finally {
      setBusy(false);
    }
  }

  const suggestions = propertyId ? SUGGESTIONS_PROPERTY : SUGGESTIONS_GENERAL;
  return (
    <div className="card flex flex-col" style={{ height }}>
      <div className="flex items-center justify-between border-b border-slate-100 px-4 py-2.5">
        <div className="flex items-center gap-2 text-sm font-semibold"><Bot className="h-4 w-4 text-brand-700" /> BhuVani</div>
        <span className="text-[11px] text-slate-500" title={t("Gemini via Vertex AI when configured; otherwise a deterministic rules engine over the same tools")}>
          {engine === "disabled" ? t("Rules engine (Gemini not configured)") : engine ? `Gemini · ${engine}` : ""}
        </span>
      </div>
      <div className="flex-1 space-y-4 overflow-y-auto p-4">
        {messages.length === 0 && (
          <div className="text-sm text-slate-600">
            <p>{t("Ask about owners, title history, mortgages, court cases, risk or documents. I cite every record I use and remember what you tell me.")}</p>
            <div className="mt-3 flex flex-wrap gap-2">
              {suggestions.map((s) => <button key={s} className="btn-secondary px-3 py-1 text-xs" onClick={() => send(engine === "disabled" ? s : t(s))}>{t(s)}</button>)}
            </div>
          </div>
        )}
        {messages.map((m) => (
          <div key={m.id} className={`flex gap-3 ${m.role === "user" ? "justify-end" : ""}`}>
            {m.role === "assistant" && <div className="grid h-7 w-7 shrink-0 place-items-center rounded-full bg-brand-100"><Bot className="h-4 w-4 text-brand-800" /></div>}
            <div className={`max-w-[85%] rounded-xl px-3.5 py-2.5 text-sm ${m.role === "user" ? "bg-brand-700 text-white" : "bg-slate-50 text-slate-800 ring-1 ring-slate-200"}`}>
              {m.role === "assistant" ? (
                <div className="prose-chat"><ReactMarkdown remarkPlugins={[remarkGfm]}>{m.content}</ReactMarkdown></div>
              ) : suggestionKeys.has(m.content) ? t(m.content) : m.content}
              {m.role === "assistant" && m.citations && m.citations.length > 0 && (
                <div className="mt-2 flex flex-wrap gap-1 border-t border-slate-200 pt-2">
                  {m.citations.slice(0, 10).map((c, i) => (
                    <span key={i} className={`rounded px-1.5 py-0.5 text-[10px] ${c.is_mock ? "bg-orange-50 text-orange-800" : "bg-brand-50 text-brand-800"}`} title={loc(c.office || "")}>
                      {CITE_KINDS[c.kind] ? t(CITE_KINDS[c.kind]) : loc(c.kind)}{c.reference ? ` · ${c.reference}` : ""}
                    </span>
                  ))}
                </div>
              )}
            </div>
            {m.role === "user" && <div className="grid h-7 w-7 shrink-0 place-items-center rounded-full bg-slate-200"><UserIcon className="h-4 w-4 text-slate-600" /></div>}
          </div>
        ))}
        {busy && <div className="flex items-center gap-2 text-sm text-slate-500"><Loader2 className="h-4 w-4 animate-spin" /> {t("BhuVani is checking the records…")}</div>}
        {error && <p className="text-sm text-red-700">{error}</p>}
        <div ref={endRef} />
      </div>
      <form className="flex gap-2 border-t border-slate-100 p-3" onSubmit={(e) => { e.preventDefault(); send(input); }}>
        <input className="input" value={input} onChange={(e) => setInput(e.target.value)} placeholder={propertyId ? t("Ask about this property…") : t("Ask BhuVani…")} aria-label={t("Message")} maxLength={4000} />
        <button className="btn-primary px-3" disabled={busy || !input.trim()} aria-label={t("Send")}><Send className="h-4 w-4" /></button>
      </form>
    </div>
  );
}
