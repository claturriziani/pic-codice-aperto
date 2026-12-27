// Verifica di U4e (D-120): axe-core e tastiera su header (home), profilo (1280 e 390 px) e /styleguide; marchio in quadrante
// nero con misure invariate; blocco «Atti presentati» a destra da 768 px e sotto su mobile, contatori senza 0 provvisorio;
// 390 px senza scorrimento orizzontale; schermate in docs/design/u4e_*.
// Uso: node scripts/u4e-verifica.mjs  (dopo npm run build; nessuna richiesta di rete)
import { createServer } from "node:http";
import { existsSync, readFileSync, statSync } from "node:fs";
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
const PROFILO = "/parlamentari/marco-meloni/";

for (const p of ["/", PROFILO, "/parlamentari/carlo-nordio/", "/styleguide/"]) {
  for (const larghezza of [1280, 390]) {
    const page = await apri(p, larghezza, { reducedMotion: "reduce" });
    const r = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"]).analyze();
    const gravi = r.violations.filter((v) => v.impact === "serious" || v.impact === "critical");
    ok(`axe ${p} ${larghezza}px: nessuna violazione seria o critica`, gravi.length === 0, gravi.map((v) => `${v.id}×${v.nodes.length}`).join(", ") || `${r.violations.length} minori`);
    if (larghezza === 390) {
      const largo = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
      ok(`390 px senza scorrimento orizzontale: ${p}`, largo <= 0, String(largo));
    }
    await page.close();
  }
}

// marchio: quadrante nero, misure invariate (prima di U4e: sigla 40 × 40 px a 1280 e 390 px), tastiera
for (const larghezza of [1280, 390]) {
  const page = await apri("/", larghezza, { reducedMotion: "reduce" });
  const m = await page.evaluate(() => {
    const s = document.querySelector(".marchio-sigla"), t = document.querySelector(".marchio-sigla-testo"), b = s.getBoundingClientRect();
    return { w: b.width, h: b.height, fondo: getComputedStyle(s).backgroundColor, testo: getComputedStyle(t).color, stile: getComputedStyle(t).fontStyle, angolo: getComputedStyle(document.querySelector(".marchio .angolari > span")).borderTopColor, header: document.querySelector("header").getBoundingClientRect().height };
  });
  ok(`marchio ${larghezza}px: quadrante --ink, sigla e angolari chiari, regular, 40 × 40 px`, m.w === 40 && m.h === 40 && m.fondo === "rgb(17, 17, 17)" && m.testo === "rgb(248, 248, 246)" && m.angolo === "rgb(248, 248, 246)" && m.stile === "normal", JSON.stringify(m));
  ok(`header ${larghezza}px: altezza invariata`, Math.round(m.header) === (larghezza === 1280 ? 61 : 73), String(m.header));
  await page.keyboard.press("Tab");
  let trovato = false;
  for (let i = 0; i < 4 && !trovato; i++) {
    trovato = await page.evaluate(() => document.activeElement?.classList.contains("marchio") && getComputedStyle(document.activeElement).outlineStyle !== "none");
    if (!trovato) await page.keyboard.press("Tab");
  }
  ok(`marchio ${larghezza}px: raggiungibile con Tab, focus visibile`, trovato);
  await page.close();
}

// atti presentati: posizione, valori finali, nessuno 0 provvisorio
{
  const d = await apri(PROFILO, 1280, { reducedMotion: "reduce" });
  const pos = await d.evaluate(() => { const a = document.querySelector("[data-atti]").getBoundingClientRect(), p = document.querySelector(".profilo-presenza-atti > div").getBoundingClientRect(); return { aX: a.x, pX: p.x, aY: a.y, pY: p.y }; });
  ok("profilo 1280 px: atti a destra di Presenza e missioni", pos.aX > pos.pX + 200 && Math.abs(pos.aY - pos.pY) < 40, JSON.stringify(pos));
  const v = await d.locator("[data-atti] [data-valore-finale]").evaluateAll((e) => e.map((x) => x.textContent));
  ok("movimento ridotto: valori finali subito (9, 49)", v.join(",") === "9,49", v.join(","));
  await d.close();
  const m = await apri(PROFILO, 390, { reducedMotion: "reduce" });
  const pos2 = await m.evaluate(() => { const a = document.querySelector("[data-atti]").getBoundingClientRect(), p = document.querySelector(".profilo-presenza-atti > div").getBoundingClientRect(); return { aY: a.y, pBottom: p.bottom }; });
  ok("profilo 390 px: atti sotto Presenza e missioni", pos2.aY >= pos2.pBottom, JSON.stringify(pos2));
  await m.close();
  const a = await apri(PROFILO, 1280);
  await a.locator("[data-atti]").scrollIntoViewIfNeeded();
  const visti = new Set();
  for (let i = 0; i < 25; i++) { for (const t of await a.locator("[data-atti] [data-valore-finale] > span:first-child").evaluateAll((e) => e.map((x) => x.textContent))) visti.add(t); await a.waitForTimeout(60); }
  ok("atti: nessuno 0 provvisorio durante l'animazione", !visti.has("0"), [...visti].join(","));
  await a.waitForTimeout(2000);
  const fin = await a.locator("[data-atti] [data-valore-finale]").evaluateAll((e) => e.map((x) => x.textContent));
  ok("atti: alla fine i valori dell'export", fin.join(",") === "9,49", fin.join(","));
  const finestra = a.locator("[data-atti]").getByRole("button", { name: "Come lo calcoliamo" });
  await finestra.focus(); await a.keyboard.press("Enter"); await a.waitForTimeout(300);
  ok("atti: la finestra «Come lo calcoliamo» si apre da tastiera", (await a.getByRole("dialog").count()) === 1);
  await a.keyboard.press("Escape");
  await a.close();
}

for (const larghezza of [1280, 390]) {
  let page = await apri("/", larghezza, { reducedMotion: "reduce" });
  await page.locator("header.sito-header").screenshot({ path: path.join(DESIGN, `u4e_${larghezza}_header.png`) });
  await page.close();
  for (const s of ["marco-meloni", "carlo-nordio"]) {
    page = await apri(`/parlamentari/${s}/`, larghezza, { reducedMotion: "reduce" });
    await page.locator("section:has(#presenza)").screenshot({ path: path.join(DESIGN, `u4e_${larghezza}_profilo_${s}_presenza_atti.png`) });
    await page.close();
  }
  page = await apri("/styleguide/", larghezza, { reducedMotion: "reduce" });
  await page.locator("#titolo-home .marchio").screenshot({ path: path.join(DESIGN, `u4e_${larghezza}_marchio.png`) });
  await page.close();
}

console.log(esiti.join("\n"));
await browser.close(); server.close();
process.exit(esiti.some((e) => e.startsWith("NO")) ? 1 : 0);
