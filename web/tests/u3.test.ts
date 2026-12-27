// U3: elenco /votazioni e pagina della votazione (D-92 (d), D-107, D-108, D-109). Test sulla build (web/out) e sull'export.
import { afterAll, beforeAll, describe, expect, it } from "vitest";
import { createServer, type Server } from "node:http";
import { existsSync, readFileSync, readdirSync, statSync } from "node:fs";
import path from "node:path";
import type { Browser } from "playwright";
import { DATI, OUT } from "./helpers";
import { decodificaVoti, votoDiverso } from "../src/components/votazioni/VotoInterattivo";
import { CODICE_ESPRESSIONE, leggiDatiVotazione, leggiPrincipali, nomeGruppoAllaData, RIGHE_PER_PAGINA } from "../src/lib/votazioni";

const json = (f: string) => JSON.parse(readFileSync(path.join(DATI, f), "utf8"));
const costruito = existsSync(path.join(OUT, "votazioni", "index.html"));
const html = (p: string) => readFileSync(path.join(OUT, p), "utf8");
const principale = (h: string) => h.slice(h.indexOf("<main"), h.indexOf("</main>")).replaceAll("<!-- -->", "");
const principali = leggiPrincipali();
const file = (id: string) => json(`votazioni/${id}.json`);

describe("U3: dati della pagina della votazione", () => {
  it("793 votazioni principali dall'indice, dalla più recente", () => {
    expect(principali).toHaveLength(json("meta.json").conteggi.find((c: { ramo: string }) => c.ramo === "parlamento").n_votazioni_principali);
    const date = principali.map((v) => v.data);
    expect(date).toEqual([...date].sort().reverse());
  });

  it("codifica compatta dei voti: stessi voti, gruppi e persone del file (campione di 40 votazioni)", () => {
    const persone: string[] = json("parlamentari/index.json").parlamentari.map((p: { id: string }) => p.id);
    for (const v of principali.filter((_, i) => i % 20 === 0)) {
      const d = leggiDatiVotazione(v.id);
      const f = file(v.id);
      if (!f.voti) { expect(d.voti).toBeNull(); continue; }
      const dec = decodificaVoti(d.voti!);
      expect(dec).toHaveLength(f.voti.length);
      f.voti.forEach((x: { persona_id: string; espressione: keyof typeof CODICE_ESPRESSIONE; gruppo_id: string | null; presidente_turno: boolean }, i: number) => {
        expect(persone[dec[i].p]).toBe(x.persona_id);
        expect(dec[i].e).toBe(CODICE_ESPRESSIONE[x.espressione]);
        expect(dec[i].g === -1 ? null : d.gruppi[dec[i].g].id).toBe(x.gruppo_id);
        expect(dec[i].pt).toBe(!!x.presidente_turno);
      });
    }
  });

  it("voto diverso dal gruppo: solo voti e posizioni favorevoli, contrari o astenuti (doc 04, allineamento)", () => {
    expect(votoDiverso("c", "favorevole")).toBe(true);
    expect(votoDiverso("a", "contrario")).toBe(true);
    expect(votoDiverso("f", "favorevole")).toBe(false);
    for (const e of ["n", "s", "m", "p"]) expect(votoDiverso(e, "favorevole")).toBe(false);
    for (const p of ["diviso", "assente", "non_votante", null]) expect(votoDiverso("c", p)).toBe(false);
  });

  it("nome del gruppo alla data (D-104) con il nome breve approvato (D-106)", () => {
    expect(nomeGruppoAllaData("camera_gr4135", "2022-12-28")).toMatchObject({ breve: "Azione – Italia Viva", nome: "AZIONE - ITALIA VIVA - RENEW EUROPE" });
    const oggi = nomeGruppoAllaData("camera_gr4135", "2026-10-14");
    expect(oggi.breveOggi).toBeNull();
    expect(oggi.nome).toBe(json("gruppi/camera_gr4135.json").nome);
  });
});

