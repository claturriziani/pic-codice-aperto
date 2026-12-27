// Verifica di U4b (D-114): axe-core su home (Parlamento e Camera), /gruppi (Camera e Senato), una votazione con un gruppo
// selezionato e /votazioni con «Tutte»; tastiera su legenda della home, selettore di /gruppi, bottoni dei gruppi e nomi nelle
// barre della votazione; movimento ridotto; 390 px senza scorrimento orizzontale; schermate a 1280 e 390 px in docs/design/u4b_*.
// Uso: node scripts/u4b-verifica.mjs  (dopo npm run build; nessuna richiesta di rete)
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

// votazione di esempio dai dati: la più recente della Camera con voti individuali; gruppo con più membri
const DATI = path.resolve("..", "data", "processed", "site");
const leggi = (f) => JSON.parse(readFileSync(path.join(DATI, f), "utf8"));
const pagine = readdirSync(path.join(OUT, "votazioni")).filter((d) => d !== "pagina" && existsSync(path.join(OUT, "votazioni", d, "index.html")));
const camera = pagine.filter((id) => id.startsWith("camera_") && leggi(`votazioni/${id}.json`).voti).sort().at(-1);
const fv = leggi(`votazioni/${camera}.json`);
const g = [...fv.posizioni_gruppi].sort((a, b) => b.n_membri - a.n_membri)[0].soggetto_id;
const conGruppo = `/votazioni/${camera}/?gruppo=${g}`;

