"use client";
import { createContext, useCallback, useContext, useEffect, useState } from "react";

/**
 * Lightweight UI translations. Keys are the English strings, so a missing translation simply
 * shows English. Record data (names, deed numbers, survey numbers) is never translated.
 * Hindi strings were machine-drafted and should be reviewed by a native speaker before launch.
 */
export const LANGUAGES = [
  { code: "en", label: "English" },
  { code: "hi", label: "हिंदी" },
] as const;
export type Lang = (typeof LANGUAGES)[number]["code"];

const HI: Record<string, string> = {
  // Navigation and shell
  "Dashboard": "डैशबोर्ड",
  "Property search": "संपत्ति खोज",
  "Ask Atlas (AI)": "Atlas से पूछें (AI)",
  "Document intelligence": "दस्तावेज़ विश्लेषण",
  "Reports": "रिपोर्ट",
  "Watchlist & alerts": "निगरानी सूची और अलर्ट",
  "State coverage": "राज्य कवरेज",
  "Bulk verification": "बल्क सत्यापन",
  "API & webhooks": "API और वेबहुक",
  "Admin": "एडमिन",
  "Workspace": "वर्कस्पेस",
  "Bank workspace": "बैंक वर्कस्पेस",
  "NBFC workspace": "NBFC वर्कस्पेस",
  "Legal workspace": "विधिक वर्कस्पेस",
  "Government workspace": "सरकारी वर्कस्पेस",
  "Developer workspace": "डेवलपर वर्कस्पेस",
  "Enterprise workspace": "एंटरप्राइज़ वर्कस्पेस",
  "Sign out": "साइन आउट",
  "Individual": "व्यक्तिगत",
  "Platform admin": "प्लेटफ़ॉर्म एडमिन",
  "Ask Atlas": "Atlas से पूछें",
  "Search owner, survey no, village, address…": "मालिक, सर्वे नं., गाँव, पता खोजें…",
  "Checking your session…": "आपका सत्र जाँचा जा रहा है…",
  "Language": "भाषा",
  // Dashboard
  "Welcome, {name}": "स्वागत है, {name}",
  "Check a property, review your recent verifications or ask Atlas.": "संपत्ति जाँचें, हाल के सत्यापन देखें या Atlas से पूछें।",
  "Open the {org} workspace": "{org} वर्कस्पेस खोलें",
  "Cases, portfolio risk, bulk checks →": "केस, पोर्टफ़ोलियो जोखिम, बल्क जाँच →",
  "Properties checked": "जाँची गई संपत्तियाँ",
  "Documents": "दस्तावेज़",
  "Watching": "निगरानी में",
  "AI conversations": "AI बातचीत",
  "Unread alerts": "अपठित अलर्ट",
  "Quick property lookup": "त्वरित संपत्ति खोज",
  "Recently checked": "हाल ही में जाँची गई",
  "No properties checked yet": "अभी तक कोई संपत्ति नहीं जाँची गई",
  // Lookup
  "State": "राज्य",
  "District": "ज़िला",
  "Village / locality": "गाँव / इलाका",
  "Survey / gut / khasra no.": "सर्वे / गट / खसरा नं.",
  "Retrieving records…": "रिकॉर्ड प्राप्त किए जा रहे हैं…",
  "Retrieve EC, {ror} & more": "EC, {ror} और अन्य प्राप्त करें",
  "No live land-record source is connected for {state} yet.": "{state} के लिए अभी कोई लाइव भूमि-रिकॉर्ड स्रोत जुड़ा नहीं है।",
  "No live source is configured for {state}, so results will be labelled sample data.": "{state} के लिए कोई लाइव स्रोत नहीं है, इसलिए परिणाम नमूना डेटा के रूप में चिह्नित होंगे।",
  // Sample data
  "SAMPLE DATA": "नमूना डेटा",
  "Sample data.": "नमूना डेटा।",
  "No authorised live source is configured for this state, so these records are synthetic and generated for demonstration. They are not government records and must not be relied on for a transaction.":
    "इस राज्य के लिए कोई अधिकृत लाइव स्रोत नहीं है, इसलिए ये रिकॉर्ड प्रदर्शन के लिए बनाए गए कृत्रिम रिकॉर्ड हैं। ये सरकारी रिकॉर्ड नहीं हैं और किसी लेन-देन के लिए इन पर भरोसा नहीं किया जाना चाहिए।",
  // Property page
  "Overview": "सारांश",
  "Records": "रिकॉर्ड",
  "Title chain": "स्वामित्व श्रृंखला",
  "Encumbrances & litigation": "भार और मुकदमे",
  "Verify owner": "मालिक सत्यापित करें",
  "Watch": "निगरानी करें",
  "Unwatch": "निगरानी बंद करें",
  "Refresh records": "रिकॉर्ड ताज़ा करें",
  "Add to case": "केस में जोड़ें",
  "Verification report": "सत्यापन रिपोर्ट",
  "Clear title": "स्पष्ट स्वामित्व",
  "Proceed with conditions": "शर्तों के साथ आगे बढ़ें",
  "Not recommended": "अनुशंसित नहीं",
  "Not assessed yet": "अभी मूल्यांकन नहीं हुआ",
  "Run risk assessment": "जोखिम मूल्यांकन चलाएँ",
  "Re-run assessment": "मूल्यांकन फिर से चलाएँ",
  "Data completeness {pct}%": "डेटा पूर्णता {pct}%",
  "Method: {m}": "विधि: {m}",
  "Risk factors ({n})": "जोखिम कारक ({n})",
  "No risk factors found in the available records.": "उपलब्ध रिकॉर्ड में कोई जोखिम कारक नहीं मिला।",
  "Source": "स्रोत",
  "Property": "संपत्ति",
  "Owner of record": "रिकॉर्ड में मालिक",
  "Address": "पता",
  "Land use": "भूमि उपयोग",
  "Area": "क्षेत्रफल",
  "Pincode": "पिनकोड",
  "Record of rights": "अधिकार अभिलेख",
  "Revenue portal": "राजस्व पोर्टल",
  "Registration": "पंजीकरण",
  "Refreshed": "ताज़ा किया गया",
  "Fraud signals": "धोखाधड़ी के संकेत",
  "RISK / 100": "जोखिम / 100",
  // Risk factor titles (by code)
  "factor.CHAIN_BREAK": "स्वामित्व श्रृंखला में टूट",
  "factor.SHORT_CHAIN": "स्वामित्व श्रृंखला 30 वर्ष से कम",
  "factor.LONG_GAP": "हस्तांतरणों के बीच लंबा अंतर",
  "factor.OWNER_MISMATCH": "राजस्व रिकॉर्ड का मालिक अंतिम खरीदार से अलग",
  "factor.MUTATION_PENDING": "नामांतरण प्रमाणित नहीं",
  "factor.KHATA_MISMATCH": "नगरपालिका रिकॉर्ड में मालिक का अंतर",
  "factor.ACTIVE_MORTGAGE": "सक्रिय बंधक / भार",
  "factor.PENDING_LITIGATION": "लंबित मुकदमा",
  "factor.PAST_LITIGATION": "निपटाया गया मुकदमा दर्ज",
  "factor.GOVT_LAND": "सरकारी भूमि के रूप में वर्गीकृत",
  "factor.TAX_DUES": "संपत्ति कर बकाया",
  "factor.AGRI_LAND": "कृषि भूमि",
  "factor.EC_NOT_CHECKED": "भार प्रमाणपत्र (EC) की जाँच नहीं हुई",
  "factor.LITIGATION_NOT_CHECKED": "अदालती मामलों की जाँच नहीं हुई",
  "factor.FRAUD_SELLER_NOT_OWNER": "धोखाधड़ी संकेत: विक्रेता मालिक नहीं",
  "factor.FRAUD_UNDERVALUED": "धोखाधड़ी संकेत: कम मूल्यांकन",
  "factor.FRAUD_RAPID_RESALE": "धोखाधड़ी संकेत: जल्दी दोबारा बिक्री",
  "factor.FRAUD_GPA_SALE": "धोखाधड़ी संकेत: GPA के माध्यम से बिक्री",
  "factor.FRAUD_SOLD_WHILE_MORTGAGED": "धोखाधड़ी संकेत: बंधक रहते हुए बिक्री",
  "factor.FRAUD_DUPLICATE_DEED": "धोखाधड़ी संकेत: दोहरी विलेख संख्या",
  "factor.FRAUD_DOC_MISMATCH": "धोखाधड़ी संकेत: दस्तावेज़ मेल नहीं खाता",
  // Login
  "Sign in": "साइन इन",
  "Signing in…": "साइन इन हो रहा है…",
  "Email": "ईमेल",
  "Password": "पासवर्ड",
  "New here?": "नए हैं?",
  "Create an account": "खाता बनाएँ",
};

