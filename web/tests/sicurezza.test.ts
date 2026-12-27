// S5-05 (T5.8), header di sicurezza di web/vercel.json, Playwright sul sito statico (web/out/) servito con gli stessi header:
//  - ci sono CSP, HSTS, X-Content-Type-Options, Referrer-Policy, X-Frame-Options e Permissions-Policy, su tutte le pagine;
//  - le pagine principali (grafici, foto ufficiali della Camera, foto del Senato pubblicate dal sito, ricerca Pagefind con
//    WebAssembly e worker) non producono violazioni della CSP;
//  - lo script di Umami (cloud.umami.is) e l'invio delle visite (gateway.umami.is) sono permessi, un host qualsiasi no.
// Nessuna richiesta esce dal test: le foto e Umami sono intercettati.
import { afterAll, beforeAll, describe, expect, it } from "vitest";
import { createServer, type Server } from "node:http";
import { existsSync, readFileSync, statSync } from "node:fs";
import path from "node:path";
import type { Browser, Page } from "playwright";
import { OUT, WEB } from "./helpers";

interface Header { key: string; value: string }
const vercel = JSON.parse(readFileSync(path.join(WEB, "vercel.json"), "utf8")) as { headers?: { source: string; headers: Header[] }[] };
const blocco = vercel.headers?.find((h) => h.source === "/(.*)");
const HEADER = Object.fromEntries((blocco?.headers ?? []).map((h) => [h.key, h.value]));
const CSP = HEADER["Content-Security-Policy"] ?? "";
const direttiva = (nome: string) => CSP.split(";").map((d) => d.trim().split(/\s+/)).find((d) => d[0] === nome)?.slice(1) ?? [];

const TIPI: Record<string, string> = { ".html": "text/html", ".js": "text/javascript", ".css": "text/css", ".json": "application/json", ".woff2": "font/woff2", ".svg": "image/svg+xml", ".txt": "text/plain", ".png": "image/png", ".ico": "image/x-icon", ".jpg": "image/jpeg", ".wasm": "application/wasm", ".pf_meta": "application/octet-stream" };
const PNG = Buffer.from("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==", "base64");
const STUB_UMAMI = `fetch("https://gateway.umami.is/api/send", { method: "POST", body: "{}" }).then(() => { window.__umami = "ok"; }, () => { window.__umami = "bloccato"; });`;

describe("header di sicurezza (vercel.json)", () => {
  it("tutti gli header su tutte le pagine", () => {
    expect(blocco).toBeTruthy();
    expect(Object.keys(HEADER).sort()).toEqual(["Content-Security-Policy", "Permissions-Policy", "Referrer-Policy", "Strict-Transport-Security", "X-Content-Type-Options", "X-Frame-Options"]);
    expect(HEADER["X-Content-Type-Options"]).toBe("nosniff");
    expect(HEADER["X-Frame-Options"]).toBe("DENY");
    expect(HEADER["Strict-Transport-Security"]).toMatch(/^max-age=\d{8,}$/);
  });
  it("CSP restrittiva: niente eval, niente iframe, solo gli host necessari", () => {
    expect(direttiva("default-src")).toEqual(["'self'"]);
    expect(direttiva("script-src")).toEqual(["'self'", "'unsafe-inline'", "'wasm-unsafe-eval'", "https://cloud.umami.is"]);
    expect(CSP).not.toContain("'unsafe-eval'");
    expect(direttiva("connect-src")).toEqual(["'self'", "https://gateway.umami.is"]);
    expect(direttiva("img-src")).toEqual(["'self'", "data:", "https://documenti.camera.it"]);
    expect(direttiva("frame-src")).toEqual(["'none'"]);
    expect(direttiva("frame-ancestors")).toEqual(["'none'"]);
    expect(direttiva("object-src")).toEqual(["'none'"]);
  });
});

let server: Server, browser: Browser, base: string;

