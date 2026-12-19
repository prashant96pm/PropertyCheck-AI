"use client";
import clsx from "clsx";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import {
  AlertOctagon, BadgeCheck, Bot, CheckCircle2, Download, Eye, EyeOff, FileText, GitBranch, Landmark, Loader2, RefreshCw, Scale, ShieldCheck, Upload, UserCheck, XCircle,
} from "lucide-react";
import { api, fmtDate, inr, sqmToSqft } from "@/lib/api";
import type { Assessment, LandRecord, Property, TitleChain } from "@/lib/types";
import { useAuth } from "@/components/auth";
import { Empty, ErrorNote, GradeBadge, MockBadge, MockBanner, RiskGauge, SEVERITY_STYLE, Spinner } from "@/components/ui";
import PropertyMap from "@/components/MapLazy";
import ChatPanel from "@/components/ChatPanel";
import DocumentUploader from "@/components/DocumentUploader";
import OfficialCopies from "@/components/OfficialCopies";
import { isLang, languageLabel, loc, msg, useT } from "@/lib/i18n";
import { factorDetail, localSummary } from "@/lib/report-text";

const TABS = [
  ["overview", "Overview", ShieldCheck], ["records", "Records", FileText], ["chain", "Title chain", GitBranch], ["encumbrances", "Encumbrances & litigation", Landmark],
  ["verify", "Verify owner", UserCheck], ["official", "Official copies", BadgeCheck], ["documents", "Documents", Upload], ["ask", "Ask BhuVani", Bot],
] as const;

const VERDICT: Record<string, { label: string; sub: string; cls: string; icon: any }> = {
  CLEAR: { label: "Go", sub: "Clear title", cls: "text-green-800 bg-green-50 ring-green-600/20", icon: CheckCircle2 },
  CONDITIONAL: { label: "Go with conditions", sub: "Proceed with conditions", cls: "text-amber-800 bg-amber-50 ring-amber-600/20", icon: AlertOctagon },
  NOT_RECOMMENDED: { label: "No-go", sub: "Not recommended", cls: "text-red-800 bg-red-50 ring-red-600/20", icon: XCircle },
};

/** What the buyer or lender should get done for each issue. Shown as a "before you proceed" checklist. */
const CONDITIONS: Record<string, string> = {
  CHAIN_BREAK: "Get the broken link in the title chain explained and documented by a lawyer.",
  OWNER_MISMATCH: "Ask the seller to complete mutation so the revenue record shows their name.",
  MUTATION_PENDING: "Get the pending mutation certified before registration.",
  KHATA_MISMATCH: "Get the municipal record (khata) transferred to the seller's name.",
  ACTIVE_MORTGAGE: "Get the lender's no-dues letter and a registered release deed before paying.",
  PENDING_LITIGATION: "Wait for the court case to be resolved, or get a lawyer's opinion on its impact.",
  GOVT_LAND: "Do not proceed until the Tahsildar confirms the land is not government land.",
  TAX_DUES: "Ask the seller to clear property tax arrears and share the receipt.",
  SHORT_CHAIN: "Collect older deeds so the title can be traced for 30 years.",
  EC_NOT_CHECKED: "Get a certified EC from the Sub-Registrar for the last 30 years.",
  LITIGATION_NOT_CHECKED: "Search eCourts for cases against the owners.",
  AGRI_LAND: "Check that you're eligible to buy agricultural land in this state, and get conversion if needed.",
  FRAUD_SELLER_NOT_OWNER: "Verify the seller's identity and ownership documents in person.",
  FRAUD_UNDERVALUED: "Ask why the declared price was far below the guideline value.",
  FRAUD_GPA_SALE: "Check that the power of attorney was registered and valid on the deed date.",
  FRAUD_SOLD_WHILE_MORTGAGED: "Confirm the earlier mortgage was cleared and the lender agreed to the sale.",
  FRAUD_RAPID_RESALE: "Ask the seller to explain the quick resale and check the earlier deeds.",
  FRAUD_DUPLICATE_DEED: "Get certified copies of both deeds with the same number from the Sub-Registrar.",
  FRAUD_DOC_MISMATCH: "Resolve the mismatch between your document and the official record.",
};

const METHOD: Record<string, string> = { rules: msg("rules-based"), gemini: "Gemini" };

