"use client";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { api } from "@/lib/api";
import { useAuth } from "@/components/auth";
import { ErrorNote } from "@/components/ui";
import { Logo } from "@/components/Logo";
import GoogleButton from "@/components/GoogleButton";
import { LanguageSelect } from "@/components/LanguageSelect";
import { msg, useT } from "@/lib/i18n";
import type { User } from "@/lib/types";

const DEMO_LABELS: Record<string, string> = {
  buyer: msg("Home buyer"), bank: msg("Bank"), nbfc: "NBFC", legal: msg("Legal firm"), gov: msg("Government"), admin: msg("Admin"),
};
type DemoLogins = { show: boolean; password?: string; accounts: { role: string; email: string }[] };

export default function LoginForm() {
  const router = useRouter();
  const params = useSearchParams();
  const { setUser } = useAuth();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const { t } = useT();
  const [demo, setDemo] = useState<DemoLogins | null>(null);
  useEffect(() => {
    api("/meta/demo-logins").then((d) => setDemo(d as DemoLogins)).catch(() => setDemo(null));
  }, []);

  const go = useCallback((u: User) => {
    setUser(u);
    const next = params.get("next") || "";
    // Only allow same-site relative paths (prevents open redirects like ?next=https://evil.example)
    router.push(next.startsWith("/") && !next.startsWith("//") && !next.startsWith("/\\") ? next : "/dashboard");
  }, [params, router, setUser]);

  async function submit(e: React.FormEvent, creds?: [string, string]) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const r = await api<{ user: User }>("/auth/login", { method: "POST", body: { email: creds?.[0] ?? email, password: creds?.[1] ?? password } });
      go(r.user);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="grid min-h-screen place-items-center bg-gradient-to-br from-brand-50 to-white px-4">
      <div className="w-full max-w-md">
        <div className="mb-6 flex items-center justify-between gap-3"><Link href="/"><Logo /></Link><LanguageSelect /></div>
        <form onSubmit={submit} className="card space-y-4 p-6">
          <h1 className="text-lg font-semibold">{t("Sign in")}</h1>
          <ErrorNote error={error} />
          <div><label className="label" htmlFor="login-1">{t("Email")}</label><input id="login-1" autoComplete="email" className="input" type="email" required value={email} onChange={(e) => setEmail(e.target.value)} /></div>
          <div><label className="label" htmlFor="login-2">{t("Password")}</label><input id="login-2" autoComplete="current-password" className="input" type="password" required value={password} onChange={(e) => setPassword(e.target.value)} /></div>
          <button className="btn-primary w-full" disabled={busy}>{busy ? t("Signing in…") : t("Sign in")}</button>
          <GoogleButton onSignedIn={go} onError={setError} />
          <p className="text-center text-sm text-slate-500">{t("New here?")} <Link className="font-medium text-brand-700" href="/register">{t("Create an account")}</Link></p>
        </form>
        {demo?.show && demo.password && (
          <div className="card mt-4 p-4">
            <p className="text-xs font-medium text-slate-500">{t("Demo accounts (seeded locally, password {password})", { password: demo.password })}</p>
            <div className="mt-2 flex flex-wrap gap-2">
              {demo.accounts.map(({ role, email: em }) => (
                <button key={em} className="btn-secondary px-3 py-1 text-xs" onClick={(e) => submit(e, [em, demo.password!])}>{t(DEMO_LABELS[role] ?? role)}</button>
              ))}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