describe.skipIf(!existsSync(path.join(OUT, "pagefind", "pagefind.js")))("CSP nel browser (web/out)", () => {
  beforeAll(async () => {
    server = createServer((req, res) => {
      let f = path.join(OUT, decodeURIComponent((req.url ?? "/").split("?")[0]));
      if (existsSync(f) && statSync(f).isDirectory()) f = path.join(f, "index.html");
      // come Vercel: per un indirizzo inesistente risponde 404 con out/404.html
      if (!existsSync(f)) { res.writeHead(404, { ...HEADER, "content-type": "text/html" }).end(readFileSync(path.join(OUT, "404.html"))); return; }
      res.writeHead(200, { ...HEADER, "content-type": TIPI[path.extname(f)] ?? "application/octet-stream" }).end(readFileSync(f));
    });
    await new Promise<void>((ok) => server.listen(0, "127.0.0.1", ok));
    base = `http://127.0.0.1:${(server.address() as { port: number }).port}`;
    const { chromium } = await import("playwright");
    browser = await chromium.launch().catch(() => chromium.launch({ channel: "chrome" }));
  });
  afterAll(async () => { await browser?.close(); server?.closeAllConnections(); await new Promise((ok) => server?.close(ok)); });

  /** Pagina con le violazioni della CSP registrate; foto e Umami intercettati, ogni altro host esterno bloccato. */
  async function apri(percorso: string): Promise<{ page: Page; violazioni: () => Promise<string[]> }> {
    const page = await browser.newPage({ viewport: { width: 1280, height: 900 }, reducedMotion: "reduce" });
    const console: string[] = [];
    page.on("console", (m) => { if (/Content Security Policy/i.test(m.text())) console.push(m.text()); });
    await page.addInitScript(() => {
      (window as unknown as { __csp: string[] }).__csp = [];
      document.addEventListener("securitypolicyviolation", (e) => (window as unknown as { __csp: string[] }).__csp.push(`${e.violatedDirective} ${e.blockedURI}`));
    });
    await page.route("**/*", (route) => {
      const u = new URL(route.request().url());
      if (u.host === "documenti.camera.it") return route.fulfill({ contentType: "image/png", body: PNG });
      if (u.origin === "https://cloud.umami.is") return route.fulfill({ contentType: "text/javascript", body: STUB_UMAMI });
      if (u.origin === "https://gateway.umami.is") return route.fulfill({ status: 200, body: "{}" });
      if (u.host !== new URL(base).host) return route.abort();
      return route.continue();
    });
    await page.goto(`${base}${percorso}`);
    await page.waitForLoadState("networkidle");
    return { page, violazioni: async () => [...console, ...await page.evaluate(() => (window as unknown as { __csp: string[] }).__csp)] };
  }

  for (const percorso of ["/", "/votazioni/camera_2023_0103_052/", "/temi/sanita/", "/gruppi/camera_gr4131/", "/gruppi/senato_gr49/", "/parlamentari/adolfo-urso/", "/votazioni/", "/pagina-che-non-esiste/"]) {
    it(`${percorso}: nessuna violazione della CSP`, async () => {
      const { page, violazioni } = await apri(percorso);
      await page.mouse.wheel(0, 4000); // foto in lazy loading
      await page.waitForTimeout(300);
      expect(await violazioni()).toEqual([]);
      await page.close();
    });
  }

  it("foto ufficiali della Camera caricate", async () => {
    const { page, violazioni } = await apri("/gruppi/camera_gr4131/");
    const foto = page.locator('img[src^="https://documenti.camera.it/"]').first();
    await foto.scrollIntoViewIfNeeded();
    await expect.poll(() => foto.evaluate((i: HTMLImageElement) => i.complete && i.naturalWidth > 0)).toBe(true);
    expect(await violazioni()).toEqual([]);
    await page.close();
  });

  it("ricerca (Pagefind, WebAssembly e worker) senza violazioni", async () => {
    const { page, violazioni } = await apri("/cos-e-pic/");
    await page.keyboard.press("/");
    await page.getByRole("searchbox").fill("Sanità");
    await page.locator("a[data-risultato]").first().waitFor({ timeout: 10000 });
    expect(await violazioni()).toEqual([]);
    await page.close();
  });

  it("Umami permesso (script e invio), un altro host bloccato", async () => {
    const { page, violazioni } = await apri("/");
    await page.evaluate(() => new Promise<void>((ok) => {
      const s = document.createElement("script");
      s.src = "https://cloud.umami.is/script.js";
      s.onload = () => ok();
      document.head.appendChild(s);
    }));
    await expect.poll(() => page.evaluate(() => (window as unknown as { __umami?: string }).__umami)).toBe("ok");
    expect(await violazioni()).toEqual([]);
    const bloccato = await page.evaluate(() => fetch("https://esempio.invalid/x").then(() => "ok", () => "bloccato"));
    expect(bloccato).toBe("bloccato");
    expect((await violazioni()).some((v) => v.includes("connect-src") && v.includes("esempio.invalid"))).toBe(true);
    await page.close();
  });
});
