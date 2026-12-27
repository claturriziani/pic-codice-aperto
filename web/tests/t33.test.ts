// T3.3: pagine dei temi. Richiede `npm run build` (web/out) e, per le viste, Playwright.
// Valori attesi letti dai JSON dell'export: nessun tema, partito, gruppo o numero scritto qui.
import { afterAll, beforeAll, describe, expect, it } from "vitest";
import { createServer, type Server } from "node:http";
import { existsSync, readFileSync, readdirSync, statSync } from "node:fs";
import path from "node:path";
import type { Browser, Page } from "playwright";
import { DATI, OUT, WEB, id } from "./helpers";
import { ANCORE } from "../src/lib/metodologia";

const json = (f: string) => JSON.parse(readFileSync(path.join(DATI, f), "utf8"));
const costruito = existsSync(path.join(OUT, "index.html"));
const temi = id("temi").map((t) => json(`temi/${t}.json`));
const meta = json("meta.json");
const soglia: number = meta.soglie.pochi_dati;
const html = (p: string) => readFileSync(path.join(OUT, p), "utf8");
const principale = (h: string) => h.slice(h.indexOf("<main"), h.indexOf("</main>"));
// partiti: nome breve solo se diverso dalla sigla, altrimenti il nome (D-156, estende D-149); gruppi: nome breve o nome
const breve = (tipo: "partiti" | "gruppi", i: string) => {
  const x = json(`${tipo}/${i}.json`);
  if (tipo === "partiti") return (x.nome_breve && x.nome_breve !== x.sigla ? x.nome_breve : x.nome) as string;
  return (x.nome_breve ?? x.nome) as string;
};
const nomeCompleto = (tipo: "partiti" | "gruppi", i: string) => json(`${tipo}/${i}.json`).nome as string;

/** I tre numeri attesi di un tema per ramo, dai conteggi dell'export (stessa definizione delle card della home, D-85 d). */
function numeri(t: { n_votazioni_tema: Record<string, number>; n_votazioni_principali_tema: Record<string, number>; provvedimenti: { votazioni: { ramo: string }[] }[] }, ramo: string) {
  const nel = (r: string) => ramo === "parlamento" || r === ramo;
  return [t.n_votazioni_tema[ramo] ?? 0, t.n_votazioni_principali_tema[ramo] ?? 0, t.provvedimenti.filter((p) => p.votazioni.some((v) => nel(v.ramo))).length];
}

