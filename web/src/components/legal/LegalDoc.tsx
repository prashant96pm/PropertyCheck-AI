"use client";
import Link from "next/link";
import { msg, useT } from "@/lib/i18n";
import { fmtDate } from "@/lib/api";
import { useSite, type SiteInfo } from "@/components/PublicPage";

/** Date shown as "Last updated". Change it whenever the wording below changes. */
export const LEGAL_UPDATED = "2026-12-17";
/** Days after which backups that may still hold deleted data are overwritten (see the backup retention settings). */
const BACKUP_DAYS = 30;

type Section = { h: string; p: string[] };

export const PRIVACY: { title: string; intro: string; sections: Section[] } = {
  title: msg("Privacy policy"),
  intro: msg("This policy explains what personal data PropertyCheck AI collects, why, how long it is kept, and the rights you have under India's Digital Personal Data Protection Act, 2023. {operator} runs this service and is responsible for your data."),
  sections: [
    { h: msg("What we collect"), p: [
      msg("Account details: your name, email address, password (stored only as a secure hash) and preferred language. If you sign in with Google, we receive your name and verified email address from Google."),
      msg("What you do in the service: searches, properties you look up or watch, reports you create, documents you upload and the text read from them, and your conversations with BhuVani, including facts you ask it to remember."),
      msg("Organisation accounts: the organisation's name and type, its members and their roles, API keys (stored as hashes) and webhook addresses."),
      msg("Technical data: sign-in times, the IP address of security-relevant actions, and server logs used to keep the service running and secure."),
    ] },
    { h: msg("Property records"), p: [
      msg("Land records include the names of owners and parties to transactions. We fetch them from official sources or licensed providers when you ask, so that you can check a property. We do not sell them or use them for marketing. Sample records, where shown, are synthetic and labelled as sample data."),
    ] },
    { h: msg("Why we use it"), p: [
      msg("To provide the service you ask for: retrieving records, scoring risk, generating reports, answering your questions and sending watchlist alerts."),
      msg("To keep the service secure, prevent misuse and meet legal obligations."),
      msg("We do not sell personal data, show advertising, or use your documents and conversations to train AI models."),
    ] },
    { h: msg("Who processes it for us"), p: [
      msg("Cloud hosting providers run our servers, database and file storage, in India where available."),
      msg("When AI features are turned on, the text needed to answer you is sent to Google's Gemini service through Google Cloud. When record retrieval uses a licensed provider, the property details you enter are sent to that provider."),
      msg("If you use voice input with BhuVani, your browser's own speech service turns your speech into text. In Chrome and Edge this audio is processed by Google or Microsoft under their terms. We receive only the text. Read-aloud uses the voices on your device."),
      msg("Each provider may use the data only to provide its service to us."),
    ] },
    { h: msg("Cookies and browser storage"), p: [
      msg("We use one essential cookie to keep you signed in. Your language choice is saved in your browser. We use no advertising or tracking cookies."),
    ] },
    { h: msg("How long we keep it"), p: [
      msg("Your data stays while your account is open. When you delete your account, your profile, documents, reports, conversations, watchlist and alerts are deleted straight away. Backups that may still contain them are overwritten within {days} days. Security logs keep the action and its date, without your IP address."),
    ] },
    { h: msg("Your rights"), p: [
      msg("You can see and correct your details, and download a copy of your data, from your Account page."),
      msg("You can delete your account from the Account page at any time, which also withdraws your consent. You can also ask us to erase your data."),
      msg("You may nominate another person to exercise these rights for you if you die or become unable to act."),
      msg("If you have a concern, contact our grievance officer below. We reply within 30 days. If you are not satisfied, you can complain to the Data Protection Board of India."),
    ] },
    { h: msg("Children"), p: [
      msg("The service is not meant for anyone under 18, and we do not knowingly collect their data."),
    ] },
    { h: msg("Security"), p: [
      msg("Data is encrypted in transit, passwords and API keys are stored as one-way hashes, and access to production systems is limited. No system is perfectly secure. If a breach affects your data, we will tell you and the authorities as the law requires."),
    ] },
    { h: msg("Changes to this policy"), p: [
      msg("We post changes here and update the date above. For significant changes we also tell you in the app or by email."),
    ] },
  ],
};

