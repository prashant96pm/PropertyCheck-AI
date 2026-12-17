"use client";
import Link from "next/link";
import { useState } from "react";
import { Download, Trash2 } from "lucide-react";
import { api, ApiError, fmtDate } from "@/lib/api";
import { useAuth } from "@/components/auth";
import { PageHeader } from "@/components/ui";
import { msg, useT } from "@/lib/i18n";

const DELETE_ERRORS: Record<string, string> = {
  confirm_failed: msg("Confirmation did not match."),
  last_platform_admin: msg("Make someone else a platform admin first."),
  last_org_admin: msg("Make another member an organisation admin first."),
};

export default function AccountPage() {
  const { t } = useT();
  const { user, refresh } = useAuth();
  const [name, setName] = useState(user?.name ?? "");
  const [saved, setSaved] = useState(false);
  const [confirm, setConfirm] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  if (!user) return null;
  const usesPassword = user.has_password !== false;

  const save = async (e: React.FormEvent) => {
    e.preventDefault();
    await api("/auth/me", { method: "PATCH", body: { name: name.trim() } });
    await refresh();
    setSaved(true);
  };

  const remove = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await api("/account", { method: "DELETE", body: { confirm } });
      // A full page load clears every cached view of the deleted account.
      // eslint-disable-next-line @next/next/no-location-assign-relative-destination
      window.location.href = "/";
    } catch (err) {
      let code = "";
      if (err instanceof ApiError) {
        try { code = JSON.parse(err.message).code; } catch {}
      }
      setError(t(DELETE_ERRORS[code] ?? "Something went wrong. Try again."));
      setBusy(false);
    }
  };

  return (
    <div className="max-w-3xl">
      <PageHeader title="Account" subtitle="Your profile, your data and your account." />

      <section className="card p-5">
        <h2 className="font-semibold text-slate-900">{t("Profile")}</h2>
        <form onSubmit={save} className="mt-4 grid gap-4 sm:grid-cols-2">
          <label className="text-sm">
            <span className="mb-1 block text-slate-600">{t("Name")}</span>
            <input className="input" value={name} minLength={2} maxLength={200} required onChange={(e) => { setName(e.target.value); setSaved(false); }} />
          </label>
          <div className="text-sm">
            <span className="mb-1 block text-slate-600">{t("Email")}</span>
            <p className="py-2">{user.email}</p>
          </div>
          <div className="text-sm">
            <span className="mb-1 block text-slate-600">{t("Signs in with")}</span>
            <p className="py-2">{usesPassword ? t("Email and password") : t("Google")}</p>
          </div>
          {user.created_at && (
            <div className="text-sm">
              <span className="mb-1 block text-slate-600">{t("Member since")}</span>
              <p className="py-2">{fmtDate(user.created_at)}</p>
            </div>
          )}
          <div className="flex items-center gap-3 sm:col-span-2">
            <button className="btn-primary" disabled={name.trim().length < 2 || name.trim() === user.name}>{t("Save")}</button>
            {saved && <span role="status" className="text-sm text-green-700">{t("Saved")}</span>}
          </div>
        </form>
      </section>

      <section className="card mt-5 p-5">
        <h2 className="font-semibold text-slate-900">{t("Download my data")}</h2>
        <p className="mt-1 text-sm text-slate-600">{t("Get a copy of everything stored about you: profile, documents, reports, conversations, watchlist and alerts, as one JSON file.")}</p>
        <a href="/api/account/export" className="btn-secondary mt-4 inline-flex" download><Download className="h-4 w-4" /> {t("Download")}</a>
      </section>

      <section className="card mt-5 border-red-200 p-5">
        <h2 className="font-semibold text-red-800">{t("Delete my account")}</h2>
        <p className="mt-1 text-sm text-slate-600">{t("This permanently deletes your profile, documents, reports, conversations, watchlist and alerts. It cannot be undone.")}{" "}
          <Link href="/privacy" className="text-brand-700 underline">{t("Privacy policy")}</Link>
        </p>
        <form onSubmit={remove} className="mt-4 flex flex-wrap items-end gap-3">
          <label className="text-sm">
            <span className="mb-1 block text-slate-600">{usesPassword ? t("Type your password to confirm") : t("Type your email address to confirm")}</span>
            <input className="input w-72" type={usesPassword ? "password" : "email"} autoComplete={usesPassword ? "current-password" : "off"} value={confirm} onChange={(e) => setConfirm(e.target.value)} required />
          </label>
          <button className="btn bg-red-700 text-white hover:bg-red-800" disabled={busy || !confirm}><Trash2 className="h-4 w-4" /> {t("Delete my account permanently")}</button>
        </form>
        {error && <p role="alert" className="mt-3 text-sm text-red-700">{error}</p>}
      </section>
    </div>
  );
}
