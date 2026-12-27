// R1 (D-91): il progetto si chiama «Parlamento in chiaro». Richiede `npm run build` (web/out/).
// Nome vecchio assente da sito generato, codice, test e dataset aperto; header, titoli e apertura della home;
// menu senza rotte inesistenti; niente animazione con movimento ridotto; solo colori neutri; nessuno scorrimento a 390 px.
import { afterAll, beforeAll, describe, expect, it } from "vitest";
import { createServer, type Server } from "node:http";
import { existsSync, readFileSync, readdirSync, statSync } from "node:fs";
import path from "node:path";
import type { Browser } from "playwright";
import { DATI, OUT, WEB } from "./helpers";
import tokens from "@/lib/tokens.generated.json";

const HOME = path.join(OUT, "index.html");
const RADICE = path.resolve(WEB, "..");
const OPEN = path.join(RADICE, "data", "processed", "open");
const CODICE = path.join(WEB, "src");
// le forme del nome vecchio, costruite a pezzi per non far scattare il test su se stesso
const A = "chi", B = "ci", C = "mi", R = "rappresenta";
const VECCHIO = new RegExp(`${A}\\s*(${B}|${C})\\s*${R}`, "i");

function file(dir: string, ok: (f: string) => boolean, escludi: string[] = []): string[] {
  const r: string[] = [];
  for (const nome of readdirSync(dir)) {
    if (nome.startsWith(".") || escludi.includes(nome)) continue;
    const p = path.join(dir, nome);
    if (statSync(p).isDirectory()) r.push(...file(p, ok, escludi));
    else if (ok(p)) r.push(p);
  }
  return r;
}
const TESTO = /\.(html|txt|js|css|json|ts|tsx|md|csv|xml|svg|mjs)$/;
const testo = (html: string) => html.replace(/<!-- -->/g, "").replace(/<[^>]+>/g, " ").replace(/\s+/g, " ").replace(/\s+([,.)])/g, "$1");
const gg = (iso: string) => iso.split("-").reverse().join("/");

describe("nome vecchio assente", () => {
  const cerca = (nome: string, dir: string, ok: (f: string) => boolean = (f) => TESTO.test(f), escludi: string[] = []) => {
    if (!existsSync(dir)) return;
    const trovati = file(dir, ok, escludi).filter((f) => VECCHIO.test(readFileSync(f, "latin1")) || VECCHIO.test(readFileSync(f, "utf8")));
    expect(trovati.map((f) => path.relative(RADICE, f)), nome).toEqual([]);
  };
  it("nel sito generato (web/out)", () => cerca("web/out", OUT));
  it("nel codice di web/src", () => cerca("web/src", CODICE));
  it("nei test web (questo file escluso)", () => cerca("web/tests", path.join(WEB, "tests"), (f) => TESTO.test(f) && path.basename(f) !== "r1-nome.test.ts"));
  it("nel dataset aperto (data/processed/open)", () => cerca("open", OPEN, () => true));
});

