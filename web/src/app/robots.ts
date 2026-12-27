import type { MetadataRoute } from "next";
import { PRODUZIONE, PROGETTO } from "@/lib/site";

export const dynamic = "force-static";

// Il prototipo vieta tutto; in produzione (PIC_PRODUZIONE=1) il divieto sparisce e compare l'indirizzo della sitemap (S5-03).
export default function robots(): MetadataRoute.Robots {
  return PRODUZIONE
    ? { rules: { userAgent: "*", allow: "/" }, sitemap: `${PROGETTO.url}/sitemap.xml` }
    : { rules: { userAgent: "*", disallow: "/" } };
}
