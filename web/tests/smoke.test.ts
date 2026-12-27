// S5-02 (T5.3), ridotto a smoke test (aggiornamento del 26/11/2026 del prompt): Playwright sul sito statico (web/out/,
// richiede `npm run build`), a 1280 e a 390 px. I percorsi principali si aprono senza errori in console e portano alle pagine
// giuste; i dettagli di ogni pagina sono nei test dei singoli task (u2b, u3, u4*, ricerca, a11y, sicurezza).
//  1. home → card di un tema → pagina del tema → riga di una votazione → pagina della votazione, con «Fonte ↗» e totali;
//  2. menu → /gruppi → pagina di un gruppo → nome di un membro → profilo;
//  3. ricerca di un cognome → profilo;
//  4. /votazioni → pagina 2 dell'elenco statico;
//  5. finestra «Come lo calcoliamo»: si apre, si chiude con Esc, il focus torna al pulsante;
//  6. un indirizzo inesistente → pagina 404;
//  7. con il movimento ridotto i contatori della home mostrano subito il valore finale (mai uno 0 provvisorio).
// Le foto della Camera e lo script di Umami sono intercettati: nessuna richiesta esce dal test.
import { afterAll, beforeAll, describe, expect, it } from "vitest";
import { createServer, type Server } from "node:http";
import { existsSync, readFileSync, statSync } from "node:fs";
import path from "node:path";
import type { Browser, Page } from "playwright";
import { OUT } from "./helpers";

const TIPI: Record<string, string> = { ".html": "text/html", ".js": "text/javascript", ".css": "text/css", ".json": "application/json", ".woff2": "font/woff2", ".svg": "image/svg+xml", ".png": "image/png", ".jpg": "image/jpeg", ".wasm": "application/wasm", ".txt": "text/plain" };

let server: Server, browser: Browser, base: string;

