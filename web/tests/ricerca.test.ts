// Ricerca (T3.7), Playwright sul sito statico (web/out/, richiede `npm run build` con Pagefind):
//  - la scorciatoia «/» apre la ricerca; un parlamentare, un gruppo, un tema e una votazione principale si trovano e
//    il risultato porta alla pagina giusta;
//  - ogni risultato punta a una pagina che esiste (B7) e ha un tipo del perimetro;
//  - l'evento `ricerca` ha solo lunghezza e numero di risultati, mai il testo cercato (doc 12).
import { afterAll, beforeAll, describe, expect, it } from "vitest";
import { createServer, type Server } from "node:http";
import { existsSync, readFileSync, readdirSync, statSync } from "node:fs";
import path from "node:path";
import type { Browser, Page } from "playwright";
import { OUT } from "./helpers";

const TIPI: Record<string, string> = { ".html": "text/html", ".js": "text/javascript", ".css": "text/css", ".json": "application/json", ".woff2": "font/woff2", ".svg": "image/svg+xml", ".pf_meta": "application/octet-stream" };
const INDICE = path.join(OUT, "pagefind", "pagefind.js");

const CASI = [
  { cerca: "Urso", tipo: "Parlamentari", url: "/parlamentari/adolfo-urso/" },
  { cerca: "Partito Democratico", tipo: "Gruppi", url: "/gruppi/senato_gr49/" },
  { cerca: "Sanità", tipo: "Temi", url: "/temi/sanita/" },
  { cerca: "collegamento stabile Sicilia Calabria", tipo: "Votazioni principali", url: "/votazioni/camera_2023_0103_052/" },
];

let server: Server, browser: Browser, base: string;

describe.skipIf(!existsSync(INDICE))("ricerca (Pagefind)", () => {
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

  async function cerca(testo: string, larghezza = 1280): Promise<{ page: Page; eventi: unknown[] }> {
    const page = await browser.newPage({ viewport: { width: larghezza, height: 900 }, reducedMotion: "reduce" });
    await page.addInitScript(() => {
      (window as unknown as { __eventi: unknown[] }).__eventi = [];
      (window as unknown as { umami: unknown }).umami = { track: (e: string, d: unknown) => (window as unknown as { __eventi: unknown[] }).__eventi.push([e, d]) };
    });
    await page.goto(`${base}/cos-e-pic/`);
    await page.keyboard.press("/");
    const campo = page.getByRole("searchbox");
    await campo.waitFor();
    await campo.fill(testo);
    await page.locator("a[data-risultato]").first().waitFor({ timeout: 10000 });
    await page.waitForTimeout(1300); // evento dopo la pausa nella digitazione
    const eventi = await page.evaluate(() => (window as unknown as { __eventi: unknown[] }).__eventi);
    return { page, eventi };
  }

  for (const c of CASI) {
    it(`«${c.cerca}» trova ${c.url} tra i ${c.tipo} e ci porta`, async () => {
      const { page } = await cerca(c.cerca);
      const voce = page.locator(`section:has(h2:text-is("${c.tipo}")) a[data-risultato][href="${c.url}"]`);
      await expect(voce.count()).resolves.toBeGreaterThan(0);
      await voce.first().click();
      await page.waitForURL(`**${c.url}`);
      expect(new URL(page.url()).pathname).toBe(c.url);
      await page.close();
    });
  }

  it("ogni risultato punta a una pagina che esiste e l'evento non contiene il testo", async () => {
    const testo = "Partito Democratico";
    const { page, eventi } = await cerca(testo, 390);
    const href = await page.locator("a[data-risultato]").evaluateAll((a) => a.map((x) => x.getAttribute("href")));
    expect(href.length).toBeGreaterThan(0);
    for (const h of href) expect(existsSync(path.join(OUT, h!, "index.html")), h!).toBe(true);
    // a 390 px la finestra occupa tutta la pagina
    const box = await page.locator(".ricerca-finestra").boundingBox();
    expect(box?.width).toBe(390);
    expect(eventi.length).toBeGreaterThan(0);
    for (const [nome, dati] of eventi as [string, Record<string, unknown>][]) {
      expect(nome).toBe("ricerca");
      expect(Object.keys(dati).sort()).toEqual(["lunghezza", "n_risultati"]);
      expect(JSON.stringify(dati)).not.toContain("Partito");
      expect(dati.lunghezza).toBe(testo.length);
    }
    await page.close();
  });

  it("solo le pagine del perimetro hanno l'indice", () => {
    const cartelle = new Set<string>();
    const visita = (d: string) => {
      for (const n of readdirSync(d, { withFileTypes: true })) {
        const p = path.join(d, n.name);
        if (n.isDirectory()) { if (n.name !== "pagefind" && n.name !== "dati" && n.name !== "_next") visita(p); }
        else if (n.name === "index.html" && readFileSync(p, "utf8").includes("data-pagefind-body")) cartelle.add(path.relative(OUT, p).split(path.sep)[0]);
      }
    };
    visita(OUT);
    expect([...cartelle].sort()).toEqual(["gruppi", "parlamentari", "partiti", "temi", "votazioni"]);
    // né gli elenchi né le pagine istituzionali
    for (const p of ["parlamentari", "gruppi", "votazioni", "temi", "partiti", "cos-e-pic"]) {
      expect(readFileSync(path.join(OUT, p, "index.html"), "utf8").includes("data-pagefind-body"), p).toBe(false);
    }
  });
});
