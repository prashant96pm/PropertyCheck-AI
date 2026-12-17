"use client";
import { createContext, useCallback, useContext, useEffect, useState } from "react";
import EN_TEMPLATES from "./locales/en-templates";
import { L } from "./locale-state";
export { loc } from "./locale-state";

/**
 * UI translations for English and the official languages of every state PropertyCheck AI covers.
 * Keys are the English strings, so a missing translation shows English. Record data (names, deed
 * and survey numbers) is never translated; names and places are shown in the reader's script through the
 * "n:" glossary (see loc() in ./locale-state). Each language loads on demand from ./locales.
 * The Indian-language strings were machine-drafted; review them with native speakers before launch.
 */
export const LANGUAGES = [
  { code: "en", label: "English", english: "English" },
  { code: "hi", label: "हिंदी", english: "Hindi" },
  { code: "bn", label: "বাংলা", english: "Bengali" },
  { code: "mr", label: "मराठी", english: "Marathi" },
  { code: "te", label: "తెలుగు", english: "Telugu" },
  { code: "ta", label: "தமிழ்", english: "Tamil" },
  { code: "gu", label: "ગુજરાતી", english: "Gujarati" },
  { code: "kn", label: "ಕನ್ನಡ", english: "Kannada" },
  { code: "ml", label: "മലയാളം", english: "Malayalam" },
  { code: "or", label: "ଓଡ଼ିଆ", english: "Odia" },
  { code: "pa", label: "ਪੰਜਾਬੀ", english: "Punjabi" },
  { code: "as", label: "অসমীয়া", english: "Assamese" },
  { code: "kok", label: "कोंकणी", english: "Konkani" },
] as const;
export type Lang = (typeof LANGUAGES)[number]["code"];
export const isLang = (v: unknown): v is Lang => LANGUAGES.some((l) => l.code === v);
/** Marks an English string for translation where t() runs later (e.g. in a lookup table), so
 * `npm run check:i18n` sees it. Returns the string unchanged. */
export const msg = (s: string) => s;
export const languageLabel = (code: string) => LANGUAGES.find((l) => l.code === code)?.label ?? code;

const LOADERS: Record<Exclude<Lang, "en">, () => Promise<{ default: Record<string, string> }>> = {
  hi: () => import("./locales/hi"), bn: () => import("./locales/bn"), mr: () => import("./locales/mr"), te: () => import("./locales/te"),
  ta: () => import("./locales/ta"), gu: () => import("./locales/gu"), kn: () => import("./locales/kn"), ml: () => import("./locales/ml"),
  or: () => import("./locales/or"), pa: () => import("./locales/pa"), as: () => import("./locales/as"), kok: () => import("./locales/kok"),
};

function show(v: string | number | null | undefined) {
  if (v == null || v === "") return "-";
  return typeof v === "number" && Math.abs(v) >= 1000 ? v.toLocaleString("en-IN") : String(v);
}

function format(s: string, vars?: Record<string, string | number | null | undefined>) {
  return vars ? s.replace(/\{(\w+)\}/g, (_, k) => show(vars[k])) : s;
}

type Vars = Record<string, string | number | null | undefined>;
type Ctx = {
  lang: Lang; setLang: (l: Lang) => void;
  /** UI string: English key, translated when available. */
  t: (key: string, vars?: Vars) => string;
  /** Risk-factor title by code, falling back to the server's English title. */
  tf: (code: string, fallback: string) => string;
  /** Template for server facts (detail.*, summary.*, grade.*, severity.*, kind.*): translated text, else `fallback`. */
  tx: (key: string, vars: Vars | undefined, fallback: string) => string;
  /** True when the current language translates this template key. */
  has: (key: string) => boolean;
};
const I18nContext = createContext<Ctx>({
  lang: "en", setLang: () => {}, t: (k, v) => format(k, v), tf: (_c, f) => f, tx: (_k, _v, f) => f, has: () => false,
});

export function I18nProvider({ children }: { children: React.ReactNode }) {
  const [lang, setLangState] = useState<Lang>("en");
  const [dict, setDict] = useState<Record<string, string>>({});
  useEffect(() => {
    const saved = localStorage.getItem("pc_lang");
    if (isLang(saved)) setLangState(saved);
  }, []);
  useEffect(() => {
    document.documentElement.lang = lang;
    if (lang === "en") {
      L.lang = "en";
      L.dict = {};
      setDict({});
      return;
    }
    let live = true;
    const use = (d: Record<string, string>) => {
      if (!live) return;
      L.lang = Object.keys(d).length ? lang : "en";
      L.dict = d;
      setDict(d);
    };
    LOADERS[lang]().then((m) => use(m.default)).catch(() => use({}));
    return () => {
      live = false;
    };
  }, [lang]);
  const setLang = useCallback((l: Lang) => {
    setLangState(l);
    localStorage.setItem("pc_lang", l);
  }, []);
  const t = useCallback((key: string, vars?: Vars) => format(dict[key] ?? key, vars), [dict]);
  const tf = useCallback((code: string, fallback: string) => dict[`factor.${code}`] ?? fallback, [dict]);
  const tx = useCallback((key: string, vars: Vars | undefined, fallback: string) => {
    const tpl = dict[key] ?? (lang === "en" && /^(grade|severity|kind)\./.test(key) ? EN_TEMPLATES[key] : undefined);
    return tpl ? format(tpl, vars) : fallback;
  }, [dict, lang]);
  const has = useCallback((key: string) => key in dict, [dict]);
  return <I18nContext.Provider value={{ lang, setLang, t, tf, tx, has }}>{children}</I18nContext.Provider>;
}

export const useT = () => useContext(I18nContext);
