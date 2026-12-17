"use client";
import clsx from "clsx";
import { AlertTriangle, FlaskConical, Loader2 } from "lucide-react";
import { useT } from "@/lib/i18n";

export const GRADE_STYLE: Record<string, string> = {
  LOW: "bg-green-50 text-green-800 ring-green-600/20",
  MEDIUM: "bg-amber-50 text-amber-800 ring-amber-600/20",
  HIGH: "bg-orange-50 text-orange-800 ring-orange-600/20",
  CRITICAL: "bg-red-50 text-red-800 ring-red-600/20",
};
export const SEVERITY_STYLE: Record<string, string> = {
  low: "bg-slate-100 text-slate-700",
  medium: "bg-amber-100 text-amber-800",
  high: "bg-orange-100 text-orange-800",
  critical: "bg-red-100 text-red-800",
};

export function MockBadge({ className }: { className?: string }) {
  const { t } = useT();
  return (
    <span title={t("Synthetic sample data. Not a government record.")} className={clsx("inline-flex items-center gap-1 rounded-full bg-orange-100 px-2 py-0.5 text-[11px] font-semibold text-orange-800", className)}>
      <FlaskConical className="h-3 w-3" /> {t("SAMPLE DATA")}
    </span>
  );
}

export function MockBanner() {
  const { t } = useT();
  return (
    <div className="flex items-start gap-3 rounded-lg border border-orange-200 bg-orange-50 px-4 py-3 text-sm text-orange-900">
      <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
      <p>
        <b>{t("Sample data.")}</b>{" "}
        {t("No authorised live source is configured for this state, so these records are synthetic and generated for demonstration. They are not government records and must not be relied on for a transaction.")}
      </p>
    </div>
  );
}

export function GradeBadge({ grade, score }: { grade?: string; score?: number }) {
  const { t, tx } = useT();
  if (!grade) return <span className="text-xs text-slate-500">{t("Not assessed")}</span>;
  return (
    <span className={clsx("inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-xs font-semibold ring-1 ring-inset", GRADE_STYLE[grade])}>
      {tx(`grade.${grade}`, undefined, grade)}
      {score != null && <span className="font-normal">· {score}</span>}
    </span>
  );
}

export function Spinner({ label }: { label?: string }) {
  return (
    <div className="flex items-center gap-2 p-6 text-sm text-slate-500">
      <Loader2 className="h-4 w-4 animate-spin" /> {label || "Loading…"}
    </div>
  );
}

export function ErrorNote({ error }: { error?: string | null }) {
  if (!error) return null;
  return <div className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-800">{error}</div>;
}

export function Stat({ label, value, hint, icon: Icon }: { label: string; value: React.ReactNode; hint?: string; icon?: any }) {
  const { t } = useT();
  return (
    <div className="card p-4">
      <div className="flex items-center justify-between text-xs font-medium text-slate-500">
        {t(label)}
        {Icon && <Icon className="h-4 w-4 text-brand-600" />}
      </div>
      <div className="mt-1 text-2xl font-semibold text-slate-900">{value}</div>
      {hint && <div className="mt-0.5 text-xs text-slate-500">{t(hint)}</div>}
    </div>
  );
}

export function PageHeader({ title, subtitle, actions }: { title: string; subtitle?: string; actions?: React.ReactNode }) {
  const { t } = useT();
  return (
    <div className="mb-6 flex flex-wrap items-end justify-between gap-3">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-slate-900">{t(title)}</h1>
        {subtitle && <p className="mt-1 text-sm text-slate-500">{t(subtitle)}</p>}
      </div>
      {actions && <div className="flex gap-2">{actions}</div>}
    </div>
  );
}

export function Empty({ title, children }: { title: string; children?: React.ReactNode }) {
  const { t } = useT();
  return (
    <div className="rounded-xl border border-dashed border-slate-300 p-8 text-center">
      <p className="text-sm font-medium text-slate-700">{t(title)}</p>
      {children && <div className="mt-2 text-sm text-slate-500">{children}</div>}
    </div>
  );
}

export function RiskGauge({ score, grade }: { score: number; grade: string }) {
  const { t, tx } = useT();
  const color = { LOW: "#15803d", MEDIUM: "#ca8a04", HIGH: "#ea580c", CRITICAL: "#b91c1c" }[grade] || "#334155";
  const r = 42, c = Math.PI * r;
  return (
    <svg viewBox="0 0 100 60" className="h-28 w-44" role="img" aria-label={t("Risk score {score} of 100, {grade}", { score, grade: tx(`grade.${grade}`, undefined, grade) })}>
      <path d="M8 52 A42 42 0 0 1 92 52" fill="none" stroke="#e2e8f0" strokeWidth="9" strokeLinecap="round" />
      <path d="M8 52 A42 42 0 0 1 92 52" fill="none" stroke={color} strokeWidth="9" strokeLinecap="round" strokeDasharray={`${(score / 100) * c} ${c}`} />
      <text x="50" y="46" textAnchor="middle" className="fill-slate-900" fontSize="18" fontWeight="600">{score}</text>
      <text x="50" y="57" textAnchor="middle" className="fill-slate-500" fontSize="6">{t("RISK / 100")}</text>
    </svg>
  );
}

/** Single-series bar chart (one hue; values in text ink; per-bar hover tooltip). */
export function Bars({ data, format = (v: number) => String(v) }: { data: { label: string; value: number }[]; format?: (v: number) => string }) {
  const { t } = useT();
  const max = Math.max(1, ...data.map((d) => d.value));
  if (!data.length) return <p className="text-sm text-slate-500">{t("No data yet.")}</p>;
  return (
    <div className="space-y-2">
      {data.map((d) => (
        <div key={d.label} className="group grid grid-cols-[8rem_1fr_3.5rem] items-center gap-2" title={`${d.label}: ${format(d.value)}`}>
          <span className="truncate text-xs text-slate-600">{d.label}</span>
          <div className="h-3 rounded-r bg-slate-100">
            <div className="h-3 rounded-r bg-brand-600 transition group-hover:bg-brand-800" style={{ width: `${(d.value / max) * 100}%` }} />
          </div>
          <span className="text-right text-xs tabular-nums text-slate-700">{format(d.value)}</span>
        </div>
      ))}
    </div>
  );
}

/** Grade distribution using reserved status colours, always with a text label. */
export function GradeBars({ counts }: { counts: Record<string, number> }) {
  const { t, tx } = useT();
  const name = (g: string) => (g === "UNSCORED" ? t("Not assessed") : tx(`grade.${g}`, undefined, g));
  const order = ["LOW", "MEDIUM", "HIGH", "CRITICAL", "UNSCORED"];
  const fill: Record<string, string> = { LOW: "bg-green-700", MEDIUM: "bg-amber-500", HIGH: "bg-orange-600", CRITICAL: "bg-red-700", UNSCORED: "bg-slate-400" };
  const max = Math.max(1, ...Object.values(counts));
  return (
    <div className="space-y-2">
      {order.filter((g) => counts[g]).map((g) => (
        <div key={g} className="grid grid-cols-[5.5rem_1fr_2.5rem] items-center gap-2" title={`${name(g)}: ${counts[g]}`}>
          <span className="text-xs font-medium text-slate-600">{name(g)}</span>
          <div className="h-3 rounded-r bg-slate-100"><div className={clsx("h-3 rounded-r", fill[g])} style={{ width: `${(counts[g] / max) * 100}%` }} /></div>
          <span className="text-right text-xs tabular-nums text-slate-700">{counts[g]}</span>
        </div>
      ))}
    </div>
  );
}
