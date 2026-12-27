// Verifica di U5 (punto 8, B13): axe-core su /dati, /metodologia, /chi-siamo, /segnala, /privacy, /termini-d-uso,
// /note-legali a 1280 e 390 px; 390 px senza scorrimento orizzontale; tastiera su indice della Metodologia, FAQ espandibili
// e colonne dei file di /dati; schermate in docs/design/u5_*; Lighthouse mobile con gzip su /metodologia e /dati.
// Uso: node scripts/u5-verifica.mjs [--senza-lighthouse]  (dopo npm run build; nessuna richiesta di rete)
import { createServer } from "node:http";
import { existsSync, readFileSync, statSync, writeFileSync } from "node:fs";
import { gzipSync } from "node:zlib";
import path from "node:path";
import { chromium } from "playwright";
import AxeBuilder from "@axe-core/playwright";

const OUT = path.resolve("out"), DESIGN = path.resolve("..", "docs", "design");
const TIPI = { ".html": "text/html; charset=utf-8", ".js": "text/javascript", ".css": "text/css", ".json": "application/json", ".txt": "text/plain", ".woff2": "font/woff2", ".svg": "image/svg+xml" };
const server = createServer((req, res) => {
  let f = path.join(OUT, decodeURIComponent((req.url ?? "/").split("?")[0]));
  if (existsSync(f) && statSync(f).isDirectory()) f = path.join(f, "index.html");
  if (!existsSync(f)) { res.writeHead(404).end(); return; }
  const corpo = readFileSync(f);
  const tipo = TIPI[path.extname(f)] ?? "application/octet-stream";
  if (/gzip/.test(req.headers["accept-encoding"] ?? "") && path.extname(f) !== ".woff2") {
    res.writeHead(200, { "content-type": tipo, "content-encoding": "gzip", "cache-control": "public, max-age=31536000" }).end(gzipSync(corpo));
  } else res.writeHead(200, { "content-type": tipo }).end(corpo);
});
await new Promise((ok) => server.listen(0, "127.0.0.1", ok));
const base = `http://127.0.0.1:${server.address().port}`;
const browser = await chromium.launch().catch(() => chromium.launch({ channel: "chrome" }));
const esiti = [];
const ok = (nome, v, dettaglio = "") => { esiti.push(`${v ? "OK " : "NO "} ${nome}${dettaglio ? ` (${dettaglio})` : ""}`); };
const apri = async (url, larghezza = 1280, extra = {}) => {
  const ctx = await browser.newContext({ viewport: { width: larghezza, height: 900 }, ...extra });
  const page = await ctx.newPage();
  page.on("close", () => ctx.close().catch(() => {}));
  await page.goto(`${base}${url}`); await page.waitForLoadState("networkidle"); await page.waitForTimeout(300);
  return page;
};
const PAGINE = ["/dati/", "/metodologia/", "/chi-siamo/", "/segnala/", "/privacy/", "/termini-d-uso/", "/note-legali/"];

// 1. axe, 390 px, schermate
for (const p of PAGINE) {
  for (const larghezza of [1280, 390]) {
    const page = await apri(p, larghezza, { reducedMotion: "reduce" });
    const r = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"]).analyze();
    const gravi = r.violations.filter((v) => v.impact === "serious" || v.impact === "critical");
    ok(`axe ${p} ${larghezza}px: nessuna violazione seria o critica`, gravi.length === 0, gravi.map((v) => `${v.id}×${v.nodes.length}`).join(", ") || `${r.violations.length} minori`);
    if (larghezza === 390) {
      const largo = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
      ok(`390 px senza scorrimento orizzontale: ${p}`, largo <= 0, String(largo));
    }
    const nome = p.replace(/\//g, "") || "home";
    await page.screenshot({ path: path.join(DESIGN, `u5_${larghezza}_${nome}.png`) });
    await page.close();
  }
}

// 2. tastiera: indice della Metodologia, FAQ, colonne di /dati, focus visibile
{
  const page = await apri("/metodologia/", 1280, { reducedMotion: "reduce" });
  const primo = page.locator(".met-indice a").first();
  await primo.focus();
  const visibile = await primo.evaluate((a) => getComputedStyle(a).outlineStyle !== "none" || getComputedStyle(a).textDecorationLine !== "none");
  await page.keyboard.press("Enter"); await page.waitForTimeout(200);
  ok("tastiera: indice della Metodologia, Invio porta alla sezione", page.url().endsWith("#visione") && visibile, page.url());
  const domanda = page.locator("#domande-frequenti").locator("xpath=ancestor::section[1]").locator("details summary").first();
  await domanda.focus(); await page.keyboard.press("Enter"); await page.waitForTimeout(100);
  const aperta = await domanda.evaluate((s) => s.parentElement.open);
  await page.keyboard.press("Enter"); await page.waitForTimeout(100);
  const chiusa = await domanda.evaluate((s) => !s.parentElement.open);
  ok("tastiera: FAQ della Metodologia si aprono e chiudono con Invio", aperta && chiusa);
  await page.locator("#domande-frequenti").locator("xpath=ancestor::section[1]").screenshot({ path: path.join(DESIGN, "u5_1280_metodologia_faq.png") });
  await page.close();
}
{
  const page = await apri("/dati/", 1280, { reducedMotion: "reduce" });
  const s = page.locator(".dati-colonne summary").first();
  await s.focus(); await page.keyboard.press("Space"); await page.waitForTimeout(100);
  const aperta = await s.evaluate((x) => x.parentElement.open);
  const focus = await s.evaluate((x) => getComputedStyle(x).outlineStyle);
  ok("tastiera: colonne di un file di /dati si aprono con Spazio, focus visibile", aperta && focus !== "none", focus);
  const link = await page.locator("a[download]").count();
  ok("/dati: nessun collegamento di download finché DATI_BASE_URL è vuota (B7)", link === 0, String(link));
  await page.close();
}

// 3. Lighthouse mobile con gzip
if (!process.argv.includes("--senza-lighthouse")) {
  const { default: lighthouse } = await import("lighthouse");
  const chromeLauncher = await import("chrome-launcher");
  const percorso = existsSync(chromium.executablePath()) ? chromium.executablePath() : "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome";
  const chrome = await chromeLauncher.launch({ chromePath: percorso, chromeFlags: ["--headless=new", "--no-sandbox"] });
  const righe = [];
  for (const p of ["/metodologia/", "/dati/"]) {
    const r = await lighthouse(`${base}${p}`, { port: chrome.port, output: "json", onlyCategories: ["performance", "accessibility", "best-practices"], formFactor: "mobile", screenEmulation: { mobile: true, width: 412, height: 823, deviceScaleFactor: 1.75, disabled: false } });
    const c = r.lhr.categories, a = r.lhr.audits;
    const v = { pagina: p, prestazioni: Math.round(c.performance.score * 100), accessibilita: Math.round(c.accessibility.score * 100), best: Math.round(c["best-practices"].score * 100), lcp: a["largest-contentful-paint"].displayValue, tbt: a["total-blocking-time"].displayValue, peso: a["total-byte-weight"].displayValue };
    righe.push(v);
    ok(`Lighthouse ${p}: prestazioni ≥ 90, accessibilità ≥ 95`, v.prestazioni >= 90 && v.accessibilita >= 95, JSON.stringify(v));
  }
  writeFileSync(path.join(DESIGN, "u5_lighthouse.json"), JSON.stringify(righe, null, 2));
  await chrome.kill();
}

console.log(esiti.join("\n"));
await browser.close(); server.close();
process.exit(esiti.some((e) => e.startsWith("NO")) ? 1 : 0);
