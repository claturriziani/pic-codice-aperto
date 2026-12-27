// U4: profilo minimo, partiti, etichetta dell'esito, nomi brevi storici (D-110), nota su C.5.
// Test sui sorgenti, sui dati dell'export e sulla build (web/out).
import { describe, expect, it } from "vitest";
import { existsSync, readFileSync, readdirSync } from "node:fs";
import { gzipSync } from "node:zlib";
import path from "node:path";
import { renderToStaticMarkup } from "react-dom/server";
import { DATI, OUT, WEB } from "./helpers";
import { NESSUN_ESITO, numero, testoEsito } from "../src/lib/format";
import { PAGINE_ATTIVE, hrefParlamentare, hrefPartito, vociMenuAttive } from "../src/lib/rotte";
import { RigaVotazione, type DatiRigaVotazione } from "../src/components/votazioni/RigaVotazione";

const json = (f: string) => JSON.parse(readFileSync(path.join(DATI, f), "utf8"));
const sorgente = (p: string) => readFileSync(path.join(WEB, "src", p), "utf8");
const costruito = existsSync(path.join(OUT, "parlamentari", "marco-meloni", "index.html"));
const html = (p: string) => readFileSync(path.join(OUT, p), "utf8").replaceAll("<!-- -->", "");
const principale = (h: string) => h.slice(h.indexOf("<main"), h.indexOf("</main>"));
const RADICE = path.resolve(WEB, "..");
/** Coerenza (D-133): numeri attesi letti dall'export, non fissati nel test. */
const esc = (s: string) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
const statistiche = (slug: string) => (json(`parlamentari/${slug}.json`).statistiche as Record<string, number | string | null>[]).find((s) => s.ramo !== "parlamento")! as Record<string, number>;
const persone = new Map<string, { nome: string; cognome: string }>(
  (json("parlamentari/index.json").parlamentari as { id: string; nome: string; cognome: string }[]).map((p) => [p.id, p]),
);
const perCognome = (a: string, b: string) => {
  const x = persone.get(a)!, y = persone.get(b)!;
  return x.cognome.localeCompare(y.cognome, "it", { sensitivity: "base" }) || x.nome.localeCompare(y.nome, "it", { sensitivity: "base" });
};
const profili = readdirSync(path.join(DATI, "parlamentari")).filter((f) => f.endsWith(".json") && f !== "index.json" && !/-senza-tema/.test(f)).map((f) => f.slice(0, -5));

describe("U4: esito senza dato nella fonte (redazione, 09/11/2026)", () => {
  it("«Nessun esito nella fonte» al posto di «Dato non disponibile», ovunque compaia l'esito", () => {
    expect(testoEsito(null)).toBe(NESSUN_ESITO);
    expect(NESSUN_ESITO).toBe("Nessun esito nella fonte");
    expect(testoEsito("approvata")).toBe("Approvata");
    const v: DatiRigaVotazione = { id: "x", ramo: "senato", data: "2023-01-10", titolo: null, oggetto: "Verifica del numero legale", oggettoBreve: "Verifica del numero legale", esito: null, fonteUri: "https://x", openpolis: false, conPagina: false };
    const h = renderToStaticMarkup(<RigaVotazione v={v} />);
    expect(h).toContain(">Nessun esito nella fonte<");
    expect(h).not.toContain("Dato non disponibile");
    expect(renderToStaticMarkup(<RigaVotazione v={v} oggettoPrima />)).toContain(">Nessun esito nella fonte<");
    for (const f of ["components/votazioni/RigaVotazione.tsx", "app/votazioni/[id]/page.tsx"]) expect(sorgente(f)).not.toMatch(/Esito: \$\{DATO_NON_DISPONIBILE\}/);
  });
  it("le votazioni senza esito dell'export sono le verifiche del numero legale del Senato (tutte, come in meta.json)", () => {
    let n = 0;
    for (const b of json("votazioni/archivio/index.json").blocchi as { file: string }[]) {
      for (const v of json(`votazioni/archivio/${path.basename(b.file)}`).votazioni as { esito: string | null; ramo: string; tipo: string }[]) {
        if (v.esito === null) { n++; expect(v.ramo).toBe("senato"); expect(v.tipo).toBe("verifica_numero_legale"); }
      }
    }
    // coerenza con meta.json (D-133): il numero cambia a ogni aggiornamento (112 al 09/11, 117 al 21/11/2026)
    const escluse = json("meta.json").votazioni_escluse as { ramo: string; motivo: string; n_votazioni: number }[];
    expect(n).toBeGreaterThan(0);
    expect(n).toBe(escluse.find((e) => e.ramo === "senato" && e.motivo === "verifica_numero_legale")!.n_votazioni);
  });
  it("doc 04 e Metodologia descrivono l'etichetta", () => {
    expect(readFileSync(path.join(RADICE, "docs", "04_METODOLOGIA.md"), "utf8")).toContain("«Nessun esito nella fonte»");
    expect(sorgente("app/cos-e-pic/page.tsx")).toContain("«Nessun esito nella fonte»");
  });
});

