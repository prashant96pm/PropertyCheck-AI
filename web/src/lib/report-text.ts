import type { Assessment } from "./types";

type Tx = (key: string, vars: Record<string, any> | undefined, fallback: string) => string;

/** A risk factor's detail in the reader's language from its code and params. Assessments made
 * before params existed keep their English text until re-run. */
export function factorDetail(tx: Tx, code: string, params: Record<string, any> | undefined | null, fallback: string): string {
  if (!params) return fallback;
  return tx(`detail.${code}`, { ...params, kind: params.kind ? tx(`kind.${params.kind}`, undefined, params.kind) : undefined }, fallback);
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

