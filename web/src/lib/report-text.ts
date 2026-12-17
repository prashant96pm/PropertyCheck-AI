import type { Assessment } from "./types";
import EN_TEMPLATES from "./locales/en-templates";
import { loc } from "./locale-state";

type Tx = (key: string, vars: Record<string, any> | undefined, fallback: string) => string;

/** Params for a detail saved before params were stored, read back from its English text. */
function inferParams(key: string, english: string): Record<string, string> | null {
  const tpl = EN_TEMPLATES[key];
  if (!tpl || !english) return null;
  const parts = tpl.split(/(\{\w+\})/);
  const names = parts.filter((_, i) => i % 2).map((p) => p.slice(1, -1));
  const rx = new RegExp("^" + parts.map((p, i) => (i % 2 ? "(.+?)" : p.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"))).join("") + "$", "s");
  const m = english.match(rx);
  return m ? Object.fromEntries(names.map((n, i) => [n, m[i + 1]])) : null;
}

/** A risk factor's detail in the reader's language from its code and params. Names and places in it
 * go through the glossary. */
export function factorDetail(tx: Tx, code: string, params: Record<string, any> | undefined | null, fallback: string): string {
  const p = params ?? inferParams(`detail.${code}`, fallback);
  if (!p) return fallback;
  const q = Object.fromEntries(Object.entries(p).map(([k, v]) => [k, typeof v === "string" && k !== "kind" ? loc(v) : v]));
  return tx(`detail.${code}`, { ...q, kind: p.kind ? tx(`kind.${p.kind}`, undefined, p.kind) : undefined }, fallback);
}

/** The rules-based summary, phrased in the user's language from the assessment's facts. English (and any
 * language without the summary templates) shows the server's text, which may be Gemini-written. */
export function localSummary(a: Assessment, tx: Tx, tf: (code: string, fallback: string) => string, has: (k: string) => boolean): string {
  if (!has("summary.score")) return a.summary || "";
  const chain = (a.title_chain || {}) as any;
  const parts = [tx(`summary.${a.verdict}`, undefined, ""), tx("summary.score", { score: a.score, grade: tx(`grade.${a.grade}`, undefined, a.grade) }, "")];
  if (a.factors.some((f) => f.code === "EC_NOT_CHECKED")) parts.push(tx("summary.chain_not_checked", undefined, ""));
  else if (chain.breaks?.length) parts.push(tx("summary.chain_breaks", { n: chain.total_transfers, from: chain.covered_from, breaks: chain.breaks.length }, ""));
  else parts.push(tx("summary.chain_ok", { n: chain.total_transfers, from: chain.covered_from }, ""));
  const issues = Array.from(new Set(a.factors.map((f) => tf(f.code, f.title)))).slice(0, 4).join("; ");
  if (issues) parts.push(tx("summary.issues", { issues }, ""));
  if (a.based_on_mock_data) parts.push(tx("summary.mock", undefined, ""));
  return parts.filter(Boolean).join(" ");
}

