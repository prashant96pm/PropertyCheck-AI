import type { MetadataRoute } from "next";
import { siteUrl } from "@/lib/site-url";

export default async function sitemap(): Promise<MetadataRoute.Sitemap> {
  const base = await siteUrl();
  const page = (path: string, priority: number, changeFrequency: "weekly" | "monthly" | "yearly") => ({ url: `${base}${path}`, priority, changeFrequency });
  return [
    page("", 1, "weekly"),
    page("/coverage", 0.8, "weekly"),
    page("/register", 0.6, "yearly"),
    page("/contact", 0.5, "yearly"),
    page("/privacy", 0.3, "yearly"),
    page("/terms", 0.3, "yearly"),
  ];
}
