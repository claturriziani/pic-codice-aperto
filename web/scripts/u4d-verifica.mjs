// Verifica di U4d (D-119): axe-core e tastiera su home, /gruppi, una votazione, un profilo e /styleguide; bottoni di
// selezione (angolari, scuro in sovrimpressione, nessuno spostamento del layout, area di tocco ≥ 44 px, movimento ridotto);
// marchio senza corsivo; 390 px senza scorrimento orizzontale; schermate a 1280 e 390 px in docs/design/u4d_*.
// Uso: node scripts/u4d-verifica.mjs  (dopo npm run build; nessuna richiesta di rete)
import { createServer } from "node:http";
import { existsSync, readFileSync, readdirSync, statSync } from "node:fs";
import path from "node:path";
import { chromium } from "playwright";
import AxeBuilder from "@axe-core/playwright";

const OUT = path.resolve("out"), DESIGN = path.resolve("..", "docs", "design");
const TIPI = { ".html": "text/html; charset=utf-8", ".js": "text/javascript", ".css": "text/css", ".json": "application/json", ".txt": "text/plain", ".woff2": "font/woff2", ".svg": "image/svg+xml" };
const server = createServer((req, res) => {
  let f = path.join(OUT, decodeURIComponent((req.url ?? "/").split("?")[0]));
  if (existsSync(f) && statSync(f).isDirectory()) f = path.join(f, "index.html");
  if (!existsSync(f)) { res.writeHead(404).end(); return; }
  res.writeHead(200, { "content-type": TIPI[path.extname(f)] ?? "application/octet-stream" }).end(readFileSync(f));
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
const DATI = path.resolve("..", "data", "processed", "site");
const votazione = readdirSync(path.join(OUT, "votazioni")).filter((d) => d.startsWith("camera_") && existsSync(path.join(OUT, "votazioni", d, "index.html"))).sort().at(-1);
const PAGINE = ["/", "/gruppi/", `/votazioni/${votazione}/`, "/parlamentari/luca-pastorino/", "/styleguide/"];
const SEL = ".segmentato button, .pillola[aria-pressed], .legenda-voce";

// 1. axe-core e 390 px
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
    // area di tocco e stile dei bottoni di selezione visibili
    const misure = await page.locator(SEL).evaluateAll((els) => els.filter((e) => e.offsetParent).map((e) => {
      const s = getComputedStyle(e), b = e.getBoundingClientRect();
      return { h: b.height, r: s.borderTopLeftRadius, it: s.fontStyle, ang: !!e.querySelector(":scope > .angolari") };
    }));
    if (misure.length) {
      ok(`${p} ${larghezza}px: ${misure.length} bottoni di selezione ≥ 44 px, angoli retti, senza corsivo, con angolari`,
        misure.every((m) => m.h >= 44 && m.r === "0px" && m.it === "normal" && m.ang), JSON.stringify(misure.find((m) => !(m.h >= 44 && m.r === "0px" && m.it === "normal" && m.ang)) ?? ""));
    }
    await page.close();
  }
}

