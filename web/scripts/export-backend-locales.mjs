// Writes the strings the server needs (watchlist alerts, PDF reports, BhuVani's rules-engine answers and
// the "n:" name glossary) from the web locales to
// backend/app/i18n/<lang>.json, so both sides say the same thing. `npm run check:i18n` fails when
// the exported files are out of date. Run: npm run export:i18n
import { readFileSync, readdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";

const dir = fileURLToPath(new URL("../src/lib/locales/", import.meta.url));
export const outDir = fileURLToPath(new URL("../../backend/app/i18n/", import.meta.url));
const PREFIXES = ["n:", "bot.", "alert.", "pdf.", "factor.", "detail.", "summary.", "grade.", "severity.", "kind.", "verify."];
// Plain UI strings the PDF reuses as they are.
const PLAIN = ["Go", "Go with conditions", "No-go", "active", "released", "pending", "disposed"];

const load = (f) => {
  const s = readFileSync(join(dir, f), "utf8");
  return JSON.parse(s.slice(s.indexOf("= ") + 2, s.lastIndexOf(";\nexport default")));
};
const pick = (d) => Object.fromEntries(Object.keys(d).filter((k) => PREFIXES.some((p) => k.startsWith(p)) || PLAIN.includes(k)).sort().map((k) => [k, d[k]]));

/** { "en.json": "...", "hi.json": "...", ... } exactly as they should be on disk. */
export function backendLocales() {
  const files = { "en.json": { ...pick(load("en-templates.ts")), ...Object.fromEntries(PLAIN.map((k) => [k, k])) } };
  for (const f of readdirSync(dir).filter((f) => f.endsWith(".ts") && f !== "en-templates.ts")) files[f.replace(".ts", ".json")] = pick(load(f));
  return Object.fromEntries(Object.entries(files).map(([f, d]) => [f, JSON.stringify(Object.fromEntries(Object.entries(d).sort(([a], [b]) => (a < b ? -1 : a > b ? 1 : 0))), null, 1) + "\n"]));
}

if (process.argv[1] && fileURLToPath(import.meta.url) === process.argv[1]) {
  const files = backendLocales();
  for (const [f, body] of Object.entries(files)) writeFileSync(join(outDir, f), body);
  console.log(`Wrote ${Object.keys(files).length} files to backend/app/i18n/`);
}
