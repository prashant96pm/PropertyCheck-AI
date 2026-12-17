"use client";
import { useState } from "react";
import { useT } from "@/lib/i18n";
import { intlLocale } from "@/lib/locale-state";

/** Single-series daily column chart: one hue, recessive axis, hover tooltip per day, and the
 * peak and latest values labelled. A visually hidden table carries the same numbers. */
export default function Columns({ data, label }: { data: { date: string; value: number }[]; label: string }) {
  const { t } = useT();
  const [hover, setHover] = useState<number | null>(null);
  const max = Math.max(1, ...data.map((d) => d.value));
  const W = 600, H = 160, pad = 18;
  const bw = (W - pad * 2) / Math.max(1, data.length);
  const peak = data.reduce((m, d, i) => (d.value > data[m].value ? i : m), 0);
  const fmt = (iso: string) => new Date(iso + "T00:00:00").toLocaleDateString(intlLocale(), { day: "numeric", month: "short" });
  if (!data.length) return <p className="text-sm text-slate-500">{t("No data yet.")}</p>;
  const h = data[hover ?? -1];
  return (
    <div className="relative">
      <svg viewBox={`0 0 ${W} ${H + 20}`} className="w-full" role="img" aria-label={t("{label}, daily", { label })}>
        <line x1={pad} x2={W - pad} y1={H} y2={H} stroke="#cbd5e1" strokeWidth="1" />
        <text x={pad} y={12} fontSize="10" fill="#64748b">{max}</text>
        {data.map((d, i) => {
          const bh = (d.value / max) * (H - 24);
          const x = pad + i * bw;
          return (
            <g key={d.date} onMouseEnter={() => setHover(i)} onMouseLeave={() => setHover(null)}>
              <rect x={x} y={0} width={bw} height={H} fill="transparent" />
              {d.value > 0 && <rect x={x + 1} y={H - bh} width={Math.max(1, bw - 2)} height={bh} rx={Math.min(4, bw / 3)} fill={hover === i ? "#115e59" : "#0f766e"} />}
              {(i === peak || i === data.length - 1) && d.value > 0 && (
                <text x={x + bw / 2} y={H - bh - 4} fontSize="10" textAnchor="middle" fill="#334155">{d.value}</text>
              )}
            </g>
          );
        })}
        <text x={pad} y={H + 14} fontSize="10" fill="#64748b">{fmt(data[0].date)}</text>
        <text x={W - pad} y={H + 14} fontSize="10" textAnchor="end" fill="#64748b">{fmt(data[data.length - 1].date)}</text>
      </svg>
      {h && (
        <div className="pointer-events-none absolute right-0 top-0 rounded-md bg-slate-900 px-2 py-1 text-xs text-white">
          {fmt(h.date)}: <b>{h.value}</b>
        </div>
      )}
      <table className="sr-only">
        <caption>{label}</caption>
        <tbody>{data.map((d) => <tr key={d.date}><th>{d.date}</th><td>{d.value}</td></tr>)}</tbody>
      </table>
    </div>
  );
}
