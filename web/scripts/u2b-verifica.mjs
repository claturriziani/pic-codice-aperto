// Verifica di U2b (punto 11): axe-core, tastiera, scorrimento orizzontale a 390 px, movimento ridotto, schermate a 1280 e
// 390 px in docs/design/u2b_*, Lighthouse mobile con gzip. Sostituisce scripts/u2-verifica.mjs (card apribili tolte, D-101).
// Uso: node scripts/u2b-verifica.mjs [--senza-lighthouse]  (dopo npm run build; nessuna richiesta di rete)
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

// gruppo più grande (più seggi) e tema più grande (file più pesante) dall'export, non scritti qui
const DATI = path.resolve("..", "data", "processed", "site");
const leggi = (f) => JSON.parse(readFileSync(path.join(DATI, f), "utf8"));
const gruppi = leggi("rami/camera.json").gruppi.map((g) => g.id).concat(leggi("rami/senato.json").gruppi.map((g) => g.id));
const gruppoGrande = gruppi.map((id) => leggi(`gruppi/${id}.json`)).sort((a, b) => b.seggi - a.seggi)[0].id;
const temaGrande = (await import("node:fs")).readdirSync(path.join(DATI, "temi")).filter((f) => f.endsWith(".json"))
  .map((f) => [f.slice(0, -5), statSync(path.join(DATI, "temi", f)).size]).sort((a, b) => b[1] - a[1])[0][0];
const conUsciti = gruppi.map((id) => leggi(`gruppi/${id}.json`)).find((g) => ["dall_inizio", "entrato_dopo", "uscito"].every((b) => g.percorsi_membri.some((p) => p.blocco === b))).id;

// 1. axe-core: nessuna violazione seria o critica
for (const p of ["/", "/temi/", `/temi/${temaGrande}/`, "/gruppi/", `/gruppi/${conUsciti}/`, "/metodologia/"]) {
  for (const larghezza of [1280, 390]) {
    const page = await apri(p, larghezza);
    const r = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"]).analyze();
    const gravi = r.violations.filter((v) => v.impact === "serious" || v.impact === "critical");
    ok(`axe ${p} ${larghezza}px: nessuna violazione seria o critica`, gravi.length === 0, gravi.map((v) => `${v.id}×${v.nodes.length}`).join(", ") || `${r.violations.length} minori`);
    await page.close();
  }
}

// 2. emicicli: tastiera, nome e seggi, collegamento alla pagina del gruppo; schermate con un gruppo selezionato
for (const [larghezza, nome] of [[1280, "1280"], [768, "768"], [390, "390"]]) {
  const page = await apri("/", larghezza, { reducedMotion: "reduce" });
  ok(`${nome}: menu nell'ordine di D-99`, (await page.locator("nav[aria-label=Principale] a").allInnerTexts()).join("|") === "Temi|Gruppi|Parlamentari|Metodologia");
  await page.locator("#composizione").scrollIntoViewIfNeeded();
  const voce = page.locator("svg[data-ramo=senato]").locator("xpath=ancestor::figure").locator(".legenda-voce").last();
  await voce.focus(); await page.keyboard.press("Enter"); await page.waitForTimeout(200);
  ok(`${nome}: Invio sulla legenda seleziona il gruppo`, (await voce.getAttribute("aria-pressed")) === "true");
  ok(`${nome}: compare «Pagina del gruppo →»`, (await page.getByRole("link", { name: "Pagina del gruppo →" }).count()) > 0);
  // testo centrale dentro lo spazio libero: nessuna riga più larga del vuoto interno e nessun seggio sotto il testo
  const sovrapposti = await page.evaluate(() => {
    let n = 0;
    for (const svg of document.querySelectorAll("svg[data-ramo]")) {
      const testi = [...svg.querySelectorAll(".emiciclo-testo, .emiciclo-numero")].map((t) => t.getBoundingClientRect());
      for (const c of svg.querySelectorAll("circle")) {
        const b = c.getBoundingClientRect();
        for (const t of testi) if (b.right > t.left && b.left < t.right && b.bottom > t.top && b.top < t.bottom) n++;
      }
    }
    return n;
  });
  ok(`${nome}: numero e nome dentro lo spazio libero degli emicicli`, sovrapposti === 0, `${sovrapposti} seggi sotto il testo`);
  await page.locator("section:has(#composizione)").screenshot({ path: path.join(DESIGN, `u2b_${nome}_emicicli_gruppo_selezionato.png`) });
  await page.close();
}

