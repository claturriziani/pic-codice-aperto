// S5-04 (T5.7), Playwright su una build di produzione separata (PIC_PRODUZIONE=1, variabili di Umami di prova, NEXT_DIST_DIR):
//  - lo script di Umami si carica dall'indirizzo configurato con l'ID del sito e data-domains / data-do-not-track;
//  - gli eventi del doc 12 partono come richieste verso Umami (intercettate: nessuna richiesta esce dal test);
//  - Do Not Track non spegne il conteggio (D-164);
//  - nessuna richiesta a host diversi dal sito e da Umami (niente pixel, embed social o font esterni).
import { afterAll, beforeAll, describe, expect, it } from "vitest";
import { spawnSync } from "node:child_process";
import { createServer, type Server } from "node:http";
import { existsSync, readFileSync, rmSync, statSync } from "node:fs";
import path from "node:path";
import type { Browser, Page } from "playwright";
import { WEB, buildEsclusiva } from "./helpers";

const DIST = ".test-build-analytics";
const DIR = path.join(WEB, DIST);
const UMAMI = "https://umami.invalid";
const ID_SITO = "00000000-0000-4000-8000-000000000000";
const TIPI: Record<string, string> = { ".html": "text/html", ".js": "text/javascript", ".css": "text/css", ".json": "application/json", ".woff2": "font/woff2", ".svg": "image/svg+xml", ".txt": "text/plain", ".png": "image/png", ".ico": "image/x-icon", ".jpg": "image/jpeg" };

// Script di prova al posto di quello di Umami: stessa interfaccia (window.umami.track) e una richiesta POST /api/send per
// visita ed evento, con l'ID del sito letto dal tag.
const STUB = `(() => {
  const s = document.currentScript;
  const id = s && s.getAttribute("data-website-id");
  const invia = (payload) => fetch("${UMAMI}/api/send", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ type: "event", payload: { website: id, url: location.pathname, ...payload } }) });
  window.umami = { track: (name, data) => invia({ name, data }) };
  invia({});
})();`;

interface Invio { website: string; url: string; name?: string; data?: Record<string, unknown> }

let server: Server, browser: Browser, base: string;
let buildOk = false;

