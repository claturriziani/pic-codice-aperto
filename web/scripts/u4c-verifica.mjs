// Verifica di U4c (D-117): axe-core sul profilo (senza filtro e con ?voto=), su /partiti/pd e sulla home (menu); tastiera sui
// bottoni-filtro del profilo, su «Togli il filtro» e sul menu; contatori (valore finale, nessuno 0 provvisorio, movimento
// ridotto); 390 px senza scorrimento orizzontale; schermate a 1280 e 390 px in docs/design/u4c_*.
// Uso: node scripts/u4c-verifica.mjs  (dopo npm run build; nessuna richiesta di rete)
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
const DIVERSO = "/parlamentari/luca-pastorino/", MISSIONE = "/parlamentari/giorgio-napolitano/";

// 1. axe-core e 390 px
for (const p of [DIVERSO, `${DIVERSO}?voto=contrario`, MISSIONE, "/partiti/pd/", "/gruppi/senato_gr49/", "/"]) {
  for (const larghezza of [1280, 390]) {
    const page = await apri(p, larghezza, { reducedMotion: "reduce" });
    if (p.includes("voto=")) await page.waitForSelector('[data-filtro-voto="contrario"] .voto-profilo');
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

// 2. tastiera: filtri del profilo e menu
{
  const page = await apri(DIVERSO, 1280, { reducedMotion: "reduce" });
  const contrario = page.locator('[data-espressione="c"] button');
  const n = Number((await contrario.locator(".cifre").textContent()).replace(/\./g, ""));
  await contrario.focus();
  ok("profilo: focus visibile sul bottone-filtro", await contrario.evaluate((b) => getComputedStyle(b).outlineStyle !== "none"));
  await page.keyboard.press("Enter");
  await page.waitForSelector('[data-filtro-voto="contrario"] .voto-profilo');
  await page.waitForFunction(() => !document.querySelector('[data-filtro-voto] [role="status"]')?.textContent?.includes("Caricamento"));
  ok("profilo: Invio filtra, scrive ?voto=contrario e preme il bottone (aria-pressed, spunta)", page.url().includes("voto=contrario")
    && (await contrario.getAttribute("aria-pressed")) === "true" && (await contrario.locator(".legenda-spunta").count()) === 1);
  const stile = await contrario.evaluate((b) => { const s = getComputedStyle(b); return { peso: s.fontWeight, ombra: s.boxShadow }; });
  ok("profilo: stato premuto non solo colore (grassetto e bordo spesso)", Number(stile.peso) >= 600 && stile.ombra !== "none", JSON.stringify(stile));
  const voti = await page.locator(".voto-profilo").evaluateAll((li) => li.map((x) => x.getAttribute("data-voto")));
  ok("profilo: con il filtro solo righe «Contrario»", voti.length > 0 && voti.every((v) => v === "c"), `${voti.length} righe`);
  ok("profilo: totale scritto", (await page.locator("[data-totale-filtro]").getAttribute("data-totale-filtro")) === String(n), `${n}`);
  if (n > 10) {
    await page.getByRole("button", { name: /Mostra tutte le .* con voto «Contrario»/ }).click();
    await page.waitForFunction((x) => document.querySelectorAll(".voto-profilo").length === x, n);
    ok("profilo: «Mostra tutte» con il filtro carica tutte le righe filtrate", true, String(n));
  }
  const togli = page.getByRole("button", { name: "Togli il filtro" });
  await togli.focus(); await page.keyboard.press("Enter"); await page.waitForTimeout(300);
  ok("profilo: «Togli il filtro» da tastiera toglie ?voto= e torna alle 10 più recenti", !page.url().includes("voto=")
    && (await page.locator(".voto-profilo").count()) === 10 && (await page.locator('.legenda-voce[aria-pressed="true"]').count()) === 0);
  const diverso = page.locator('.voto-profilo[data-diverso="true"]').first();
  const sfondo = await diverso.evaluate((li) => [getComputedStyle(li).backgroundColor, getComputedStyle(li).boxShadow]);
  ok("profilo: riga diversa dal gruppo con tinta, bordo e badge", sfondo[0] !== "rgba(0, 0, 0, 0)" && sfondo[1].includes("inset")
    && (await diverso.locator('[data-voto-diverso="true"]').textContent()) === "Voto diverso dal gruppo", sfondo.join(" | "));
  await page.goto(`${base}${DIVERSO}?voto=presidente`); await page.waitForLoadState("networkidle");
  ok("profilo: filtro senza votazioni con messaggio chiaro", (await page.getByText("Nessuna votazione principale con voto «Presiede la seduta, senza voto».").count()) === 1);
  await page.close();

  const h = await apri("/", 1280);
  const voci = await h.locator("header nav a").evaluateAll((a) => a.map((x) => x.textContent?.trim()));
  ok("menu: 5 voci", JSON.stringify(voci.filter((v) => ["Temi", "Gruppi", "Parlamentari", "Votazioni", "Metodologia"].includes(v))) === JSON.stringify(["Temi", "Gruppi", "Parlamentari", "Votazioni", "Metodologia"])
    && !voci.some((v) => /Maggioranza/.test(v ?? "")), voci.join(", "));
  const raggiunte = [];
  for (let i = 0; i < 12; i++) {
    await h.keyboard.press("Tab");
    const t = await h.evaluate(() => { const a = document.activeElement; return a?.closest("header nav") ? `${a.textContent?.trim()}|${getComputedStyle(a).outlineStyle}` : null; });
    if (t) raggiunte.push(t);
  }
  ok("menu: le 5 voci si raggiungono con Tab, con focus visibile", raggiunte.length >= 5 && raggiunte.every((t) => !t.endsWith("|none")), raggiunte.join(", "));
  await h.close();

  const pd = await apri("/partiti/pd/", 1280);
  await pd.getByRole("button", { name: "Senato" }).focus(); await pd.keyboard.press("Enter"); await pd.waitForTimeout(300);
  ok("/partiti/pd: Invio su «Senato» scrive ?ramo=senato", pd.url().includes("ramo=senato"));
  await pd.close();

  const gr = await apri("/gruppi/senato_gr49/", 1280);
  ok("gruppo: collegamento al partito", (await gr.locator('[data-partiti-gruppo] a[href="/partiti/pd/"]').count()) === 1);
  await gr.close();
}

// 3. contatori: valore finale con movimento ridotto; nessuno 0 provvisorio con l'animazione
{
  const r = await apri("/parlamentari/marco-meloni/", 1280, { reducedMotion: "reduce" });
  const finali = await r.locator("[data-valore-finale]").evaluateAll((els) => els.map((e) => e.textContent));
  ok("movimento ridotto: numeri del profilo subito al valore finale", finali.join("|").includes("53,0%") && finali.join("|").includes("3.736"), finali.join(" | "));
  await r.close();
  const a = await apri("/parlamentari/marco-meloni/", 1280);
  const visti = new Set();
  for (let i = 0; i < 25; i++) {
    for (const t of await a.locator("[data-valore-finale] > span:first-child").evaluateAll((els) => els.map((e) => e.textContent))) visti.add(t);
    await a.waitForTimeout(60);
  }
  ok("animazione: nessuno 0 provvisorio", ![...visti].some((t) => /^0(,0)?$/.test(t ?? "")), `${visti.size} valori osservati`);
  await a.close();
}

// 4. schermate a 1280 e 390 px (a conteggio finito)
for (const larghezza of [1280, 390]) {
  for (const [nome, url] of [["diverso", DIVERSO], ["missione", MISSIONE]]) {
    const page = await apri(url, larghezza, { reducedMotion: "reduce" });
    await page.screenshot({ path: path.join(DESIGN, `u4c_${larghezza}_profilo_${nome}.png`), fullPage: true });
    await page.close();
  }
  const page = await apri(`${DIVERSO}?voto=contrario`, larghezza, { reducedMotion: "reduce" });
  await page.waitForSelector('[data-filtro-voto="contrario"] .voto-profilo');
  await page.locator("section:has(#votazioni)").screenshot({ path: path.join(DESIGN, `u4c_${larghezza}_profilo_filtro_contrario.png`) });
  await page.close();
}

console.log(esiti.join("\n"));
await browser.close(); server.close();
process.exit(esiti.some((e) => e.startsWith("NO")) ? 1 : 0);