const DICTS: Record<Lang, Record<string, string>> = { en: {}, hi: HI };

function format(s: string, vars?: Record<string, string | number | undefined>) {
  return vars ? s.replace(/\{(\w+)\}/g, (_, k) => String(vars[k] ?? "")) : s;
}

type Ctx = { lang: Lang; setLang: (l: Lang) => void; t: (key: string, vars?: Record<string, string | number | undefined>) => string; tf: (code: string, fallback: string) => string };
const I18nContext = createContext<Ctx>({ lang: "en", setLang: () => {}, t: (k, v) => format(k, v), tf: (_c, f) => f });

export function I18nProvider({ children }: { children: React.ReactNode }) {
  const [lang, setLangState] = useState<Lang>("en");
  useEffect(() => {
    const saved = localStorage.getItem("pc_lang");
    if (saved === "hi" || saved === "en") setLangState(saved);
  }, []);
  useEffect(() => {
    document.documentElement.lang = lang;
  }, [lang]);
  const setLang = useCallback((l: Lang) => {
    setLangState(l);
    localStorage.setItem("pc_lang", l);
  }, []);
  const t = useCallback((key: string, vars?: Record<string, string | number | undefined>) => format(DICTS[lang][key] ?? key, vars), [lang]);
  const tf = useCallback((code: string, fallback: string) => DICTS[lang][`factor.${code}`] ?? fallback, [lang]);
  return <I18nContext.Provider value={{ lang, setLang, t, tf }}>{children}</I18nContext.Provider>;
}

export const useT = () => useContext(I18nContext);
