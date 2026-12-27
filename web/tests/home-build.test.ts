// Home e /parlamentari nell'HTML statico e nel browser (richiede `npm run build`; Playwright per i filtri).
// I valori attesi si calcolano dai JSON dell'export, mai scritti qui.
import { afterAll, beforeAll, describe, expect, it } from "vitest";
import { createServer, type Server } from "node:http";
import { existsSync, readFileSync, readdirSync, statSync } from "node:fs";
import path from "node:path";
import type { Browser } from "playwright";
import { DATI, OUT, WEB, id } from "./helpers";

const json = (f: string) => JSON.parse(readFileSync(path.join(DATI, f), "utf8"));
const HOME = path.join(OUT, "index.html");
const fmt = (n: number, d = 0) => new Intl.NumberFormat("it-IT", { minimumFractionDigits: d, maximumFractionDigits: d, useGrouping: "always" }).format(n);

describe.skipIf(!existsSync(HOME))("home nell'HTML statico", () => {
  const html = existsSync(HOME) ? readFileSync(HOME, "utf8").replace(/<!-- -->/g, "") : "";
  const home = json("home.json"), meta = json("meta.json");
  const k = home.kpi.find((x: { ramo: string }) => x.ramo === "parlamento");
  const escl = (m: string) => meta.votazioni_escluse.find((e: { ramo: string; motivo: string }) => e.ramo === "parlamento" && e.motivo === m)?.n_votazioni ?? 0;

  it("i valori dei KPI (vista Parlamento) sono nel markup, con le etichette dell'export", () => {
    const attesi: [number, number][] = [
      [k.n_votazioni - escl("verifica_numero_legale") - escl("controprova"), 0], [k.n_leggi, 0], [k.n_leggi_conversione, 0], [k.n_fiducie, 0], [k.presenza_mediana, 1],
    ];
    for (const [v, d] of attesi) {
      expect(html).toContain(`data-valore-finale="${v}"`);
      expect(html).toContain(`>${fmt(v, d)}<`);
    }
    for (const e of Object.values(k.etichette) as string[]) expect(html).toContain(e);
    const c = home.kpi.find((x: { ramo: string }) => x.ramo === "camera"), s = home.kpi.find((x: { ramo: string }) => x.ramo === "senato");
    // vista Parlamento senza righe di dettaglio per ramo (D-114)
    expect(html).not.toContain(`${fmt(c.n_fiducie)} Camera + ${fmt(s.n_fiducie)} Senato`);
    expect(html).not.toContain(`Camera ${fmt(c.n_votazioni_aula)} · Senato ${fmt(s.n_votazioni_aula)}`);
  });

  it("un solo h1, con il titolo completo", () => {
    expect(html.match(/<h1[ >]/g)).toHaveLength(1);
    expect(html.replace(/<h1[^>]*>([\s\S]*?)<\/h1>/, (_, t: string) => t.replace(/<[^>]+>/g, "").replace(/\s+/g, " ")  )).toContain("Parlamento in chiaro.");
  });

  it("i seggi degli emicicli coincidono con i dati (seggi_totali, seggi_vacanti e senza_gruppo di home.json → composizione)", () => {
    for (const comp of home.composizione) {
      const svg = new RegExp(`<svg[^>]*data-ramo="${comp.ramo}"[^>]*>([\\s\\S]*?)</svg>`).exec(html)![1];
      const occupati = (svg.match(/data-stato="occupato"/g) ?? []).length;
      const senza = (svg.match(/data-stato="senza-gruppo"/g) ?? []).length;
      const vacanti = (svg.match(/data-stato="vacante"/g) ?? []).length;
      const attribuiti = comp.gruppi.reduce((a: number, g: { seggi: number }) => a + g.seggi, 0);
      // D-155: un parlamentare in carica senza gruppo è un seggio neutro, mai un vacante
      const nSenza = (comp.senza_gruppo ?? []).length;
      expect(occupati).toBe(attribuiti);
      expect(senza).toBe(nSenza);
      expect(occupati + senza).toBe(comp.in_carica);
      expect(vacanti).toBe(comp.seggi_vacanti);
      expect(occupati + senza + vacanti).toBe(comp.seggi_totali);
      if (nSenza > 0) expect(html).toContain(`data-senza-gruppo="${nSenza}"`);
      // la data dei vacanti compare solo se è nei dati (vacanti_dal), mai stimata
      const testo = new RegExp(`data-vacanti="${comp.seggi_vacanti}"[^>]*>([^<]*)<`).exec(html);
      if (comp.seggi_vacanti > 0) expect(testo![1]).toBe(`${comp.seggi_vacanti === 1 ? "1 seggio vacante" : `${fmt(comp.seggi_vacanti)} seggi vacanti`}${comp.vacanti_dal ? ` dal ${comp.vacanti_dal.split("-").reverse().join("/")}` : ""}`);
    }
  });

  it("una card per ogni tema dei dati: tre numeri nell'ordine votazioni del tema, principali, provvedimenti, con il valore finale nell'HTML", () => {
    for (const t of id("temi")) {
      const p = json(`temi/${t}.json`);
      const k = html.indexOf(`data-tema="${t}"`);
      expect(k, t).toBeGreaterThan(-1);
      const blocco = html.slice(k, html.indexOf("</a>", k));
      const valori = [...blocco.matchAll(/data-valore-finale="(\d+)"/g)].map((m) => Number(m[1]));
      expect(valori, t).toEqual([p.n_votazioni_tema.parlamento ?? 0, p.n_votazioni_principali_tema.parlamento ?? 0, p.provvedimenti.length]);
      for (const v of valori) expect(blocco).toContain(`>${fmt(v)}<`);
    }
  });

  it("le ultime votazioni sono le prime 4 di home.json → ultime_principali, nel formato unico (U2, D-156)", () => {
    const sezione = html.slice(html.indexOf("data-ultime="), html.indexOf('id="metodologia-in-breve"'));
    const ids = [...sezione.matchAll(/data-votazione="([^"]+)"/g)].map((m) => m[1]);
    expect(ids).toEqual(home.ultime_principali.slice(0, 4).map((v: { id: string }) => v.id));
    expect((sezione.match(/class="riga-vot-esito"/g) ?? []).length).toBe(4);
    expect((sezione.match(/>Fonte ↗/g) ?? []).length).toBe(4);
  });

  it("nessun nome di tema scritto nel codice del sito (i temi arrivano dai dati)", () => {
    const nomi = id("temi").map((t) => json(`temi/${t}.json`).tema.nome as string);
    const sorgenti: string[] = [];
    const scorri = (d: string) => { for (const f of readdirSync(d)) { const p = path.join(d, f); if (statSync(p).isDirectory()) scorri(p); else if (/\.(ts|tsx)$/.test(f) && !p.includes("styleguide")) sorgenti.push(readFileSync(p, "utf8")); } };
    scorri(path.join(WEB, "src"));
    for (const n of nomi) expect(sorgenti.some((s) => s.includes(n)), n).toBe(false);
  });
});

