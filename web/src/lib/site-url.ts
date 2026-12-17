import { headers } from "next/headers";

/** The public origin, e.g. https://propertycheck.example.in. SITE_URL wins; otherwise it is taken from the
 * request (the proxy's forwarded host and protocol), so no setting is needed behind Caddy or a load balancer. */
export async function siteUrl(): Promise<string> {
  if (process.env.SITE_URL) return process.env.SITE_URL.replace(/\/$/, "");
  const h = await headers();
  const host = h.get("x-forwarded-host") ?? h.get("host") ?? "localhost:3000";
  const proto = h.get("x-forwarded-proto") ?? (host.startsWith("localhost") ? "http" : "https");
  return `${proto}://${host}`;
}