// 1. axe-core e 390 px
for (const p of ["/", "/?ramo=camera", "/gruppi/", "/gruppi/?ramo=senato", conGruppo, "/votazioni/?voti=tutte"]) {
  for (const larghezza of [1280, 390]) {
    const page = await apri(p, larghezza);
    if (p.includes("tutte")) await page.waitForSelector('[data-elenco="filtrato"] article');
    // il clic porta in vista la sezione: si aspetta la fine della comparsa (Reveal), altrimenti axe misura colori a metà dissolvenza
    if (p === "/") { await page.locator(".legenda-voce").first().click(); await page.waitForTimeout(1500); }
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

// 2. tastiera e movimento ridotto
{
  const page = await apri("/", 1280, { reducedMotion: "reduce" });
  const voce = page.locator(".emiciclo-legenda .legenda-voce").first();
  await voce.focus();
  ok("home: il focus su un bottone della legenda accende il gruppo nell'emiciclo", (await page.locator('circle[data-colorato="true"]').count()) > 0);
  await page.keyboard.press("Enter"); await page.waitForTimeout(150);
  ok("home: Invio seleziona (aria-pressed, spunta) e mostra «Pagina del gruppo →»", (await voce.getAttribute("aria-pressed")) === "true"
    && (await voce.locator(".legenda-spunta").count()) === 1 && (await page.getByRole("link", { name: "Pagina del gruppo →" }).count()) > 0);
  const stile = await voce.evaluate((b) => { const s = getComputedStyle(b); return { peso: s.fontWeight, ombra: s.boxShadow }; });
  ok("home: stato selezionato non solo colore (grassetto e bordo spesso)", Number(stile.peso) >= 600 && stile.ombra !== "none", JSON.stringify(stile));
  const fuoco = await voce.evaluate((b) => getComputedStyle(b).outlineStyle !== "none");
  ok("home: focus visibile sul bottone della legenda", fuoco);
  await page.locator('circle[data-stato="occupato"]').nth(300).hover(); await page.waitForTimeout(100);
  ok("home: passaggio del mouse su un seggio evidenzia il bottone della legenda", (await page.locator('.legenda-voce[data-evidenziato="true"]').count()) >= 1);
  ok("home: menu «Temi» verso /#temi", (await page.locator('header nav a', { hasText: "Temi" }).getAttribute("href")) === "/#temi");
  const finali = await page.locator(".griglia-kpi [data-valore-finale]").evaluateAll((els) => els.map((e) => [e.getAttribute("data-valore-finale"), e.textContent]));
  ok("movimento ridotto: numeri della home al valore finale", finali.every(([f, t]) => (t ?? "").replace(/\./g, "").replace(",", ".").startsWith(String(Number(f).toFixed(0)).slice(0, 2))));
  await page.close();

  const gr = await apri("/gruppi/", 1280);
  await gr.getByRole("button", { name: "Senato" }).focus(); await gr.keyboard.press("Enter"); await gr.waitForTimeout(300);
  ok("/gruppi: Invio su «Senato» scrive ?ramo=senato e mostra solo il Senato", gr.url().includes("ramo=senato")
    && await gr.locator('[data-lista-ramo="senato"]').isVisible() && !(await gr.locator('[data-lista-ramo="camera"]').isVisible()));
  await gr.close();

  const v = await apri(`/votazioni/${camera}/`, 1280, { reducedMotion: "reduce" });
  const b = v.locator(`[data-bottone-gruppo="${g}"]`);
  await b.focus(); await v.keyboard.press("Enter");
  await v.waitForSelector(`[data-elenco-gruppo="${g}"] .elenco-voti li`);
  ok("votazione: Invio sul bottone del gruppo apre il dettaglio e scrive ?gruppo=", v.url().includes(`gruppo=${g}`) && (await b.getAttribute("aria-pressed")) === "true");
  const altro = fv.posizioni_gruppi.find((x) => x.soggetto_id !== g).soggetto_id;
  await v.locator(`[data-apri-gruppo="${altro}"]`).focus(); await v.keyboard.press("Enter");
  await v.waitForFunction(() => document.activeElement?.id === "dettaglio-gruppo");
  ok("votazione: Invio sul nome nella barra apre il dettaglio di quel gruppo e gli dà il focus", v.url().includes(`gruppo=${altro}`));
  const trans = await v.locator(".voti-punti circle").first().evaluate((c) => getComputedStyle(c).transitionDuration);
  ok("movimento ridotto: nessuna transizione sui punti", parseFloat(trans) < 0.001, trans);
  ok("votazione: tabella dei dati visibile senza aprirla", await v.locator("[data-tabella-voti] table").isVisible());
  await v.close();
}

// 3. schermate a 1280 e 390 px
for (const larghezza of [1280, 390]) {
  // i contatori dei KPI animano dal 0,x del valore (--t-count): la schermata si prende a conteggio finito
  let page = await apri("/", larghezza);
  await page.waitForTimeout(2500);
  await page.locator("section:has(#numeri)").screenshot({ path: path.join(DESIGN, `u4b_${larghezza}_kpi_parlamento.png`) });
  await page.close();
  page = await apri("/?ramo=camera", larghezza);
  await page.waitForSelector('.griglia-kpi[data-vista="camera"]');
  await page.waitForTimeout(2500);
  await page.locator("section:has(#numeri)").screenshot({ path: path.join(DESIGN, `u4b_${larghezza}_kpi_camera.png`) });
  await page.close();
  page = await apri("/", larghezza);
  await page.locator(".emiciclo-legenda .legenda-voce").nth(1).click(); await page.waitForTimeout(200);
  await page.locator("section:has(#composizione)").screenshot({ path: path.join(DESIGN, `u4b_${larghezza}_emiciclo_selezionato.png`) });
  await page.close();
  for (const r of ["camera", "senato"]) {
    page = await apri(r === "camera" ? "/gruppi/" : "/gruppi/?ramo=senato", larghezza);
    await page.screenshot({ path: path.join(DESIGN, `u4b_${larghezza}_gruppi_${r}.png`), fullPage: false });
    await page.close();
  }
  page = await apri(conGruppo, larghezza);
  await page.waitForSelector("[data-elenco-gruppo] .elenco-voti li");
  await page.locator("section:has(#voti)").screenshot({ path: path.join(DESIGN, `u4b_${larghezza}_votazione_gruppo.png`) });
  await page.close();
  page = await apri("/votazioni/?voti=tutte", larghezza);
  await page.waitForSelector('[data-elenco="filtrato"] article[data-oggetto-prima]');
  await page.locator('[data-elenco="filtrato"] article[data-oggetto-prima]').first().scrollIntoViewIfNeeded();
  await page.screenshot({ path: path.join(DESIGN, `u4b_${larghezza}_tutte.png`), fullPage: false });
  await page.close();
}

console.log(esiti.join("\n"));
await browser.close(); server.close();
process.exit(esiti.some((e) => e.startsWith("NO")) ? 1 : 0);
