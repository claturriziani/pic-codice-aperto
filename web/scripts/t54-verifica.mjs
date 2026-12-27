// Verifica di T5.4 (S5-03): Lighthouse in mobile su home, tema, gruppo, profilo, votazione e /votazioni, con le quattro
// categorie (prestazioni, accessibilità, best practice, SEO), sulla build servita con gli header di vercel.json e la
// compressione gzip, come su Vercel. Obiettivo: ≥ 90 in tutte. Risultati in docs/design/t54_lighthouse.json.
// Uso: node scripts/t54-verifica.mjs [cartella]   (default .prova-produzione: la build con PIC_PRODUZIONE=1, web/README.md)
// Le foto della Camera si caricano da documenti.camera.it come sul sito: serve la rete.
import { createServer } from "node:http";
import { existsSync, readFileSync, statSync, writeFileSync } from "node:fs";
import { gzipSync } from "node:zlib";
import path from "node:path";
import { chromium } from "playwright";

const DIR = path.resolve(process.argv[2] ?? ".prova-produzione");
const DESIGN = path.resolve("..", "docs", "design");
const vercel = JSON.parse(readFileSync("vercel.json", "utf8"));
const HEADER = Object.fromEntries(vercel.headers.find((h) => h.source === "/(.*)").headers.map((h) => [h.key, h.value]));
const TIPI = { ".html": "text/html; charset=utf-8", ".js": "text/javascript", ".css": "text/css", ".json": "application/json", ".txt": "text/plain", ".xml": "application/xml", ".woff2": "font/woff2", ".svg": "image/svg+xml", ".png": "image/png", ".ico": "image/x-icon", ".jpg": "image/jpeg", ".wasm": "application/wasm" };
const COMPRIMI = new Set([".html", ".js", ".css", ".json", ".txt", ".xml", ".svg"]);

const server = createServer((req, res) => {
  let f = path.join(DIR, decodeURIComponent((req.url ?? "/").split("?")[0]));
  if (existsSync(f) && statSync(f).isDirectory()) f = path.join(f, "index.html");
  if (!existsSync(f)) { res.writeHead(404, { ...HEADER, "content-type": TIPI[".html"] }).end(readFileSync(path.join(DIR, "404.html"))); return; }
  const est = path.extname(f), corpo = readFileSync(f);
  // come Vercel: file con hash in /_next/static/ in cache per un anno, il resto rivalidato
  const cache = f.includes(`${path.sep}_next${path.sep}static${path.sep}`) ? "public, max-age=31536000, immutable" : "public, max-age=0, must-revalidate";
  const testa = { ...HEADER, "content-type": TIPI[est] ?? "application/octet-stream", "cache-control": cache };
  if (COMPRIMI.has(est) && /gzip/.test(req.headers["accept-encoding"] ?? "")) res.writeHead(200, { ...testa, "content-encoding": "gzip" }).end(gzipSync(corpo));
  else res.writeHead(200, testa).end(corpo);
});
await new Promise((ok) => server.listen(0, "127.0.0.1", ok));
const base = `http://127.0.0.1:${server.address().port}`;

export const PAGINE = [
  { nome: "home", url: "/" },
  { nome: "tema", url: "/temi/sanita/" },
  { nome: "gruppo", url: "/gruppi/camera_gr4133/" },
  { nome: "profilo", url: "/parlamentari/adolfo-urso/" },
  { nome: "votazione", url: "/votazioni/camera_2023_0103_052/" },
  { nome: "votazioni", url: "/votazioni/" },
];

const { default: lighthouse } = await import("lighthouse");
const chromeLauncher = await import("chrome-launcher");
const percorso = existsSync(chromium.executablePath()) ? chromium.executablePath() : "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome";
const chrome = await chromeLauncher.launch({ chromePath: percorso, chromeFlags: ["--headless=new", "--no-sandbox"] });
const giri = Number(process.env.GIRI ?? 3);
const righe = [];
for (const p of PAGINE) {
  // mediana di `giri` misure sulle prestazioni (Lighthouse varia da un giro all'altro)
  const misure = [];
  for (let i = 0; i < giri; i++) {
    const r = await lighthouse(`${base}${p.url}`, { port: chrome.port, output: "json", logLevel: "error", onlyCategories: ["performance", "accessibility", "best-practices", "seo"], formFactor: "mobile" });
    misure.push(r.lhr);
  }
  misure.sort((a, b) => a.categories.performance.score - b.categories.performance.score);
  const lhr = misure[Math.floor(misure.length / 2)];
  const c = lhr.categories, a = lhr.audits;
  const v = {
    pagina: p.nome, url: p.url,
    prestazioni: Math.round(c.performance.score * 100), accessibilita: Math.round(c.accessibility.score * 100),
    best_practice: Math.round(c["best-practices"].score * 100), seo: Math.round(c.seo.score * 100),
    fcp: a["first-contentful-paint"].displayValue, lcp: a["largest-contentful-paint"].displayValue, tbt: a["total-blocking-time"].displayValue,
    cls: a["cumulative-layout-shift"].displayValue, peso: a["total-byte-weight"].displayValue,
    prestazioni_giri: misure.map((m) => Math.round(m.categories.performance.score * 100)),
    falliti: Object.values(a).filter((x) => x.score !== null && x.score < 0.9 && x.scoreDisplayMode === "binary").map((x) => x.id),
  };
  righe.push(v);
  console.log(JSON.stringify(v));
}
await chrome.kill();
server.close();
writeFileSync(path.join(DESIGN, "t54_lighthouse.json"), JSON.stringify({ misurato_il: new Date().toISOString().slice(0, 10), modalita: "mobile (Lighthouse predefinito: Moto G Power, 4G lento, CPU 4×)", giri, pagine: righe }, null, 2) + "\n");
const sotto = righe.filter((r) => Math.min(r.prestazioni, r.accessibilita, r.best_practice, r.seo) < 90);
console.log(sotto.length ? `NO: sotto 90 → ${sotto.map((r) => r.pagina).join(", ")}` : "OK: tutte le pagine ≥ 90 nelle quattro categorie");
process.exit(sotto.length ? 1 : 0);
