// T3.2b: etichette dei KPI, finestra «Come lo calcoliamo», fonti nel piè di pagina, ancore della Metodologia.
// Richiede `npm run build` e Playwright (chromium). I valori attesi vengono dai JSON dell'export o dal sorgente delle ancore.
import { afterAll, beforeAll, describe, expect, it } from "vitest";
import { createServer, type Server } from "node:http";
import { existsSync, readFileSync, readdirSync, statSync } from "node:fs";
import path from "node:path";
import type { Browser } from "playwright";
import { DATI, OUT, WEB } from "./helpers";
import { ANCORE, hrefMetodologia } from "../src/lib/metodologia";

const json = (f: string) => JSON.parse(readFileSync(path.join(DATI, f), "utf8"));
const costruito = existsSync(path.join(OUT, "index.html"));
const pulisci = (h: string) => h.replace(/<!-- -->/g, "");
const ETICHETTE = {
  n_votazioni_aula: "votazioni svolte", n_leggi: "leggi approvate e pubblicate", n_leggi_conversione: "decreti legge convertiti",
  n_fiducie: "votazioni su questioni di fiducia", presenza_mediana: "presenza mediana",
};
const ATTRIBUZIONE = "Elaborazione di dati della Camera dei deputati e del Senato della Repubblica"; // doc 18, C3

function tutteLePagine(d = OUT, acc: string[] = []): string[] {
  for (const f of readdirSync(d)) {
    const p = path.join(d, f);
    if (statSync(p).isDirectory()) { if (f !== "_next") tutteLePagine(p, acc); } else if (f === "index.html") acc.push(p);
  }
  return acc;
}

