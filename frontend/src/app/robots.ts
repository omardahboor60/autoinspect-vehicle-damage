import type { MetadataRoute } from "next";

import { siteUrl } from "@/lib/site-config";

export default function robots(): MetadataRoute.Robots {
  return {
    rules: {
      userAgent: "*",
      allow: ["/", "/research"],
      disallow: ["/dashboard", "/inspections", "/settings", "/dev"],
    },
    sitemap: `${siteUrl}/sitemap.xml`,
  };
}
