import { L, intlLocale, loc } from "./locale-state";

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

type Opts = Omit<RequestInit, "body"> & { body?: unknown; form?: FormData };

export async function api<T = any>(path: string, opts: Opts = {}): Promise<T> {
  const { body, form, headers, ...rest } = opts;
  const res = await fetch(`/api${path}`, {
    credentials: "include",
    ...rest,
    headers: form ? headers : { "Content-Type": "application/json", ...(headers || {}) },
    body: form ?? (body !== undefined ? JSON.stringify(body) : undefined),
  });
  if (!res.ok) {
    let msg = res.statusText;
    try {
      const j = await res.json();
      msg = typeof j.detail === "string" ? j.detail : JSON.stringify(j.detail);
    } catch {}
    throw new ApiError(res.status, msg);
  }
  const ct = res.headers.get("content-type") || "";
  return (ct.includes("application/json") ? res.json() : res.text()) as Promise<T>;
}

export { loc };

export const inr = (v?: number | null) =>
  v == null ? "-" : "₹" + v.toLocaleString("en-IN");

export const inrShort = (v?: number | null) => {
  if (v == null) return "-";
  const unit = (n: string, u: string) => (L.dict[`₹{n} ${u}`] ?? `₹{n} ${u}`).replace("{n}", n);
  if (v >= 1e7) return unit((v / 1e7).toFixed(2), "Cr");
  if (v >= 1e5) return unit((v / 1e5).toFixed(1), "L");
  return inr(v);
};

export const fmtDate = (s?: string | null) =>
  s ? new Date(s).toLocaleDateString(intlLocale(), { day: "2-digit", month: "short", year: "numeric" }) : "-";

export const sqmToSqft = (m?: number | null) => (m ? Math.round(m * 10.7639).toLocaleString("en-IN") : "-");
