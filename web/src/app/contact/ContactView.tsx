"use client";
import Link from "next/link";
import { Building2, LifeBuoy, ShieldCheck } from "lucide-react";
import { useSite } from "@/components/PublicPage";
import { ContactBlock } from "@/components/legal/LegalDoc";
import { useT } from "@/lib/i18n";

export default function ContactView() {
  const { t } = useT();
  const site = useSite();
  const card = "card p-5";
  return (
    <div>
      <h1 className="text-3xl font-semibold tracking-tight text-slate-900">{t("Contact us")}</h1>
      {site?.operator && <p className="mt-2 text-slate-600">{site.operator}</p>}
      <div className="mt-8 grid gap-4">
        <section className={card}>
          <h2 className="flex items-center gap-2 font-semibold text-slate-900"><LifeBuoy className="h-4 w-4 text-brand-700" /> {t("Support and feedback")}</h2>
          <p className="mb-3 mt-1 text-sm text-slate-600">{t("Questions about your account, a record or a report. Include the property's state, district and survey number if it is about a property.")}</p>
          <ContactBlock site={site} />
        </section>
        <section className={card}>
          <h2 className="flex items-center gap-2 font-semibold text-slate-900"><ShieldCheck className="h-4 w-4 text-brand-700" /> {t("Privacy and grievances")}</h2>
          <p className="mb-3 mt-1 text-sm text-slate-600">{t("Requests about your personal data, or complaints. We reply within 30 days.")} <Link href="/privacy" className="text-brand-700 underline">{t("Privacy policy")}</Link></p>
          <ContactBlock site={site} grievance />
        </section>
        <section className={card}>
          <h2 className="flex items-center gap-2 font-semibold text-slate-900"><Building2 className="h-4 w-4 text-brand-700" /> {t("Banks, NBFCs and enterprises")}</h2>
          <p className="mt-1 text-sm text-slate-600">{t("For bulk verification, API access and custom plans, write to us with your organisation's name and expected monthly volume.")}</p>
          {site?.contact_email && <a href={`mailto:${site.contact_email}`} className="btn-primary mt-3 inline-flex">{t("Email us")}</a>}
        </section>
      </div>
    </div>
  );
}