const TIPI: Record<string, string> = { ".html": "text/html", ".js": "text/javascript", ".css": "text/css", ".json": "application/json", ".txt": "text/plain", ".woff2": "font/woff2", ".svg": "image/svg+xml" };
let server: Server, browser: Browser, base: string;

describe.skipIf(!existsSync(path.join(OUT, "parlamentari", "index.html")))("/parlamentari: filtri dell'URL", () => {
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

  const persone = json("parlamentari/index.json").parlamentari as { gruppo_id: string | null; rami: string[] }[];
  async function righe(url: string) {
    const page = await browser.newPage();
    await page.goto(base + url);
    await page.waitForSelector("table.tabella tbody tr");
    await page.waitForTimeout(300);
    const n = await page.locator("table.tabella tbody tr").count();
    await page.close();
    return n;
  }

  it("senza filtri: i deputati (Camera di default, U4)", async () => {
    expect(await righe("/parlamentari/")).toBe(persone.filter((p) => p.rami.includes("camera")).length);
  });
  it("?gruppo=<id>: solo i parlamentari del gruppo (ogni gruppo della composizione)", async () => {
    for (const c of json("home.json").composizione.slice(0, 2)) {
      const g = c.gruppi[0].gruppo_id;
      expect(await righe(`/parlamentari/?gruppo=${g}`), g).toBe(persone.filter((p) => p.gruppo_id === g).length);
    }
  });
  it("?ramo=senato: solo i senatori", async () => {
    expect(await righe("/parlamentari/?ramo=senato")).toBe(persone.filter((p) => p.rami.includes("senato")).length);
  });
  it("emiciclo: il clic sulla legenda seleziona il gruppo e mostra «Pagina del gruppo →» verso una pagina che esiste (U2b)", async () => {
    const page = await browser.newPage();
    await page.goto(base + "/");
    expect(await page.getByRole("link", { name: "Pagina del gruppo →" }).count()).toBe(0);
    await page.locator(".legenda-voce").first().click();
    expect(await page.locator(".etichetta-gruppo").first().innerText()).toMatch(/seggi/);
    const href = await page.getByRole("link", { name: "Pagina del gruppo →" }).first().getAttribute("href");
    expect(href).toMatch(/^\/gruppi\/[a-z0-9_]+\/$/);
    expect(existsSync(path.join(OUT, href!, "index.html"))).toBe(true);
    // il bottone resta selezionato (aria-pressed e spunta), D-114
    expect(await page.locator(".legenda-voce").first().getAttribute("aria-pressed")).toBe("true");
    expect(await page.locator(".legenda-voce").first().locator(".legenda-spunta").count()).toBe(1);
    await page.close();
  });
  it("home, ?ramo=senato: KPI del Senato; ultime votazioni ed emicicli invariati (il ramo cambia solo i numeri, D-96)", async () => {
    const page = await browser.newPage();
    await page.goto(base + "/?ramo=senato");
    await page.waitForSelector('.griglia-kpi[data-vista="senato"]');
    const s = json("home.json").kpi.find((x: { ramo: string }) => x.ramo === "senato");
    expect(await page.locator('.griglia-kpi [data-valore-finale]').nth(3).getAttribute("data-valore-finale")).toBe(String(s.n_fiducie));
    const ultime = await page.locator("[data-ultime] [data-votazione]").evaluateAll((els) => els.map((e) => e.getAttribute("data-votazione")));
    expect(ultime).toEqual(json("home.json").ultime_principali.slice(0, 4).map((v: { id: string }) => v.id));
    expect(await page.locator("svg[data-ramo]").count()).toBe(2);
    await page.close();
  });
});