describe.skipIf(!costruito)("T3.2b: HTML statico", () => {
  const home = json("home.json");
  const html = pulisci(readFileSync(path.join(OUT, "index.html"), "utf8"));

  it("le cinque etichette dell'export sono quelle decise e stanno nell'HTML della home", () => {
    for (const k of home.kpi) expect(k.etichette).toEqual(ETICHETTE);
    for (const e of Object.values(ETICHETTE)) expect(html).toContain(`>${e}<`);
    expect(html).not.toContain("votazioni in aula<");
    expect(html).toContain("tra le leggi approvate");
    const griglia = html.slice(html.indexOf('class="griglia-kpi"'), html.indexOf('id="composizione"'));
    expect(griglia.match(/class="kpi-etichetta"/g)).toHaveLength(5);
  });

  it("vista Parlamento: nessun sottotesto per ramo (D-114)", () => {
    const c = home.kpi.find((x: { ramo: string }) => x.ramo === "camera"), s = home.kpi.find((x: { ramo: string }) => x.ramo === "senato");
    const fmt = (n: number) => new Intl.NumberFormat("it-IT", { useGrouping: "always" }).format(n);
    expect(html).not.toContain(`Camera ${fmt(c.n_leggi)} · Senato ${fmt(s.n_leggi)}`);
    expect(html).not.toContain(`Camera ${fmt(c.n_leggi_conversione)} · Senato ${fmt(s.n_leggi_conversione)}`);
    // D-114: nella vista Parlamento nessuna riga di dettaglio per ramo, nemmeno per votazioni e fiducie
    expect(html).not.toContain(`Camera ${fmt(c.n_votazioni_aula)} · Senato ${fmt(s.n_votazioni_aula)}`);
    expect(html).not.toContain(`${fmt(c.n_fiducie)} Camera + ${fmt(s.n_fiducie)} Senato`);
  });

  it("nessuna riga «Fonte:» nelle sezioni della home; «Aggiornato al <data>» resta", () => {
    expect(html).not.toMatch(/Fonte:/);
    const [g, m, a] = home.aggiornato_il.split("-").reverse();
    const n = (html.match(new RegExp(`Aggiornato al ${g}/${m}/${a}`, "g")) ?? []).length;
    expect(n).toBeGreaterThanOrEqual(4);
  });

  it("ogni sezione della home ha il pulsante «Come lo calcoliamo»", () => {
    // U2: numeri, composizione, temi, ultime votazioni (heatmap e «Come lavoriamo» tolte, D-92)
    expect((html.match(/>(Come lo calcoliamo|Come leggerlo)</g) ?? []).length).toBe(4);
  });

  it("il piè di pagina con l'attribuzione e il collegamento a «Le fonti» è in tutte le pagine", () => {
    const pagine = tutteLePagine();
    expect(pagine.length).toBeGreaterThan(100);
    for (const p of pagine) {
      const h = pulisci(readFileSync(p, "utf8"));
      expect(h, p).toContain(ATTRIBUZIONE);
      expect(h, p).toMatch(/href="\/cos-e-pic\/#fonti"[^>]*>Le fonti</);
    }
  });

  it("Cos'è PIC ha tutte le ancore della struttura e nessun id duplicato (doc 18)", () => {
    const h = pulisci(readFileSync(path.join(OUT, "cos-e-pic", "index.html"), "utf8"));
    for (const a of Object.values(ANCORE)) expect(h, a).toMatch(new RegExp(`id="${a}"`));
    const ids = [...h.matchAll(/ id="([^"]+)"/g)].map((m) => m[1]);
    expect(new Set(ids).size).toBe(ids.length);
  });

  it("la pagina /fonti non esiste; nel piè di pagina c'è un solo collegamento «Le fonti»; l'ancora #fonti esiste", () => {
    expect(existsSync(path.join(OUT, "fonti"))).toBe(false);
    const h = pulisci(readFileSync(path.join(OUT, "index.html"), "utf8"));
    const foot = h.slice(h.indexOf("<footer"), h.indexOf("</footer>"));
    // doc 18 (C2, C3): «Le fonti» nella colonna Progetto e nella riga dell'attribuzione, verso la stessa ancora
    expect(foot.match(/>Le fonti</g)).toHaveLength(2);
    for (const [, href] of foot.matchAll(/href="([^"]*)"[^>]*>Le fonti</g)) expect(href).toBe("/cos-e-pic/#fonti");
    expect(foot).not.toMatch(/href="\/fonti/);
    expect(foot).not.toMatch(/>Fonti</);
    for (const p of tutteLePagine()) expect(readFileSync(p, "utf8"), p).not.toMatch(/href="\/fonti\/?"/);
    expect(pulisci(readFileSync(path.join(OUT, "cos-e-pic", "index.html"), "utf8"))).toMatch(/id="fonti"/);
  });

  it("nessuna frase sul motivo della missione nel sito; Cos'è PIC senza numeri dei dati, con la data dei dati (doc 18)", () => {
    for (const p of tutteLePagine()) expect(readFileSync(p, "utf8"), p).not.toContain("assenza giustificata per incarico istituzionale");
    const h = pulisci(readFileSync(path.join(OUT, "cos-e-pic", "index.html"), "utf8")).replace(/<[^>]+>/g, "");
    const p = home.kpi.find((x: { ramo: string }) => x.ramo === "parlamento");
    expect(h).not.toContain(new Intl.NumberFormat("it-IT").format(p.n_votazioni_aula));
    expect(h).toContain(`Dati aggiornati al ${home.aggiornato_il.split("-").reverse().join("/")}`);
  });
});

const TIPI: Record<string, string> = { ".html": "text/html", ".js": "text/javascript", ".css": "text/css", ".json": "application/json", ".txt": "text/plain", ".woff2": "font/woff2", ".svg": "image/svg+xml" };
let server: Server, browser: Browser, base: string;

describe.skipIf(!costruito)("T3.2b: finestra «Come lo calcoliamo» (Playwright)", () => {
  beforeAll(async () => {
    server = createServer((req, res) => {
      let f = path.join(OUT, decodeURIComponent((req.url ?? "/").split("?")[0]));
      if (existsSync(f) && statSync(f).isDirectory()) f = path.join(f, "index.html");
      if (!existsSync(f)) { res.writeHead(404).end(); return; }
      res.writeHead(200, { "content-type": TIPI[path.extname(f)] ?? "application/octet-stream" }).end(readFileSync(f));
    });
    await new Promise<void>((ok) => server.listen(0, "127.0.0.1", ok));
    base = `http://127.0.0.1:${(server.address() as { port: number }).port}`;
    const { chromium } = await import("playwright");
    browser = await chromium.launch().catch(() => chromium.launch({ channel: "chrome" }));
  });
  afterAll(async () => { await browser?.close(); server?.closeAllConnections(); await new Promise((ok) => server?.close(ok)); });

  async function apri(width = 1280, opzioni: { reducedMotion?: "reduce" } = {}) {
    const ctx = await browser.newContext({ viewport: { width, height: 800 }, ...opzioni });
    const page = await ctx.newPage();
    await page.goto(base + "/");
    await page.waitForLoadState("networkidle");
    const bottone = page.getByRole("button", { name: "Come lo calcoliamo" }).first();
    return { ctx, page, bottone };
  }

  it("si apre con role=dialog, aria-modal e titolo collegato; contenuto della sezione 01", async () => {
    const { ctx, page, bottone } = await apri();
    await bottone.click();
    const dlg = page.getByRole("dialog");
    await dlg.waitFor();
    expect(await dlg.getAttribute("aria-modal")).toBe("true");
    const idTitolo = await dlg.getAttribute("aria-labelledby");
    expect(await page.locator(`#${idTitolo}`).innerText()).toBe("Come calcoliamo questi numeri");
    const testo = await dlg.innerText();
    const u = json("home.json").ultimo_dato;
    const ultima = [u.camera, u.senato].sort().at(-1).split("-").reverse().join("/");
    expect(testo).toContain(`XIX legislatura, fino al ${ultima}`);
    for (const t of ["Votazioni svolte:", "Leggi approvate e pubblicate:", "Decreti legge convertiti:", "Questioni di fiducia:", "Presenza mediana:", "senza verifiche del numero legale e controprove", "Leggi la spiegazione completa →"]) expect(testo).toContain(t);
    expect(testo).toMatch(/in breve/i);
    expect(testo).not.toMatch(/Cosa non è incluso/i);
    await ctx.close();
  });

  it("Esc chiude e il focus torna al pulsante", async () => {
    const { ctx, page, bottone } = await apri();
    await bottone.click();
    await page.getByRole("dialog").waitFor();
    await page.keyboard.press("Escape");
    await page.getByRole("dialog").waitFor({ state: "detached" });
    expect(await bottone.evaluate((el) => el === document.activeElement)).toBe(true);
    await ctx.close();
  });

  it("il pulsante di chiusura e il clic fuori chiudono; il focus torna al pulsante", async () => {
    const { ctx, page, bottone } = await apri();
    await bottone.click();
    await page.getByRole("button", { name: "Chiudi" }).click();
    await page.getByRole("dialog").waitFor({ state: "detached" });
    expect(await bottone.evaluate((el) => el === document.activeElement)).toBe(true);
    await bottone.click();
    await page.getByRole("dialog").waitFor();
    await page.waitForTimeout(400);
    await page.mouse.click(5, 5);
    await page.getByRole("dialog").waitFor({ state: "detached" });
    expect(await bottone.evaluate((el) => el === document.activeElement)).toBe(true);
    await ctx.close();
  });

  it("il focus entra nella finestra e vi resta con Tab e Maiusc+Tab; lo scroll della pagina è bloccato", async () => {
    const { ctx, page, bottone } = await apri();
    await bottone.click();
    const dlg = page.getByRole("dialog");
    await dlg.waitFor();
    const dentro = () => dlg.evaluate((el) => el.contains(document.activeElement));
    expect(await dentro()).toBe(true);
    for (let i = 0; i < 6; i++) { await page.keyboard.press("Tab"); expect(await dentro()).toBe(true); }
    for (let i = 0; i < 6; i++) { await page.keyboard.press("Shift+Tab"); expect(await dentro()).toBe(true); }
    expect(await page.evaluate(() => getComputedStyle(document.body).overflow)).toBe("hidden");
    await ctx.close();
  });

  for (const width of [1280, 390]) {
    it(`a ${width} px la finestra sta nello schermo, senza scroll orizzontale`, async () => {
      const { ctx, page, bottone } = await apri(width);
      await bottone.click();
      const dlg = page.getByRole("dialog");
      await dlg.waitFor();
      await page.waitForTimeout(400);
      // pannello laterale (doc 18, G2): attaccato al bordo destro, largo al massimo 480 px; a tutta larghezza sotto i 720 px
      const b = (await dlg.boundingBox())!;
      expect(Math.abs(b.x + b.width - width)).toBeLessThan(1);
      expect(b.width).toBeLessThanOrEqual(480.5);
      if (width === 390) expect(Math.abs(b.width - 390)).toBeLessThan(1);
      expect(b.y).toBeGreaterThanOrEqual(0);
      expect(b.y + b.height).toBeLessThanOrEqual(800.5);
      expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
      await ctx.close();
    });
  }

  it("con prefers-reduced-motion l'animazione della finestra è azzerata", async () => {
    const { ctx, page, bottone } = await apri(1280, { reducedMotion: "reduce" });
    await bottone.click();
    const durata = await page.getByRole("dialog").evaluate((el) => getComputedStyle(el).animationDuration);
    expect(parseFloat(durata)).toBeLessThan(0.01);
    await ctx.close();
  });

  it("ogni «Leggi la spiegazione completa →» della home punta a un'ancora che esiste", async () => {
    const metodologia = pulisci(readFileSync(path.join(OUT, "cos-e-pic", "index.html"), "utf8"));
    const { ctx, page } = await apri();
    const BOTTONE = /^(Come lo calcoliamo|Come leggerlo)$/;
    const n = await page.getByRole("button", { name: BOTTONE }).count();
    expect(n).toBe(4);
    const viste = new Set<string>();
    for (let i = 0; i < n; i++) {
      await page.getByRole("button", { name: BOTTONE }).nth(i).click();
      const dlg = page.getByRole("dialog");
      await dlg.waitFor();
      await dlg.getByRole("link", { name: "Leggi la spiegazione completa →" }).waitFor();
      for (const href of await dlg.locator("a[data-metodologia]").evaluateAll((els) => els.map((e) => e.getAttribute("href")!))) {
        const ancora = href.split("#")[1];
        expect(href).toBe(hrefMetodologia(ancora as (typeof ANCORE)[keyof typeof ANCORE]));
        expect(metodologia, href).toMatch(new RegExp(`id="${ancora}"`));
        viste.add(ancora);
      }
      // D-87 (a): finestra breve, circa 100 parole; 130 con titolo, periodo, intestazioni dei blocchi e collegamenti
      const parole = (await dlg.innerText()).split(/\s+/).length;
      if ((await dlg.getByRole("heading").first().innerText()) === "Come leggiamo la tabella dei temi") expect(parole).toBeLessThanOrEqual(130);
      else expect(parole).toBeLessThan(200);
      await page.keyboard.press("Escape");
      await dlg.waitFor({ state: "detached" });
    }
    // U2: home-numeri, home-composizione, home-temi, home-ultime (la finestra dei temi non ha più il secondo collegamento della heatmap)
    expect(viste.size).toBe(4);
    await ctx.close();
  });

  it("il collegamento «Le fonti» del piè di pagina porta alla sezione Fonti della Metodologia", async () => {
    const { ctx, page } = await apri();
    await page.locator("footer").getByRole("link", { name: "Le fonti" }).last().click();
    await page.waitForURL(/\/cos-e-pic\/(\?[^#]*)?#fonti$/);
    expect(await page.locator("#fonti").count()).toBe(1);
    await ctx.close();
  });
});
