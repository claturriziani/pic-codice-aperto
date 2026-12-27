// Controllo di produzione dopo `next build` (U5, B11, D-113). Solo con PIC_PRODUZIONE=1: la build fallisce se una pagina
// pubblica contiene il segnaposto [DA SCRIVERE] (testi non documentati, componente InPreparazione) o il modulo di
// «Segnala un errore» non è configurato (NEXT_PUBLIC_TALLY_URL assente). In sviluppo e sullo staging della beta il
// controllo non blocca: i segnaposto restano visibili e marcati.
// Cartella controllata: NEXT_DIST_DIR (build dei test) oppure web/out.
import { existsSync, readdirSync, readFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

export const SEGNAPOSTO = "[DA SCRIVERE]";
export const MODULO_NON_CONFIGURATO = "data-modulo-non-configurato";

function* pagineHtml(dir) {
  for (const e of readdirSync(dir, { withFileTypes: true })) {
    const p = path.join(dir, e.name);
    if (e.isDirectory()) yield* pagineHtml(p);
    else if (e.name.endsWith(".html")) yield p;
  }
}

/** Pagine della build con un segnaposto o con il modulo non configurato: [{ pagina, problemi }]. */
export function problemiProduzione(dir) {
  const esito = [];
  for (const f of pagineHtml(dir)) {
    const html = readFileSync(f, "utf8");
    const problemi = [];
    // conteggio sul testo visibile (il payload della pagina negli <script> ripete lo stesso testo); basta una presenza per fermare
    const visibile = html.replace(/<script[\s\S]*?<\/script>/g, "");
    const n = Math.max(visibile.split(SEGNAPOSTO).length - 1, html.includes(SEGNAPOSTO) ? 1 : 0);
    if (n > 0) problemi.push(`${n} segnaposto ${SEGNAPOSTO}`);
    if (html.includes(MODULO_NON_CONFIGURATO)) problemi.push("modulo «Segnala un errore» non configurato (NEXT_PUBLIC_TALLY_URL)");
    if (problemi.length) esito.push({ pagina: `/${path.relative(dir, f).replace(/index\.html$/, "").replace(/\\/g, "/")}`, problemi });
  }
  return esito;
}

const URL_SITO = "https://www.parlamentoinchiaro.it";
const attributo = (html, re) => html.match(re)?.[1] ?? null;
const meta = (html, chiave) => attributo(html, new RegExp(`<meta (?:name|property)="${chiave}" content="([^"]*)"`));

/**
 * SEO della build di produzione (S5-03, T5.4): robots.txt con Allow e Sitemap; sitemap.xml con indirizzi che esistono nella
 * build; ogni pagina indicizzabile (senza noindex) ha title, description, og:title, og:description e il canonico uguale al
 * proprio indirizzo, ed è nella sitemap. Titoli o descrizioni ripetuti non fermano la build (due votazioni possono avere lo
 * stesso titolo ufficiale): si contano a parte. Restituisce { problemi, ripetuti, pagine }.
 */
export function problemiSeo(dir) {
  const problemi = [];
  const robots = readFileSync(path.join(dir, "robots.txt"), "utf8");
  if (!/Allow: \/\n/.test(robots)) problemi.push("robots.txt senza «Allow: /»");
  if (!robots.includes(`Sitemap: ${URL_SITO}/sitemap.xml`)) problemi.push("robots.txt senza l'indirizzo della sitemap");
  const sitemap = new Set([...readFileSync(path.join(dir, "sitemap.xml"), "utf8").matchAll(/<loc>([^<]+)<\/loc>/g)].map((m) => m[1]));
  for (const u of sitemap) {
    const rel = u.startsWith(URL_SITO) ? u.slice(URL_SITO.length) : null;
    if (!rel || !rel.endsWith("/") || !existsSync(path.join(dir, rel, "index.html"))) problemi.push(`sitemap: ${u} non è una pagina della build`);
  }
  const titoli = new Map(), descrizioni = new Map();
  let pagine = 0;
  for (const f of pagineHtml(dir)) {
    const rel = `/${path.relative(dir, f).replace(/\\/g, "/")}`;
    if (!rel.endsWith("/index.html")) continue; // 404.html e simili
    const html = readFileSync(f, "utf8");
    const robotsMeta = meta(html, "robots") ?? "";
    if (/noindex/.test(robotsMeta)) continue;
    pagine++;
    const indirizzo = `${URL_SITO}${rel.replace(/index\.html$/, "")}`;
    const titolo = attributo(html, /<title>([^<]*)<\/title>/), descrizione = meta(html, "description");
    const mancano = [["title", titolo], ["description", descrizione], ["og:title", meta(html, "og:title")], ["og:description", meta(html, "og:description")]].filter(([, v]) => !v).map(([k]) => k);
    if (mancano.length) problemi.push(`${indirizzo}: manca ${mancano.join(", ")}`);
    const canonico = attributo(html, /<link rel="canonical" href="([^"]*)"/);
    if (canonico !== indirizzo) problemi.push(`${indirizzo}: canonico ${canonico ?? "assente"}`);
    if (!sitemap.has(indirizzo)) problemi.push(`${indirizzo}: non è nella sitemap`);
    for (const [mappa, v] of [[titoli, titolo], [descrizioni, descrizione]]) if (v) mappa.set(v, [...(mappa.get(v) ?? []), indirizzo]);
  }
  const ripetuti = [...titoli, ...descrizioni].filter(([, l]) => l.length > 1).map(([v, l]) => ({ valore: v, pagine: l }));
  return { problemi, ripetuti, pagine };
}

const principale = process.argv[1] && pathToFileURL(path.resolve(process.argv[1])).href === import.meta.url;
if (principale) {
  const radice = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
  const dir = path.resolve(radice, process.argv[2] ?? process.env.NEXT_DIST_DIR ?? "out");
  if (process.env.PIC_PRODUZIONE !== "1") {
    console.log("[produzione] controllo dei segnaposto non bloccante: PIC_PRODUZIONE non impostata (sviluppo o staging)");
    process.exit(0);
  }
  const esito = problemiProduzione(dir);
  if (esito.length) {
    console.error(`[produzione] build di produzione fermata: ${esito.length} pagine con testi da completare`);
    for (const e of esito) console.error(`  ${e.pagina}: ${e.problemi.join("; ")}`);
    process.exit(1);
  }
  console.log("[produzione] nessun segnaposto e modulo configurato");
  const seo = problemiSeo(dir);
  if (seo.problemi.length) {
    console.error(`[produzione] build di produzione fermata: ${seo.problemi.length} problemi SEO`);
    for (const p of seo.problemi.slice(0, 50)) console.error(`  ${p}`);
    process.exit(1);
  }
  console.log(`[produzione] SEO: ${seo.pagine} pagine indicizzabili con title, description, Open Graph, canonico e sitemap; ${seo.ripetuti.length} titoli o descrizioni ripetuti`);
}
