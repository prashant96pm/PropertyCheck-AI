// Checks the UI translations: same keys in every language, matching {placeholders},
// every t("...") key used in the code is translated, and no stale product names.
// Run: npm run check:i18n
import { readFileSync, readdirSync, statSync } from "node:fs";
import { join } from "node:path";

const root = new URL("../src/", import.meta.url).pathname;
const dir = join(root, "lib/locales");
const load = (f) => {
  const s = readFileSync(join(dir, f), "utf8");
  return JSON.parse(s.slice(s.indexOf("= ") + 2, s.lastIndexOf(";\nexport default")));
};
const en = load("en-templates.ts");
const langs = readdirSync(dir).filter((f) => f.endsWith(".ts") && f !== "en-templates.ts").map((f) => f.replace(".ts", ""));
const ph = (s) => [...s.matchAll(/\{\w+\}/g)].map((m) => m[0]).sort().join(",");

function walk(d, out = []) {
  for (const f of readdirSync(d)) {
    const p = join(d, f);
    if (statSync(p).isDirectory()) walk(p, out);
    else if (p.endsWith(".tsx")) out.push(p);
  }
  return out;
}
const used = new Set();
for (const f of walk(root)) for (const m of readFileSync(f, "utf8").matchAll(/\bt\(\s*"((?:[^"\\]|\\.)*)"/g)) used.add(m[1].replace(/\\"/g, '"'));

const errors = [];
const warnings = [];
const base = load(`${langs[0]}.ts`);
for (const lang of langs) {
  const d = load(`${lang}.ts`);
  for (const k of Object.keys(base)) if (!(k in d)) errors.push(`${lang}: missing "${k}"`);
  for (const k of Object.keys(d)) if (!(k in base)) errors.push(`${lang}: extra key "${k}" (not in ${langs[0]})`);
  for (const [k, v] of Object.entries(d)) {
    const source = en[k] ?? k;
    if (ph(source) !== ph(v)) errors.push(`${lang}: placeholders differ for "${k}": ${ph(source)} vs ${ph(v)}`);
    if (/Atlas/.test(v)) errors.push(`${lang}: old assistant name in "${k}"`);
    if (v === source && /[a-z]{4,}\s+[a-z]{4,}/i.test(v)) warnings.push(`${lang}: "${k}" looks untranslated`);
  }
  for (const k of used) if (!(k in d)) errors.push(`${lang}: code uses t("${k}") but it has no translation`);
}
for (const w of warnings) console.warn("warn:", w);
if (errors.length) {
  for (const e of errors) console.error("error:", e);
  console.error(`\n${errors.length} translation problem(s).`);
  process.exit(1);
}
console.log(`Translations OK: ${langs.length} languages, ${Object.keys(base).length} strings, ${used.size} keys used in code.`);