describe.skipIf(!costruito)("T3.3: pagine statiche", () => {
  it("una pagina per ogni tema dei dati, e in /temi una card per tema", () => {
    const pagine = readdirSync(path.join(OUT, "temi")).filter((f) => statSync(path.join(OUT, "temi", f)).isDirectory() && existsSync(path.join(OUT, "temi", f, "index.html")));
    expect(pagine.sort()).toEqual(id("temi").sort());
    const indice = principale(html("temi/index.html"));
    expect([...indice.matchAll(/class="tema-numeri" data-tema="([^"]+)"/g)].map((m) => m[1]).sort()).toEqual(id("temi").sort());
  });

  it("intestazione: nome, descrizione e i tre numeri uguali ai dati, già nell'HTML statico (vista Parlamento)", () => {
    for (const t of temi) {
      const h = principale(html(`temi/${t.tema.id}/index.html`));
      // titolo con l'icona del tema accanto (D-148): l'icona è nascosta alle tecnologie assistive, il testo è il nome
      expect(h).toMatch(new RegExp(`<h1[^>]*><span class="titolo-tema"><svg aria-hidden="true"[^]*?</svg>${t.tema.nome.replaceAll("'", "&#x27;").replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}</span></h1>`));
      if (t.tema.descrizione) expect(h).toContain(t.tema.descrizione.replaceAll("'", "&#x27;"));
      const testa = h.slice(h.indexOf('class="tema-numeri-testa"'));
      const valori = [...testa.matchAll(/data-valore-finale="(\d+)"/g)].slice(0, 3).map((m) => Number(m[1]));
      expect(valori, t.tema.id).toEqual(numeri(t, "parlamento"));
    }
  });

  it("card di /temi e della home: stesso componente e stessi numeri", () => {
    for (const p of ["index.html", "temi/index.html"]) {
      const h = principale(html(p));
      for (const t of temi) {
        const i = h.indexOf(`class="tema-numeri" data-tema="${t.tema.id}"`);
        expect(i, `${p} ${t.tema.id}`).toBeGreaterThan(-1);
        const valori = [...h.slice(i).matchAll(/data-valore-finale="(\d+)"/g)].slice(0, 3).map((m) => Number(m[1]));
        expect(valori).toEqual(numeri(t, "parlamento"));
      }
    }
  });

  it("«Pochi dati» sotto la soglia di meta.json nelle posizioni (vista iniziale: partiti, D-102); nessuna sezione affinità (D-92 (h))", () => {
    for (const t of temi) {
      const h = principale(html(`temi/${t.tema.id}/index.html`));
      const pos = h.slice(h.indexOf('id="posizioni"'), h.indexOf('id="votazioni"'));
      const attesi = t.profili.filter((p: { soggetto_tipo: string; ramo: string; solo_principali: boolean; soggetto_id: string; n_votazioni: number }) =>
        p.soggetto_tipo === "partito" && p.ramo === "parlamento" && p.solo_principali && p.n_votazioni > 0);
      const pochi = [...pos.matchAll(/data-pochi-dati="true" data-n="(\d+)" data-soggetto="([^"]+)"/g)].map((m) => [m[2], Number(m[1])]);
      expect(new Set(pochi.map((x) => x[0])), t.tema.id).toEqual(new Set(attesi.filter((p: { n_votazioni: number }) => p.n_votazioni < soglia).map((p: { soggetto_id: string }) => p.soggetto_id)));
      for (const [, n] of pochi) expect(n as number).toBeLessThan(soglia);
      expect(h).not.toContain('id="affinita"');
      expect(h).not.toContain("Chi vota con chi");
    }
  });

  it("nessun collegamento verso rotte inesistenti o segnaposto (home, /temi, pagine dei temi)", () => {
    const pagine = ["index.html", "temi/index.html", ...id("temi").map((t) => `temi/${t}/index.html`)];
    for (const p of pagine) {
      const h = principale(html(p));
      for (const [, href] of h.matchAll(/href="(\/[^"#?]*)/g)) {
        const f = path.join(OUT, href, href.endsWith("/") ? "index.html" : "");
        expect(existsSync(f), `${p} → ${href}`).toBe(true);
        if (f.endsWith("index.html")) expect(readFileSync(f, "utf8"), `${p} → ${href} è un segnaposto`).not.toContain("Pagina segnaposto");
      }
    }
  });

  it("le ancore della Metodologia usate dalle finestre delle pagine dei temi esistono", () => {
    const m = html("cos-e-pic/index.html");
    for (const a of [ANCORE.temaPosizioni, ANCORE.temaVotazioni, ANCORE.homeTemi, ANCORE.perchePrincipali]) expect(m).toMatch(new RegExp(`id="${a}"`));
  });
});

describe("T3.3: nessun tema, partito o gruppo scritto nel codice delle pagine dei temi", () => {
  it("niente id né numero di temi, partiti o gruppi nei sorgenti", () => {
    const sorgenti: [string, string][] = [];
    const scorri = (d: string) => { for (const f of readdirSync(d)) { const p = path.join(d, f); if (statSync(p).isDirectory()) scorri(p); else if (/\.(ts|tsx)$/.test(f) && !p.includes("styleguide")) sorgenti.push([p, readFileSync(p, "utf8")]); } };
    scorri(path.join(WEB, "src"));
    // lib/partiti.ts e lib/coalizioni.ts associano gli id ai token di colore (D-72, D-73), lib/temiIcone.ts gli id dei temi
    // alle icone (A1, D-138): sono le uniche eccezioni
    const ammessi = (p: string) => /lib[\\/](partiti|coalizioni|temiIcone)\.ts$/.test(p) || p.endsWith("types/data.ts");
    const ids = [...id("temi"), ...id("gruppi"), ...id("partiti").filter((x) => x.length > 3)];
    for (const [p, s0] of sorgenti) {
      if (ammessi(p)) continue;
      // unica eccezione: l'esempio della Metodologia (U2b), verificato sui dati a ogni build (lib/metodologiaDati.ts)
      const s = s0.split("\n").filter((r) => !r.startsWith("export const ESEMPIO_NUMERO_VOTAZIONI")).join("\n");
      for (const x of ids) expect(s.includes(`"${x}"`), `${x} in ${p}`).toBe(false);
      expect(s, p).not.toMatch(new RegExp(`\\b${id("temi").length} temi\\b`));
    }
  });
});

const TIPI: Record<string, string> = { ".html": "text/html", ".js": "text/javascript", ".css": "text/css", ".json": "application/json", ".txt": "text/plain", ".woff2": "font/woff2", ".svg": "image/svg+xml" };
let server: Server, browser: Browser, base: string;
// tema con più votazioni principali: tutte le viste hanno righe
const tema = [...temi].sort((a, b) => (b.n_votazioni_principali_tema.parlamento ?? 0) - (a.n_votazioni_principali_tema.parlamento ?? 0))[0];

describe.skipIf(!costruito)("T3.3: viste delle pagine dei temi (Playwright)", () => {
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

  async function apri(q: string, width = 1280): Promise<Page> {
    const page = await browser.newPage({ viewport: { width, height: 900 } });
    await page.goto(`${base}/temi/${tema.tema.id}/${q}`);
    await page.waitForLoadState("networkidle");
    await page.waitForTimeout(300);
    return page;
  }
  const righe = (page: Page) => page.locator(".posizioni-elenco [data-soggetto]").evaluateAll((els) => els.map((e) => ({ id: e.getAttribute("data-soggetto")!, n: Number(e.getAttribute("data-n")) })));
  const profili = (tipo: string, ramo: string, solo: boolean) => tema.profili.filter((p: { soggetto_tipo: string; ramo: string; solo_principali: boolean; n_votazioni: number }) => p.soggetto_tipo === tipo && p.ramo === ramo && p.solo_principali === solo && p.n_votazioni > 0);

  it("due viste (Partiti, Gruppi) e l'interruttore cambiano righe e valori, con i dati dei profili (D-102)", async () => {
    const casi = [
      { q: "", tipo: "partito", ramo: "parlamento", solo: true },
      { q: "?voti=tutte", tipo: "partito", ramo: "parlamento", solo: false },
      { q: "?ramo=camera&soggetti=gruppi", tipo: "gruppo", ramo: "camera", solo: true },
      { q: "?ramo=senato&soggetti=gruppi&voti=tutte", tipo: "gruppo", ramo: "senato", solo: false },
    ];
    const visti: string[] = [];
    for (const c of casi) {
      const page = await apri(c.q);
      const r = await righe(page);
      const attesi = profili(c.tipo, c.ramo, c.solo);
      expect(new Set(r.map((x) => x.id)), c.q).toEqual(new Set(attesi.map((p: { soggetto_id: string }) => p.soggetto_id)));
      for (const x of r) expect(x.n, `${c.q} ${x.id}`).toBe(attesi.find((p: { soggetto_id: string }) => p.soggetto_id === x.id).n_votazioni);
      if (!c.solo) expect(await page.locator("[data-contesto-voti]").count()).toBe(1);
      else expect(await page.locator("[data-contesto-voti]").count()).toBe(0);
      visti.push(JSON.stringify(r));
      await page.close();
    }
    expect(new Set(visti).size).toBe(casi.length);
    // parametri tolti da D-102: non cambiano più la vista
    const page = await apri("?coalizioni=governo&ordine=favorevole");
    expect(JSON.stringify(await righe(page))).toBe(visti[0]);
    expect(await page.locator("[data-ordine]").count()).toBe(0);
    await page.close();
  });

  it("il clic sui controlli cambia la vista (Gruppi con un ramo, poi Tutte le votazioni); solo due controlli", async () => {
    const page = await apri("?ramo=camera");
    const sezione = page.locator("section:has(#posizioni)");
    expect(await sezione.getByRole("button", { name: /Coalizioni|Maggioranza|Per nome|favorevole/ }).count()).toBe(0);
    const prima = JSON.stringify(await righe(page));
    await sezione.getByRole("button", { name: "Gruppi", exact: true }).click();
    await page.waitForURL(/soggetti=gruppi/);
    const gruppi = JSON.stringify(await righe(page));
    expect(gruppi).not.toBe(prima);
    await sezione.getByRole("button", { name: "Tutte le votazioni" }).click();
    await page.waitForURL(/voti=tutte/);
    expect(JSON.stringify(await righe(page))).not.toBe(gruppi);
    await page.close();
  });

  it("ordine per nome breve; il nome di un gruppo porta alla sua pagina filtrata sul tema, quello di un partito alla pagina del partito (U4, D-102)", async () => {
    let page = await apri("");
    let r = (await righe(page)).map((x) => x.id);
    expect(r).toEqual([...r].sort((a, b) => breve("partiti", a).localeCompare(breve("partiti", b), "it") || nomeCompleto("partiti", a).localeCompare(nomeCompleto("partiti", b), "it")));
    expect(await page.locator(".posizioni-elenco .posizione-nome a").evaluateAll((els) => els.map((e) => e.getAttribute("href")))).toEqual(r.map((i) => `/partiti/${i}/`));
    // D-156: nessuna sigla di partito nei nomi della sezione
    // il nome senza la riga del periodo (D-165), che sta in uno span a parte
    const visPartiti = await page.locator(".posizioni-elenco .posizione-nome").evaluateAll((els) => els.map((e) => e.querySelector("[aria-hidden]")?.textContent ?? (e.querySelector("a") ?? e).textContent));
    // D-165: periodo del partito solo nella forma fissa, mai «costituito» o «cessato»
    for (const t of await page.locator(".posizioni-elenco [data-periodo]").allTextContents()) expect(t).toMatch(/^In Parlamento (dal \d{2}\/\d{2}\/\d{4}( al \d{2}\/\d{2}\/\d{4})?|fino al \d{2}\/\d{2}\/\d{4})$/);
    expect(visPartiti).toEqual(r.map((i) => breve("partiti", i)));
    for (const i of r) { const s = json(`partiti/${i}.json`).sigla; if (s && s !== json(`partiti/${i}.json`).nome) expect(visPartiti, i).not.toContain(s); }
    await page.close();
    page = await apri("?ramo=camera&soggetti=gruppi");
    r = (await righe(page)).map((x) => x.id);
    expect(r).toEqual([...r].sort((a, b) => breve("gruppi", a).localeCompare(breve("gruppi", b), "it")));
    const nomi = await page.locator(".posizioni-elenco .posizione-nome").evaluateAll((els) => els.map((e) => ({ vis: e.querySelector("[aria-hidden]")?.textContent ?? e.textContent, href: e.querySelector("a")?.getAttribute("href") })));
    expect(nomi.map((x) => x.vis)).toEqual(r.map((i) => breve("gruppi", i)));
    expect(nomi.map((x) => x.href)).toEqual(r.map((i) => `/gruppi/${i}/?tema=${tema.tema.id}#votazioni`));
    await page.close();
  });

  it("barre complete: le sei categorie nella legenda e nella tabella alternativa", async () => {
    const page = await apri("?soggetti=partiti&voti=tutte");
    const legenda = await page.locator(".posizione-legenda").first().locator("li").allInnerTexts();
    expect(legenda).toHaveLength(6);
    const categorie = await page.locator(".posizioni-elenco [data-categoria]").evaluateAll((els) => [...new Set(els.map((e) => e.getAttribute("data-categoria")))]);
    expect(categorie.length).toBeGreaterThanOrEqual(4);
    await page.close();
  });

  it("votazioni principali: raggruppate per provvedimento, dalla più recente, nel formato unico con Fonte ↗, esito scritto e senza collegamenti a pagine che non esistono", async () => {
    const page = await apri("?ramo=camera");
    const date = await page.locator(".prov").evaluateAll((els) => els.map((e) => [...e.querySelectorAll("[data-votazione] .riga-vot-meta .cifre")].map((x) => x.textContent!.split("/").reverse().join("-")).sort().at(-1)!));
    expect(date).toEqual([...date].sort().reverse());
    const n = await page.locator(".prov [data-votazione]").count();
    expect(n).toBe(tema.n_votazioni_principali_tema.camera);
    expect(await page.locator(".prov a", { hasText: "Fonte ↗" }).count()).toBe(n);
    // ogni votazione principale ha la sua pagina (U3): un collegamento per riga
    expect(await page.locator('.prov a.riga-vot-link[href^="/votazioni/"]').count()).toBe(n);
    expect(await page.locator(".prov .riga-vot-esito").allInnerTexts()).toEqual(expect.arrayContaining([expect.stringMatching(/^(Approvata|Respinta)$/)]));
    expect(await page.locator(".striscia").count()).toBe(0);
    await page.close();
  });

  it("ogni «Come lo calcoliamo» della pagina punta a un'ancora che esiste, in circa 100 parole", async () => {
    const metodologia = html("cos-e-pic/index.html");
    const page = await apri("");
    const BOTTONE = /^(Come lo calcoliamo|Come leggerlo)$/;
    const n = await page.getByRole("button", { name: BOTTONE }).count();
    expect(n).toBe(3);
    for (let i = 0; i < n; i++) {
      await page.getByRole("button", { name: BOTTONE }).nth(i).click();
      const dlg = page.getByRole("dialog");
      await dlg.waitFor();
      for (const href of await dlg.locator("a[data-metodologia]").evaluateAll((els) => els.map((e) => e.getAttribute("href")!))) {
        expect(metodologia, href).toMatch(new RegExp(`id="${href.split("#")[1]}"`));
      }
      // «Cosa vedi» e «Come leggerlo»: al massimo circa 100 parole (D-87 a)
      const corpo = (await dlg.locator(".dialog-corpo").innerText()).replace(/In breve|Come si calcola/g, "");
      expect(corpo.split(/\s+/).filter(Boolean).length).toBeLessThanOrEqual(105);
      expect(await dlg.innerText()).not.toMatch(/Cosa non è incluso/);
      await page.keyboard.press("Escape");
      await dlg.waitFor({ state: "detached" });
    }
    await page.close();
  });

  it("controllo di ramo locale nell'intestazione (D-96, D12): ?ramo=senato cambia i numeri; «Gruppi» solo con un ramo", async () => {
    let page = await apri("");
    expect(await page.locator("[data-controllo-ramo='tema'] [role=group]").count()).toBe(1);
    expect(await page.getByRole("button", { name: "Gruppi", exact: true }).count()).toBe(0);
    await page.locator("[data-controllo-ramo='tema']").getByRole("button", { name: "Senato" }).click();
    await page.waitForURL(/ramo=senato/);
    await page.close();
    page = await apri("?ramo=senato");
    expect(await page.locator(".prov [data-votazione]").count()).toBe(tema.n_votazioni_principali_tema.senato ?? 0);
    await page.close();
  });

  it("390 px: nessuno scorrimento orizzontale della pagina", async () => {
    const page = await apri("?soggetti=partiti", 390);
    const largo = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
    expect(largo).toBeLessThanOrEqual(0);
    await page.close();
  });
});
