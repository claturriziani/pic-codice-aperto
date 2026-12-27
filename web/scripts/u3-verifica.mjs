// Verifica di U3 (punto 14): axe-core su /votazioni (con e senza filtri), /votazioni/pagina/2, pagine di votazione (Camera,
// Senato, voto segreto, Openpolis) e una con un gruppo aperto; tastiera su controlli, barre ed elenco del gruppo;
// movimento ridotto; 390 px senza scorrimento orizzontale; schermate a 1280 e 390 px in docs/design/u3_*; Lighthouse mobile
// con gzip sulla pagina di votazione più pesante e su /votazioni.
// Uso: node scripts/u3-verifica.mjs [--senza-lighthouse]  (dopo npm run build; nessuna richiesta di rete)
import { createServer } from "node:http";
import { existsSync, readFileSync, readdirSync, statSync, writeFileSync } from "node:fs";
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

// pagine di esempio scelte dai dati, non scritte qui
const pagine = readdirSync(path.join(OUT, "votazioni")).filter((d) => d !== "pagina" && existsSync(path.join(OUT, "votazioni", d, "index.html")));
const DATI = path.resolve("..", "data", "processed", "site");
const leggi = (f) => JSON.parse(readFileSync(path.join(DATI, f), "utf8"));
const file = Object.fromEntries(pagine.map((id) => [id, leggi(`votazioni/${id}.json`)]));
const piuPesante = pagine.map((id) => [id, statSync(path.join(OUT, "votazioni", id, "index.html")).size]).sort((a, b) => b[1] - a[1])[0][0];
const camera = pagine.filter((id) => file[id].votazione.ramo === "camera" && file[id].voti && file[id].votazione.fonte !== "openpolis").sort().at(-1);
const senato = pagine.filter((id) => file[id].votazione.ramo === "senato" && file[id].voti && file[id].votazione.fonte !== "openpolis").sort().at(-1);
const segreta = pagine.find((id) => file[id].votazione.voto_segreto);
// una votazione con voti Openpolis presa da meta.json (dal 29/11/2026 C.705 ha i dati ufficiali della Camera)
const openpolis = leggi("meta.json").votazioni_openpolis.map((o) => o.votazione_id).find((id) => pagine.includes(id));
const gruppoGrande = (id) => [...file[id].posizioni_gruppi].sort((a, b) => b.n_membri - a.n_membri)[0].soggetto_id;
const conGruppo = `/votazioni/${camera}/?gruppo=${gruppoGrande(camera)}`;
const tema = leggi("votazioni/index.json") && pagine.map((id) => file[id].votazione.tema_id).find(Boolean);

// 1. axe-core: nessuna violazione seria o critica
const daControllare = ["/votazioni/", `/votazioni/?tema=${tema}&ramo=senato`, "/votazioni/?voti=tutte&tipo=mozioni", "/votazioni/pagina/2/",
  `/votazioni/${camera}/`, `/votazioni/${senato}/`, `/votazioni/${segreta}/`, `/votazioni/${openpolis}/`, conGruppo];
for (const p of daControllare) {
  for (const larghezza of [1280, 390]) {
    const page = await apri(p, larghezza);
    await page.waitForTimeout(500);
    const r = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"]).analyze();
    const gravi = r.violations.filter((v) => v.impact === "serious" || v.impact === "critical");
    ok(`axe ${p} ${larghezza}px: nessuna violazione seria o critica`, gravi.length === 0, gravi.map((v) => `${v.id}×${v.nodes.length}`).join(", ") || `${r.violations.length} minori`);
    const largo = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
    if (larghezza === 390) ok(`390 px senza scorrimento orizzontale: ${p}`, largo <= 0, String(largo));
    await page.close();
  }
}

// 2. tastiera: controllo Gruppi/Partiti, apertura dell'elenco del gruppo, filtro per voto, chiusura; filtri dell'elenco
{
  const page = await apri(`/votazioni/${camera}/`, 1280, { reducedMotion: "reduce" });
  const g = gruppoGrande(camera);
  const bottone = page.locator(`[data-apri-gruppo="${g}"]`); // dal 09/11 (D-114) il nome nella barra apre il dettaglio
  await bottone.focus(); await page.keyboard.press("Enter");
  await page.waitForSelector(`[data-elenco-gruppo="${g}"] .elenco-voti li`);
  ok("tastiera: Invio sul pulsante apre l'elenco del gruppo e scrive ?gruppo=", page.url().includes(`gruppo=${g}`));
  ok("aria-expanded vero sul pulsante del gruppo aperto", (await bottone.getAttribute("aria-expanded")) === "true");
  const pillola = page.locator(`[data-elenco-gruppo="${g}"] button.pillola`).nth(1);
  await pillola.focus(); await page.keyboard.press("Enter"); await page.waitForTimeout(300);
  ok("tastiera: filtro per voto con Invio (?voto=)", page.url().includes("voto="));
  const focus = await page.evaluate(() => getComputedStyle(document.activeElement).outlineStyle !== "none" || getComputedStyle(document.activeElement).boxShadow !== "none");
  ok("focus visibile sul filtro", focus);
  const trans = await page.locator(".voti-punti circle").first().evaluate((c) => getComputedStyle(c).transitionDuration);
  // la regola globale del sito per il movimento ridotto porta le durate a 0,01 ms
  ok("prefers-reduced-motion: nessuna transizione sui punti", parseFloat(trans) < 0.001, trans);
  const finali = await page.locator("[data-valore-finale]").evaluateAll((els) => els.map((e) => [e.getAttribute("data-valore-finale"), e.textContent]));
  ok("prefers-reduced-motion: numeri al valore finale", finali.every(([f, t]) => (t ?? "").replace(/\./g, "").includes(f ?? "")));
  ok("vista Partiti tolta (D-114)", (await page.getByRole("button", { name: "Partiti", exact: true }).count()) === 0);
  await page.close();
  const elenco = await apri("/votazioni/", 1280);
  await elenco.locator("#f-ramo").focus(); await elenco.keyboard.press("ArrowDown"); await elenco.waitForTimeout(300);
  await elenco.locator("#f-ramo").selectOption("senato"); await elenco.waitForSelector('[data-elenco="filtrato"] article');
  ok("elenco: il filtro ramo scrive ?ramo= e mostra le righe filtrate", elenco.url().includes("ramo=senato") && (await elenco.locator('[data-elenco="filtrato"] article[data-ramo=camera]').count()) === 0);
  await elenco.close();
}

