"use client";
import clsx from "clsx";
import { LANGUAGES, useT, type Lang } from "@/lib/i18n";

/** Language picker for every page, including the ones outside the signed-in app. */
export function LanguageSelect({ className, onChange }: { className?: string; onChange?: (l: Lang) => void }) {
  const { t, lang, setLang } = useT();
  return (
    <select aria-label={t("Language")} className={clsx("input w-auto py-1.5 text-sm", className)} value={lang}
      onChange={(e) => {
        const l = e.target.value as Lang;
        setLang(l);
        onChange?.(l);
      }}>
      {LANGUAGES.map((l) => <option key={l.code} value={l.code}>{l.label}</option>)}
    </select>
  );
}
