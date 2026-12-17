/**
 * The active language for plain helpers (dates, money, record values) that run outside React hooks.
 * I18nProvider keeps it in step with the selected language before the new strings render.
 */
export const L: { lang: string; dict: Record<string, string> } = { lang: "en", dict: {} };

/** BCP 47 locale for Intl, with Latin digits to match the rest of the UI. */
export const intlLocale = () => (L.lang === "en" ? "en-IN" : `${L.lang}-IN-u-nu-latn`);

const TOKEN = /[A-Za-z][A-Za-z.&'’-]*|\s+|[^A-Za-z\s]/g;
const MAX_SPAN = 15;

/**
 * Shows a record value (a name, place, office, deed type or land use) in the selected language.
 * Known terms come from the "n:" glossary in each locale file; the longest known phrase wins, and
 * words the glossary doesn't know (for example names from a live source) stay as recorded.
 * Reference numbers and digits are never changed.
 */
export function loc(value: string | null | undefined): string {
  if (value == null) return "";
  const s = String(value);
  const d = L.dict;
  if (L.lang === "en" || !s || !/[A-Za-z]/.test(s)) return s;
  const whole = d["n:" + s];
  if (whole) return whole;
  const tokens = s.match(TOKEN) ?? [s];
  let out = "";
  for (let i = 0; i < tokens.length; ) {
    if (!/^[A-Za-z]/.test(tokens[i])) {
      out += tokens[i++];
      continue;
    }
    let hit = "";
    let end = i;
    let span = "";
    for (let j = i; j < Math.min(tokens.length, i + MAX_SPAN); j++) {
      span += tokens[j];
      const v = d["n:" + span];
      if (v) {
        hit = v;
        end = j;
      }
    }
    if (hit) {
      out += hit;
      i = end + 1;
    } else {
      // A word ending a sentence ("Hebbal.") still matches; a word stuck to a code (e.g. "RAN-2001")
      // or an unknown word stays as recorded.
      const t = tokens[i++];
      const bare = t.endsWith(".") ? d["n:" + t.slice(0, -1)] : undefined;
      out += bare ? bare + "." : t;
    }
  }
  return out;
}
