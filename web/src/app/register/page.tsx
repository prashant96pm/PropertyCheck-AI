"use client";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useState } from "react";
import { api } from "@/lib/api";
import { useAuth } from "@/components/auth";
import { ErrorNote } from "@/components/ui";
import { Logo } from "@/components/Logo";
import GoogleButton from "@/components/GoogleButton";

const TYPES = [
  ["individual", "Individual (buyer / owner)"], ["bank", "Bank"], ["nbfc", "NBFC / HFC"], ["legal", "Law firm / advocate"],
  ["government", "Government department"], ["developer", "Real-estate developer"], ["enterprise", "Other enterprise"],
];

export default function RegisterPage() {
  const router = useRouter();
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
      const r = await api("/auth/register", { method: "POST", body: { ...f, organization_name: f.organization_name || null } });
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
        <Link href="/" className="mb-6 flex justify-center"><Logo /></Link>
        <form onSubmit={submit} className="card space-y-4 p-6">
          <h1 className="text-lg font-semibold">Create your account</h1>
          <ErrorNote error={error} />
          <div><label className="label">Full name</label><input className="input" required value={f.name} onChange={set("name")} /></div>
          <div><label className="label">Email</label><input className="input" type="email" required value={f.email} onChange={set("email")} /></div>
          <div><label className="label">Password (8+ characters)</label><input className="input" type="password" minLength={8} required value={f.password} onChange={set("password")} /></div>
          <div>
            <label className="label">Account type</label>
            <select className="input" value={f.account_type} onChange={set("account_type")}>
              {TYPES.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
            </select>
          </div>
          {f.account_type !== "individual" && (
            <div><label className="label">Organisation name</label><input className="input" required value={f.organization_name} onChange={set("organization_name")} /></div>
          )}
          <button className="btn-primary w-full" disabled={busy}>{busy ? "Creating…" : "Create account"}</button>
          <GoogleButton text="signup_with" accountType={f.account_type} organizationName={f.organization_name} onSignedIn={onGoogle} onError={setError} />
          <p className="text-center text-sm text-slate-500">Have an account? <Link className="font-medium text-brand-700" href="/login">Sign in</Link></p>
        </form>
      </div>
    </div>
  );
}