export const TERMS: { title: string; intro: string; sections: Section[] } = {
  title: msg("Terms of use"),
  intro: msg("These terms apply when you use PropertyCheck AI, run by {operator}. By creating an account or using the service, you agree to them."),
  sections: [
    { h: msg("What the service is"), p: [
      msg("PropertyCheck AI helps you find and read property information from official sources and licensed providers, and gives automated risk indicators and AI answers. It is a research aid."),
      msg("It is not legal advice, a title certificate or a valuation. Before you buy, lend against or register a property, have an advocate verify the title from certified copies."),
    ] },
    { h: msg("Accuracy of records"), p: [
      msg("Records come from government systems and providers that can be incomplete, out of date or wrong. We show the source and fetch time of each record but cannot guarantee accuracy. Risk scores and AI answers are generated automatically and can be mistaken."),
      msg("Where no live source is connected, the service may show sample data. Sample data is always labelled and must never be treated as a real record."),
    ] },
    { h: msg("Your account"), p: [
      msg("Give accurate details, keep your password and API keys secret, and tell us if you suspect misuse. You are responsible for activity under your account and keys."),
    ] },
    { h: msg("Acceptable use"), p: [
      msg("Use the service only for lawful purposes, such as due diligence on a property you have a legitimate interest in."),
      msg("Do not scrape, resell or bulk-download records, use the data to harass or profile people, try to get around security or usage limits, or upload content you have no right to share."),
    ] },
    { h: msg("Your content"), p: [
      msg("You keep ownership of the documents you upload, and you allow us to store and process them to provide the service. Anyone with a report's share link can view that report until you revoke the link."),
    ] },
    { h: msg("Fees"), p: [
      msg("Paid plans, quotas and fees are as agreed in your order or shown in the app. Government or provider charges for certified copies may apply separately."),
    ] },
    { h: msg("Availability and changes"), p: [
      msg("We aim to keep the service available but cannot promise it will be uninterrupted. We may change features, and we post changes to these terms here."),
    ] },
    { h: msg("Liability"), p: [
      msg("As far as the law allows, the service is provided as is, and our total liability for any claim is limited to the fees you paid us in the 12 months before the claim. We are not liable for decisions you make based on the service."),
    ] },
    { h: msg("Suspension and closing your account"), p: [
      msg("We may suspend accounts that break these terms. You can close your account at any time from the Account page."),
    ] },
    { h: msg("Law and disputes"), p: [
      msg("These terms are governed by the laws of India. The courts at {city} have exclusive jurisdiction."),
    ] },
  ],
};

export function ContactBlock({ site, grievance = false }: { site: SiteInfo | null; grievance?: boolean }) {
  const { t } = useT();
  const email = grievance ? site?.grievance_email : site?.contact_email;
  const none = <span className="text-slate-500">{t("Not yet published")}</span>;
  return (
    <dl className="grid gap-x-4 gap-y-1 text-sm sm:grid-cols-[180px_1fr]">
      {grievance && <><dt className="text-slate-500">{t("Grievance officer")}</dt><dd>{site?.grievance_officer || none}</dd></>}
      <dt className="text-slate-500">{t("Email")}</dt><dd>{email ? <a className="text-brand-700 underline" href={`mailto:${email}`}>{email}</a> : none}</dd>
      <dt className="text-slate-500">{t("Postal address")}</dt><dd>{site?.address || none}</dd>
    </dl>
  );
}

export function LegalDoc({ doc, kind }: { doc: typeof PRIVACY; kind: "privacy" | "terms" }) {
  const { t } = useT();
  const site = useSite();
  const vars = {
    operator: site?.operator || t("the operator of this site"),
    city: site?.jurisdiction || t("the operator's registered office"),
    days: BACKUP_DAYS,
  };
  return (
    <article className="text-slate-700">
      <h1 className="text-3xl font-semibold tracking-tight text-slate-900">{t(doc.title)}</h1>
      <p className="mt-2 text-sm text-slate-500">{t("Last updated: {date}", { date: fmtDate(LEGAL_UPDATED) })}</p>
      <p className="mt-6 leading-7">{t(doc.intro, vars)}</p>
      {doc.sections.map((s) => (
        <section key={s.h} className="mt-8">
          <h2 className="text-lg font-semibold text-slate-900">{t(s.h)}</h2>
          {s.p.map((p) => <p key={p} className="mt-3 leading-7">{t(p, vars)}</p>)}
        </section>
      ))}
      <section className="mt-8">
        <h2 className="text-lg font-semibold text-slate-900">{kind === "privacy" ? t("Grievance officer") : t("Contact us")}</h2>
        <div className="mt-3"><ContactBlock site={site} grievance={kind === "privacy"} /></div>
      </section>
      <p className="mt-10 text-sm text-slate-500">
        {kind === "privacy" ? <Link href="/terms" className="underline">{t("Terms of use")}</Link> : <Link href="/privacy" className="underline">{t("Privacy policy")}</Link>}
        {" · "}<Link href="/contact" className="underline">{t("Contact us")}</Link>
      </p>
    </article>
  );
}
