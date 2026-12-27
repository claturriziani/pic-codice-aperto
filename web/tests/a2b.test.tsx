// A2, sessione 3b (D-138, D-139, D-146): gruppi, partiti, /votazioni e votazione, temi nel design v3.1; riga di votazione
// condivisa in due varianti; barra dei voti nelle righe di gruppi e partiti (regola 8); ritocchi della home (D-146).
import { describe, expect, it } from "vitest";
import { existsSync, readFileSync } from "node:fs";
import path from "node:path";
import { renderToStaticMarkup } from "react-dom/server";
import { RigaVotazione, type DatiRigaVotazione } from "../src/components/votazioni/RigaVotazione";
import { VoteBar } from "../src/components/data/PositionBar";
import { NumeriDelTema } from "../src/components/temi/CardTemi";
import { etichettaTipo, TIPO_VOTAZIONE } from "../src/lib/etichette";
import { OUT, WEB } from "./helpers";

const RADICE = path.resolve(WEB, "..");
const html = (p: string) => readFileSync(path.join(OUT, p), "utf8").replaceAll("<!-- -->", "");
const principale = (h: string) => h.slice(h.indexOf("<main"), h.indexOf("</main>"));
const costruito = existsSync(path.join(OUT, "gruppi", "index.html")) && existsSync(path.join(OUT, "temi", "index.html"));

const V: DatiRigaVotazione = {
  id: "camera_2026_0001_001", ramo: "camera", data: "2026-11-10", titolo: "Titolo del provvedimento", oggetto: "Oggetto ufficiale intero della votazione",
  oggettoBreve: "Oggetto breve", esito: "approvata", fonteUri: "https://example.org/fonte", openpolis: false,
  tema: "ambiente-energia", temaNome: "Ambiente ed energia", tipo: "Voto finale",
};

describe("riga di votazione v3.1 (variante «elenco», §7)", () => {
  const h = renderToStaticMarkup(<RigaVotazione v={V} variante="elenco" />);
  it("data e ramo lungo nella colonna mono, titolo, testo breve, tema con icona, tipo, «Fonte ↗», esito", () => {
    expect(h).toContain("riga-elenco-quando");
    expect(h).toContain("10/11/2026");
    expect(h).toContain("Camera dei deputati");
    expect(h).toContain("Titolo del provvedimento");
    expect(h).toContain("Oggetto breve");
    expect(h).toMatch(/data-tema-icona=/);
    expect(h).toContain("Ambiente ed energia");
    expect(h).toContain("Voto finale");
    expect(h).toContain("Fonte ↗");
    expect(h).toMatch(/data-esito="approvata"[^>]*>Approvata</);
  });
  it("tutta la riga è un collegamento alla votazione; «Fonte ↗» resta un collegamento distinto", () => {
    expect(h).toContain('class="riga-vot-link" href="/votazioni/camera_2026_0001_001/"');
    expect(h.match(/<a /g)).toHaveLength(2);
  });
  it("senza tema né tipo la riga non inventa etichette", () => {
    const s = renderToStaticMarkup(<RigaVotazione v={{ ...V, tema: null, temaNome: null, tipo: null }} variante="elenco" />);
    expect(s).not.toMatch(/data-tema-icona=|data-tipo-votazione/);
  });
  it("la variante di default (gruppi, partiti) resta quella con posizione e ombra di D-143", () => {
    const s = renderToStaticMarkup(<RigaVotazione v={V} posizione={{ valore: "favorevole" }} />);
    expect(s).toContain('data-ombra="favorevole"');
    expect(s).not.toContain("riga-elenco");
  });
  it("tipi di votazione dell'export: ogni tipo ha un'etichetta, uno sconosciuto nessuna", () => {
    for (const t of ["finale", "fiducia", "sfiducia", "mozione", "emendamento", "articolo", "odg", "risoluzione", "pregiudiziale", "procedurale", "altro", "verifica_numero_legale", "controprova"]) {
      expect(TIPO_VOTAZIONE[t]).toBeTruthy();
    }
    expect(etichettaTipo(null, "sconosciuto")).toBeNull();
  });
});

describe("barra dei voti di gruppi e partiti (regola 8)", () => {
  const h = renderToStaticMarkup(<VoteBar conteggi={{ favorevoli: 8, astenuti: 2, contrari: 4, non_votanti: 0, assenti: 8, missione: 3 }} etichetta="Voti dei parlamentari del gruppo" />);
  it("solo colori di voto, ogni segmento con etichetta, conteggio e percentuale", () => {
    expect(h).not.toMatch(/--party-|--coal-|background:/);
    expect(h).toMatch(/Favorevole <span class="cifre" data-conteggio="8">8<\/span> \(32,0\s?%\)/);
    expect(h).toContain("In missione");
    expect(h).not.toContain('data-categoria="non_votante"');
  });
  it("nessun voto: nessuna barra (mai uno zero al posto del dato)", () => {
    expect(renderToStaticMarkup(<VoteBar conteggi={{ favorevoli: 0, astenuti: 0, contrari: 0, non_votanti: 0, assenti: 0, missione: 0 }} etichetta="x" />)).toBe("");
  });
});