/** Labels for the fields records carry; a field not listed here shows its own name. */
const FIELD: Record<string, string> = {
  period: msg("Period"), entries: msg("Entries"), nil_encumbrance: msg("Nil encumbrance"), date: msg("Date"), nature: msg("Nature"),
  executant: msg("Executant"), claimant: msg("Claimant"), document_no: msg("Document no."), consideration_inr: msg("Consideration"),
  market_value_inr: msg("Market value"), survey_no: msg("Survey no."), village: msg("Village"), owner: msg("Owner"), extent_sqm: msg("Extent (sq.m)"),
  land_classification: msg("Land classification"), cultivation: msg("Cultivation"), liabilities: msg("Liabilities"), mutation_no: msg("Mutation no."),
  government_land: msg("Government land"), khata_no: msg("Khata no."), assessment_year: msg("Assessment year"), property_tax_due_inr: msg("Property tax due"),
  site_area_sqm: msg("Site area (sq.m)"), registration_date: msg("Registration date"), vendor: msg("Vendor"), purchaser: msg("Purchaser"),
  stamp_duty_paid_on_inr: msg("Stamp duty paid on"), schedule: msg("Schedule"), from: msg("From"), to: msg("To"), basis: msg("Basis"), status: msg("Status"),
  area_sqm: msg("Area (sq.m)"), boundaries: msg("Boundaries"), north: msg("North"), south: msg("South"), east: msg("East"), west: msg("West"),
};

/** Record fields and values in the reader's language: dates, yes/no, money, and names through the glossary. */
function useRecordText() {
  const { t } = useT();
  const field = (k: string) => (FIELD[k] ? t(FIELD[k]) : k.replaceAll("_", " "));
  const value = (k: string, x: unknown): string => {
    if (x == null || x === "") return "-";
    if (typeof x === "boolean") return t(x ? "Yes" : "No");
    if (typeof x === "number") return k.includes("inr") ? inr(x) : x.toLocaleString("en-IN");
    const s = String(x);
    if (/^\d{4}-\d{2}-\d{2}$/.test(s)) return fmtDate(s);
    const per = s.match(/^(\d{4}-\d{2}-\d{2}) to (\d{4}-\d{2}-\d{2})$/);
    if (per) return t("{from} to {to}", { from: fmtDate(per[1]), to: fmtDate(per[2]) });
    const sch = s.match(/^All that piece of land in Sy\. No\. (.+?), (.+), measuring ([\d.]+) sq\.m\.$/);
    if (sch) return t("All that piece of land in Sy. No. {s}, {v}, measuring {a} sq.m.", { s: sch[1], v: loc(sch[2]), a: sch[3] });
    if (k === "status") return t(s);
    return loc(s);
  };
  return { field, value };
}

const CORE_DOCS = [["EC", "Encumbrance Certificate (EC)"], ["ROR", "Record of Rights"], ["KHATA", "Khata / property card"],
  ["SALE_DEED", "Sale deed"], ["MUTATION", "Mutation extract"], ["SURVEY_SKETCH", "Survey sketch"]] as const;
const NON_ROR = new Set(["EC", "KHATA", "SALE_DEED", "MUTATION", "SURVEY_SKETCH"]);
const matchesDoc = (r: LandRecord, doc: string) => (doc === "ROR" ? !NON_ROR.has(r.record_type) : r.record_type === doc);

