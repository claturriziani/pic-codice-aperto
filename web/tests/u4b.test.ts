// U4b: modifiche di usabilità del 09/11/2026 (D-114). Test sui sorgenti, sulla build (web/out) e con Playwright.
import { afterAll, beforeAll, describe, expect, it } from "vitest";
import { createServer, type Server } from "node:http";
import { existsSync, readFileSync, statSync } from "node:fs";
import path from "node:path";
import type { Browser } from "playwright";
import { DATI, OUT, WEB } from "./helpers";
import { VOCI_MENU } from "../src/lib/rotte";
import { leggiPrincipali } from "../src/lib/votazioni";

const json = (f: string) => JSON.parse(readFileSync(path.join(DATI, f), "utf8"));
const costruito = existsSync(path.join(OUT, "gruppi", "index.html"));
const html = (p: string) => readFileSync(path.join(OUT, p), "utf8").replaceAll("<!-- -->", "");
const principale = (h: string) => h.slice(h.indexOf("<main"), h.indexOf("</main>"));
const sorgente = (p: string) => readFileSync(path.join(WEB, "src", p), "utf8");
type RigaArchivio = { id: string; is_principale: boolean; oggetto_breve: string; titolo_breve: string | null };
let cacheArchivio: Map<string, RigaArchivio> | null = null;
/** Le votazioni dell'archivio a blocchi dell'export (id → riga). */
function archivio(): Map<string, RigaArchivio> {
  if (!cacheArchivio) {
    cacheArchivio = new Map();
    for (const b of json("votazioni/archivio/index.json").blocchi as { file: string }[]) {
      for (const v of json(`votazioni/archivio/${path.basename(b.file)}`).votazioni as RigaArchivio[]) cacheArchivio.set(v.id, v);
    }
  }
  return cacheArchivio;
}