describe("D-146: etichette complete dei numeri dei temi", () => {
  it("plurale e singolare", () => {
    const molti = renderToStaticMarkup(<NumeriDelTema n={{ tutte: 12, principali: 3, provvedimenti: 2 }} temaId="t" />);
    expect(molti).toContain("votazioni del tema");
    expect(molti).toContain("votazioni principali");
    expect(molti).toContain("provvedimenti con voto principale");
    const uno = renderToStaticMarkup(<NumeriDelTema n={{ tutte: 1, principali: 1, provvedimenti: 1 }} temaId="t" />);
    expect(uno).toContain("votazione del tema");
    expect(uno).toContain("votazione principale<");
    expect(uno).toContain("provvedimento con voto principale");
  });
});

describe("D-146: testi della home e doc 04", () => {
  const faq = readFileSync(path.join(WEB, "src", "content", "faq.ts"), "utf8");
  const pagina = readFileSync(path.join(WEB, "src", "app", "page.tsx"), "utf8");
  const doc04 = readFileSync(path.join(RADICE, "docs", "04_METODOLOGIA.md"), "utf8");
  it("card 06 «segnalalo», sottotitolo «Le regole che seguiamo, in breve.»", () => {
    // doc 18 (A2): card 06 «Tutto si può correggere», stesso testo in home e in Cos'è PIC
    expect(faq).toContain("Tutto si può correggere");
    expect(faq).toContain("lo verifichiamo e, se serve, lo correggiamo.");
    expect(pagina).toContain("Le regole che seguiamo, in breve.");
    expect(pagina).not.toContain("con le parole della Metodologia");
  });
  it("doc 04: composizione 2022 al 27/10/2022 (D-97 (1))", () => {
    expect(doc04).toContain("è quella del 27/10/2022, la prima data in cui esistono tutti i gruppi costituiti a inizio legislatura");
    expect(doc04).not.toContain("è quella del 18/10/2022");
  });
});

describe.skipIf(!costruito)("pagine costruite (A2, sessione 3b)", () => {
  const pagine: [string, string][] = [
    ["gruppi/index.html", "Sezione / Gruppi"], ["partiti/index.html", "Sezione / Partiti"],
    ["votazioni/index.html", "Sezione / Votazioni"], ["temi/index.html", "Sezione / Temi"],
  ];
  it.each(pagine)("%s: PageHead con occhiello, title, description e og propri", (file, occhiello) => {
    const h = html(file);
    expect(principale(h)).toContain(occhiello);
    expect(principale(h)).toContain('data-page-head="true"');
    expect(h).toMatch(/<meta name="description" content="[^"]{40,}"/);
    expect(h).toMatch(/<meta property="og:title"/);
    expect(h).toMatch(/<meta property="og:description" content="[^"]{40,}"/);
  });
  it("/votazioni: righe v3.1 con tema e tipo, pagine da 20", () => {
    const m = principale(html("votazioni/index.html"));
    expect(m.match(/class="riga-vot riga-elenco"/g)).toHaveLength(20);
    expect(m).toMatch(/data-tipo-votazione/);
    expect(m).toMatch(/riga-elenco-tema/);
  });
  it("/gruppi: pallino del colore con il nome accanto e seggi con il contatore", () => {
    const m = principale(html("gruppi/index.html"));
    expect(m).toMatch(/voce-gruppo-pallino" style="background:var\(--party-/);
    expect(m).toMatch(/data-valore-finale="\d+"/);
  });
  it("/partiti: nome intero come titolo, in ordine alfabetico del nome; nessuna sigla (D-147, D-149)", () => {
    const m = principale(html("partiti/index.html"));
    const nomi = [...m.matchAll(/class="voce-gruppo-link" href="[^"]+">([^<]+)</g)].map((x) => x[1].replaceAll("&#x27;", "'"));
    expect(nomi.length).toBeGreaterThan(5);
    expect(nomi).toEqual([...nomi].sort((a, b) => a.localeCompare(b, "it", { sensitivity: "base" })));
    expect(nomi).toContain("Partito Democratico");
    // nessuna sigla dei partiti (D-149)
    expect(m).not.toMatch(/Sigla /);
    expect(m).toContain("in ordine alfabetico del nome.");
  });
  it("pagina del gruppo: 01 Numeri chiave, 02 Come ha votato con barre dei voti senza colori di partito, 03 Parlamentari", () => {
    const m = principale(html("gruppi/camera_gr4111/index.html"));
    const i1 = m.indexOf("Numeri chiave"), i2 = m.indexOf("Come ha votato"), i3 = m.indexOf(">Parlamentari<");
    expect(i1).toBeGreaterThan(0); expect(i2).toBeGreaterThan(i1); expect(i3).toBeGreaterThan(i2);
    const sezione = m.slice(i2, i3);
    expect(sezione).toMatch(/data-vote-bar="true"/);
    expect(sezione).not.toMatch(/--party-|--coal-/);
    for (const blocco of ["dall_inizio", "entrato_dopo", "uscito"]) expect(m).toContain(`data-blocco="${blocco}"`);
  });
  it("pagina della votazione: 01 I numeri, 02 Come hanno votato, 03 Per gruppo; barre senza colori di partito", () => {
    const m = principale(html("votazioni/camera_2026_0742_049/index.html"));
    expect(m).toContain("Votazioni · Camera dei deputati");
    const i2 = m.indexOf(">Come hanno votato<"), i3 = m.indexOf(">Per gruppo<");
    expect(i2).toBeGreaterThan(0); expect(i3).toBeGreaterThan(i2);
    expect(m.slice(i3)).not.toMatch(/--party-|--coal-/);
    expect(m).toContain("Scegli un gruppo");
  });
});