// 3. card dei temi come collegamento (D-101), da tastiera
for (const [larghezza, nome] of [[1280, "1280"], [390, "390"]]) {
  const page = await apri("/", larghezza);
  const card = page.locator(".griglia-temi a.card-tema-link").first();
  const href = await card.getAttribute("href");
  ok(`${nome}: card dei temi → /temi/<id>/#votazioni`, /^\/temi\/[^/]+\/#votazioni$/.test(href ?? ""), href ?? "");
  ok(`${nome}: nessun pulsante di apertura nelle card`, (await page.locator(".card-tema-pulsante, .pannello-tema").count()) === 0);
  await page.locator("section:has(#temi)").screenshot({ path: path.join(DESIGN, `u2b_${nome}_card_temi.png`) });
  await card.focus(); await page.keyboard.press("Enter"); await page.waitForURL(/\/temi\//); await page.waitForTimeout(400);
  ok(`${nome}: Invio sulla card apre la sezione votazioni del tema`, (await page.evaluate(() => location.hash)) === "#votazioni");
  await page.close();
}

// 4. Posizioni del tema (barre, due controlli) e pagina del gruppo (tre blocchi), esito colorato
for (const [larghezza, nome] of [[1280, "1280"], [390, "390"]]) {
  let page = await apri(`/temi/${temaGrande}/?ramo=camera&soggetti=gruppi`, larghezza);
  await page.locator("section:has(#posizioni)").screenshot({ path: path.join(DESIGN, `u2b_${nome}_posizioni_tema.png`) });
  const esiti_ = await page.locator(".riga-vot-esito").allInnerTexts();
  ok(`${nome}: esiti scritti`, esiti_.length > 0 && esiti_.every((t) => /^(Approvata|Respinta)$/.test(t)));
  for (const e of ["approvata", "respinta"]) {
    const riga = page.locator(`.riga-vot[data-esito=${e}]`).first();
    if (await riga.count()) await riga.screenshot({ path: path.join(DESIGN, `u2b_${nome}_esito_${e}.png`) });
  }
  await page.close();
  page = await apri(`/gruppi/${conUsciti}/`, larghezza);
  await page.locator("section:has(#parlamentari)").screenshot({ path: path.join(DESIGN, `u2b_${nome}_gruppo_tre_blocchi.png`) });
  await page.locator("header.tema-testa").screenshot({ path: path.join(DESIGN, `u2b_${nome}_gruppo_intestazione.png`) });
  // «Tutte le votazioni» su richiesta, da tastiera
  await page.locator("#votazioni").scrollIntoViewIfNeeded();
  const tutte = page.locator("section:has(#votazioni)").getByRole("button", { name: "Tutte le votazioni" });
  await tutte.focus(); await page.keyboard.press("Enter"); await page.waitForURL(/voti=tutte/);
  await page.waitForFunction(() => document.querySelectorAll("section[aria-labelledby=votazioni] .riga-vot").length >= 50, null, { timeout: 15000 }).catch(() => {});
  ok(`${nome}: «Tutte le votazioni» del gruppo caricate su richiesta`, (await page.locator("section[aria-labelledby=votazioni] .riga-vot").count()) >= 50);
  await page.locator("section:has(#votazioni)").screenshot({ path: path.join(DESIGN, `u2b_${nome}_gruppo_votazioni.png`), clip: undefined }).catch(() => {});
  // «Respinta» non compare tra le principali dei temi: la schermata viene dalle votazioni «Tutte» del gruppo
  for (let i = 0; i < 6 && (await page.locator(".riga-vot[data-esito=respinta]").count()) === 0; i++) {
    await page.getByRole("button", { name: /Mostra altre/ }).click().catch(() => {}); await page.waitForTimeout(800);
  }
  const respinta = page.locator(".riga-vot[data-esito=respinta]").first();
  ok(`${nome}: riga «Respinta» con l'etichetta`, (await respinta.count()) > 0 && (await respinta.locator(".riga-vot-esito").innerText()) === "Respinta");
  if (await respinta.count()) { await respinta.scrollIntoViewIfNeeded(); await respinta.screenshot({ path: path.join(DESIGN, `u2b_${nome}_esito_respinta.png`) }); }
  await page.close();
}

// 5. 390 px senza scorrimento orizzontale e collegamenti interni verso pagine della build
for (const p of ["/", "/temi/", `/temi/${temaGrande}/?ramo=camera&soggetti=gruppi`, "/gruppi/", `/gruppi/${gruppoGrande}/`, `/gruppi/${conUsciti}/`, "/metodologia/", "/parlamentari/"]) {
  const page = await apri(p, 390);
  const largo = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
  ok(`390 px senza scorrimento orizzontale: ${p}`, largo <= 0, String(largo));
  const hrefs = await page.evaluate(() => [...document.querySelectorAll("a[href^='/']")].map((a) => a.getAttribute("href")));
  const rotti = [...new Set(hrefs)].filter((href) => {
    const pulito = href.split(/[?#]/)[0];
    const f = path.join(OUT, pulito, pulito.endsWith("/") ? "index.html" : "");
    return !existsSync(f) || (f.endsWith("index.html") && readFileSync(f, "utf8").includes("Pagina segnaposto"));
  });
  ok(`collegamenti interni di ${p} verso pagine esistenti`, rotti.length === 0, rotti.slice(0, 3).join(", "));
  await page.close();
}

// 6. movimento ridotto: contatori con il valore finale nell'HTML e nessuna transizione
{
  const page = await apri(`/gruppi/${gruppoGrande}/`, 1280, { reducedMotion: "reduce" });
  const finali = await page.locator("[data-valore-finale]").evaluateAll((els) => els.map((e) => [e.getAttribute("data-valore-finale"), e.textContent]));
  ok("prefers-reduced-motion: contatori al valore finale", finali.every(([f, t]) => (t ?? "").replace(/\./g, "").includes(f ?? "")), JSON.stringify(finali.slice(0, 2)));
  await page.close();
}

// 7. Lighthouse mobile con gzip
if (!process.argv.includes("--senza-lighthouse")) {
  const { default: lighthouse } = await import("lighthouse");
  const chromeLauncher = await import("chrome-launcher");
  const percorso = existsSync(chromium.executablePath()) ? chromium.executablePath() : "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome";
  const chrome = await chromeLauncher.launch({ chromePath: percorso, chromeFlags: ["--headless=new", "--no-sandbox"] });
  const righe = [];
  for (const p of ["/", `/temi/${temaGrande}/`, `/gruppi/${gruppoGrande}/`]) {
    const r = await lighthouse(`${base}${p}`, { port: chrome.port, output: "json", onlyCategories: ["performance", "accessibility", "best-practices"], formFactor: "mobile", screenEmulation: { mobile: true, width: 412, height: 823, deviceScaleFactor: 1.75, disabled: false } });
    const c = r.lhr.categories, a = r.lhr.audits;
    const v = { pagina: p, prestazioni: Math.round(c.performance.score * 100), accessibilita: Math.round(c.accessibility.score * 100), best: Math.round(c["best-practices"].score * 100), lcp: a["largest-contentful-paint"].displayValue, tbt: a["total-blocking-time"].displayValue, peso: a["total-byte-weight"].displayValue };
    righe.push(v);
    ok(`Lighthouse ${p}: prestazioni ≥ 90, accessibilità ≥ 95`, v.prestazioni >= 90 && v.accessibilita >= 95, JSON.stringify(v));
  }
  writeFileSync(path.join(DESIGN, "u2b_lighthouse.json"), JSON.stringify(righe, null, 2));
  await chrome.kill();
}

console.log(esiti.join("\n"));
await browser.close(); server.close();
process.exit(esiti.some((e) => e.startsWith("NO")) ? 1 : 0);