// 2. tastiera, sovrimpressione, nessuno spostamento del layout, movimento ridotto
const prova = async (url, selettore, nome) => {
  const page = await apri(url, 390, { reducedMotion: "reduce" });
  const bottoni = page.locator(selettore);
  const n = await bottoni.count();
  const i = await bottoni.evaluateAll((els) => els.findIndex((e) => e.getAttribute("aria-pressed") === "false" && e.offsetParent));
  const prima = await bottoni.evaluateAll((els) => els.map((e) => { const b = e.getBoundingClientRect(), g = (e.closest("ul, [role=group]") ?? e.parentElement).getBoundingClientRect(); return [Math.round(b.x - g.x), Math.round(b.y - g.y), Math.round(b.width), Math.round(b.height)].join(","); }));
  const b = bottoni.nth(i);
  await b.focus(); await page.waitForTimeout(150);
  const fuoco = await b.evaluate((e) => ({ o: getComputedStyle(e).outlineStyle, a: getComputedStyle(e.querySelector(".angolari")).opacity }));
  ok(`${nome}: focus visibile con angolari leggeri`, fuoco.o !== "none" && Number(fuoco.a) > 0 && Number(fuoco.a) < 1, JSON.stringify(fuoco));
  await page.keyboard.press("Enter"); await page.waitForTimeout(400);
  const stato = await bottoni.nth(i).evaluate((e) => {
    const s = getComputedStyle(e);
    return { p: e.getAttribute("aria-pressed"), bg: s.backgroundColor, c: s.color, z: s.zIndex, ombra: s.boxShadow, peso: s.fontWeight, a: getComputedStyle(e.querySelector(".angolari")).opacity, t: s.transitionDuration };
  });
  ok(`${nome}: Invio seleziona (aria-pressed), scuro, grassetto, angolari pieni, in sovrimpressione con ombra`,
    stato.p === "true" && stato.bg === "rgb(17, 17, 17)" && Number(stato.peso) >= 600 && stato.a === "1" && Number(stato.z) >= 1 && stato.ombra.split("rgb").length > 2, JSON.stringify(stato));
  ok(`${nome}: movimento ridotto senza transizione`, stato.t.split(",").every((x) => parseFloat(x) < 0.001), stato.t);
  const dopo = await page.locator(selettore).evaluateAll((els) => els.map((e) => { const b = e.getBoundingClientRect(), g = (e.closest("ul, [role=group]") ?? e.parentElement).getBoundingClientRect(); return [Math.round(b.x - g.x), Math.round(b.y - g.y), Math.round(b.width), Math.round(b.height)].join(","); }));
  const diversi = prima.filter((x, k) => x !== dopo[k]).length;
  ok(`${nome}: nessuno spostamento dei ${n} bottoni alla selezione`, diversi === 0 && prima.length === dopo.length, `${diversi} cambiati: ${prima.map((x, k) => (x !== dopo[k] ? `${k} ${x} → ${dopo[k]}` : "")).filter(Boolean).join("; ")}`);
  await page.close();
};
await prova("/", ".segmentato button", "home, Parlamento / Camera / Senato");
await prova("/", ".emiciclo-legenda .legenda-voce", "home, legenda dell'emiciclo");
await prova("/gruppi/", ".segmentato button", "/gruppi, Camera / Senato");
await prova(`/votazioni/${votazione}/`, "[data-bottoni-gruppi] .legenda-voce", "votazione, bottoni dei gruppi");
await prova("/parlamentari/luca-pastorino/", ".profilo-filtri-voto .legenda-voce", "profilo, filtri di voto");
await prova("/styleguide/", '[aria-label="Filtro multiplo di esempio"] .pillola', "/styleguide, bottoni filtro");
{
  const page = await apri("/", 1280);
  const m = await page.evaluate(() => ({ stile: getComputedStyle(document.querySelector(".marchio-sigla-testo")).fontStyle, angoli: document.querySelectorAll(".marchio .angolari > span").length, i: document.querySelectorAll(".marchio i, .marchio svg").length }));
  ok("marchio: sigla senza corsivo, quattro angolari dal componente condiviso", m.stile === "normal" && m.angoli === 4 && m.i === 0, JSON.stringify(m));
  const t = await page.locator(".segmentato button").first().evaluate((e) => getComputedStyle(e).transitionDuration);
  ok("transizione breve senza movimento ridotto", t.split(",").some((x) => parseFloat(x) > 0 && parseFloat(x) <= 0.2), t);
  await page.close();
}

// 3. schermate
for (const larghezza of [1280, 390]) {
  let page = await apri("/styleguide/", larghezza, { reducedMotion: "reduce" });
  await page.locator("[data-stati-selezione]").screenshot({ path: path.join(DESIGN, `u4d_${larghezza}_stati_bottoni.png`) });
  await page.locator("#titolo-home").screenshot({ path: path.join(DESIGN, `u4d_${larghezza}_marchio.png`) });
  await page.close();
  page = await apri("/", larghezza, { reducedMotion: "reduce" });
  await page.locator(".emiciclo-legenda .legenda-voce").nth(1).click(); await page.waitForTimeout(200);
  await page.locator("section:has(#composizione)").screenshot({ path: path.join(DESIGN, `u4d_${larghezza}_home_emiciclo.png`) });
  await page.locator("section:has(#numeri)").screenshot({ path: path.join(DESIGN, `u4d_${larghezza}_home_numeri.png`) });
  await page.close();
  page = await apri("/parlamentari/luca-pastorino/?voto=contrario", larghezza, { reducedMotion: "reduce" });
  await page.waitForSelector('[data-filtro-voto="contrario"] .voto-profilo');
  await page.locator(".profilo-filtri-voto").screenshot({ path: path.join(DESIGN, `u4d_${larghezza}_profilo_filtri.png`) });
  await page.close();
  page = await apri(`/votazioni/${votazione}/`, larghezza, { reducedMotion: "reduce" });
  await page.locator("[data-bottoni-gruppi] .legenda-voce").nth(1).click(); await page.waitForTimeout(300);
  await page.locator("[data-bottoni-gruppi]").screenshot({ path: path.join(DESIGN, `u4d_${larghezza}_votazione_gruppi.png`) });
  await page.close();
}

console.log(esiti.join("\n"));
await browser.close(); server.close();
process.exit(esiti.some((e) => e.startsWith("NO")) ? 1 : 0);
