"use client";
import clsx from "clsx";
import { useCallback, useEffect, useState } from "react";
import { ExternalLink, FileCheck2, Loader2, RefreshCw, Search } from "lucide-react";
import { api, fmtDate } from "@/lib/api";
import { Empty, ErrorNote, MockBadge, Spinner } from "./ui";
import { msg, useT } from "@/lib/i18n";

type Field = { name: string; label: string; required: boolean; type: string; choices: (string | number)[] | null; from_list: string | null; filled_by_list: string | null };
type Product = { code: string; kind: string; name: string; expected_minutes?: number; address: { list: string; level: string } | null; one_of: string[] | null; price_paise: number; fields: Field[]; defaults: Record<string, string> };
type Options = { mode: string; is_mock: boolean; lookups_live?: boolean; enabled: boolean; state: string; address_query: string; products: Product[]; price_per_document_paise: number };
type Address = { address_id: number; display: string; list: string; level: string };
type Copy = { id: string; product: string; name: string; kind: string; address_display?: string; status: string; outcome?: string | null; failure?: string | null;
  price_paise: number; charged_paise: number; document_id?: string | null; is_mock: boolean; created_at: string;
  facts_status?: "applied" | "needs_review" | null;
  facts?: { owners?: string[]; entries?: unknown[]; cases?: unknown[] } | null };

/** One line on what was read from the copy. */
function factsLine(c: Copy, t: (k: string, p?: Record<string, string | number>) => string): string | null {
  const f = c.facts;
  if (!f) return null;
  if (c.kind === "ROR") return f.owners?.length ? t("Owner: {name}", { name: f.owners.join(", ") }) : null;
  if (c.kind === "EC") return f.entries?.length ? t("{n} entries", { n: f.entries.length }) : t("Nil encumbrance");
  if (c.kind === "COURT_CASES") return f.cases?.length ? t("{n} court cases", { n: f.cases.length }) : t("No cases found");
  if (c.kind === "MUTATION") return t("{n} mutation entries", { n: f.entries?.length ?? 0 });
  return null;
}

const KIND: Record<string, string> = { ROR: msg("Land record"), EC: msg("Encumbrance certificate"), COURT_CASES: msg("Court cases"), MUTATION: msg("Mutation / transactions") };
const rupees = (paise: number) => "₹" + (paise / 100).toLocaleString("en-IN");

/** Reads the {code, message} detail the official-copies API returns. */
function errText(e: unknown): string {
  const text = e instanceof Error ? e.message : String(e);
  try {
    return JSON.parse(text).message || text;
  } catch {
    return text;
  }
}

export default function OfficialCopies({ propertyId, onStored }: { propertyId: string; onStored?: () => void }) {
  const { t } = useT();
  const [opts, setOpts] = useState<Options | null>(null);
  const [copies, setCopies] = useState<Copy[]>([]);
  const [open, setOpen] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const loadCopies = useCallback(() => api<Copy[]>(`/properties/${propertyId}/official-copies`).then(setCopies), [propertyId]);
  useEffect(() => {
    api<Options>(`/properties/${propertyId}/official-copies/options`).then(setOpts).catch((e) => setError(errText(e)));
    loadCopies().catch(() => {});
  }, [propertyId, loadCopies]);

  // Settle orders still running: reading them again is free.
  const pending = copies.filter((c) => c.status === "sending" || c.status === "processing" || (c.outcome === "found" && !c.document_id));
  useEffect(() => {
    if (!pending.length) return;
    const timer = setTimeout(async () => {
      await Promise.all(pending.map((c) => api(`/official-copies/${c.id}/refresh`, { method: "POST" }).catch(() => {})));
      loadCopies();
    }, 10000);
    return () => clearTimeout(timer);
  }, [pending, loadCopies]);

  if (!opts) return error ? <ErrorNote error={error} /> : <Spinner />;
  return (
    <div className="space-y-5">
      <div className="card p-5">
        <div className="flex flex-wrap items-center gap-2">
          <h2 className="text-base font-semibold">{t("Official copies from the government source")}</h2>
          {opts.is_mock && <MockBadge />}
        </div>
        <p className="mt-1 text-sm text-slate-600">
          {t("Get a fresh copy of a land record straight from the state's own system, through our records partner Landeed. Each copy costs {price} if it is found, and nothing if there is no record.", { price: rupees(opts.price_per_document_paise) })}
        </p>
        {opts.is_mock && <p className="mt-2 rounded-lg bg-orange-50 px-3 py-2 text-sm text-orange-900">{opts.lookups_live
          ? t("Village and survey lists come live from Landeed at no cost. Copies are still samples: no paid search is made and nothing is charged.")
          : t("Practice mode: no live search is made and nothing is charged. Files are samples, not government records.")}</p>}
      </div>
      <ErrorNote error={error} />
      {!opts.enabled ? <Empty title={t("Official copies are not turned on.")} /> : opts.products.length === 0 ? (
        <Empty title={t("No official copies are offered for {state} yet.", { state: opts.state })} />
      ) : (
        <div className="grid gap-3 md:grid-cols-2">
          {opts.products.map((p) => (
            <div key={p.code} className={clsx("card p-4", open === p.code && "md:col-span-2")}>
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div>
                  <p className="text-xs font-medium uppercase tracking-wide text-slate-500">{t(KIND[p.kind] ?? p.kind)}</p>
                  <p className="font-medium">{p.name}</p>
                  <p className="text-xs text-slate-500">{t("{price} if found · about {n} min", { price: rupees(p.price_paise), n: p.expected_minutes ?? 3 })}</p>
                </div>
                {open !== p.code && <button className="btn-secondary" onClick={() => setOpen(p.code)}>{t("Request")}</button>}
              </div>
              {open === p.code && (
                <OrderForm propertyId={propertyId} product={p} addressQuery={opts.address_query} isMock={opts.is_mock}
                  onCancel={() => setOpen(null)} onOrdered={() => { setOpen(null); loadCopies().then(() => onStored?.()); }} />
              )}
            </div>
          ))}
        </div>
      )}
      <div className="card overflow-x-auto">
        <h3 className="border-b border-slate-100 px-5 py-3 text-sm font-semibold">{t("Your requests")}</h3>
        {copies.length === 0 ? <p className="p-5 text-sm text-slate-500">{t("No official copies requested for this property yet.")}</p> : (
          <ul className="divide-y divide-slate-100">
            {copies.map((c) => <CopyRow key={c.id} c={c} />)}
          </ul>
        )}
      </div>
    </div>
  );
}