export default function PropertyPage() {
  const { id } = useParams<{ id: string }>();
  const { user } = useAuth();
  const [tab, setTab] = useState<string>("overview");
  const [data, setData] = useState<{ property: Property; assessment: Assessment | null; watching: boolean; state_info: any } | null>(null);
  const [records, setRecords] = useState<LandRecord[]>([]);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [focusDoc, setFocusDoc] = useState<string | null>(null);
  const { t, lang, setLang } = useT();
  useEffect(() => {
    const doc = new URLSearchParams(window.location.search).get("doc");
    if (doc && doc !== "FULL") {
      setFocusDoc(doc);
      setTab("records");
    }
  }, []);

  const load = useCallback(async () => {
    const [d, r] = await Promise.all([api(`/properties/${id}`), api(`/properties/${id}/records`)]);
    setData(d);
    setRecords(r.records);
  }, [id]);
  useEffect(() => {
    load().catch((e) => setError(e.message));
  }, [load]);

  async function action(name: string, fn: () => Promise<any>) {
    setBusy(name);
    setError(null);
    setNotice(null);
    try {
      await fn();
    } catch (e: any) {
      setError(e.message);
    } finally {
      setBusy(null);
    }
  }

  if (error && !data) return <ErrorNote error={error} />;
  if (!data) return <Spinner />;
  const { property: p, assessment: a, state_info } = data;

  const assess = () => action("assess", async () => { await api(`/properties/${id}/assess`, { method: "POST" }); await load(); });
  const refresh = () => action("refresh", async () => { await api(`/properties/${id}/refresh`, { method: "POST" }); await api(`/properties/${id}/assess`, { method: "POST" }); await load(); });
  const toggleWatch = () => action("watch", async () => { await api(`/watchlist/${id}`, { method: data.watching ? "DELETE" : "POST" }); await load(); });
  const report = () => action("report", async () => {
    const r = await api(`/properties/${id}/reports`, { method: "POST" });
    window.open(`/api/reports/${r.id}/pdf?lang=${lang}`, "_blank");
    setNotice(t("Report generated. It's also saved under Reports."));
  });
  const addCase = () => action("case", async () => {
    const name = window.prompt(t("Applicant / client name"), p.current_owner || "");
    if (!name) return;
    const amt = window.prompt(t("Loan amount in INR (optional)"), "");
    await api("/org/cases", { method: "POST", body: { property_id: id, applicant_name: name, amount_inr: amt ? Number(amt.replace(/[^0-9]/g, "")) : null } });
    setNotice(t("Added to your workspace cases."));
  });

  return (
    <div>
      <div className="mb-5 flex flex-wrap items-start justify-between gap-4">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <h1 className="text-2xl font-semibold tracking-tight">{t("Sy. No. {n}", { n: p.survey_no })}, {loc(p.village)}</h1>
            {p.is_mock && <MockBadge />}
          </div>
          <p className="mt-1 text-sm text-slate-500">{loc(p.taluk)}, {loc(p.district)}, {loc(p.state)} · ULPIN {p.ulpin || "-"} · {t("Khata")} {p.khata_no || "-"}</p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button className="btn-secondary" onClick={toggleWatch} disabled={!!busy}>{data.watching ? <><EyeOff className="h-4 w-4" /> {t("Unwatch")}</> : <><Eye className="h-4 w-4" /> {t("Watch")}</>}</button>
          <button className="btn-secondary" onClick={refresh} disabled={!!busy}>{busy === "refresh" ? <Loader2 className="h-4 w-4 animate-spin" /> : <RefreshCw className="h-4 w-4" />} {t("Refresh records")}</button>
          {user?.organization && <button className="btn-secondary" onClick={addCase} disabled={!!busy}><Scale className="h-4 w-4" /> {t("Add to case")}</button>}
          <button className="btn-primary" onClick={report} disabled={!!busy}>{busy === "report" ? <Loader2 className="h-4 w-4 animate-spin" /> : <Download className="h-4 w-4" />} {t("Verification report")}</button>
        </div>
      </div>
      {(() => {
        const local = (state_info?.languages || []).find((l: string) => l !== "en" && isLang(l));
        return local && local !== lang ? (
          <button className="mb-3 text-sm font-medium text-brand-700 hover:underline" onClick={() => {
            setLang(local);
            api("/auth/me", { method: "PATCH", body: { preferred_language: local } }).catch(() => {});
          }}>{t("View this page in {lang}", { lang: languageLabel(local) })}</button>
        ) : null;
      })()}
      <DocTracker records={records} stateInfo={state_info} onOpen={(doc) => { setFocusDoc(doc); setTab("records"); }} />
      {p.is_mock && <div className="mb-4"><MockBanner /></div>}
      {!p.is_mock && <CoverageNote checked={p.datasets_checked} source={p.data_source} />}
      <ErrorNote error={error} />
      {notice && <div className="mb-4 rounded-lg bg-brand-50 px-3 py-2 text-sm text-brand-800">{notice} <Link href="/reports" className="underline">{t("View reports")}</Link></div>}

      <div role="tablist" aria-label={t("Property sections")} className="mb-5 flex gap-1 overflow-x-auto border-b border-slate-200">
        {TABS.map(([key, label, Icon]) => (
          <button key={key} role="tab" aria-selected={tab === key} onClick={() => setTab(key)} className={clsx("flex shrink-0 items-center gap-2 border-b-2 px-3 py-2 text-sm font-medium",
            tab === key ? "border-brand-700 text-brand-800" : "border-transparent text-slate-500 hover:text-slate-800")}>
            <Icon className="h-4 w-4" /> {t(label)}
          </button>
        ))}
      </div>

      {tab === "overview" && <Overview p={p} a={a} assess={assess} busy={busy === "assess"} stateInfo={state_info} />}
      {tab === "records" && <Records key={focusDoc || "all"} records={records} focusDoc={focusDoc} />}
      {tab === "chain" && <ChainTab id={id} />}
      {tab === "encumbrances" && <EncLit id={id} />}
      {tab === "verify" && <Verify id={id} owner={p.current_owner} />}
      {tab === "official" && <OfficialCopies propertyId={id} onStored={() => setNotice(t("Official copy saved to this property's documents. Re-run the assessment to include it."))} />}
      {tab === "documents" && <DocumentUploader propertyId={id} onProcessed={() => setNotice(t("Document processed. Re-run the assessment to include its cross-checks."))} />}
      {tab === "ask" && <ChatPanel propertyId={id} />}
    </div>
  );
}