describe.skipIf(!existsSync(path.join(OUT, "pagefind", "pagefind.js")))("smoke test dei percorsi principali (web/out)", () => {
  beforeAll(async () => {
    server = createServer((req, res) => {
      let f = path.join(OUT, decodeURIComponent((req.url ?? "/").split("?")[0]));
      if (existsSync(f) && statSync(f).isDirectory()) f = path.join(f, "index.html");
      if (!existsSync(f)) { res.writeHead(404, { "content-type": "text/html" }).end(readFileSync(path.join(OUT, "404.html"))); return; }
      res.writeHead(200, { "content-type": TIPI[path.extname(f)] ?? "application/octet-stream" }).end(readFileSync(f));
    });
    await new Promise<void>((ok) => server.listen(0, "127.0.0.1", ok));
    base = `http://127.0.0.1:${(server.address() as { port: number }).port}`;
    const { chromium } = await import("playwright");
    browser = await chromium.launch().catch(() => chromium.launch({ channel: "chrome" }));
  });
  afterAll(async () => { await browser?.close(); server?.closeAllConnections(); await new Promise((ok) => server?.close(ok)); });

  async function apri(url: string, larghezza: number): Promise<{ page: Page; errori: string[] }> {
    const ctx = await browser.newContext({ viewport: { width: larghezza, height: 900 }, reducedMotion: "reduce" });
    await ctx.route(/^https:\/\//, (r) => r.fulfill({ status: 204, body: "" }));
    const page = await ctx.newPage();
    const errori: string[] = [];
    page.on("console", (m) => { if (m.type() === "error" && !/Failed to load resource/.test(m.text())) errori.push(m.text()); });
    page.on("pageerror", (e) => errori.push(String(e)));
    page.on("close", () => { ctx.close().catch(() => {}); });
    await page.goto(`${base}${url}`);
    await page.waitForLoadState("networkidle");
    return { page, errori };
  }
  const percorso = (page: Page) => new URL(page.url()).pathname;

  for (const larghezza of [1280, 390]) {
    it(`${larghezza} px · home → tema → votazione, con fonte e totali`, async () => {
      const { page, errori } = await apri("/", larghezza);
      await page.locator('a[data-tema-card="sanita"]').first().click();
      await page.waitForURL(/\/temi\/sanita\/$/);
      await page.locator("a.riga-vot-link").first().click();
      await page.waitForURL(/\/votazioni\/[a-z0-9_]+\/$/);
      await expect.poll(() => page.locator("a", { hasText: "Fonte ↗" }).count()).toBeGreaterThan(0);
      await expect.poll(() => page.locator('[data-totali="true"] [data-valore-finale]').count()).toBeGreaterThan(0);
      expect(errori).toEqual([]);
      await page.close();
    });

    it(`${larghezza} px · menu → gruppi → gruppo → profilo`, async () => {
      const { page, errori } = await apri("/", larghezza);
      if (larghezza < 1024) {
        await page.getByRole("button", { name: "Apri il menù" }).click();
        await page.getByRole("dialog").getByRole("link", { name: "Gruppi" }).click();
      } else {
        await page.getByRole("navigation", { name: "Principale" }).getByRole("link", { name: "Gruppi" }).click();
      }
      await page.waitForURL(/\/gruppi\/$/);
      await page.locator("a.voce-gruppo-link").first().click();
      await page.waitForURL(/\/gruppi\/[a-z0-9_]+\/$/);
      await page.locator(".membro-nome a.link").first().click();
      await page.waitForURL(/\/parlamentari\/[a-z0-9-]+\/$/);
      expect(await page.locator("[data-profilo]").count()).toBe(1);
      expect(errori).toEqual([]);
      await page.close();
    });

    it(`${larghezza} px · ricerca di un cognome → profilo`, async () => {
      const { page, errori } = await apri("/", larghezza);
      await page.locator("button.ricerca-apri").first().click();
      await page.locator("#ricerca-campo").fill("Urso");
      const risultato = page.locator('a[data-risultato][href="/parlamentari/adolfo-urso/"]');
      await risultato.waitFor();
      await risultato.click();
      await page.waitForURL(/\/parlamentari\/adolfo-urso\/$/);
      expect(errori).toEqual([]);
      await page.close();
    });

    it(`${larghezza} px · /votazioni → pagina 2`, async () => {
      const { page, errori } = await apri("/votazioni/", larghezza);
      await page.locator('a[href="/votazioni/pagina/2/"]').first().click();
      await page.waitForURL(/\/votazioni\/pagina\/2\/$/);
      expect(await page.locator("a.riga-vot-link").count()).toBeGreaterThan(0);
      expect(errori).toEqual([]);
      await page.close();
    });

    it(`${larghezza} px · «Come lo calcoliamo»: apertura, Esc, focus restituito`, async () => {
      const { page, errori } = await apri("/temi/sanita/", larghezza);
      const bottone = page.locator("button.nota-bottone", { hasText: "Come lo calcoliamo" }).first();
      await bottone.click();
      await page.getByRole("dialog").waitFor();
      await page.keyboard.press("Escape");
      await expect.poll(() => page.getByRole("dialog").count()).toBe(0);
      await expect.poll(() => bottone.evaluate((el) => el === document.activeElement)).toBe(true);
      expect(errori).toEqual([]);
      await page.close();
    });
  }

  it("indirizzo inesistente → pagina 404", async () => {
    const { page } = await apri("/pagina-che-non-esiste/", 1280);
    expect(await page.locator("h1").first().textContent()).toContain("Pagina non trovata");
    expect(percorso(page)).toBe("/pagina-che-non-esiste/");
    await page.close();
  });

  it("movimento ridotto: i contatori della home mostrano subito il valore finale", async () => {
    const { page, errori } = await apri("/", 1280);
    // il testo è il valore formattato in italiano (punto delle migliaia, virgola dei decimali, arrotondato): si confronta
    // il numero letto dal testo con il valore finale, entro l'arrotondamento a un decimale
    const valori = await page.$$eval("[data-valore-finale]", (l) => l.map((e) => ({ finale: Number(e.getAttribute("data-valore-finale")), testo: e.textContent ?? "" })));
    expect(valori.length).toBeGreaterThan(0);
    for (const v of valori) {
      const letto = Number(v.testo.replace(/[^\d,]/g, "").replace(",", "."));
      expect(Math.abs(letto - v.finale), JSON.stringify(v)).toBeLessThanOrEqual(0.05 + 1e-9);
    }
    expect(errori).toEqual([]);
    await page.close();
  });
});