describe("U4: nomi brevi storici (D-110)", () => {
  it("le tre righe sono nel file approvato e la bozza è in archivio", () => {
    const csv = readFileSync(path.join(RADICE, "data", "mappature", "gruppi_nomi_brevi_2022.csv"), "utf8");
    expect(csv.match(/approvata \(redazione, 09\/11\/2026\)/g)).toHaveLength(3);
    expect(csv).toContain("camera_gr4211,camera,ITALIA VIVA-IL CENTRO-RENEW EUROPE,,Italia Viva – Il Centro,");
    expect(existsSync(path.join(RADICE, "data", "mappature", "gruppi_nomi_brevi_storici.bozza.csv"))).toBe(false);
    expect(existsSync(path.join(RADICE, "data", "mappature", "archivio", "gruppi_nomi_brevi_storici.bozza.csv"))).toBe(true);
  });
  it("l'export ha il nome breve per i tre nomi storici", () => {
    const breve = (g: string, nome: string) => (json(`gruppi/${g}.json`).denominazioni_alla_data as { nome: string; nome_breve: string | null }[]).find((d) => d.nome === nome)?.nome_breve;
    expect(breve("camera_gr4211", "ITALIA VIVA-IL CENTRO-RENEW EUROPE")).toBe("Italia Viva – Il Centro");
    expect(breve("senato_gr91", "Italia Viva - Il Centro - Renew Europe")).toBe("Italia Viva – Il Centro");
    expect(breve("camera_gr4152", "NOI MODERATI (NOI CON L'ITALIA, CORAGGIO ITALIA, UDC, ITALIA AL CENTRO)-MAIE")).toBe("Noi Moderati");
  });
  it.skipIf(!costruito)("pagina della votazione: nessun bottone o riga della tabella con la denominazione ufficiale di un nome breve approvato", () => {
    const ufficiali = new Set<string>();
    for (const f of readdirSync(path.join(DATI, "gruppi")).filter((x) => x.endsWith(".json"))) {
      const g = json(`gruppi/${f}`);
      for (const d of g.denominazioni_alla_data as { nome: string; nome_breve: string | null }[]) if (d.nome_breve && d.nome_breve !== d.nome) ufficiali.add(d.nome);
    }
    const visibili = /class="sel-testo legenda-nome" data-testo="([^"]+)"/g;
    for (const id of ["camera_2024_0229_029", "senato_2024_0206_001"]) {
      const h = html(`votazioni/${id}/index.html`);
      const nomi = [...h.matchAll(visibili)].map((m) => m[1]);
      expect(nomi.length, id).toBeGreaterThan(0);
      expect(nomi.filter((n) => ufficiali.has(n)), id).toEqual([]);
    }
  });
});