function CopyRow({ c }: { c: Copy }) {
  const { t } = useT();
  const running = c.status === "sending" || c.status === "processing";
  const state = running ? t("Searching the source…") : c.outcome === "found" ? (c.document_id ? t("Found and saved") : t("Found, saving the file…"))
    : c.outcome === "no_record" ? t("No record at the source") : t("Not completed");
  return (
    <li className="flex flex-wrap items-center justify-between gap-3 px-5 py-3 text-sm">
      <div>
        <p className="font-medium">{c.name} {c.is_mock && <MockBadge className="ml-1" />}</p>
        <p className="text-xs text-slate-500">{c.address_display ? `${c.address_display} · ` : ""}{fmtDate(c.created_at)}</p>
        {c.failure && !running && <p className="text-xs text-amber-800">{c.failure}</p>}
        {c.facts_status === "applied" && <p className="text-xs text-emerald-800">{t("Added to the risk check")}{factsLine(c, t) ? ` · ${factsLine(c, t)}` : ""}</p>}
        {c.facts_status === "needs_review" && <p className="text-xs text-amber-800">{t("Couldn't be read automatically. Check the copy yourself.")}</p>}
      </div>
      <div className="flex items-center gap-3">
        <span className={clsx("inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-xs font-medium",
          running ? "bg-slate-100 text-slate-700" : c.outcome === "found" ? "bg-emerald-50 text-emerald-800" : "bg-amber-50 text-amber-900")}>
          {running && <Loader2 className="h-3 w-3 animate-spin" />} {state}
        </span>
        <span className="text-xs tabular-nums text-slate-600">{c.is_mock ? t("Sample, no charge") : t("Charged {amount}", { amount: rupees(c.charged_paise) })}</span>
        {c.document_id && <a className="btn-secondary py-1" href={`/api/official-copies/${c.id}/file`} target="_blank" rel="noopener"><ExternalLink className="h-4 w-4" /> {t("Open copy")}</a>}
      </div>
    </li>
  );
}

