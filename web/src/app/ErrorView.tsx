"use client";
import Link from "next/link";
import { useEffect } from "react";
import { useT } from "@/lib/i18n";

/** Shared body of the error pages. The error itself is logged to the browser console only. */
export function ErrorView({ error, retry }: { error: unknown; retry: () => void }) {
  const { t } = useT();
  useEffect(() => {
    console.error(error);
  }, [error]);
  return (
    <div className="mx-auto max-w-xl px-6 py-20 text-center">
      <h1 className="text-2xl font-semibold tracking-tight text-slate-900">{t("Something went wrong")}</h1>
      <p className="mt-3 text-slate-600">{t("An unexpected error stopped this page. Try again, or come back in a few minutes.")}</p>
      <div className="mt-8 flex justify-center gap-3">
        <button className="btn-primary" onClick={() => retry()}>{t("Try again")}</button>
        <Link href="/" className="btn-secondary">{t("Go to home page")}</Link>
      </div>
    </div>
  );
}
