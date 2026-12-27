import type { MetadataRoute } from "next";
import { elencaGruppi, elencaParlamentari, elencaPartiti, elencaTemi, leggiMeta } from "@/lib/data";
import { PAGINE_ATTIVE } from "@/lib/rotte";
import { PRODUZIONE, PROGETTO } from "@/lib/site";
import { elencaPagineVotazioni, numeroPagine } from "@/lib/votazioni";

export const dynamic = "force-static";

/**
 * Sitemap (S5-03, T5.4): le pagine pubbliche della build, con gli stessi indirizzi canonici (barra finale, trailingSlash).
 * Fuori: /styleguide e la 404 (noindex), i redirect di vercel.json. Data di modifica: aggiornato_il dei dati (meta.json).
 * Sullo staging (senza PIC_PRODUZIONE) la sitemap è vuota: robots.txt vieta tutto e nessun indirizzo deve circolare.
 */
export function percorsiSitemap(): string[] {
  const fissi = ["/", "/temi/", "/gruppi/", "/parlamentari/", "/partiti/", "/votazioni/", "/cos-e-pic/"];
  if (PAGINE_ATTIVE.segnala) fissi.push("/segnala/");
  if (PAGINE_ATTIVE.notelegali) fissi.push("/note-legali/");
  if (PAGINE_ATTIVE.privacy) fissi.push("/privacy/");
  if (PAGINE_ATTIVE.terminiUso) fissi.push("/termini-d-uso/");
  return [
    ...fissi,
    ...elencaTemi().map((id) => `/temi/${id}/`),
    ...elencaGruppi().map((id) => `/gruppi/${id}/`),
    ...elencaPartiti().map((id) => `/partiti/${id}/`),
    ...elencaParlamentari().map((id) => `/parlamentari/${id}/`),
    ...elencaPagineVotazioni().map((id) => `/votazioni/${id}/`),
    ...Array.from({ length: Math.max(numeroPagine() - 1, 0) }, (_, i) => `/votazioni/pagina/${i + 2}/`),
  ];
}

export default function sitemap(): MetadataRoute.Sitemap {
  if (!PRODUZIONE) return [];
  const lastModified = leggiMeta().aggiornato_il;
  return percorsiSitemap().map((p) => ({ url: `${PROGETTO.url}${p}`, lastModified }));
}