function Overview({ p, a, assess, busy, stateInfo }: { p: Property; a: Assessment | null; assess: () => void; busy: boolean; stateInfo: any }) {
  const V = a ? VERDICT[a.verdict] : null;
  const { t, tf, tx, has } = useT();
  const detail = (code: string, params: Record<string, any> | undefined, fallback: string) => factorDetail(tx, code, params, fallback);
  const summary = a ? localSummary(a, tx, tf, has) : null;
  return (
    <div className="grid gap-6 lg:grid-cols-[1.4fr_1fr]">
      <div className="space-y-6">
        <div className="card p-5">
          {!a ? (
            <Empty title={t("Not assessed yet")}><button className="btn-primary mt-2" onClick={assess} disabled={busy}>{t("Run risk assessment")}</button></Empty>
          ) : (
            <>
              <div className="flex flex-wrap items-center gap-6">
                <RiskGauge score={a.score} grade={a.grade} />
                <div className="flex-1 space-y-2">
                  {V && (
                    <div className={clsx("inline-flex items-center gap-3 rounded-xl px-4 py-2.5 ring-1 ring-inset", V.cls)}>
                      <V.icon className="h-6 w-6" />
                      <span><span className="block text-lg font-bold leading-tight">{t(V.label)}</span><span className="text-xs opacity-80">{t(V.sub)}</span></span>
                    </div>
                  )}
                  <div className="flex flex-wrap gap-3 text-xs text-slate-500">
                    <GradeBadge grade={a.grade} />
                    <span>{t("Data completeness {pct}%", { pct: Math.round(a.confidence * 100) })}</span>
                    <span>{t("Method: {m}", { m: t(METHOD[a.method] ?? a.method) })}</span>
                    <span>{fmtDate(a.created_at)}</span>
                  </div>
                  <button className="btn-ghost -ml-3 text-xs" onClick={assess} disabled={busy}>{busy ? <Loader2 className="h-3 w-3 animate-spin" /> : <RefreshCw className="h-3 w-3" />} {t("Re-run assessment")}</button>
                </div>
              </div>
              <p className="mt-4 rounded-lg bg-slate-50 p-3 text-sm leading-relaxed text-slate-700">{summary}</p>
            </>
          )}
        </div>
        {a && <Conditions a={a} />}
        {a && (
          <div className="card">
            <div className="border-b border-slate-100 px-5 py-3 font-semibold">{t("Risk factors ({n})", { n: a.factors.length })}</div>
            {a.factors.length === 0 ? <p className="p-5 text-sm text-slate-500">{t("No risk factors found in the available records.")}</p> : (
              <ul className="divide-y divide-slate-100">
                {a.factors.map((f, i) => (
                  <li key={i} className="flex gap-3 px-5 py-3">
                    <span className={clsx("h-fit shrink-0 rounded px-2 py-0.5 text-[11px] font-semibold uppercase", SEVERITY_STYLE[f.severity])}>{tx(`severity.${f.severity}`, undefined, f.severity)}</span>
                    <div className="min-w-0">
                      <p className="text-sm font-medium">{tf(f.code, f.title)} <span className="text-xs font-normal text-slate-500">+{f.points}</span></p>
                      <p className="text-sm text-slate-600">{detail(f.code, f.params, f.detail)}</p>
                      {f.evidence?.filter((e: any) => e && e.reference).length > 0 && (
                        <p className="mt-1 text-xs text-slate-500">{t("Source")}: {f.evidence.filter((e: any) => e && e.reference).map((e: any) => `${loc(e.local_name || e.record_type)} ${e.reference}`).join("; ")}</p>
                      )}
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </div>
        )}
      </div>
      <div className="space-y-6">
        <PropertyMap properties={[p]} height={300} />
        <div className="card p-5">
          <h3 className="mb-3 font-semibold">{t("Property")}</h3>
          <dl className="grid grid-cols-[8rem_1fr] gap-y-2 text-sm">
            {[["Owner of record", loc(p.current_owner)], ["Address", loc(p.address)], ["Land use", loc(p.land_use)], ["Area", t("{m} sq.m ({f} sq.ft)", { m: p.area_sqm?.toLocaleString("en-IN"), f: sqmToSqft(p.area_sqm) })],
              ["Pincode", p.pincode], ["Record of rights", loc(stateInfo?.ror_name)], ["Revenue portal", loc(stateInfo?.revenue_portal)], ["Registration", loc(stateInfo?.registration_portal)],
              ["Source", p.is_mock ? t("Sample data") : loc(p.data_source)], ["Refreshed", fmtDate(p.last_refreshed_at)]].map(([k, v]) => (
              <div key={k as string} className="contents"><dt className="text-slate-500">{t(k as string)}</dt><dd className="text-slate-800">{v || "-"}</dd></div>
            ))}
          </dl>
        </div>
        {a && a.fraud_signals.length > 0 && (
          <div className="card border-red-200 p-5">
            <h3 className="mb-2 flex items-center gap-2 font-semibold text-red-800"><AlertOctagon className="h-4 w-4" /> {t("Fraud signals")}</h3>
            <ul className="space-y-2 text-sm">{a.fraud_signals.map((f, i) => <li key={i}><b className="text-xs">{tf(`FRAUD_${f.code}`, f.code.replaceAll("_", " "))}</b>: {detail(`FRAUD_${f.code}`, f.params, f.detail)}</li>)}</ul>
          </div>
        )}
      </div>
    </div>
  );
}

function Records({ records, focusDoc }: { records: LandRecord[]; focusDoc?: string | null }) {
  const { t } = useT();
  const [open, setOpen] = useState<string | null>((focusDoc && records.find((r) => matchesDoc(r, focusDoc))?.id) || records[0]?.id || null);
  return (
    <div className="grid gap-4 lg:grid-cols-[18rem_1fr]">
      <ul className="card divide-y divide-slate-100 self-start">
        {records.map((r) => (
          <li key={r.id}>
            <button onClick={() => setOpen(r.id)} className={clsx("w-full px-4 py-3 text-left", open === r.id ? "bg-brand-50" : "hover:bg-slate-50")}>
              <p className="text-sm font-medium">{loc(r.local_name)}</p>
              <p className="text-xs text-slate-500">{r.source_reference} · <span className="text-green-700">{t(r.status === "ready" ? "Ready" : r.status)}</span></p>
            </button>
          </li>
        ))}
      </ul>
      {records.filter((r) => r.id === open).map((r) => (
        <div key={r.id} className="card p-5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="text-lg font-semibold">{loc(r.local_name)}</h3>
            {r.is_mock && <MockBadge />}
          </div>
          <p className="mt-1 text-xs text-slate-500">{t("Issuing office")}: {loc(r.source_office)} · {t("Ref")} {r.source_reference} · {t("Retrieved")} {fmtDate(r.retrieved_at)}{r.period_from && ` · ${t("Period {from} to {to}", { from: fmtDate(r.period_from), to: fmtDate(r.period_to) })}`}</p>
          <div className="mt-4"><RecordData data={r.data} /></div>
        </div>
      ))}
    </div>
  );
}

function RecordData({ data }: { data: Record<string, any> }) {
  const { t } = useT();
  const { field, value } = useRecordText();
  const entries = Object.entries(data).filter(([k]) => k !== "disclaimer" && k !== "polygon");
  return (
    <div className="space-y-4">
      {entries.map(([k, v]) => Array.isArray(v) && v.length && typeof v[0] === "object" ? (
        <div key={k} className="overflow-x-auto">
          <p className="mb-1 text-xs font-semibold uppercase text-slate-500">{field(k)}</p>
          <table className="w-full rounded border border-slate-200">
            <thead className="bg-slate-50"><tr>{Object.keys(v[0]).map((h) => <th key={h} className="th">{field(h)}</th>)}</tr></thead>
            <tbody className="divide-y divide-slate-100">{v.map((row: any, i: number) => <tr key={i}>{Object.entries(row).map(([c, x]) => <td key={c} className="td">{value(c, x)}</td>)}</tr>)}</tbody>
          </table>
        </div>
      ) : null)}
      <dl className="grid gap-x-6 gap-y-2 text-sm sm:grid-cols-[12rem_1fr]">
        {entries.filter(([, v]) => !(Array.isArray(v) && v.length && typeof v[0] === "object")).map(([k, v]) => (
          <div key={k} className="contents">
            <dt className="text-slate-500">{field(k)}</dt>
            <dd className="text-slate-800">{typeof v === "object" && v !== null ? (Array.isArray(v) ? v.map((x) => value(k, x)).join(", ") || t("None") : Object.entries(v).map(([a, b]) => `${field(a)}: ${value(a, b)}`).join(" · ")) : value(k, v)}</dd>
          </div>
        ))}
      </dl>
      {data.disclaimer && <p className="rounded bg-orange-50 p-2 text-xs text-orange-800">{t(data.disclaimer)}</p>}
    </div>
  );
}

function ChainTab({ id }: { id: string }) {
  const { t } = useT();
  const [years, setYears] = useState(30);
  const [c, setC] = useState<TitleChain | null>(null);
  useEffect(() => {
    api(`/properties/${id}/title-chain?years=${years}`).then(setC);
  }, [id, years]);
  if (!c) return <Spinner />;
  return (
    <div className="grid gap-6 lg:grid-cols-[1fr_20rem]">
      <div className="card p-5">
        <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
          <h3 className="font-semibold">{t("Ownership timeline")}</h3>
          <select aria-label={t("Search period")} className="input w-auto" value={years} onChange={(e) => setYears(Number(e.target.value))}>
            {[13, 30, 40].map((y) => <option key={y} value={y}>{t("{y}-year search", { y })}</option>)}
          </select>
        </div>
        <ol className="relative ml-3 border-l-2 border-slate-200">
          {[...c.links].reverse().map((l) => (
            <li key={l.seq} className="mb-6 ml-6">
              <span className={clsx("absolute -left-[9px] mt-1 h-4 w-4 rounded-full ring-4 ring-white", l.continuous ? "bg-brand-600" : "bg-red-600")} />
              <p className="text-xs text-slate-500">{fmtDate(l.date)} · {loc(l.type)}</p>
              <p className="text-sm font-medium">{loc(l.from)} → {loc(l.to)}</p>
              <p className="text-xs text-slate-500">{t("Deed")} {l.deed_no} · {loc(l.office)}{l.consideration_inr ? ` · ${inr(l.consideration_inr)}` : ""}{l.guideline_value_inr ? ` (${t("guideline {v}", { v: inr(l.guideline_value_inr) })})` : ""}</p>
              <div className="mt-1 flex gap-2">
                {!l.continuous && <span className="rounded bg-red-100 px-1.5 text-[11px] font-semibold text-red-800">{t("CHAIN BREAK: seller is not the prior owner")}</span>}
                {!l.mutated && <span className="rounded bg-amber-100 px-1.5 text-[11px] font-semibold text-amber-800">{t("Mutation pending")}</span>}
              </div>
            </li>
          ))}
        </ol>
      </div>
      <div className="card space-y-3 self-start p-5 text-sm">
        <h3 className="font-semibold">{t("Chain summary")}</h3>
        <p>{t("Completeness")} <b>{c.completeness_score}/100</b></p>
        <p>{t("{n} transfers since {date}", { n: c.total_transfers, date: fmtDate(c.covered_from) })}</p>
        <p>{c.covers_window ? t("✓ Covers the {y}-year window (from {date})", { y: c.years_requested, date: fmtDate(c.window_start) }) : t("✗ Does not cover the {y}-year window (from {date})", { y: c.years_requested, date: fmtDate(c.window_start) })}</p>
        <p>{c.breaks.length === 0 ? t("✓ No breaks in the chain") : t("✗ {n} break(s)", { n: c.breaks.length })}</p>
        <p>{c.owner_consistent === false ? t("✗ RoR shows {ror}, last deed conveys to {deed}", { ror: loc(c.current_owner_per_ror), deed: loc(c.current_owner_per_chain) }) : t("✓ RoR owner matches last purchaser")}</p>
        {c.long_gaps.length > 0 && <p>{t("{n} long gap(s) between transfers", { n: c.long_gaps.length })}</p>}
        {c.is_mock && <MockBadge />}
      </div>
    </div>
  );
}

function EncLit({ id }: { id: string }) {
  const { t, tx } = useT();
  const [e, setE] = useState<any[] | null>(null);
  const [l, setL] = useState<any[] | null>(null);
  useEffect(() => {
    api(`/properties/${id}/encumbrances`).then((r) => setE(r.items));
    api(`/properties/${id}/litigation`).then((r) => setL(r.items));
  }, [id]);
  if (!e || !l) return <Spinner />;
  return (
    <div className="grid gap-6 lg:grid-cols-2">
      <div className="card overflow-x-auto">
        <div className="border-b border-slate-100 px-5 py-3 font-semibold">{t("Encumbrances (from EC)")}</div>
        {e.length === 0 ? <p className="p-5 text-sm text-slate-500">{t("Nil encumbrance in the EC period.")}</p> : (
          <table className="w-full"><thead className="bg-slate-50"><tr><th className="th">{t("Charge")}</th><th className="th">{t("Amount")}</th><th className="th">{t("Period")}</th><th className="th">{t("Status")}</th></tr></thead>
            <tbody className="divide-y divide-slate-100">{e.map((x) => (
              <tr key={x.id}><td className="td">{tx(`kind.${x.kind}`, undefined, x.kind)} · {loc(x.holder)}<div className="text-xs text-slate-500">{x.deed_no}</div></td><td className="td">{inr(x.amount_inr)}</td>
                <td className="td text-xs">{fmtDate(x.created_on)} → {x.released_on ? fmtDate(x.released_on) : "-"}</td>
                <td className="td"><span className={clsx("rounded px-1.5 py-0.5 text-xs font-semibold", x.status === "active" ? "bg-orange-100 text-orange-800" : "bg-slate-100 text-slate-600")}>{t(x.status)}</span></td></tr>
            ))}</tbody></table>
        )}
      </div>
      <div className="card overflow-x-auto">
        <div className="border-b border-slate-100 px-5 py-3 font-semibold">{t("Litigation")}</div>
        {l.length === 0 ? <p className="p-5 text-sm text-slate-500">{t("No cases found in the courts checked.")}</p> : (
          <table className="w-full"><thead className="bg-slate-50"><tr><th className="th">{t("Case")}</th><th className="th">{t("Parties")}</th><th className="th">{t("Status")}</th></tr></thead>
            <tbody className="divide-y divide-slate-100">{l.map((x) => (
              <tr key={x.id}><td className="td">{x.case_no}<div className="text-xs text-slate-500">{loc(x.case_type)}<br />{loc(x.court)}</div></td><td className="td">{loc(x.parties)}</td>
                <td className="td"><span className={clsx("rounded px-1.5 py-0.5 text-xs font-semibold", x.status === "pending" ? "bg-red-100 text-red-800" : "bg-slate-100 text-slate-600")}>{t(x.status)}</span>
                  {x.next_hearing && <div className="mt-1 text-xs text-slate-500">{t("Next hearing")}: {fmtDate(x.next_hearing)}</div>}</td></tr>
            ))}</tbody></table>
        )}
      </div>
    </div>
  );
}

function Verify({ id, owner }: { id: string; owner?: string }) {
  const { t, tx } = useT();
  const [name, setName] = useState("");
  const [r, setR] = useState<any>(null);
  const [busy, setBusy] = useState(false);
  async function go(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    try {
      setR(await api(`/properties/${id}/verify-owner`, { method: "POST", body: { claimed_owner: name } }));
    } finally {
      setBusy(false);
    }
  }
  const color = r?.result === "MATCH" ? "text-green-800 bg-green-50" : r?.result === "PARTIAL" ? "text-amber-800 bg-amber-50" : "text-red-800 bg-red-50";
  return (
    <div className="card max-w-2xl p-5">
      <h3 className="font-semibold">{t("Ownership verification")}</h3>
      <p className="mt-1 text-sm text-slate-500">{t("Check the seller's or borrower's name against the RoR, the municipal record and the latest deed.")}</p>
      <form onSubmit={go} className="mt-4 flex gap-2">
        <input className="input" required minLength={2} placeholder={t("e.g. {name}", { name: loc(owner) })} aria-label={t("Name to verify")} value={name} onChange={(e) => setName(e.target.value)} />
        <button className="btn-primary" disabled={busy}>{busy ? <Loader2 className="h-4 w-4 animate-spin" /> : <UserCheck className="h-4 w-4" />} {t("Verify")}</button>
      </form>
      {r && (
        <div className="mt-5">
          <p className={clsx("inline-block rounded-lg px-3 py-1.5 text-sm font-semibold", color)}>{tx(`verify.${r.result}`, undefined, r.result.replace("_", " "))} · {t("best similarity {pct}%", { pct: Math.round(r.match_score * 100) })}</p>
          <table className="mt-3 w-full"><thead className="bg-slate-50"><tr><th className="th">{t("Source")}</th><th className="th">{t("Owner of record")}</th><th className="th">{t("Similarity")}</th></tr></thead>
            <tbody className="divide-y divide-slate-100">{r.checks.map((c: any) => (
              <tr key={c.source}><td className="td">{loc(c.source)}</td><td className="td">{loc(c.owner_of_record)}</td><td className="td">{c.match ? "✓" : "✗"} {Math.round(c.similarity * 100)}%</td></tr>
            ))}</tbody></table>
          {r.is_mock && <p className="mt-2 text-xs text-orange-700">{t("Based on sample data.")}</p>}
        </div>
      )}
    </div>
  );
}


const DATASET_LABEL: Record<string, string> = { EC: "Encumbrance certificate and deed history", LITIGATION: "Court cases" };

function CoverageNote({ checked, source }: { checked?: string[] | null; source: string }) {
  const { t } = useT();
  if (!checked) return null;
  const missing = ["EC", "LITIGATION"].filter((d) => !checked.includes(d));
  if (!missing.length) return null;
  return (
    <div className="mb-4 rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900">
      <b>{t("Live data from {source}.", { source: loc(source) })}</b>{" "}
      {t("This source did not check: {what}. Those sections are not verified, and an empty list there means \"not checked\", not \"clear\".",
        { what: missing.map((m) => t(DATASET_LABEL[m])).join(", ") })}
    </div>
  );
}

function DocTracker({ records, stateInfo, onOpen }: { records: LandRecord[]; stateInfo: any; onOpen: (doc: string) => void }) {
  const { t } = useT();
  return (
    <div className="mb-4 flex gap-2 overflow-x-auto pb-1">
      {CORE_DOCS.map(([key, label]) => {
        const r = records.find((x) => matchesDoc(x, key));
        const status = !r ? "missing" : r.status === "ready" ? "ready" : "fetching";
        const name = r?.local_name || (key === "ROR" ? stateInfo?.ror_name : key === "KHATA" ? stateInfo?.urban_record : null) || t(label);
        return (
          <button key={key} onClick={() => r && onOpen(key)} disabled={!r}
            className="flex min-w-[11rem] shrink-0 items-center gap-2 rounded-lg border border-slate-200 bg-white px-3 py-2 text-left hover:border-brand-300 disabled:cursor-default disabled:hover:border-slate-200">
            <span className={clsx("h-2.5 w-2.5 shrink-0 rounded-full", status === "ready" ? "bg-green-500" : status === "fetching" ? "animate-pulse bg-amber-400" : "bg-slate-300")} />
            <span className="min-w-0">
              <span className="block truncate text-xs font-semibold text-slate-800">{loc(name)}</span>
              <span className={clsx("text-[11px]", status === "ready" ? "text-green-700" : status === "fetching" ? "text-amber-700" : "text-slate-500")}>
                {status === "ready" ? t("Ready") : status === "fetching" ? t("Fetching") : t("Not available from source")}
              </span>
            </span>
          </button>
        );
      })}
    </div>
  );
}

function Conditions({ a }: { a: Assessment }) {
  const { t } = useT();
  const items = Array.from(new Set(a.factors.filter((f) => f.severity !== "low" && CONDITIONS[f.code]).map((f) => CONDITIONS[f.code])));
  if (!items.length) return null;
  return (
    <div className="card p-5">
      <h3 className="mb-3 font-semibold">{t("Before you proceed")}</h3>
      <ul className="space-y-2">
        {items.map((c) => (
          <li key={c} className="flex gap-2 text-sm text-slate-700">
            <span className="mt-0.5 grid h-4 w-4 shrink-0 place-items-center rounded border border-slate-300" />
            {t(c)}
          </li>
        ))}
      </ul>
    </div>
  );
}