describe("U4: nota sulla legge 175/2022 (atto C.5) nella vista Camera", () => {
  it("la finestra «Come calcoliamo questi numeri» la scrive solo per la Camera e resta sotto le 200 parole", () => {
    const s = sorgente("components/home/SezioniHome.tsx");
    expect(s).toMatch(/ramo === "camera" && <li data-nota-c5="true">La legge 175\/2022 \(atto C\.5\) è solo nei dati del Senato\.<\/li>/);
    const blocco = s.slice(s.indexOf('titolo="Come calcoliamo questi numeri"'), s.indexOf("<SourceNote", s.indexOf('titolo="Come calcoliamo questi numeri"')));
    const testo = blocco.replace(/\{\/\*.*?\*\/\}/gs, "").replace(/<[^>]+>/g, " ").replace(/\{[^}]*\}/g, " x ").replace(/[^\p{L}\p{N}’']+/gu, " ").trim();
    expect(testo.split(/\s+/).length).toBeLessThan(200);
    // coerenza (D-133): senza C.5 la Camera conta meno leggi del Senato
    expect(json("rami/camera.json").kpi.n_leggi).toBeGreaterThan(0);
    expect(json("rami/camera.json").kpi.n_leggi).toBeLessThan(json("rami/senato.json").kpi.n_leggi);
    expect(readFileSync(path.join(RADICE, "docs", "04_METODOLOGIA.md"), "utf8")).toContain("La legge 175/2022 (atto C.5) non è nei dati della Camera");
  });
});

describe("U4: ordine dei membri (D-94) e seggi", () => {
  const gruppi = readdirSync(path.join(DATI, "gruppi")).filter((f) => f.endsWith(".json")).map((f) => json(`gruppi/${f}`));
  it("19 gruppi: membri_oggi e membri_2022 in ordine alfabetico per cognome e nome", () => {
    expect(gruppi).toHaveLength(19);
    for (const g of gruppi) {
      for (const campo of ["membri_oggi", "membri_2022"] as const) {
        const m = g[campo] as string[];
        expect([...m].sort(perCognome), `${g.id} ${campo}`).toEqual(m);
      }
    }
  });
  it("il numero di membri coincide con i seggi, oggi e nella composizione 2022", () => {
    const c2022 = new Map<string, number>();
    for (const r of json("home.json").composizione_2022) for (const x of r.gruppi) c2022.set(x.gruppo_id, x.seggi);
    for (const g of gruppi) {
      expect(g.membri_oggi.length, g.id).toBe(g.seggi);
      expect(g.membri_2022.length, g.id).toBe(c2022.get(g.id) ?? 0);
    }
  });
});

describe("U4: rotte attive e collegamenti", () => {
  it("profili e partiti attivi; menu senza Maggioranza e opposizioni (D-117)", () => {
    expect(PAGINE_ATTIVE.parlamentare && PAGINE_ATTIVE.partito).toBe(true);
    expect(hrefParlamentare("marco-meloni")).toBe("/parlamentari/marco-meloni/");
    expect(hrefPartito("pd")).toBe("/partiti/pd/");
    expect(vociMenuAttive().map((v) => v.href)).toEqual(["/#temi", "/gruppi/", "/parlamentari/", "/votazioni/", "/cos-e-pic/"]);
  });
  it("tolte dal codice /coalizioni, /camera, /senato (U4), /confronta e /report (T3.7)", () => {
    for (const r of ["coalizioni", "camera", "senato", "confronta", "report"]) expect(existsSync(path.join(WEB, "src", "app", r)), r).toBe(false);
  });
  it.skipIf(!costruito)("tolte dalla build /coalizioni, /camera, /senato, /confronta e /report (T3.7)", () => {
    for (const r of ["coalizioni", "camera", "senato", "confronta", "report"]) expect(existsSync(path.join(OUT, r)), r).toBe(false);
  });
  it.skipIf(!costruito)("i membri della pagina del gruppo collegano ai profili", () => {
    const h = principale(html("gruppi/senato_gr49/index.html"));
    const link = [...h.matchAll(/href="\/parlamentari\/([a-z0-9-]+)\/"/g)].map((m) => m[1]);
    expect(link.length).toBeGreaterThan(30);
    for (const s of link) expect(existsSync(path.join(OUT, "parlamentari", s, "index.html")), s).toBe(true);
  });
});

describe.skipIf(!costruito)("U4: profilo del parlamentare (build)", () => {
  it("un profilo per ogni parlamentare dell'indice, ciascuno con un solo h1, foto o iniziali, sotto i 20 KB con gzip (contatori animati: D-117, test in u4c)", () => {
    expect(profili.length).toBeGreaterThan(0);
    expect(profili).toHaveLength((json("parlamentari/index.json").parlamentari as unknown[]).length);
    let massimo = 0;
    for (const s of profili) {
      const raw = readFileSync(path.join(OUT, "parlamentari", s, "index.html"));
      massimo = Math.max(massimo, gzipSync(raw).length);
      const h = principale(raw.toString("utf8"));
      expect((h.match(/<h1/g) ?? []).length, s).toBe(1);
      // D-150: foto ufficiale con didascalia o, se non mappata, l'avatar con le iniziali (dettagli in foto.test.tsx)
      expect(h.includes('class="avatar profilo-iniziali"') || h.includes("data-foto-profilo"), s).toBe(true);
    }
    expect(massimo).toBeLessThan(20 * 1024);
  });
  it("presenza con la presenza mediana del ramo, voti diversi dal gruppo, presenze e missioni con il denominatore", () => {
    const h = principale(html("parlamentari/marco-meloni/index.html"));
    const s = statistiche("marco-meloni");
    expect(s.n_votazioni).toBeGreaterThan(s.n_missioni);
    expect(h).toMatch(new RegExp(`${esc(numero(s.pct_presenza, 1))}<\\/span><span class="kpi-unita">%<\\/span>`));
    expect(h).toContain("Presenza mediana del Senato:");
    expect(h).toContain(`${numero(s.n_voti_diversi_gruppo)} voti diversi dal proprio gruppo su ${numero(s.n_votazioni_allineamento)} votazioni`);
    expect(h).toMatch(new RegExp(`${esc(numero(s.n_presenze))}<\\/span><\\/strong> presenze su <span class="cifre">${esc(numero(s.n_votazioni - s.n_missioni))}<\\/span> votazioni senza missione`));
    expect(h).toMatch(new RegExp(`${esc(numero(s.n_missioni))}<\\/span><\\/strong> in missione su <span class="cifre">${esc(numero(s.n_votazioni))}<\\/span> votazioni`));
  });
  it("incarico di governo: la frase fattuale con missioni e incarico, senza nessi causali", () => {
    const h = principale(html("parlamentari/carlo-nordio/index.html"));
    const frase = h.slice(h.indexOf('data-incarico-governo="true"'), h.indexOf("</p>", h.indexOf('data-incarico-governo="true"')));
    expect(frase).toContain("Nei dati ufficiali della Camera risulta in missione in");
    expect(statistiche("carlo-nordio").n_missioni).toBeGreaterThan(0);
    expect(frase).toContain(numero(statistiche("carlo-nordio").n_missioni));
    expect(frase).toContain("MINISTERO DELLA GIUSTIZIA, ministro");
    expect(frase).not.toMatch(/perché|a causa|giustific/);
  });
  it("Presidenti di Camera e Senato (D-47, D-50): nessun numero di presenza, solo il fatto osservato", () => {
    for (const [s, ramo] of [["lorenzo-fontana", "Camera"], ["ignazio-la-russa", "Senato"]]) {
      const h = principale(html(`parlamentari/${s}/index.html`));
      expect(h, s).toContain(`Nei dati ufficiali del${ramo === "Camera" ? "la Camera" : " Senato"}`);
      expect(h, s).not.toMatch(/etichetta">presenza</);
    }
  });
  it("sempre in missione: «In missione», mai «Dato non disponibile» per la presenza", () => {
    const h = principale(html("parlamentari/giorgio-napolitano/index.html"));
    expect(h).toMatch(/kpi-num">In missione/);
  });
  it("D-138 D: tre valori di presenza nel profilo; sempre in missione: presenza su tutte 0% e missioni 100%", () => {
    const h = principale(html("parlamentari/giorgio-napolitano/index.html"));
    // A2 (D-140): i tre valori sono Kpi nella sezione 02 «Presenza e missioni», con le etichette approvate
    expect(h).toMatch(/data-valore="presenza"><div class="kpi"><div class="kpi-num">In missione<\/div><div class="kpi-etichetta">Presenza \(missioni escluse dal calcolo\)/);
    expect(h).toMatch(/data-valore="presenza-su-tutte"><div class="kpi"><div class="kpi-num" data-valore-finale="0"><span>0,0<\/span><span class="kpi-unita">%<\/span><\/div><div class="kpi-etichetta">Presenza su tutte le votazioni/);
    expect(h).toMatch(/data-valore="missioni"><div class="kpi"><div class="kpi-num" data-valore-finale="100"><span>100,0<\/span><span class="kpi-unita">%<\/span><\/div><div class="kpi-etichetta">Votazioni in missione/);
    const m = principale(html("parlamentari/marco-meloni/index.html"));
    for (const v of ["presenza", "presenza-su-tutte", "missioni"]) expect(m).toMatch(new RegExp(`data-valore="${v}"><div class="kpi"><div class="kpi-num" data-valore-finale="[\\d.]+"><span>\\d+,\\d<\/span>`));
    expect(m).not.toMatch(/data-valore="[^"]+"><div class="kpi"><p class="vuoto/);
  });
  it("votazioni principali: conteggi per voto con «In missione» separato, prime righe statiche e «Mostra tutte»", () => {
    const h = principale(html("parlamentari/carlo-nordio/index.html"));
    const voti = json("parlamentari/carlo-nordio.json").voti_principali as { espressione: string }[];
    const missioni = voti.filter((v) => v.espressione === "missione").length;
    expect(missioni).toBeGreaterThan(0);
    expect(voti.length).toBeGreaterThan(10);
    expect(h).toMatch(new RegExp(`data-espressione="m"><button type="button" class="legenda-voce" aria-pressed="false">.*?data-testo="In missione"><span>In missione<\\/span><\\/span><span class="sel-testo cifre" data-testo="${esc(numero(missioni))}">`));
    expect((h.match(/class="voto-profilo"/g) ?? []).length).toBe(10);
    expect(h).toContain(`Mostra tutte le ${numero(voti.length)} votazioni principali`);
    expect(existsSync(path.join(OUT, "dati", "votazioni", "principali.json"))).toBe(true);
  });
  it("nessuna parola valutativa", () => {
    for (const s of ["carlo-nordio", "marco-meloni", "lorenzo-fontana"]) expect(html(`parlamentari/${s}/index.html`)).not.toMatch(/ribell|assenteist/i);
  });
});

describe.skipIf(!costruito)("U4: partiti (build)", () => {
  it("una pagina per ogni partito dell'export, senza affinità né heatmap, membri in ordine alfabetico", () => {
    const partiti = readdirSync(path.join(DATI, "partiti")).filter((f) => f.endsWith(".json")).map((f) => f.slice(0, -5));
    // coerenza (D-133): il numero dei partiti cambia con i dati (D-132); ogni file ha la sua pagina
    expect(partiti.length).toBeGreaterThan(0);
    for (const id of partiti) {
      const h = principale(html(`partiti/${id}/index.html`));
      expect(h, id).not.toMatch(/[Aa]ffinit|heatmap/);
      expect((h.match(/<h1/g) ?? []).length, id).toBe(1);
      for (const blocco of h.split('data-blocco="').slice(1)) {
        const ids = [...blocco.slice(0, blocco.indexOf("</ul>")).matchAll(/data-persona="([^"]+)"/g)].map((m) => m[1]);
        expect([...ids].sort(perCognome), id).toEqual(ids);
      }
    }
  });
});