describe.skipIf(!existsSync(path.join(OUT, "parlamentari", "index.html")))("/parlamentari: colonna Presenza", () => {
  const html = existsSync(path.join(OUT, "parlamentari", "index.html")) ? readFileSync(path.join(OUT, "parlamentari", "index.html"), "utf8").replace(/<!-- -->/g, "") : "";
  const testo = (s: string) => s.replace(/<[^>]+>/g, "|");
  const cella = (nome: string) => testo(html.slice(html.indexOf(nome), html.indexOf(nome) + 900));
  const stat = (slug: string) => json(`parlamentari/${slug}.json`).statistiche.find((s: { ramo: string }) => s.ramo === "parlamento");

  it("chi è sempre in missione (dai conteggi): «In missione» e testo per le tecnologie assistive, senza «Dato non disponibile»", () => {
    const s = stat("giorgio-napolitano");
    expect(s.n_missioni).toBe(s.n_votazioni);
    expect(s.n_presenze).toBe(0);
    // U4: l'HTML statico mostra la Camera (vista iniziale); la riga di un senatore si legge dal payload della pagina
    expect(html).toMatch(/"nome\\?":\\?"Giorgio Napolitano\\?"[^}]*"sempre_in_missione\\?":true/);
  });
  it("Carlo Nordio e un parlamentare con presenza normale: percentuale", () => {
    // 27/11: valore dai conteggi dell'export (era fissato a 16,1%, che cambia a ogni aggiornamento dei dati)
    const n = stat("carlo-nordio");
    expect(n.n_presenze).toBeGreaterThan(0);
    expect(n.pct_presenza).toBeCloseTo((100 * n.n_presenze) / (n.n_presenze + n.n_assenze), 6);
    expect(cella("Carlo Nordio").split("Carlo Rubbia")[0]).toContain(`${fmt(n.pct_presenza, 1)}%`);
    const p = json("parlamentari/index.json").parlamentari.find((x: { id: string; pct_presenza: number | null }) => x.id === "carmela-auriemma");
    expect(cella("Carmela Auriemma").split("Carmela Bucalo")[0]).toContain(`${fmt(p.pct_presenza, 1)}%`);
  });
});
