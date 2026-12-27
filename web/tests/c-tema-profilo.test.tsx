// C (D-138): filtro per tema nel profilo del parlamentare, stesso controllo `?tema=` della pagina del gruppo
// (components/SelettoreTema.tsx), profilo per tema dai dati dell'export con la regola «Pochi dati» (D-76, D-85).
import { describe, expect, it } from "vitest";
import { existsSync, readFileSync } from "node:fs";
import path from "node:path";
import { renderToStaticMarkup } from "react-dom/server";
import { ElencoVotiProfilo } from "../src/components/parlamentari/VotiPrincipaliProfilo";
import { DATI, OUT, WEB } from "./helpers";

const sorgente = (p: string) => readFileSync(path.join(WEB, "src", p), "utf8");
const json = (f: string) => JSON.parse(readFileSync(path.join(DATI, f), "utf8"));
const costruito = existsSync(path.join(OUT, "parlamentari", "marco-meloni", "index.html"));
const html = (p: string) => readFileSync(path.join(OUT, p), "utf8").replaceAll("<!-- -->", "");
const principale = (h: string) => h.slice(h.indexOf("<main"), h.indexOf("</main>"));

const q = (n: number) => ({ n, favorevoli: 40, contrari: 20, astenuti: 10, assenti: 25, non_votanti: 5 });
const BASE = {
  ids: "v1,v2,v3,v4",
  codici: "ff0" + "cf0" + "mf0" + "fc0",
  diversi: [1, 3],
  gruppi: [{ breve: "G", nome: "Gruppo" }],
  gruppoAttuale: "G",
  testi: Object.fromEntries(["v1", "v2", "v3", "v4"].map((id, i) => [id, { d: `2026-01-0${i + 1}`, t: `Titolo ${id}`, o: "Oggetto", e: "approvata" as const }])),
  nome: "Nome Cognome",
  temi: [{ id: "t1", nome: "Tema uno" }, { id: "t2", nome: "Tema due" }, { id: "t3", nome: "Tema tre" }],
  // v1 e v4 nel tema t1, v2 nel tema t2, v3 senza tema
  temiVoti: "01-0",
  profiliTema: { t1: { principali: q(12), tutte: q(300) }, t2: { principali: q(3), tutte: q(40) }, t3: { principali: null, tutte: null } },
  sogliaPochiDati: 5,
  filtro: null, onFiltro: () => {}, onTema: () => {},
};

describe("C: componente condiviso", () => {
  it("gruppo e profilo usano lo stesso selettore e lo stesso parametro ?tema=, nessuna copia del menu", () => {
    for (const f of ["components/gruppi/VotazioniGruppo.tsx", "components/parlamentari/VotiPrincipaliProfilo.tsx"]) {
      const s = sorgente(f);
      expect(s, f).toMatch(/import \{ SelettoreTema, useTemaUrl \} from/);
      expect(s, f).not.toMatch(/<option value="">Tutti i temi<\/option>/);
      expect(s, f).not.toMatch(/params\.get\("tema"\)/);
    }
    expect(sorgente("components/SelettoreTema.tsx")).toContain('params.get("tema")');
    // la riga «Pochi dati» è una sola, condivisa con la pagina del tema
    expect(sorgente("components/temi/SezioniTema.tsx")).toContain("RigaPochiDati");
    expect(sorgente("components/temi/SezioniTema.tsx")).not.toMatch(/function RigaPochiDati/);
  });
});

describe("C: filtro per tema nel profilo (render)", () => {
  it("senza tema: menu con «Tutti i temi» e i temi, tutte le righe, nessun profilo per tema", () => {
    const h = renderToStaticMarkup(<ElencoVotiProfilo {...BASE} tema={null} />);
    expect(h).toContain('data-selettore-tema="true"');
    expect(h).toMatch(/<option value="" selected="">Tutti i temi<\/option><option value="t1">Tema uno<\/option>/);
    expect((h.match(/class="voto-profilo"/g) ?? []).length).toBe(4);
    expect(h).not.toContain("data-profilo-tema-blocco");
  });
  it("con un tema: solo le votazioni del tema, conteggi per voto sulle votazioni mostrate, due righe di profilo", () => {
    const h = renderToStaticMarkup(<ElencoVotiProfilo {...BASE} tema="t1" />);
    expect(h).toContain('data-tema="t1"');
    expect(h.match(/data-votazione="([^"]+)"/g)).toEqual(['data-votazione="v1"', 'data-votazione="v4"']);
    expect(h).toContain("2 votazioni principali del mandato nel tema «Tema uno», dalla più recente.");
    expect(h).toMatch(/data-testo="Favorevole"><span>Favorevole<\/span><\/span><span class="sel-testo cifre" data-testo="2">/);
    expect(h).not.toMatch(/data-testo="Contrario"/);
    expect(h).toContain('data-profilo-tema="principali" data-n="12"');
    expect(h).toContain('data-profilo-tema="tutte" data-n="300"');
    expect(h).toContain("su 12 votazioni principali del tema");
    expect(h).toContain("su 300 votazioni del tema");
    // persone: niente «diviso» nelle quote (doc 04 §Profilo per tema)
    const blocco = h.slice(h.indexOf("data-profilo-tema-blocco"), h.indexOf('class="profilo-filtri-voto"'));
    expect(blocco).not.toMatch(/Divis/);
    // il voto della persona non è mai nello stesso grafico di un'identità di partito
    expect(blocco).not.toContain("--party-");
  });
  it("sotto la soglia: «Pochi dati» con il numero di votazioni, nessuna barra", () => {
    const h = renderToStaticMarkup(<ElencoVotiProfilo {...BASE} tema="t2" />);
    const riga = h.slice(h.indexOf('data-profilo-tema="principali"'), h.indexOf('data-profilo-tema="tutte"'));
    expect(riga).toContain('data-pochi-dati="true"');
    expect(riga).toContain("3 votazioni principali del tema con una posizione (meno di 5)");
    expect(h).toContain('data-profilo-tema="tutte" data-n="40"');
  });
  it("tema senza profilo e senza votazioni: messaggio, mai uno zero", () => {
    const h = renderToStaticMarkup(<ElencoVotiProfilo {...BASE} tema="t3" />);
    expect(h).toContain("Nessuna votazione principale del mandato nel tema «Tema tre».");
    expect(h).toContain('data-profilo-tema="principali" data-n="0"');
    expect(h).toContain("Nessuna votazione principale del tema «Tema tre» con un voto contato per Nome Cognome.");
    expect(h).not.toMatch(/0,0\s?%/);
  });
  it("voto e tema insieme", () => {
    const h = renderToStaticMarkup(<ElencoVotiProfilo {...BASE} tema="t1" filtro="f" />);
    expect(h).toContain("2 votazioni principali con voto «Favorevole» nel tema «Tema uno».");
  });
});

describe.skipIf(!costruito)("C: profilo (build)", () => {
  it("menu dei temi nell'HTML statico con i temi dell'export; profili per tema dell'export nel payload", () => {
    const temi = (json("parlamentari/marco-meloni.json").profili as { tema_id: string }[]).map((p) => p.tema_id);
    const h = principale(html("parlamentari/marco-meloni/index.html"));
    expect(h).toContain('data-selettore-tema="true"');
    for (const t of new Set(temi)) expect(h).toContain(`<option value="${t}">`);
    expect(h).toContain('data-tema=""');
  });
});
