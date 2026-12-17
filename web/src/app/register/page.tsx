"use client";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useState } from "react";
import { api } from "@/lib/api";
import { useAuth } from "@/components/auth";
import { ErrorNote } from "@/components/ui";
import { Logo } from "@/components/Logo";
import { LanguageSelect } from "@/components/LanguageSelect";
import GoogleButton from "@/components/GoogleButton";
import { useT } from "@/lib/i18n";

const TYPES = [
  ["individual", "Individual (buyer / owner)"], ["bank", "Bank"], ["nbfc", "NBFC / HFC"], ["legal", "Law firm / advocate"],
  ["government", "Government department"], ["developer", "Real-estate developer"], ["enterprise", "Other enterprise"],
];

export default function RegisterPage() {
  const router = useRouter();
  const { t, lang } = useT();
  const { setUser } = useAuth();
  const [f, setF] = useState({ name: "", email: "", password: "", account_type: "individual", organization_name: "" });
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const set = (k: string) => (e: any) => setF({ ...f, [k]: e.target.value });

  const onGoogle = useCallback((u: any) => {
    setUser(u);
    router.push("/dashboard");
  }, [router, setUser]);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const r = await api("/auth/register", { method: "POST", body: { ...f, organization_name: f.organization_name || null, preferred_language: lang } });
      setUser(r.user);
      router.push("/dashboard");
    } catch (err: any) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="grid min-h-screen place-items-center bg-gradient-to-br from-brand-50 to-white px-4 py-10">
      <div className="w-full max-w-md">
        <div className="mb-6 flex items-center justify-between gap-3"><Link href="/"><Logo /></Link><LanguageSelect /></div>
        <form onSubmit={submit} className="card space-y-4 p-6">
          <h1 className="text-lg font-semibold">{t("Create your account")}</h1>
          <ErrorNote error={error} />
          <div><label className="label" htmlFor="reg-name">{t("Full name")}</label><input id="reg-name" autoComplete="name" className="input" required value={f.name} onChange={set("name")} /></div>
          <div><label className="label" htmlFor="reg-email">{t("Email")}</label><input id="reg-email" autoComplete="email" className="input" type="email" required value={f.email} onChange={set("email")} /></div>
          <div><label className="label" htmlFor="reg-password">{t("Password (8+ characters)")}</label><input id="reg-password" autoComplete="new-password" className="input" type="password" minLength={8} required value={f.password} onChange={set("password")} /></div>
          <div>
            <label className="label" htmlFor="reg-type">{t("Account type")}</label>
            <select id="reg-type" className="input" value={f.account_type} onChange={set("account_type")}>
              {TYPES.map(([v, l]) => <option key={v} value={v}>{t(l)}</option>)}
            </select>
          </div>
          {f.account_type !== "individual" && (
            <div><label className="label" htmlFor="reg-org">{t("Organisation name")}</label><input id="reg-org" autoComplete="organization" className="input" required value={f.organization_name} onChange={set("organization_name")} /></div>
          )}
          <button className="btn-primary w-full" disabled={busy}>{busy ? t("Creating…") : t("Create account")}</button>
          <GoogleButton text="signup_with" accountType={f.account_type} organizationName={f.organization_name} onSignedIn={onGoogle} onError={setError} />
          <p className="text-center text-xs text-slate-500">
            {t("By creating an account you agree to the {terms} and the {privacy}.").split(/(\{terms\}|\{privacy\})/).map((part, i) =>
              part === "{terms}" ? <Link key={i} className="underline" href="/terms">{t("Terms of use")}</Link>
              : part === "{privacy}" ? <Link key={i} className="underline" href="/privacy">{t("Privacy policy")}</Link>
              : part)}
          </p>
          <p className="text-center text-sm text-slate-500">{t("Have an account?")} <Link className="font-medium text-brand-700" href="/login">{t("Sign in")}</Link></p>
        </form>
      </div>
    </div>
  );
}