describe.skipIf(!existsSync(HOME))("nome nuovo nell'HTML statico", () => {
  const leggi = (p: string) => readFileSync(path.join(OUT, p), "utf8");
  const home = leggi("index.html");
  const meta = JSON.parse(readFileSync(path.join(DATI, "meta.json"), "utf8"));
  const dati = JSON.parse(readFileSync(path.join(DATI, "home.json"), "utf8"));

  it("<title> di home, /temi e /metodologia", () => {
    expect(home).toContain("<title>Parlamento in chiaro</title>");
    expect(leggi("temi/index.html")).toContain("<title>Temi · Parlamento in chiaro</title>");
    expect(leggi("cos-e-pic/index.html")).toContain("<title>Cos’è PIC · Parlamento in chiaro</title>");
  });
  it("header: marchio con testo accessibile e collegamento alla home", () => {
    const header = /<header[\s\S]*?<\/header>/.exec(home)![0];
    expect(header).toMatch(/<a[^>]*href="\/"[^>]*class="marchio"|<a[^>]*class="marchio"[^>]*href="\/"/);
    expect(testo(header)).toContain("Parlamento in chiaro, pagina iniziale");
    expect(testo(header)).toContain("PIC");
  });
  it("apertura: occhiello, h1 completo e sottotitolo", () => {
    // testi del §1.3 delle istruzioni v3.1 (D-139 punto 7); occhiello cambiato dalla redazione il 21/11/2026 (E)
    expect(testo(/<p class="occhiello[^>]*>[\s\S]*?<\/p>/.exec(home)![0]).trim()).toBe("Cosa fanno i nostri rappresentanti in Parlamento?");
    expect(testo(/<h1[\s\S]*?<\/h1>/.exec(home)![0]).trim()).toBe("Parlamento in chiaro.");
    expect(home.match(/<h1[ >]/g)).toHaveLength(1);
    expect(testo(/<p class="sottotitolo-home[^>]*>[\s\S]*?<\/p>/.exec(home)![0]).trim()).toBe("Una fotografia dell’attività politica della XIX Legislatura con i dati ufficiali di Camera e Senato.");
  });
  it("riga dei dati con le date dei dati", () => {
    const riga = testo(/<p class="home-legislatura[^"]*">[\s\S]*?<\/p>/.exec(home)![0]).trim();
    expect(riga).toBe(`Dati aggiornati al ${gg(meta.aggiornato_il)} · ultima votazione: Camera ${gg(dati.ultimo_dato.camera)}, Senato ${gg(dati.ultimo_dato.senato)}`);
  });
  it("menu dell'header: nessun collegamento a rotte inesistenti o segnaposto", () => {
    const nav = /<nav[^>]*aria-label="Principale"[^>]*>[\s\S]*?<\/nav>/.exec(home)![0];
    const hrefs = [...nav.matchAll(/href="([^"]+)"/g)].map((m) => m[1]);
    expect(hrefs.length).toBeGreaterThan(0);
    for (const h of hrefs) {
      const f = path.join(OUT, h.split("#")[0], "index.html"); // «Temi» → /#temi (D-114): la pagina è la home
      expect(existsSync(f), h).toBe(true);
      expect(readFileSync(f, "utf8"), h).not.toContain("Pagina segnaposto");
    }
  });
  it("nessun indirizzo del sito nei metadati fuori produzione", () => {
    // l'indirizzo del sito (URL) non compare; l'email info@parlamentoinchiaro.it della «Metodologia in breve» sì (17/11/2026)
    expect(home).not.toMatch(/\/\/(www\.)?parlamentoinchiaro\.it/);
    expect(home).toContain('content="Parlamento in chiaro"');
  });
});

describe("stile: solo colori neutri e movimento", () => {
  const css = readFileSync(path.join(CODICE, "app", "componenti.css"), "utf8");
  const regole = (sel: RegExp) => [...css.matchAll(/(^|\n)([^\n{}@/][^{}\n]*)\{([^}]*)\}/g)].filter((m) => sel.test(m[2])).map((m) => m[3]);
  it("marchio e apertura usano solo variabili dei token (nessun colore scritto a mano)", () => {
    const corpi = regole(/\.(marchio|occhiello|titolo-home|titolo-riga|sottotitolo-home|apertura)/);
    expect(corpi.length).toBeGreaterThan(5);
    for (const c of corpi) {
      expect(c).not.toMatch(/#[0-9a-f]{3,8}\b|rgba?\(|hsla?\(|gradient/i);
      for (const m of c.matchAll(/(?:^|[;\s])(?:color|background(?:-color)?|border(?:-color)?)\s*:\s*([^;]+)/g)) expect(m[1].trim(), c).toMatch(/^var\(--(ink|gray-1|gray-2|line|bg|marchio-fondo|marchio-segno)\)$|^currentColor$|^none$|^transparent$/);
    }
    // D-120: i token del marchio sono neutri
    expect([(tokens as Record<string, string>)["--marchio-fondo"], (tokens as Record<string, string>)["--marchio-segno"]]).toEqual(["var(--ink)", "var(--bg)"]);
    for (const f of ["Marchio.tsx", "HomeTitle.tsx"]) expect(readFileSync(path.join(CODICE, "components", "ui", f), "utf8")).not.toMatch(/#[0-9a-fA-F]{3,8}["'\s;)]|rgba?\(/);
  });
  it("con prefers-reduced-motion i token dell'apertura valgono 0 e l'animazione è tolta", () => {
    const blocco = /@media \(prefers-reduced-motion: reduce\)\s*\{[^}]*--t-apertura: 0ms; --t-apertura-step: 0ms/.exec(readFileSync(path.join(WEB, "design-tokens.css"), "utf8"));
    expect(blocco).not.toBeNull();
    // A2: entrata slide-in del v3.1 (§8), ferma con movimento ridotto
    expect(css).toMatch(/@media \(prefers-reduced-motion: reduce\) \{ \.slide-in \{ animation: none; \} \}/);
    expect(css).toMatch(/@media \(prefers-reduced-motion: reduce\) \{ \.slide-in-titolo \{ animation: none; \} \}/);
  });
});

const TIPI: Record<string, string> = { ".html": "text/html", ".js": "text/javascript", ".css": "text/css", ".json": "application/json", ".txt": "text/plain", ".woff2": "font/woff2", ".svg": "image/svg+xml" };
let server: Server, browser: Browser, base: string;

describe.skipIf(!existsSync(HOME))("nel browser", () => {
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

  it("con prefers-reduced-motion nessuna animazione; senza, l'entrata c'è e l'h1 non parte invisibile", async () => {
    const ridotto = await browser.newPage({ reducedMotion: "reduce" });
    await ridotto.goto(base + "/");
    expect(await ridotto.evaluate(() => document.querySelectorAll(".apertura .slide-in, .apertura .slide-in-titolo").length)).toBe(4);
    expect(await ridotto.evaluate(() => document.getAnimations().filter((a) => /^slide-in/.test((a as CSSAnimation).animationName)).length)).toBe(0);
    await ridotto.close();
    const normale = await browser.newPage({ reducedMotion: "no-preference" });
    await normale.goto(base + "/");
    const stato = await normale.evaluate(() => {
      const anim = document.getAnimations().filter((a) => /^slide-in/.test((a as CSSAnimation).animationName));
      const h1 = document.querySelector("h1 .titolo-riga")!;
      return { n: anim.length, opacita: parseFloat(getComputedStyle(h1).opacity) };
    });
    expect(stato.n).toBeGreaterThan(0);
    expect(stato.opacita).toBeGreaterThan(0); // l'h1 (LCP) è dipinto subito
    await normale.close();
  });

  it("i colori di marchio e apertura sono neutri dei token", async () => {
    // v3.1 (A1): i token sono in oklch e il browser li serializza a modo suo (lab(), oklch()): il colore atteso di ogni
    // token si legge nel browser da un elemento di prova con color: var(--token)
    const page = await browser.newPage({ reducedMotion: "reduce" });
    await page.goto(base + "/");
    const valori = await page.evaluate((nomi) => Object.fromEntries(nomi.map((n) => {
      const el = document.createElement("span"); el.style.color = `var(${n})`; document.body.appendChild(el);
      const c = getComputedStyle(el).color; el.remove(); return [n, c];
    })), ["--ink", "--gray-1", "--gray-2", "--bg"]);
    const rgb = (t: string) => valori[t];
    const neutri = new Set(["--ink", "--gray-1", "--gray-2"].map(rgb));
    const chiaro = rgb("--bg");
    const colori = await page.evaluate(() => [".marchio", ".marchio-sigla-testo", ".marchio-nome", ".occhiello", "h1", ".sottotitolo-home", ".home-legislatura"]
      .map((s) => [s, getComputedStyle(document.querySelector(s)!).color]));
    for (const [s, c] of colori) expect(neutri.has(c) || (s === ".marchio-sigla-testo" && c === chiaro), `${s}: ${c}`).toBe(true);
    // D-120: sigla e angolari chiari (--bg) sul quadrante --ink
    const angoli = await page.evaluate(() => getComputedStyle(document.querySelector(".marchio .angolari > span")!).borderTopColor);
    expect(angoli).toBe(chiaro);
    expect(await page.evaluate(() => getComputedStyle(document.querySelector(".marchio-sigla")!).backgroundColor)).toBe(rgb("--ink"));
    // D-119: sigla senza corsivo
    expect(await page.evaluate(() => getComputedStyle(document.querySelector(".marchio-sigla-testo")!).fontStyle)).toBe("normal");
    await page.close();
  });

  it("390 px: nessuno scorrimento orizzontale, marchio leggibile, h1 su due righe senza troncamenti (anche con movimento)", async () => {
    for (const reducedMotion of ["reduce", "no-preference"] as const) {
      const page = await browser.newPage({ viewport: { width: 390, height: 844 }, reducedMotion });
      await page.goto(base + "/");
      await page.waitForTimeout(900);
      const r = await page.evaluate(() => {
        const el = document.documentElement;
        const m = document.querySelector(".marchio")!.getBoundingClientRect();
        const sigla = document.querySelector(".marchio-sigla")!.getBoundingClientRect();
        const righe = [...document.querySelectorAll("h1 .titolo-riga")].map((e) => e.getBoundingClientRect());
        return { sw: el.scrollWidth, cw: el.clientWidth, destra: m.right, sx: sigla.left, w: sigla.width, righe: righe.map((x) => [x.left, x.right, x.height]) };
      });
      expect(r.sw, reducedMotion).toBeLessThanOrEqual(r.cw);
      expect(r.sx).toBeGreaterThanOrEqual(0);
      expect(r.w).toBeGreaterThanOrEqual(32);
      expect(r.destra).toBeLessThanOrEqual(390);
      expect(r.righe).toHaveLength(2);
      for (const [l, d] of r.righe) { expect(l).toBeGreaterThanOrEqual(0); expect(d).toBeLessThanOrEqual(390); }
      await page.close();
    }
  });
});
