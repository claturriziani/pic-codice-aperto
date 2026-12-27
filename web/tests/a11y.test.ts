// S5-03 (T5.4), accessibilità su 10 pagine tipo, Playwright sul sito statico (web/out/, richiede `npm run build`):
//  - axe-core (WCAG 2.0/2.1/2.2 A e AA): nessuna violazione seria o critica, a 1280 e a 390 px; i bersagli di 24 px
//    misurati a parte (target-size di axe dà falsi positivi sulle pagine lunghe);
//  - tastiera: il primo Tab porta allo skip link, che sposta il focus sul contenuto; la finestra della ricerca tiene il
//    focus dentro (Tab e Maiusc+Tab) e con Esc lo restituisce al pulsante che l'ha aperta;
//  - il campo di ricerca ha id, name ed etichetta accessibile (avviso di Chrome del 25/11/2026);
//  - le foto hanno width e height (nessuno spostamento dell'impaginazione mentre si caricano).
// Le foto della Camera sono intercettate: nessuna richiesta esce dal test.
import { afterAll, beforeAll, describe, expect, it } from "vitest";
import { createServer, type Server } from "node:http";
import { existsSync, readFileSync, statSync } from "node:fs";
import path from "node:path";
import type { Browser, Page } from "playwright";
import { OUT } from "./helpers";

const TIPI: Record<string, string> = { ".html": "text/html", ".js": "text/javascript", ".css": "text/css", ".json": "application/json", ".woff2": "font/woff2", ".svg": "image/svg+xml", ".png": "image/png", ".jpg": "image/jpeg", ".wasm": "application/wasm" };
const JPG = Buffer.from("/9j/4AAQSkZJRgABAQAAAQABAAD/2wBDAAgGBgcGBQgHBwcJCQgKDBQNDAsLDBkSEw8UHRofHh0aHBwgJC4nICIsIxwcKDcpLDAxNDQ0Hyc5PTgyPC4zNDL/wAALCAABAAEBAREA/8QAFAABAAAAAAAAAAAAAAAAAAAACf/EABQQAQAAAAAAAAAAAAAAAAAAAAD/2gAIAQEAAD8AKp//2Q==", "base64");

/** Dieci pagine tipo: una per modello di pagina del sito. */
export const PAGINE_TIPO = [
  "/", "/temi/sanita/", "/gruppi/camera_gr4133/", "/gruppi/senato_gr49/", "/parlamentari/adolfo-urso/",
  "/votazioni/camera_2023_0103_052/", "/votazioni/", "/parlamentari/", "/partiti/", "/cos-e-pic/",
];

let server: Server, browser: Browser, base: string;

describe.skipIf(!existsSync(path.join(OUT, "index.html")))("accessibilità (web/out)", () => {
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

  async function apri(url: string, larghezza = 1280): Promise<Page> {
    const ctx = await browser.newContext({ viewport: { width: larghezza, height: 900 }, reducedMotion: "reduce" });
    await ctx.route(/^https:\/\/(?!127\.0\.0\.1)/, (r) => r.fulfill({ status: 200, contentType: "image/jpeg", body: JPG }));
    const page = await ctx.newPage();
    page.on("close", () => { ctx.close().catch(() => {}); });
    await page.goto(`${base}${url}`);
    await page.waitForLoadState("networkidle");
    return page;
  }

  for (const larghezza of [1280, 390]) {
    it(`axe: nessuna violazione seria o critica sulle 10 pagine tipo a ${larghezza} px`, async () => {
      const { default: AxeBuilder } = await import("@axe-core/playwright");
      const gravi: string[] = [];
      for (const url of PAGINE_TIPO) {
        const page = await apri(url, larghezza);
        // tutte le foto (stub 1×1) caricate prima dell'analisi: in lazy loading arriverebbero mentre axe misura, con un
        // cambio di proporzioni che sposta la lista e dà falsi «target-size» (sul sito le proporzioni sono già riservate)
        await page.evaluate(async () => {
          const imgs = Array.from(document.images);
          imgs.forEach((i) => { i.loading = "eager"; });
          await Promise.all(imgs.map((i) => (i.complete ? null : new Promise((ok) => { i.onload = i.onerror = ok; }))));
        });
        const r = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"])
          // target-size sulle pagine lunghe dà falsi positivi (link dei membri «coperti» dai link del piè di pagina, che sono
          // altrove, 26/11/2026): la dimensione dei bersagli si misura nel test qui sotto
          .disableRules(["target-size"]).analyze();
        for (const v of r.violations.filter((x) => x.impact === "serious" || x.impact === "critical")) {
          gravi.push(`${url} ${v.id}×${v.nodes.length}: ${v.nodes.slice(0, 2).map((n) => n.target.join(" ")).join(" | ")}`);
        }
        await page.close();
      }
      expect(gravi).toEqual([]);
    });
  }

  it("bersagli di almeno 24 px: nomi e gruppi nelle liste dei membri (WCAG 2.5.8)", async () => {
    for (const url of ["/gruppi/camera_gr4133/", "/gruppi/senato_gr49/"]) {
      for (const larghezza of [1280, 390]) {
        const page = await apri(url, larghezza);
        const bassi = await page.$$eval(".membro-testo .link", (l) => l.filter((a) => a.getBoundingClientRect().height < 24).map((a) => a.textContent));
        expect(bassi, `${url} ${larghezza}`).toEqual([]);
        await page.close();
      }
    }
  });

  it("skip link: primo elemento del Tab, porta il focus sul contenuto", async () => {
    const page = await apri("/temi/sanita/");
    await page.keyboard.press("Tab");
    expect(await page.evaluate(() => document.activeElement?.textContent)).toBe("Vai al contenuto");
    await page.keyboard.press("Enter");
    expect(await page.evaluate(() => document.activeElement?.id)).toBe("contenuto");
    await page.close();
  });

  it("ricerca: campo con id, name ed etichetta; focus intrappolato nella finestra e restituito con Esc", async () => {
    const page = await apri("/");
    const apriRicerca = page.locator("button.ricerca-apri").first();
    await apriRicerca.click();
    const campo = page.getByRole("searchbox", { name: /Cerca parlamentari, gruppi, temi/ });
    await expect.poll(() => campo.count()).toBe(1);
    expect(await campo.getAttribute("id")).toBe("ricerca-campo");
    expect(await campo.getAttribute("name")).toBe("q");
    await expect.poll(() => campo.evaluate((el) => el === document.activeElement)).toBe(true);
    const dentro = () => page.evaluate(() => !!document.activeElement?.closest(".ricerca-finestra"));
    for (let i = 0; i < 4; i++) { await page.keyboard.press("Tab"); expect(await dentro()).toBe(true); }
    for (let i = 0; i < 4; i++) { await page.keyboard.press("Shift+Tab"); expect(await dentro()).toBe(true); }
    await page.keyboard.press("Escape");
    await expect.poll(() => apriRicerca.evaluate((el) => el === document.activeElement)).toBe(true);
    await page.close();
  });

  it("foto: width e height su tutte le immagini (gruppo con più foto e profilo)", async () => {
    for (const url of ["/gruppi/camera_gr4133/", "/gruppi/senato_gr49/", "/parlamentari/adolfo-urso/"]) {
      const page = await apri(url, 390);
      const senza = await page.$$eval("img", (imgs) => imgs.filter((i) => !i.getAttribute("width") || !i.getAttribute("height")).map((i) => i.src));
      const n = await page.$$eval("img[data-foto]", (imgs) => imgs.length);
      expect(n, url).toBeGreaterThan(0);
      expect(senza, url).toEqual([]);
      await page.close();
    }
  });
});
