"use client";
import Link from "next/link";
import { Bot, Building2, FileCheck2, FileText, GitBranch, Landmark, Map, Scale, Search, ShieldAlert, Upload, Workflow } from "lucide-react";
import { Logo } from "@/components/Logo";
import { LanguageSelect } from "@/components/LanguageSelect";
import { loc, msg, useT } from "@/lib/i18n";

const FEATURES = [
  { icon: Search, title: msg("Pan-India property search"), body: msg("Find parcels by state, district, village and survey number, by owner name, address, ULPIN or on the map.") },
  { icon: FileCheck2, title: msg("Land records in one place"), body: msg("EC, RTC / 7/12 / Patta / Khatauni, Khata, certified sale deed, mutation and survey sketch, each with its issuing office and reference.") },
  { icon: GitBranch, title: msg("30-year title chain"), body: msg("Every transfer traced and linked. Breaks, long gaps, pending mutation and owner mismatches are flagged automatically.") },
  { icon: ShieldAlert, title: msg("Legal risk and fraud scoring"), body: msg("An explainable 0-100 score with a verdict. Detects undervalued deeds, GPA sales, rapid resale, sale while mortgaged and forged links.") },
  { icon: Bot, title: msg("BhuVani, the AI property assistant"), body: msg("Ask in plain language. BhuVani calls the same record tools, cites every fact and remembers your properties across conversations.") },
  { icon: Upload, title: msg("Document intelligence"), body: msg("Upload a deed or extract. Gemini reads it, pulls the parties, survey and registration numbers, and cross-checks them against records.") },
  { icon: Map, title: msg("Maps and spatial search"), body: msg("Parcel boundaries on a map, radius search and nearby parcels, powered by PostGIS.") },
  { icon: FileText, title: msg("Verification reports"), body: msg("Download a PDF with the verdict, risk factors, title chain, encumbrances and litigation, or share a secure link.") },
];

const SEGMENTS = [
  { icon: Landmark, title: msg("Banks & NBFCs"), body: msg("Collateral verification inside the loan workflow, portfolio risk by grade and state, bulk checks and webhooks.") },
  { icon: Scale, title: msg("Law firms"), body: msg("Matter files per property, a pre-built title chain and source-cited findings to draft opinions faster.") },
  { icon: Building2, title: msg("Government"), body: msg("District-level dispute and data-quality signals across assessed parcels.") },
  { icon: Workflow, title: msg("Developers & platforms"), body: msg("REST API with scoped keys, bulk jobs, signed webhooks and an OpenAPI spec.") },
];

const STEPS = [
  [msg("1. Search"), msg("Enter survey details, an owner or an address, or pick on the map.")],
  [msg("2. Retrieve"), msg("Records are fetched through the state's configured connector and stored with provenance.")],
  [msg("3. Analyse"), msg("The title chain, encumbrances, litigation and fraud signals are scored and explained.")],
  [msg("4. Decide"), msg("Ask BhuVani, download the report, add it to a loan or legal file, or watch it for changes.")],
];
const SAMPLE_DOCS = [msg("Encumbrance Certificate (30 yrs)"), "ROR-1B / Pahani", msg("Certified sale deed"), msg("Mutation extract"), msg("Court case search")];