function OrderForm({ propertyId, product, addressQuery, isMock, onCancel, onOrdered }:
  { propertyId: string; product: Product; addressQuery: string; isMock: boolean; onCancel: () => void; onOrdered: () => void }) {
  const { t } = useT();
  const [q, setQ] = useState(addressQuery);
  const [found, setFound] = useState<{ match: string; address: Address | null; candidates: Address[]; message?: string | null } | null>(null);
  const [address, setAddress] = useState<Address | null>(null);
  const [fields, setFields] = useState<Record<string, string>>(product.defaults);
  const [lists, setLists] = useState<Record<string, { value: string; label: string; fields?: Record<string, string> }[]>>({});
  const [agree, setAgree] = useState(false);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const needsAddress = !!product.address;

  async function findAddress() {
    setBusy("address");
    setError(null);
    try {
      const r = await api(`/properties/${propertyId}/official-copies/addresses?product=${encodeURIComponent(product.code)}&q=${encodeURIComponent(q)}`);
      setFound(r);
      setAddress(r.match === "unique" ? r.address : null);
    } catch (e) {
      setError(errText(e));
    } finally {
      setBusy(null);
    }
  }

  async function loadList(f: Field) {
    if (!f.from_list) return;
    setBusy(f.name);
    setError(null);
    try {
      const params = new URLSearchParams({ product: product.code, list: f.from_list });
      if (address) params.set("address_id", String(address.address_id));
      const typed = product.fields.find((x) => x.filled_by_list === f.from_list)?.name;
      const hint = typed ? fields[typed] : fields[f.name];
      if (hint) params.set("q", hint);
      const r = await api(`/properties/${propertyId}/official-copies/pick-list?${params}`);
      setLists((l) => ({ ...l, [f.name]: r.options }));
    } catch (e) {
      setError(errText(e));
    } finally {
      setBusy(null);
    }
  }

  function pick(f: Field, value: string) {
    const opt = lists[f.name]?.find((o) => o.value === value);
    setFields((cur) => ({ ...cur, [f.name]: value, ...(opt?.fields || {}) }));
  }

  async function order() {
    setBusy("order");
    setError(null);
    try {
      await api("/official-copies", { method: "POST", body: { property_id: propertyId, product: product.code, address_id: address?.address_id ?? null,
        address_display: address?.display ?? null, fields, confirm_price_paise: product.price_paise } });
      onOrdered();
    } catch (e) {
      setError(errText(e));
    } finally {
      setBusy(null);
    }
  }

  const ready = (!needsAddress || address) && agree;
  return (
    <div className="mt-4 space-y-4 border-t border-slate-100 pt-4">
      {needsAddress && (
        <div>
          <label htmlFor={`addr-${product.code}`} className="label">{t("Village, as the source lists it")}</label>
          <div className="flex gap-2">
            <input id={`addr-${product.code}`} className="input" value={q} onChange={(e) => setQ(e.target.value)} onKeyDown={(e) => e.key === "Enter" && findAddress()} />
            <button className="btn-secondary shrink-0" onClick={findAddress} disabled={!q.trim() || busy === "address"}>
              {busy === "address" ? <Loader2 className="h-4 w-4 animate-spin" /> : <Search className="h-4 w-4" />} {t("Find")}
            </button>
          </div>
          {found && found.match === "none" && <p className="mt-1 text-xs text-amber-800">{found.message || t("No village matched. Try the village, taluk and district names.")}</p>}
          {found && found.candidates.length > 0 && (
            <fieldset className="mt-2 space-y-1">
              <legend className="text-xs text-slate-600">{t("Choose the right village")}</legend>
              {found.candidates.map((c) => (
                <label key={c.address_id} className="flex items-center gap-2 text-sm">
                  <input type="radio" name={`cand-${product.code}`} checked={address?.address_id === c.address_id} onChange={() => setAddress(c)} /> {c.display}
                </label>
              ))}
            </fieldset>
          )}
          {address && <p className="mt-1 flex items-center gap-1 text-xs text-emerald-800"><FileCheck2 className="h-3.5 w-3.5" /> {address.display}</p>}
        </div>
      )}
      <div className="grid gap-3 sm:grid-cols-2">
        {product.fields.map((f) => (
          <div key={f.name}>
            <label htmlFor={`${product.code}-${f.name}`} className="label">{f.label}{f.required ? " *" : ""}</label>
            {f.choices ? (
              <select id={`${product.code}-${f.name}`} className="input" value={fields[f.name] ?? ""} onChange={(e) => setFields({ ...fields, [f.name]: e.target.value })}>
                <option value="">-</option>
                {f.choices.map((c) => <option key={String(c)} value={String(c)}>{String(c)}</option>)}
              </select>
            ) : lists[f.name] ? (
              <select id={`${product.code}-${f.name}`} className="input" value={fields[f.name] ?? ""} onChange={(e) => pick(f, e.target.value)}>
                <option value="">{t("Choose…")}</option>
                {lists[f.name].map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
              </select>
            ) : (
              <div className="flex gap-2">
                <input id={`${product.code}-${f.name}`} className="input" type={f.type === "date" ? "date" : "text"} value={fields[f.name] ?? ""}
                  onChange={(e) => setFields({ ...fields, [f.name]: e.target.value })} />
                {f.from_list && (
                  <button className="btn-secondary shrink-0" onClick={() => loadList(f)} disabled={busy === f.name || (needsAddress && !address)}>
                    {busy === f.name ? <Loader2 className="h-4 w-4 animate-spin" /> : <RefreshCw className="h-4 w-4" />} {t("Show list")}
                  </button>
                )}
              </div>
            )}
          </div>
        ))}
      </div>
      {product.one_of && <p className="text-xs text-slate-500">{t("Fill in at least one of the marked numbers.")}</p>}
      <label className="flex items-start gap-2 text-sm">
        <input type="checkbox" className="mt-1" checked={agree} onChange={(e) => setAgree(e.target.checked)} />
        <span>{isMock ? t("Practice mode: this makes no live search and costs nothing.")
          : t("I understand this searches the government source now and costs {price} if the record is found. Nothing is charged if there is no record.", { price: rupees(product.price_paise) })}</span>
      </label>
      <ErrorNote error={error} />
      <div className="flex flex-wrap gap-2">
        <button className="btn-primary" onClick={order} disabled={!ready || busy === "order"}>
          {busy === "order" ? <Loader2 className="h-4 w-4 animate-spin" /> : <FileCheck2 className="h-4 w-4" />}
          {isMock ? t("Get sample copy") : t("Get official copy ({price})", { price: rupees(product.price_paise) })}
        </button>
        <button className="btn-secondary" onClick={onCancel}>{t("Cancel")}</button>
      </div>
    </div>
  );
}