describe.skipIf(!costruito)("U3: build", () => {
  const nomiPubblici = JSON.parse(readFileSync(path.join(OUT, "dati", "parlamentari", "nomi.json"), "utf8"));

  it("una pagina per votazione principale e nessuna per le altre; 40 pagine dell'elenco", () => {
    const cartelle = readdirSync(path.join(OUT, "votazioni")).filter((f) => f !== "pagina" && statSync(path.join(OUT, "votazioni", f)).isDirectory());
    expect(cartelle.sort()).toEqual(principali.map((v) => v.id).sort());
    const pagine = Math.ceil(principali.length / RIGHE_PER_PAGINA);
    expect(readdirSync(path.join(OUT, "votazioni", "pagina")).sort((a, b) => +a - +b)).toEqual(Array.from({ length: pagine - 1 }, (_, i) => String(i + 2)));
  });

  it("elenco statico: 20 righe per pagina, tutte le principali una volta, dalla più recente, con collegamento e Fonte ↗", () => {
    const pagine = Math.ceil(principali.length / RIGHE_PER_PAGINA);
    const visti: string[] = [];
    for (let n = 1; n <= pagine; n++) {
      const h = principale(html(n === 1 ? "votazioni/index.html" : `votazioni/pagina/${n}/index.html`));
      const ids = [...h.matchAll(/<article class="riga-vot[^"]*" data-votazione="([^"]+)"/g)].map((m) => m[1]);
      expect(ids.length).toBe(n < pagine ? RIGHE_PER_PAGINA : principali.length - RIGHE_PER_PAGINA * (pagine - 1));
      for (const i of ids) expect(h).toContain(`href="/votazioni/${i}/"`);
      expect((h.match(/>Fonte ↗/g) ?? []).length).toBe(ids.length);
      if (n > 1) expect(h).toContain(`rel="prev"`);
      if (n < pagine) expect(h).toContain(`href="/votazioni/pagina/${n + 1}/" rel="next"`);
      visti.push(...ids);
    }
    expect(visti).toEqual(principali.map((v) => v.id));
  });

  it("intestazione e numeri uguali al file per tutte le 793 pagine; emiciclo con un punto per voto, solo colori di voto", () => {
    for (const v of principali) {
      const f = file(v.id);
      const x = f.votazione;
      const h = principale(html(`votazioni/${v.id}/index.html`));
      const totali = h.slice(h.indexOf('data-totali="true"'));
      const valori = [...totali.matchAll(/data-valore-finale="(\d+)"/g)].slice(0, 5).map((m) => Number(m[1]));
      expect(valori, v.id).toEqual([x.favorevoli, x.contrari, x.astenuti, x.presenti, x.votanti].filter((n) => n !== null));
      // dove l'export lo garantisce: Camera votanti = favorevoli + contrari; Senato votanti = favorevoli + contrari + astenuti
      expect(x.favorevoli + x.contrari + (x.ramo === "senato" ? x.astenuti : 0), v.id).toBe(x.votanti);
      expect(h).toContain(`class="riga-vot-esito" data-esito="${x.esito}">${x.esito === "approvata" ? "Approvata" : "Respinta"}<`);
      expect(h.includes('data-fiducia="true"'), v.id).toBe(x.tipo === "fiducia");
      expect(h).toContain(`href="${x.fonte_uri.replaceAll("&", "&amp;")}"`);
      if (f.voti) {
        expect(h).toContain(`data-punti="${f.voti.length}"`);
        const fig = h.slice(h.indexOf("data-emiciclo-voto"), h.indexOf("</figure>", h.indexOf("data-emiciclo-voto")));
        const punti = fig.slice(fig.indexOf('class="voti-punti"'), fig.indexOf("</g>"));
        expect((punti.match(/<circle /g) ?? []).length, v.id).toBe(f.voti.length);
        expect(punti).not.toMatch(/style=|--party-|fill=/);
        expect(fig).not.toContain("--party-");
        // barre per gruppo nella vista iniziale, con i conteggi del file
        for (const g of f.posizioni_gruppi) expect(h, `${v.id} ${g.soggetto_id}`).toContain(`data-gruppo="${g.soggetto_id}"`);
      } else {
        expect(h).not.toContain("data-emiciclo-voto");
        expect(h).toContain(f.testo_voto_segreto);
      }
    }
  });

  it("casi speciali: voto segreto, Openpolis con nota e resoconto (D-27, D-44), nome del gruppo alla data", () => {
    const segrete = principali.filter((v) => file(v.id).votazione.voto_segreto);
    for (const v of segrete) expect(principale(html(`votazioni/${v.id}/index.html`))).toContain('data-voto-segreto="true"');
    const op = json("meta.json").votazioni_openpolis as { votazione_id: string; ramo: string }[];
    // coerenza (D-133): le votazioni Openpolis di meta.json sono le principali con fonte «openpolis» nei loro file
    expect(op.length).toBeGreaterThan(0);
    expect(op.map((o) => o.votazione_id).sort()).toEqual(principali.filter((v) => file(v.id).votazione.fonte === "openpolis").map((v) => v.id).sort());
    for (const o of op) {
      const h = principale(html(`votazioni/${o.votazione_id}/index.html`));
      expect(h).toContain(`Fonte: Openpolis, dato assente nei dati ufficiali ${o.ramo === "camera" ? "della Camera" : "del Senato"}.`);
      expect(h).toContain('data-nota-anomalia="true"');
    }
    // resoconto stenografico come fonte della pagina (D-44): per ogni votazione Openpolis, non per un id scritto qui
    // (la fiducia su C.705 dal 29/11/2026 ha i dati ufficiali della Camera, id camera_2022_0029_150)
    for (const o of op) {
      const h = principale(html(`votazioni/${o.votazione_id}/index.html`));
      expect(h, o.votazione_id).toContain(`href="${file(o.votazione_id).votazione.fonte_uri.replaceAll("&", "&amp;")}"`);
    }
    // nome del gruppo alla data: la fiducia del 28/12/2022 su C.705, da fonte ufficiale o da Openpolis
    const c705 = principali.filter((v) => ["camera_2022_0029_150", "camera_2022_0029_fiducia_c705"].includes(v.id));
    expect(c705.length).toBe(1);
    expect(principale(html(`votazioni/${c705[0].id}/index.html`))).toContain(">Azione – Italia Viva<");
  });

  it("nomi dei parlamentari serviti in /dati nello stesso ordine dell'export (indice della codifica dei voti)", () => {
    expect(nomiPubblici.ids).toEqual(json("parlamentari/index.json").parlamentari.map((p: { id: string }) => p.id));
    expect(existsSync(path.join(OUT, "dati", "votazioni", "elenco.json"))).toBe(true);
  });

  it("nessun collegamento interno verso pagine che non esistono (B7) nelle pagine delle votazioni", () => {
    const rotte = ["votazioni/index.html", "votazioni/pagina/2/index.html", ...principali.map((v) => `votazioni/${v.id}/index.html`)];
    const mancanti = new Set<string>();
    for (const r of rotte) {
      for (const m of principale(html(r)).matchAll(/href="(\/[^"#?]*)/g)) {
        const p = m[1];
        const f = path.join(OUT, p, p.endsWith("/") ? "index.html" : "");
        if (!existsSync(f)) mancanti.add(`${r} → ${p}`);
      }
    }
    expect([...mancanti]).toEqual([]);
  });

  it("nessuna parola valutativa nei testi nuovi", () => {
    const testi = ["src/components/votazioni/VotoInterattivo.tsx", "src/components/votazioni/ElencoVotazioni.tsx", "src/components/votazioni/PaginaElenco.tsx", "src/app/votazioni/[id]/page.tsx"]
      .map((f) => readFileSync(path.join(__dirname, "..", f), "utf8")).join("\n").toLowerCase();
    for (const p of ["ribelle", "traditor", "incoerent", "vergogn", "clamoros", "scandal"]) expect(testi).not.toContain(p);
  });
});

const TIPI: Record<string, string> = { ".html": "text/html", ".js": "text/javascript", ".css": "text/css", ".json": "application/json", ".txt": "text/plain", ".woff2": "font/woff2", ".svg": "image/svg+xml" };
let server: Server, browser: Browser, base: string;

describe.skipIf(!costruito)("U3: interazioni (Playwright)", () => {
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

  it("?gruppo= apre l'elenco del gruppo nella stessa pagina, con i nomi e i voti del file; ricaricando resta aperto", async () => {
    const v = principali.find((x) => x.ramo === "camera" && file(x.id).voti)!;
    const f = file(v.id);
    const g = f.posizioni_gruppi.sort((a: { n_membri: number }, b: { n_membri: number }) => b.n_membri - a.n_membri)[0].soggetto_id;
    const attesi = f.voti.filter((x: { gruppo_id: string }) => x.gruppo_id === g).length;
    const page = await browser.newPage({ viewport: { width: 1280, height: 900 } });
    await page.goto(`${base}/votazioni/${v.id}/?gruppo=${g}`);
    await page.waitForSelector(`[data-elenco-gruppo="${g}"] .elenco-voti li`);
    expect(await page.locator(`[data-elenco-gruppo="${g}"] .elenco-voti li`).count()).toBe(attesi);
    expect(await page.locator('.voti-punti circle[data-gruppo-scelto="true"]').count()).toBe(attesi);
    // filtro per voto nell'URL
    await page.locator(`[data-elenco-gruppo="${g}"] button.pillola`).nth(1).click();
    await page.waitForFunction(() => location.search.includes("voto="));
    await page.reload();
    await page.waitForSelector(`[data-elenco-gruppo="${g}"] .elenco-voti li`);
    expect(page.url()).toContain(`gruppo=${g}`);
    // un nuovo clic sul bottone del gruppo selezionato chiude il dettaglio (D-114)
    await page.locator(`[data-bottone-gruppo="${g}"]`).click();
    await page.waitForFunction(() => !location.search.includes("gruppo="));
    expect(await page.locator("[data-elenco-gruppo]").count()).toBe(0);
    // vista Partiti tolta (D-114): nessun controllo, un vecchio indirizzo mostra i gruppi
    expect(await page.getByRole("button", { name: "Partiti" }).count()).toBe(0);
    await page.goto(`${base}/votazioni/${v.id}/?soggetti=partiti`);
    await page.waitForSelector('[data-soggetti="gruppi"]');
    expect(await page.locator('[data-soggetti="partiti"]').count()).toBe(0);
    await page.close();
  });

  it("/votazioni: «Tutte» con il filtro Tipo «Immunità parlamentari» mostra le 46 votazioni, senza collegamento alle pagine", async () => {
    const page = await browser.newPage({ viewport: { width: 1280, height: 900 } });
    await page.goto(`${base}/votazioni/?voti=tutte&tipo=immunita`);
    await page.waitForSelector('[data-elenco="filtrato"] article.riga-vot');
    expect(await page.locator('[data-elenco="filtrato"]').getAttribute("data-n")).toBe(String(json("meta.json").conteggi.find((c: { ramo: string }) => c.ramo === "parlamento").n_votazioni_immunita));
    expect(await page.locator('[data-elenco="filtrato"] a.riga-vot-link').count()).toBe(0);
    await page.goto(`${base}/votazioni/?tema=${principali.find((v) => v.tema_id)!.tema_id}`);
    await page.waitForSelector('[data-elenco="filtrato"] article.riga-vot');
    const n = Number(await page.locator('[data-elenco="filtrato"]').getAttribute("data-n"));
    expect(n).toBe(principali.filter((v) => v.tema_id === principali.find((x) => x.tema_id)!.tema_id).length);
    await page.close();
  });
});
