// U5 aggiornato al doc 18 (approvato dalla redazione il 18/11/2026): Cos'è PIC al posto di Metodologia e Chi siamo, niente /dati
// (G3), segnalazioni via email (G5), piè di pagina a tre colonne (C2), domande frequenti tolte (J4), testi provvisori (D-113),
// controllo di produzione sui segnaposto, collegamento GitHub (D-123), foto (testo unico), «Maggioranza e opposizioni» assente.
import { describe, expect, it } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import { spawnSync } from "node:child_process";
import { existsSync, mkdirSync, mkdtempSync, readdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import os from "node:os";
import path from "node:path";
import { OUT, WEB } from "./helpers";
import { InPreparazione, SEGNAPOSTO, TestoProvvisorio } from "../src/components/TestoProvvisorio";
import { colonnePiede, PAGINE_ATTIVE } from "../src/lib/rotte";
import { PROGETTO, REPOSITORY_PUBBLICO, REPOSITORY_URL, TITOLARE } from "../src/lib/site";
import { regolaTestoBreve } from "../src/lib/testoBreve";
import { FOTO_PARLAMENTARI } from "../src/content/foto";
import { ANCORE } from "../src/lib/metodologia";
// @ts-expect-error modulo .mjs senza tipi
import { problemiProduzione } from "../scripts/controlla-produzione.mjs";

const RADICE = path.resolve(WEB, "..");
const html = (p: string) => readFileSync(path.join(OUT, p, "index.html"), "utf8");
const costruito = existsSync(path.join(OUT, "cos-e-pic", "index.html"));
const ISTITUZIONALI = ["segnala", "note-legali", "privacy", "termini-d-uso"];
const PAGINE_U5 = ["cos-e-pic", ...ISTITUZIONALI];

function* file(dir: string): Generator<string> {
  for (const e of readdirSync(dir, { withFileTypes: true })) {
    const p = path.join(dir, e.name);
    if (e.isDirectory()) yield* file(p);
    else yield p;
  }
}

describe("componenti dei testi provvisori", () => {
  it("«Testo provvisorio» è un solo componente, con la nota facoltativa", () => {
    const h = renderToStaticMarkup(<TestoProvvisorio nota="in revisione" />);
    expect(h.replace(/<[^>]+>/g, "")).toBe("Testo provvisorioin revisione");
    expect(h).toContain("data-testo-provvisorio");
    // nessun'altra etichetta scritta a mano nei sorgenti
    const sorgenti = [...file(path.join(WEB, "src"))].filter((f) => /\.(tsx?|ts)$/.test(f) && !f.endsWith("TestoProvvisorio.tsx"));
    for (const f of sorgenti) expect(readFileSync(f, "utf8"), f).not.toMatch(/>\s*Testo provvisorio\s*</);
  });
  it("«In preparazione» mostra il segnaposto [DA SCRIVERE]", () => {
    const h = renderToStaticMarkup(<InPreparazione cosa="titolare del sito" />);
    expect(h.replace(/<[^>]+>/g, "")).toBe(`${SEGNAPOSTO} In preparazione: titolare del sito.`);
  });
});

describe("piè di pagina e repository (D-92 (f), decisione della redazione del 10/11/2026)", () => {
  it("con il flag falso «Codice su GitHub» non c'è; con il flag vero c'è e punta a REPOSITORY_URL", () => {
    expect(REPOSITORY_PUBBLICO).toBe(false);
    const voci = (v: boolean) => colonnePiede(v, REPOSITORY_URL).flatMap((c) => c.voci);
    expect(voci(false).some((v) => v.etichetta === "Codice su GitHub")).toBe(false);
    const g = voci(true).find((v) => v.etichetta === "Codice su GitHub");
    expect(g?.href).toBe(REPOSITORY_URL);
    expect(g?.esterna).toBe(true);
  });
  it("pagine attive e piè di pagina del doc 18 (C2): Progetto, Contatti, Note legali; nessuna colonna Dati", () => {
    for (const k of ["segnala", "notelegali", "privacy", "terminiUso"] as const) expect(PAGINE_ATTIVE[k], k).toBe(true);
    expect(PAGINE_ATTIVE.reportTema).toBe(false);
    const c = colonnePiede(false, REPOSITORY_URL);
    expect(c.map((x) => x.titolo)).toEqual(["Progetto", "Contatti", "Legale"]);
    expect(c.flatMap((x) => x.voci.map((v) => v.href))).toEqual(["/cos-e-pic/", "/cos-e-pic/#chi-siamo", "/cos-e-pic/#metodologia", "/cos-e-pic/#fonti", "/segnala/", `mailto:${PROGETTO.email}`, "/note-legali/", "/privacy/", "/termini-d-uso/", "/note-legali/#licenze"]);
  });
  it("redirect permanenti di /metodologia/, /chi-siamo/ e /dati/ verso Cos'è PIC (G1)", () => {
    const v = JSON.parse(readFileSync(path.join(WEB, "vercel.json"), "utf8"));
    const r = Object.fromEntries((v.redirects ?? []).map((x: { source: string; destination: string; permanent: boolean }) => [x.source, x]));
    expect(r["/metodologia/"]).toMatchObject({ destination: "/cos-e-pic/", permanent: true });
    expect(r["/chi-siamo/"]).toMatchObject({ destination: "/cos-e-pic/#chi-siamo", permanent: true });
    expect(r["/dati/"]).toMatchObject({ destination: "/cos-e-pic/#fonti", permanent: true });
  });
});

describe("controllo di produzione (PIC_PRODUZIONE=1)", () => {
  function cartella(pagine: Record<string, string>) {
    const dir = mkdtempSync(path.join(os.tmpdir(), "prod-"));
    for (const [p, h] of Object.entries(pagine)) {
      mkdirSync(path.join(dir, p), { recursive: true });
      writeFileSync(path.join(dir, p, "index.html"), h);
    }
    return dir;
  }
  const esegui = (dir: string, prod: boolean) => spawnSync("node", ["scripts/controlla-produzione.mjs", dir], {
    cwd: WEB, encoding: "utf8", env: { ...process.env, PIC_PRODUZIONE: prod ? "1" : "" },
  });
  it("fallisce con un segnaposto; passa senza", () => {
    const sporca = cartella({ "privacy": `<p>${SEGNAPOSTO} In preparazione</p>`, segnala: "<p>ok</p>" });
    // pagine non indicizzate (noindex) e robots.txt con la sitemap: il controllo SEO (S5-03) non ha nulla da segnalare
    const pulita = cartella({ "privacy": '<meta name="robots" content="noindex"/><p>ok</p>', segnala: '<meta name="robots" content="noindex"/><p>ok</p>' });
    writeFileSync(path.join(pulita, "robots.txt"), "User-Agent: *\nAllow: /\n\nSitemap: https://www.parlamentoinchiaro.it/sitemap.xml\n");
    writeFileSync(path.join(pulita, "sitemap.xml"), "<urlset></urlset>");
    try {
      expect(problemiProduzione(sporca).map((e: { pagina: string }) => e.pagina).sort()).toEqual(["/privacy/"]);
      expect(problemiProduzione(pulita)).toEqual([]);
      const r = esegui(sporca, true);
      expect(r.status).toBe(1);
      expect(r.stderr).toContain("/privacy/");
      expect(esegui(sporca, false).status).toBe(0);
      expect(esegui(pulita, true).status).toBe(0);
    } finally {
      rmSync(sporca, { recursive: true, force: true });
      rmSync(pulita, { recursive: true, force: true });
    }
  });
});

describe("Cos'è PIC: testo breve", () => {
  it("l'elenco delle formule coincide con etl/config.py", () => {
    const r = spawnSync("uv", ["run", "python", "-c",
      "import json,sys;sys.path.insert(0,'etl');import config as m;print(json.dumps({'intere':[f['descrizione'] for f in m.TESTO_BREVE_FORMULE_INTERE],'inizio':[f['descrizione'] for f in m.TESTO_BREVE_FORMULE],'min':m.TESTO_BREVE_MIN_PAROLE}))"],
    { cwd: RADICE, encoding: "utf8" });
    expect(r.status, r.stderr).toBe(0);
    const py = JSON.parse(r.stdout);
    const ts = regolaTestoBreve();
    expect(ts.intere.map((f) => f.descrizione)).toEqual(py.intere);
    expect(ts.inizio.map((f) => f.descrizione)).toEqual(py.inizio);
    expect(ts.minParole).toBe(py.min);
  });
});

describe("foto dei parlamentari: un solo testo", () => {
  it("il testo è scritto solo in content/foto.ts", () => {
    const con = [...file(path.join(WEB, "src"))].filter((f) => /\.(tsx?|ts)$/.test(f) && readFileSync(f, "utf8").includes(FOTO_PARLAMENTARI.testo));
    expect(con.map((f) => path.relative(WEB, f))).toEqual([path.join("src", "content", "foto.ts")]);
    for (const p of [/finché le condizioni d’uso/, /licenz/i]) expect(FOTO_PARLAMENTARI.testo).not.toMatch(p);
  });
});

describe.skipIf(!costruito)("pagine U5 nella build", () => {
  const visibile = (h: string) => h.replace(/<script[\s\S]*?<\/script>/g, "");
  it("pagine istituzionali senza l'etichetta «Testo provvisorio» (testi del doc 18 approvati, A3 21/11); sezioni numerate; nessun segnaposto di prototipo", () => {
    for (const p of PAGINE_U5) expect(visibile(html(p)), p).not.toContain("data-testo-provvisorio");
    for (const p of ISTITUZIONALI) expect(visibile(html(p)), p).toMatch(/class="sezione-num"[^>]*>01</);
    for (const p of PAGINE_U5) expect(visibile(html(p)), p).not.toContain("Pagina segnaposto");
  });
  it("404 (A3): «Pagina non trovata», una frase, bottone verso la home, testata e piè di pagina", () => {
    const h = visibile(readFileSync(path.join(OUT, "404.html"), "utf8"));
    expect(h).toContain("data-pagina-404");
    expect(h).toMatch(/<h1[^>]*class="display[^"]*"[^>]*>Pagina non trovata<\/h1>/);
    expect(h).toMatch(/<a[^>]*class="btn-v3"[^>]*data-variante="primario"[^>]*href="\/"[^>]*>Torna alla home<\/a>|<a[^>]*href="\/"[^>]*class="btn-v3"[^>]*>Torna alla home<\/a>/);
    expect(h).toContain('id="contenuto"');
  });
  it("/segnala: bottone email con oggetto compilato, nessun modulo di terze parti", () => {
    const h = visibile(html("segnala"));
    expect(h).toContain(`mailto:${PROGETTO.email}?subject=Segnalazione%20errore`);
    expect(h).not.toContain("<iframe");
    expect(h).toContain("10 giorni lavorativi");
  });
  it("/note-legali ha #licenze (e #licenza), indipendenza, titolare e il testo delle foto; Cos'è PIC ha lo stesso testo", () => {
    const n = visibile(html("note-legali"));
    for (const id of ["licenze", "licenza", "titolare", "attribuzione", "affiliazione", "rettifica", "marchio", "foto"]) expect(n, id).toContain(`id="${id}"`);
    expect(n).toContain(TITOLARE.linkedin);
    for (const p of ["note-legali", "cos-e-pic"]) expect(visibile(html(p)), p).toContain(FOTO_PARLAMENTARI.testo);
  });
  it("Cos'è PIC ha tutte le ancore; home senza domande frequenti; nessuna pagina /metodologia, /chi-siamo, /dati", () => {
    const m = visibile(html("cos-e-pic"));
    for (const a of Object.values(ANCORE)) expect(m, a).toContain(`id="${a}"`);
    const home = visibile(readFileSync(path.join(OUT, "index.html"), "utf8"));
    expect(home).not.toContain('id="domande-frequenti"');
    for (const p of ["metodologia", "chi-siamo", "dati"]) expect(existsSync(path.join(OUT, p, "index.html")), p).toBe(false);
  });
  it("collegamenti interni delle pagine U5 verso pagine e ancore che esistono (B7)", () => {
    for (const p of PAGINE_U5) {
      const h = visibile(html(p));
      for (const [, href] of h.matchAll(/href="(\/[^"]*)"/g)) {
        const [percorso, ancora] = href.split("#");
        if (percorso.startsWith("/_next/") || /\.(css|js|ico|png|svg|woff2?)$/.test(percorso)) continue;
        const f = path.join(OUT, percorso.split("?")[0], "index.html");
        expect(existsSync(f), `${p} → ${href}`).toBe(true);
        if (ancora) expect(readFileSync(f, "utf8"), `${p} → ${href}`).toContain(`id="${ancora}"`);
      }
    }
  });
  it("nessuna «Maggioranza e opposizioni»; il nome della redazione solo come titolare, con il link a LinkedIn", () => {
    for (const p of [...PAGINE_U5, ""]) {
      const h = p ? html(p) : readFileSync(path.join(OUT, "index.html"), "utf8");
      expect(h, p).not.toMatch(/maggioranza e opposizion|maggioranza-opposizion/i);
      expect(h.split(TITOLARE.nome).join(""), p).not.toMatch(new RegExp(TITOLARE.nome.split(" ")[0]));
    }
  });
});