describe("analytics in produzione (Umami)", () => {
  beforeAll(async () => {
    const r = await buildEsclusiva(() => spawnSync("npx", ["next", "build"], {
      cwd: WEB, encoding: "utf8",
      env: { ...process.env, PIC_PRODUZIONE: "1", NEXT_DIST_DIR: DIST, NEXT_PUBLIC_UMAMI_WEBSITE_ID: ID_SITO, NEXT_PUBLIC_UMAMI_SRC: `${UMAMI}/script.js` },
    }));
    buildOk = r.status === 0;
    if (!buildOk) throw new Error(`build di produzione fallita:\n${r.stdout}\n${r.stderr}`);
    server = createServer((req, res) => {
      let f = path.join(DIR, decodeURIComponent((req.url ?? "/").split("?")[0]));
      if (existsSync(f) && statSync(f).isDirectory()) f = path.join(f, "index.html");
      if (!existsSync(f)) { res.writeHead(404).end(); return; }
      res.writeHead(200, { "content-type": TIPI[path.extname(f)] ?? "application/octet-stream" }).end(readFileSync(f));
    });
    await new Promise<void>((ok) => server.listen(0, "127.0.0.1", ok));
    base = `http://127.0.0.1:${(server.address() as { port: number }).port}`;
    const { chromium } = await import("playwright");
    browser = await chromium.launch().catch(() => chromium.launch({ channel: "chrome" }));
  }, 900_000);
  afterAll(async () => {
    await browser?.close();
    server?.closeAllConnections();
    await new Promise((ok) => (server ? server.close(ok) : ok(undefined)));
    rmSync(DIR, { recursive: true, force: true });
  });

  /** Pagina con Umami intercettato: registra gli invii e ogni host contattato; i link esterni non escono. */
  async function apri(percorso: string, opz: { dnt?: boolean } = {}) {
    const page = await browser.newPage({ viewport: { width: 1280, height: 900 }, reducedMotion: "reduce" });
    const invii: Invio[] = [];
    const host = new Set<string>();
    const tag: Record<string, string | null>[] = [];
    if (opz.dnt) await page.addInitScript(() => Object.defineProperty(Navigator.prototype, "doNotTrack", { get: () => "1" }));
    await page.route("**/*", async (route) => {
      const u = new URL(route.request().url());
      host.add(u.host);
      if (u.origin === UMAMI && u.pathname === "/script.js") return route.fulfill({ contentType: "text/javascript", body: STUB });
      if (u.origin === UMAMI && u.pathname === "/api/send") {
        invii.push(JSON.parse(route.request().postData() ?? "{}").payload);
        return route.fulfill({ status: 200, body: "{}" });
      }
      if (u.host !== new URL(base).host) return route.abort();
      return route.continue();
    });
    page.on("popup", (p) => { void p.close(); });
    await page.goto(`${base}${percorso}`);
    await page.waitForLoadState("networkidle");
    tag.push(...await page.locator('script[src$="/script.js"]').evaluateAll((s) => s.map((x) => ({
      src: x.getAttribute("src"), id: x.getAttribute("data-website-id"), domini: x.getAttribute("data-domains"), dnt: x.getAttribute("data-do-not-track"),
    }))));
    return { page, invii, host, tag };
  }
  const eventi = (invii: Invio[]) => invii.filter((i) => i.name).map((i) => [i.name, i.data]);
  async function attendi(invii: Invio[], n: number, page: Page) {
    for (let i = 0; i < 50 && invii.filter((x) => x.name).length < n; i++) await page.waitForTimeout(100);
  }

  it("script di Umami con l'ID del sito, il dominio, senza Do Not Track; visita registrata; nessun altro host", async () => {
    const { page, invii, host, tag } = await apri("/");
    expect(tag).toEqual([{ src: `${UMAMI}/script.js`, id: ID_SITO, domini: "www.parlamentoinchiaro.it", dnt: null }]);
    expect(invii.some((i) => !i.name && i.website === ID_SITO && i.url === "/")).toBe(true);
    expect([...host].sort()).toEqual([new URL(base).host, "umami.invalid"].sort());
    await page.close();
  });

  it("home: ramo_cambiato e tema_aperto", async () => {
    const { page, invii } = await apri("/");
    await page.getByRole("group", { name: "Parlamento / Camera / Senato" }).first().getByRole("button", { name: "Senato" }).click();
    await attendi(invii, 1, page);
    const tema = page.locator('main a[href^="/temi/sanita/"]').first();
    await tema.click();
    await attendi(invii, 2, page);
    expect(eventi(invii)).toEqual([["ramo_cambiato", { valore: "senato" }], ["tema_aperto", { tema: "sanita", origine: "home" }]]);
    await page.close();
  });

  it("votazione: fonte_aperta; «Come lo calcoliamo» senza evento", async () => {
    const { page, invii } = await apri("/votazioni/camera_2023_0103_052/");
    await page.locator('a[href="http://dati.camera.it/ocd/votazione.rdf/vs19_103_052"]').first().click();
    await attendi(invii, 1, page);
    await page.getByRole("button", { name: /Come lo calcoliamo|Come leggerlo/ }).first().click();
    await page.getByRole("dialog").waitFor();
    await page.waitForTimeout(500);
    expect(eventi(invii)).toEqual([["fonte_aperta", { tipo: "votazione" }]]);
    await page.close();
  });

  it("elenco delle votazioni: filtro_usato senza dati personali", async () => {
    const { page, invii } = await apri("/votazioni/");
    await page.locator("#f-tema").selectOption("sanita");
    await attendi(invii, 1, page);
    expect(eventi(invii)).toEqual([["filtro_usato", { pagina: "votazioni", filtro: "tema", valore: "sanita" }]]);
    await page.close();
  });

  it("con Do Not Track visita ed eventi si contano (D-164)", async () => {
    const { page, invii } = await apri("/", { dnt: true });
    await page.getByRole("group", { name: "Parlamento / Camera / Senato" }).first().getByRole("button", { name: "Senato" }).click();
    await attendi(invii, 1, page);
    expect(invii.some((i) => !i.name)).toBe(true);
    expect(eventi(invii)).toEqual([["ramo_cambiato", { valore: "senato" }]]);
    await page.close();
  });
});