export default function Landing() {
  const { t } = useT();
  return (
    <div className="bg-white">
      <header className="mx-auto flex max-w-7xl items-center justify-between px-6 py-5">
        <Logo />
        <nav className="flex items-center gap-2">
          <LanguageSelect />
          <Link href="/coverage" className="btn-ghost hidden sm:inline-flex">{t("Coverage")}</Link>
          <Link href="/login" className="btn-ghost">{t("Sign in")}</Link>
          <Link href="/register" className="btn-primary">{t("Get started")}</Link>
        </nav>
      </header>

      <section className="mx-auto grid max-w-7xl items-center gap-10 px-6 pb-16 pt-10 lg:grid-cols-2">
        <div>
          <span className="rounded-full bg-brand-50 px-3 py-1 text-xs font-semibold text-brand-800">{t("Property intelligence for India")}</span>
          <h1 className="mt-4 text-4xl font-semibold tracking-tight text-slate-900 sm:text-5xl">{t("Know who owns it, what's owed on it and whether it's safe, before you sign.")}</h1>
          <p className="mt-5 text-lg text-slate-600">
            {t("PropertyCheck AI pulls land records state by state, traces the title back 30 years, scores legal and fraud risk, and lets you ask an AI assistant that cites every record it uses.")}
          </p>
          <div className="mt-8 flex flex-wrap gap-3">
            <Link href="/register" className="btn-primary px-6 py-3 text-base">{t("Check a property")}</Link>
            <Link href="/login" className="btn-secondary px-6 py-3 text-base">{t("Try a demo account")}</Link>
          </div>
        </div>
        <div className="card overflow-hidden">
          <div className="border-b border-slate-200 bg-slate-50 px-4 py-2 text-xs text-slate-500">{t("Sy. No. {n}", { n: "42/1" })} · {loc("Kondapur")} · {loc("Rangareddy")} · {loc("Telangana")} <span className="ml-2 rounded bg-orange-100 px-1.5 text-orange-800">{t("sample")}</span></div>
          <div className="space-y-3 p-5 text-sm">
            {SAMPLE_DOCS.map((a) => (
              <div key={a} className="flex justify-between"><span>{a === "ROR-1B / Pahani" ? loc(a) : t(a)}</span><span className="font-medium text-green-700">{t("Ready")}</span></div>
            ))}
            <div className="rounded-lg bg-brand-50 p-3">
              <p className="font-semibold text-brand-900">{t("Verdict")}: {t("Go with conditions")} · {t("risk {score}/100", { score: 32 })}</p>
              <p className="mt-1 text-brand-800">{t("Active mortgage to a bank (2024) must be released before sale. Title chain continuous since 1994.")}</p>
            </div>
            <div className="rounded-lg border border-slate-200 p-3 text-slate-600">
              <b className="text-slate-800">{t("You")}:</b> {t("Who owned this before 2010?")}<br />
              <b className="text-brand-700">BhuVani:</b> {t("Two owners: … (EC ref {ec}, deed {deed})", { ec: "EC/2026/74396", deed: "RAN-2001-27287" })}
            </div>
          </div>
        </div>
      </section>

      <section className="border-y border-slate-200 bg-slate-50 py-16">
        <div className="mx-auto max-w-7xl px-6">
          <h2 className="text-2xl font-semibold">{t("How it works")}</h2>
          <div className="mt-8 grid gap-6 md:grid-cols-4">
            {STEPS.map(([h, b]) => (
              <div key={h} className="card p-5"><p className="font-semibold text-brand-800">{t(h)}</p><p className="mt-2 text-sm text-slate-600">{t(b)}</p></div>
            ))}
          </div>
        </div>
      </section>

      <section className="mx-auto max-w-7xl px-6 py-16">
        <h2 className="text-2xl font-semibold">{t("Everything for property due diligence")}</h2>
        <div className="mt-8 grid gap-5 sm:grid-cols-2 lg:grid-cols-4">
          {FEATURES.map(({ icon: Icon, title, body }) => (
            <div key={title} className="card p-5">
              <Icon className="h-5 w-5 text-brand-700" />
              <p className="mt-3 font-semibold">{t(title)}</p>
              <p className="mt-1 text-sm text-slate-600">{t(body)}</p>
            </div>
          ))}
        </div>
      </section>

      <section className="bg-brand-900 py-16 text-white">
        <div className="mx-auto max-w-7xl px-6">
          <h2 className="text-2xl font-semibold">{t("Built for institutions")}</h2>
          <div className="mt-8 grid gap-5 sm:grid-cols-2 lg:grid-cols-4">
            {SEGMENTS.map(({ icon: Icon, title, body }) => (
              <div key={title} className="rounded-xl bg-white/5 p-5 ring-1 ring-white/10">
                <Icon className="h-5 w-5 text-brand-200" />
                <p className="mt-3 font-semibold">{t(title)}</p>
                <p className="mt-1 text-sm text-brand-100">{t(body)}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      <section className="mx-auto max-w-4xl px-6 py-16 text-center">
        <h2 className="text-xl font-semibold">{t("Honest about data sources")}</h2>
        <p className="mt-3 text-slate-600">
          {t("Live retrieval needs an authorised integration for each state. Where none is configured, PropertyCheck AI shows clearly labelled sample data so you can see the whole workflow. It never presents sample data as a government record.")}{" "}
          <Link href="/coverage" className="text-brand-700 underline">{t("See state coverage")}</Link>
        </p>
      </section>

      <footer className="border-t border-slate-200 py-8 text-center text-xs text-slate-500">
        © {2026} PropertyCheck AI. {t("Information only, not legal advice.")}
      </footer>
    </div>
  );
}