describe("U4b: sorgenti", () => {
  it("menu: «Temi» porta a /#temi; nessun menu a tendina dei temi (ThemesMegaMenu tolto)", () => {
    expect(VOCI_MENU.find((v) => v.id === "temi")?.href).toBe("/#temi");
    expect(existsSync(path.join(WEB, "src", "components", "ui", "ThemesMegaMenu.tsx"))).toBe(false);
    expect(sorgente("components/ui/SiteHeader.tsx")).not.toMatch(/ThemesMegaMenu|aria-expanded/);
    expect(sorgente("app/componenti.css")).not.toMatch(/\.mega-/);
  });
  it("pagina della votazione: nessuna vista per partiti né «Parlamentari e voti» (supera in parte D-107)", () => {
    const s = sorgente("components/votazioni/VotoInterattivo.tsx");
    expect(s).not.toMatch(/soggetti === "partiti"|etichetta: "Partiti"|Parlamentari e voti \(/);
    expect(s).not.toMatch(/<details/);
  });
});

describe.skipIf(!costruito)("U4b: build", () => {
  it("KPI, vista Parlamento: nessuna riga di dettaglio Camera/Senato sotto i numeri", () => {
    const h = principale(html("index.html"));
    const griglia = h.slice(h.indexOf('class="griglia-kpi"'), h.indexOf("</div></div></div>", h.indexOf('class="griglia-kpi"')) + 200);
    expect(griglia).not.toMatch(/Camera [\d.]+ · Senato|Camera \+|Senato [\d.]+,?\d* ?%/);
    expect(griglia).toContain("ogni legge contata una volta");
  });
  it("home: sezione #temi con «Tutti i temi →» verso /temi/ (la pagina esiste)", () => {
    const h = principale(html("index.html"));
    expect(h).toMatch(/id="temi"/);
    expect(h).toMatch(/<a(?=[^>]*href="\/temi\/")(?=[^>]*data-tutti-i-temi="true")[^>]*>Tutti i temi →<\/a>/);
    expect(existsSync(path.join(OUT, "temi", "index.html"))).toBe(true);
    // il menu dell'header porta alla sezione e non ha più il pulsante dei temi
    const header = html("index.html").slice(0, html("index.html").indexOf("<main"));
    expect(header).toMatch(/href="\/#temi"/);
    expect(header).not.toMatch(/menu-temi|Elenco dei temi/);
  });
  it("/gruppi: selettore Camera / Senato; nell'HTML statico la Camera è visibile e il Senato nascosto", () => {
    const h = principale(html("gruppi/index.html"));
    expect(h).toMatch(/data-controllo-ramo="gruppi"/);
    expect(h).toMatch(/<section[^>]*data-lista-ramo="camera"(?![^>]*hidden)[^>]*>/);
    expect(h).toMatch(/<section[^>]*data-lista-ramo="senato"[^>]*hidden/);
    // ogni gruppo una volta, nella lista del suo ramo
    for (const r of ["camera", "senato"]) {
      const n = json("home.json").composizione.find((c: { ramo: string }) => c.ramo === r).gruppi.length;
      const lista = h.slice(h.indexOf(`data-lista-ramo="${r}"`));
      expect((lista.slice(0, lista.indexOf("</section>")).match(/data-gruppo="/g) ?? []).length).toBeGreaterThanOrEqual(n);
    }
  });
  it("votazione: tabella dei dati sempre aperta (non in <details>), intestazioni con i bollini di voto, nomi brevi alla data", () => {
    // coerenza (D-133): una votazione del Senato con voti individuali, favorevoli e contrari (le colonne senza voti non compaiono)
    const v = leggiPrincipali().find((x) => { if (x.ramo !== "senato") return false; const f = json(`votazioni/${x.id}.json`); return f.voti && f.votazione.favorevoli > 0 && f.votazione.contrari > 0; })!;
    expect(v).toBeDefined();
    const h = principale(html(`votazioni/${v.id}/index.html`));
    expect(h).not.toMatch(/<details/);
    expect(h).toMatch(/data-tabella-voti="true"/);
    const thead = h.slice(h.indexOf("<thead", h.indexOf('data-tabella-voti="true"')), h.indexOf("</thead>", h.indexOf('data-tabella-voti="true"')));
    for (const c of ["f", "c"]) expect(thead).toMatch(new RegExp(`data-intestazione-voto="${c}"[^>]*>.*?class="voto-punto" data-voto="${c}"`));
    // nessuna intestazione di riga con la denominazione ufficiale in maiuscolo come testo visibile
    const righe = [...h.slice(h.indexOf('data-tabella-voti="true"')).matchAll(/<th scope="row" title="([^"]*)">([^<]*)<\/th>/g)];
    expect(righe.length).toBeGreaterThan(0);
    for (const [, titolo, testo] of righe) if (titolo.length > 25) expect(testo).not.toBe(titolo);
    // bottoni dei gruppi sotto l'emiciclo e nessun controllo Gruppi / Partiti
    expect(h).toMatch(/data-bottoni-gruppi="true"/);
    expect(h).not.toMatch(/aria-label="Gruppi o partiti"/);
  });
});

const TIPI: Record<string, string> = { ".html": "text/html", ".js": "text/javascript", ".css": "text/css", ".json": "application/json", ".txt": "text/plain", ".woff2": "font/woff2", ".svg": "image/svg+xml" };
let server: Server, browser: Browser, base: string;

describe.skipIf(!costruito)("U4b: interazioni (Playwright)", () => {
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

  it("KPI, vista Camera: le leggi dichiarano che i numeri dei due rami non si sommano", async () => {
    const page = await browser.newPage();
    await page.goto(base + "/?ramo=camera");
    await page.waitForSelector('.griglia-kpi[data-vista="camera"]');
    expect(await page.locator(".griglia-kpi").innerText()).toMatch(/non si sommano/);
    await page.close();
  });

  it("/gruppi: Senato nell'URL (?ramo=senato) e una lista alla volta; Camera di default toglie il parametro", async () => {
    const page = await browser.newPage();
    await page.goto(base + "/gruppi/");
    await page.getByRole("button", { name: "Senato" }).click();
    await page.waitForFunction(() => location.search.includes("ramo=senato"));
    expect(await page.locator('[data-lista-ramo="senato"]').isVisible()).toBe(true);
    expect(await page.locator('[data-lista-ramo="camera"]').isVisible()).toBe(false);
    await page.reload();
    expect(await page.getByRole("button", { name: "Senato" }).getAttribute("aria-pressed")).toBe("true");
    await page.getByRole("button", { name: "Camera" }).click();
    await page.waitForFunction(() => !location.search.includes("ramo="));
    expect(await page.locator('[data-lista-ramo="camera"]').isVisible()).toBe(true);
    await page.close();
  });

  it("votazione: il bottone del gruppo resta premuto, apre il dettaglio con i conteggi del file e l'elenco; il nome nella barra apre lo stesso dettaglio", async () => {
    const v = leggiPrincipali().find((x) => x.ramo === "camera" && json(`votazioni/${x.id}.json`).voti)!;
    const f = json(`votazioni/${v.id}.json`);
    const g = [...f.posizioni_gruppi].sort((a: { n_membri: number }, b: { n_membri: number }) => b.n_membri - a.n_membri)[0];
    const page = await browser.newPage({ viewport: { width: 1280, height: 900 } });
    await page.goto(`${base}/votazioni/${v.id}/`);
    await page.locator(`[data-bottone-gruppo="${g.soggetto_id}"]`).click();
    await page.waitForFunction((id) => location.search.includes(`gruppo=${id}`), g.soggetto_id);
    expect(await page.locator(`[data-bottone-gruppo="${g.soggetto_id}"]`).getAttribute("aria-pressed")).toBe("true");
    const conteggio = async (c: string) => page.locator(`[data-conteggio-gruppo="${c}"] .cifre`).innerText();
    expect(await conteggio("f")).toBe(g.favorevoli.toLocaleString("it-IT"));
    expect(await conteggio("c")).toBe(g.contrari.toLocaleString("it-IT"));
    expect(await conteggio("s")).toBe(g.assenti.toLocaleString("it-IT"));
    await page.waitForSelector(`[data-elenco-gruppo="${g.soggetto_id}"] .elenco-voti li`);
    expect(await page.locator('[data-pagina-gruppo="true"]').getAttribute("href")).toBe(`/gruppi/${g.soggetto_id}/`);
    // passaggio del mouse su un altro bottone: anteprima nell'emiciclo, la selezione resta
    const altro = f.posizioni_gruppi.find((x: { soggetto_id: string }) => x.soggetto_id !== g.soggetto_id).soggetto_id;
    await page.locator(`[data-bottone-gruppo="${altro}"]`).hover();
    expect(await page.locator(`[data-bottone-gruppo="${altro}"]`).getAttribute("data-evidenziato")).toBe("true");
    expect(await page.locator(`[data-bottone-gruppo="${g.soggetto_id}"]`).getAttribute("aria-pressed")).toBe("true");
    // il nome nella barra di un altro gruppo apre il suo dettaglio e gli dà il focus
    await page.locator(`[data-apri-gruppo="${altro}"]`).click();
    await page.waitForFunction((id) => location.search.includes(`gruppo=${id}`), altro);
    await page.waitForFunction(() => document.activeElement?.id === "dettaglio-gruppo");
    expect(await page.locator("[data-elenco-gruppo]").getAttribute("data-elenco-gruppo")).toBe(altro);
    await page.close();
  });

  it("/votazioni «Tutte»: le votazioni non principali hanno l'oggetto breve come titolo e il titolo dell'atto sotto", async () => {
    const page = await browser.newPage({ viewport: { width: 1280, height: 900 } });
    await page.goto(`${base}/votazioni/?voti=tutte`);
    await page.waitForSelector('[data-elenco="filtrato"] article.riga-vot');
    const righe = page.locator('[data-elenco="filtrato"] article[data-oggetto-prima="true"]');
    expect(await righe.count()).toBeGreaterThan(0);
    for (const el of (await righe.all()).slice(0, 5)) {
      const id = (await el.getAttribute("data-votazione"))!;
      const v = archivio().get(id)!;
      expect(v.is_principale).toBe(false);
      expect(await el.locator(".riga-vot-titolo").innerText()).toContain(v.oggetto_breve);
      if (v.titolo_breve) expect(await el.locator(".riga-vot-atto").innerText()).toContain(v.titolo_breve);
      // riga v3.1 (A2, D-147): data e ramo nella colonna a sinistra; al centro titolo (oggetto breve), atto, tema, tipo e
      // «Fonte ↗»; esito a destra
      const classi = await el.evaluate((n) => [...n.children].map((c) => c.className));
      expect(classi).toEqual(["riga-elenco-quando", "riga-elenco-corpo", "riga-elenco-esito"]);
      const corpo = await el.locator(".riga-elenco-corpo").evaluate((n) => [...n.children].map((c) => c.className));
      expect(corpo.indexOf("riga-vot-titolo")).toBe(0);
      if (v.titolo_breve) expect(corpo.findIndex((c) => c.includes("riga-vot-atto"))).toBe(1);
      expect(corpo.at(-1)).toContain("riga-elenco-info");
    }
    // le principali restano nel formato unico (elenco iniziale delle principali)
    expect(principale(html("votazioni/index.html"))).not.toMatch(/data-oggetto-prima/);
    for (const el of await righe.all()) expect(archivio().get((await el.getAttribute("data-votazione"))!)!.is_principale).toBe(false);
    await page.close();
  });
});
