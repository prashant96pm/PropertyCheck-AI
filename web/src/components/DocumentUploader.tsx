"use client";
import clsx from "clsx";
import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { FileUp, Loader2, Trash2 } from "lucide-react";
import { api, fmtDate } from "@/lib/api";
import { Empty, ErrorNote } from "./ui";
import { useT } from "@/lib/i18n";

type Doc = { id: string; property_id?: string; filename: string; doc_type: string; status: string; extracted_fields: Record<string, any>; cross_checks: any[]; ai_summary?: string; created_at: string };

export default function DocumentUploader({ propertyId, onProcessed }: { propertyId?: string; onProcessed?: () => void }) {
  const { t } = useT();
  const [docs, setDocs] = useState<Doc[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [drag, setDrag] = useState(false);
  const load = useCallback(() => api(`/documents${propertyId ? `?property_id=${propertyId}` : ""}`).then(setDocs), [propertyId]);
  useEffect(() => {
    load();
  }, [load]);

  async function upload(files: FileList | null) {
    if (!files?.length) return;
    setBusy(true);
    setError(null);
    try {
      for (const f of Array.from(files)) {
        const fd = new FormData();
        fd.append("file", f);
        if (propertyId) fd.append("property_id", propertyId);
        await api("/documents", { method: "POST", form: fd });
      }
      await load();
      onProcessed?.();
    } catch (e: any) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-4">
      <label
        onDragOver={(e) => { e.preventDefault(); setDrag(true); }}
        onDragLeave={() => setDrag(false)}
        onDrop={(e) => { e.preventDefault(); setDrag(false); upload(e.dataTransfer.files); }}
        className={clsx("flex cursor-pointer flex-col items-center justify-center rounded-xl border-2 border-dashed p-8 text-center transition focus-within:ring-2 focus-within:ring-brand-500", drag ? "border-brand-600 bg-brand-50" : "border-slate-300 bg-white hover:bg-slate-50")}>
        {busy ? <Loader2 className="h-6 w-6 animate-spin text-brand-700" /> : <FileUp className="h-6 w-6 text-brand-700" />}
        <p className="mt-2 text-sm font-medium">{busy ? t("Reading and analysing…") : t("Drop a sale deed, EC, RTC / 7/12, Khata or tax receipt")}</p>
        <p className="text-xs text-slate-500">{t("PDF, image or text, up to 15 MB.")} {propertyId ? t("Fields are cross-checked against this property's records.") : t("Attach to a property from its page to cross-check.")}</p>
        <input type="file" className="sr-only" aria-label={t("Upload documents")} multiple accept=".pdf,.png,.jpg,.jpeg,.webp,.txt" onChange={(e) => upload(e.target.files)} />
      </label>
      <ErrorNote error={error} />
      {docs.length === 0 ? <Empty title="No documents yet" /> : docs.map((d) => (
        <div key={d.id} className="card p-4">
          <div className="flex flex-wrap items-start justify-between gap-2">
            <div>
              <p className="font-medium">{d.filename}</p>
              <p className="text-xs text-slate-500">{d.doc_type.replaceAll("_", " ")} · {fmtDate(d.created_at)} · {d.extracted_fields?._extraction_method}
                {!propertyId && d.property_id && <> · <Link className="text-brand-700" href={`/properties/${d.property_id}`}>{t("property")}</Link></>}</p>
            </div>
            <button className="btn-ghost px-2" aria-label={t("Delete")} onClick={async () => { await api(`/documents/${d.id}`, { method: "DELETE" }); load(); }}><Trash2 className="h-4 w-4" /></button>
          </div>
          {d.ai_summary && <p className="mt-2 text-sm text-slate-700">{d.ai_summary}</p>}
          <div className="mt-3 grid gap-4 md:grid-cols-2">
            <dl className="grid grid-cols-[8rem_1fr] gap-y-1 text-xs">
              {Object.entries(d.extracted_fields || {}).filter(([k]) => !k.startsWith("_")).map(([k, v]) => (
                <div key={k} className="contents"><dt className="text-slate-500">{k.replaceAll("_", " ")}</dt><dd className="text-slate-800">{Array.isArray(v) ? v.join(", ") : String(v)}</dd></div>
              ))}
            </dl>
            {d.cross_checks?.length > 0 && (
              <ul className="space-y-1 text-xs">
                {d.cross_checks.map((c, i) => (
                  <li key={i} className={clsx("rounded px-2 py-1", c.status === "match" ? "bg-green-50 text-green-800" : c.status === "mismatch" ? "bg-red-50 text-red-800" : "bg-amber-50 text-amber-800")}>
                    <b>{t(c.field.replaceAll("_", " "))}</b>: {t(c.status.replace("_", " "))}. {t("Document: “{doc}”. Records: “{rec}”.", { doc: c.document_value ?? "-", rec: c.record_value ?? "-" })}
                  </li>
                ))}
              </ul>
            )}
          </div>
        </div>
      ))}
    </div>
  );
}