// 3. schermate a 1280 e 390 px
for (const [larghezza, nome] of [[1280, "1280"], [390, "390"]]) {
  let page = await apri(`/votazioni/?tema=${tema}&ramo=senato`, larghezza);
  await page.waitForSelector('[data-elenco="filtrato"] article');
  await page.screenshot({ path: path.join(DESIGN, `u3_${nome}_elenco_filtrato.png`), fullPage: false });
  await page.close();
  page = await apri("/votazioni/", larghezza);
  await page.screenshot({ path: path.join(DESIGN, `u3_${nome}_elenco.png`), fullPage: false });
  await page.close();
  page = await apri(conGruppo, larghezza);
  await page.waitForSelector("[data-elenco-gruppo] .elenco-voti li");
  await page.locator("section:has(#voti)").screenshot({ path: path.join(DESIGN, `u3_${nome}_votazione_gruppo_aperto.png`) });
  await page.locator("header.tema-testa").screenshot({ path: path.join(DESIGN, `u3_${nome}_votazione_intestazione.png`) });
  await page.close();
  page = await apri(`/votazioni/${segreta}/`, larghezza);
  await page.screenshot({ path: path.join(DESIGN, `u3_${nome}_voto_segreto.png`), fullPage: true });
  await page.close();
  page = await apri(`/votazioni/${openpolis}/`, larghezza);
  await page.locator("section:has(#numeri)").screenshot({ path: path.join(DESIGN, `u3_${nome}_openpolis.png`) });
  await page.close();
}

// 4. peso: pagina di votazione più grande, con gzip
const pesoHtml = statSync(path.join(OUT, "votazioni", piuPesante, "index.html")).size;
const pesoGzip = gzipSync(readFileSync(path.join(OUT, "votazioni", piuPesante, "index.html"))).length;
ok(`pagina di votazione più grande: ${piuPesante}`, true, `HTML ${pesoHtml} byte, gzip ${pesoGzip} byte`);

// 5. Lighthouse mobile con gzip
if (!process.argv.includes("--senza-lighthouse")) {
  const { default: lighthouse } = await import("lighthouse");
  const chromeLauncher = await import("chrome-launcher");
  const percorso = existsSync(chromium.executablePath()) ? chromium.executablePath() : "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome";
  const chrome = await chromeLauncher.launch({ chromePath: percorso, chromeFlags: ["--headless=new", "--no-sandbox"] });
  const righe = [];
  for (const p of ["/votazioni/", `/votazioni/${piuPesante}/`]) {
    const r = await lighthouse(`${base}${p}`, { port: chrome.port, output: "json", onlyCategories: ["performance", "accessibility", "best-practices"], formFactor: "mobile", screenEmulation: { mobile: true, width: 412, height: 823, deviceScaleFactor: 1.75, disabled: false } });
    const c = r.lhr.categories, a = r.lhr.audits;
    const v = { pagina: p, prestazioni: Math.round(c.performance.score * 100), accessibilita: Math.round(c.accessibility.score * 100), best: Math.round(c["best-practices"].score * 100), lcp: a["largest-contentful-paint"].displayValue, tbt: a["total-blocking-time"].displayValue, peso: a["total-byte-weight"].displayValue };
    righe.push(v);
    ok(`Lighthouse ${p}: prestazioni ≥ 90, accessibilità ≥ 95`, v.prestazioni >= 90 && v.accessibilita >= 95, JSON.stringify(v));
  }
  writeFileSync(path.join(DESIGN, "u3_lighthouse.json"), JSON.stringify({ piuPesante, pesoHtml, pesoGzip, righe }, null, 2));
  await chrome.kill();
}

console.log(esiti.join("\n"));
await browser.close(); server.close();
process.exit(esiti.some((e) => e.startsWith("NO")) ? 1 : 0);
