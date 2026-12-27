// Screenshot del design (A1, D-138): serve web/out e fotografa alcune pagine a 390, 768 e 1280 px in docs/design/.
// Uso: node scripts/screenshot-design.mjs [prefisso] (dopo npm run build). Controlla anche lo scorrimento orizzontale.
import { createServer } from "node:http";
import { existsSync, readFileSync, statSync, mkdirSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "playwright";

const WEB = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const OUT = path.join(WEB, "out");
const DEST = path.resolve(WEB, "..", "docs", "design");
const prefisso = process.argv[2] ?? "a1";
const TIPI = { ".html": "text/html", ".js": "text/javascript", ".css": "text/css", ".json": "application/json", ".woff2": "font/woff2", ".svg": "image/svg+xml" };
// A2 (D-139): nome con il numero della schermata di PIC/screen (a2_NN_<pagina>_<larghezza>.png), pagina intera
const PAGINE_PER_PREFISSO = {
  a1: [["styleguide", "/styleguide/"], ["profilo", "/parlamentari/marco-meloni/?tema=ambiente-energia#votazioni"], ["home", "/"]],
  a2: [["01_home", "/"], ["07_profilo", "/parlamentari/aboubakar-soumahoro/"], ["06_parlamentari", "/parlamentari/"]],
  // sessione 3b: gruppi, partiti, votazioni, temi (schermate 02-05 e 08-11 di PIC/screen)
  a2b: [["02_temi", "/temi/"], ["03_tema", "/temi/ambiente-energia/"], ["04_gruppi", "/gruppi/"], ["05_gruppo", "/gruppi/camera_gr4154/"],
    ["08_partiti", "/partiti/"], ["09_partito", "/partiti/avs/"], ["10_votazioni", "/votazioni/"], ["11_votazione", "/votazioni/camera_2026_0742_049/"], ["01_home", "/"]],
};
const PAGINE = PAGINE_PER_PREFISSO[prefisso] ?? PAGINE_PER_PREFISSO.a1;
const intera = (nome) => nome === "styleguide" || prefisso !== "a1";
// file: a2b scrive con il prefisso a2 (a2_NN_<pagina>_<larghezza>.png, D-139)
const prefissoFile = prefisso === "a2b" ? "a2" : prefisso;
const LARGHEZZE = [390, 768, 1280];

mkdirSync(DEST, { recursive: true });
const server = createServer((req, res) => {
  let f = path.join(OUT, decodeURIComponent((req.url ?? "/").split("?")[0]));
  if (existsSync(f) && statSync(f).isDirectory()) f = path.join(f, "index.html");
  if (!existsSync(f)) { res.writeHead(404).end(); return; }
  res.writeHead(200, { "content-type": TIPI[path.extname(f)] ?? "application/octet-stream" }).end(readFileSync(f));
});
await new Promise((ok) => server.listen(0, "127.0.0.1", ok));
const base = `http://127.0.0.1:${server.address().port}`;
const browser = await chromium.launch().catch(() => chromium.launch({ channel: "chrome" }));
let errori = 0;
for (const [nome, url] of PAGINE) {
  for (const w of LARGHEZZE) {
    const page = await browser.newPage({ viewport: { width: w, height: 900 }, reducedMotion: "reduce" });
    await page.goto(base + url, { waitUntil: "networkidle" });
    // content-visibility: auto non disegna le sezioni fuori vista: per la foto della pagina intera si disegna tutto
    await page.addStyleTag({ content: ".home-sezione, .tema-sezione { content-visibility: visible !important; }" });
    const largo = await page.evaluate(() => document.documentElement.scrollWidth);
    if (largo > w) { errori++; console.error(`${nome} ${w}px: scrollWidth ${largo}`); }
    // elenchi molto lunghi (/parlamentari, centinaia di righe): solo i primi 2600 px della pagina
    const alto = await page.evaluate(() => document.documentElement.scrollHeight);
    // pagine molto lunghe (elenchi di centinaia di righe): solo la parte alta della pagina
    const lunghe = { _parlamentari: 2600, _gruppo: 6000, _partito: 6000, _tema: 6000, _votazione: 4600 };
    const taglio = Object.entries(lunghe).find(([k]) => nome.endsWith(k))?.[1];
    const ritaglio = intera(nome) && taglio && alto > taglio + 400 ? { clip: { x: 0, y: 0, width: w, height: taglio } } : {};
    await page.screenshot({ path: path.join(DEST, `${prefissoFile}_${nome}_${w}.png`), fullPage: intera(nome), ...ritaglio });
    console.log(`${prefissoFile}_${nome}_${w}.png  scrollWidth ${largo}`);
    await page.close();
  }
}
await browser.close();
server.closeAllConnections(); server.close();
process.exit(errori ? 1 : 0);
