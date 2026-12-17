"use client";
import { useEffect, useRef, useState } from "react";
import { api } from "@/lib/api";
import type { User } from "@/lib/types";
import { useT } from "@/lib/i18n";

declare global {
  interface Window { google?: any }
}

let scriptPromise: Promise<void> | null = null;
function loadGsi(): Promise<void> {
  if (window.google?.accounts?.id) return Promise.resolve();
  scriptPromise ??= new Promise((resolve, reject) => {
    const s = document.createElement("script");
    s.src = "https://accounts.google.com/gsi/client";
    s.async = true;
    s.onload = () => resolve();
    s.onerror = () => reject(new Error("Could not load Google sign-in"));
    document.head.appendChild(s);
  });
  return scriptPromise;
}

/** Renders "Sign in with Google" when the backend has a Google OAuth client ID configured; otherwise renders nothing. */
export default function GoogleButton({ onSignedIn, onError, accountType = "individual", organizationName, text = "signin_with" }: {
  onSignedIn: (u: User) => void; onError: (msg: string) => void; accountType?: string; organizationName?: string; text?: "signin_with" | "signup_with";
}) {
  const { t, lang } = useT();
  const ref = useRef<HTMLDivElement>(null);
  const [clientId, setClientId] = useState<string | null>(null);
  const opts = useRef({ accountType, organizationName, lang });
  opts.current = { accountType, organizationName, lang };

  useEffect(() => {
    api<{ google_client_id: string | null }>("/auth/config").then((c) => setClientId(c.google_client_id)).catch(() => {});
  }, []);

  useEffect(() => {
    if (!clientId || !ref.current) return;
    let cancelled = false;
    loadGsi()
      .then(() => {
        if (cancelled || !ref.current) return;
        window.google.accounts.id.initialize({
          client_id: clientId,
          callback: async ({ credential }: { credential: string }) => {
            try {
              const r = await api("/auth/google", { method: "POST", body: { credential, account_type: opts.current.accountType, organization_name: opts.current.organizationName || null, preferred_language: opts.current.lang } });
              onSignedIn(r.user);
            } catch (e: any) {
              onError(e.message);
            }
          },
        });
        window.google.accounts.id.renderButton(ref.current, { theme: "outline", size: "large", width: 360, text, locale: lang });
      })
      .catch((e) => onError(e.message));
    return () => {
      cancelled = true;
    };
  }, [clientId, text, lang, onSignedIn, onError]);

  if (!clientId) return null;
  return (
    <>
      <div className="flex items-center gap-3 text-xs text-slate-500"><span className="h-px flex-1 bg-slate-200" />{t("or")}<span className="h-px flex-1 bg-slate-200" /></div>
      <div ref={ref} className="flex justify-center" />
    </>
  );
}
