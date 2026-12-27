// Playwright a 390 px sul sito statico (web/out/, richiede `npm run build`):
//  - nessuno scorrimento orizzontale;
//  - nessun elemento visibile con contenuto che inizia a meno di 16 px dal bordo sinistro (né finisce a meno di 16 px dal destro);
//  - l'header sticky (due righe) non copre il titolo di una sezione raggiunta da un'ancora.
import { afterAll, beforeAll, describe, expect, it } from "vitest";
import { createServer, type Server } from "node:http";
import { existsSync, readFileSync, statSync } from "node:fs";
import path from "node:path";
import type { Browser } from "playwright";
import { OUT } from "./helpers";

const TIPI: Record<string, string> = { ".html": "text/html", ".js": "text/javascript", ".css": "text/css", ".json": "application/json", ".txt": "text/plain", ".woff2": "font/woff2", ".svg": "image/svg+xml" };
const MARGINE = 16;
const PAGINE = ["/styleguide/", "/", "/temi/", "/partiti/", "/parlamentari/", "/cos-e-pic/"];

let server: Server, browser: Browser, base: string;

describe.skipIf(!existsSync(path.join(OUT, "styleguide", "index.html")))("mobile 390 px", () => {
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
    // Chromium di Playwright (npx playwright install chromium); in mancanza, Google Chrome installato
    browser = await chromium.launch().catch(() => chromium.launch({ channel: "chrome" }));
  });
  afterAll(async () => { await browser?.close(); server?.closeAllConnections(); await new Promise((ok) => server?.close(ok)); });

  async function apri(url: string) {
    const page = await browser.newPage({ viewport: { width: 390, height: 844 }, reducedMotion: "reduce" });
    await page.goto(base + url);
    await page.waitForTimeout(600);
    return page;
  }

  for (const url of PAGINE) {
    it(`${url}: nessuno scorrimento orizzontale e margine di ${MARGINE} px`, async () => {
      const page = await apri(url);
      const r = await page.evaluate((margine) => {
        const L = window.innerWidth;
        const fuori: string[] = [];
        for (const el of document.body.querySelectorAll("*")) {
          const cs = getComputedStyle(el);
          if (cs.display === "none" || cs.visibility === "hidden" || Number(cs.opacity) === 0) continue;
          if (el.closest(".sr-solo, .skip-link, [aria-hidden='true'] > .parola")) continue;
          let b = el.getBoundingClientRect();
          if (b.width === 0 || b.height === 0) continue;
          // elemento con testo proprio: conta il testo effettivamente disegnato, non il box
          const testi = [...el.childNodes].filter((n) => n.nodeType === 3 && (n.textContent ?? "").trim() !== "");
          if (testi.length) {
            const rg = document.createRange();
            const rr = testi.flatMap((n) => { rg.selectNodeContents(n); return [...rg.getClientRects()]; }).filter((x) => x.width > 0);
            if (rr.length) b = new DOMRect(Math.min(...rr.map((x) => x.left)), b.top, Math.max(...rr.map((x) => x.right)) - Math.min(...rr.map((x) => x.left)), b.height);
          } else if (b.left <= 0.5 && b.right >= L - 0.5) continue; // wrapper o sfondo a tutta larghezza senza testo proprio
          // fuori da un contenitore a scorrimento orizzontale: valgono le sue regole
          if (el.closest(".menu-scorrevole") && el.closest(".menu-scorrevole") !== el) {
            if (b.left < margine - 0.5 && b.left >= 0) fuori.push(`${el.tagName}.${el.className} left=${b.left}`);
            continue;
          }
          if (b.left < margine - 0.5 || (b.right > L - margine + 0.5 && !el.closest(".scorrimento-x"))) fuori.push(`${el.tagName}.${String(el.className).slice(0, 40)} left=${b.left.toFixed(1)} right=${b.right.toFixed(1)}`);
        }
        return { scorrimento: document.documentElement.scrollWidth - L, fuori: fuori.slice(0, 10), n: fuori.length };
      }, MARGINE);
      expect(r.scorrimento).toBeLessThanOrEqual(0);
      expect(r.fuori, `${r.n} elementi a meno di ${MARGINE}px dal bordo`).toEqual([]);
      await page.close();
    });
  }

  it("header a una riga su mobile con «Cerca» e ≡ (E), ancora non coperta dall'header sticky", async () => {
    const page = await apri("/styleguide/#emicicli");
    await page.waitForTimeout(400);
    const r = await page.evaluate(() => {
      const h = document.querySelector("header.sito-header")!.getBoundingClientRect();
      const t = document.getElementById("emicicli")!.getBoundingClientRect();
      const tops = [...document.querySelectorAll("header.sito-header .contenitore > *")].map((e) => e.getBoundingClientRect())
        .filter((b) => b.height > 0).map((b) => b.top).sort((a, b) => a - b);
      const menu = document.querySelector("[data-menu-mobile]")!.getBoundingClientRect();
      const righe = 1 + tops.filter((t, i) => i > 0 && t - tops[i - 1] > 20).length;
      return { headerBottom: h.bottom, sezioneTop: t.top, righe, menu: [menu.width, menu.height], scroll: window.scrollY, offset: getComputedStyle(document.documentElement).getPropertyValue("--header-offset") };
    });
    expect(r.scroll).toBeGreaterThan(0);
    expect(r.sezioneTop).toBeGreaterThanOrEqual(r.headerBottom - 0.5);
    expect(r.righe).toBe(1);
    expect(r.menu).toEqual([44, 44]);
    await page.close();
  });

  it("menù mobile (E): il ≡ apre il pannello con le voci, la voce scelta lo chiude", async () => {
    const page = await apri("/");
    await page.locator("[data-menu-mobile]").click();
    const pannello = page.getByRole("dialog");
    await expect.poll(() => pannello.getByRole("link").count()).toBeGreaterThanOrEqual(5);
    await pannello.getByRole("link", { name: "Parlamentari" }).click();
    await page.waitForURL(/\/parlamentari\/$/);
    expect(await page.getByRole("dialog").count()).toBe(0);
    await page.close();
  });

  it("l'header non contiene il selettore delle coalizioni (controllo locale)", async () => {
    const page = await apri("/");
    expect(await page.locator("header.sito-header").getByText("Maggioranza e opposizione").count()).toBe(0);
    await page.close();
  });
});
