import type { MetadataRoute } from "next";
import { siteUrl } from "@/lib/site-url";

// Public pages can be indexed. Signed-in pages, the API and shared report links stay out of search results.
export default async function robots(): Promise<MetadataRoute.Robots> {
  const base = await siteUrl();
  return {
    rules: {
      userAgent: "*",
      allow: ["/", "/coverage", "/privacy", "/terms", "/contact", "/login", "/register"],
      disallow: ["/api/", "/shared/", "/dashboard", "/lookup", "/search", "/properties", "/assistant", "/documents", "/reports",
        "/watchlist", "/org", "/developers", "/admin", "/account"],
    },
    sitemap: `${base}/sitemap.xml`,
  };
}
