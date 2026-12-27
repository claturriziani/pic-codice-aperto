// S5-02 (aggiornamento del 26/11/2026): le 30 votazioni controllate a mano in T5.2 (data/processed/qa/controllo_manuale_30.csv,
// 30 su 30 uguali alla pagina ufficiale, la redazione 26/11/2026) sono uguali anche sul sito. Chiude il passaggio
// fonte → database → sito che T5.2 non copriva.
//  - votazioni con una pagina (principali): favorevoli, contrari e astenuti dei totali della pagina (web/out) uguali al file;
//  - tutte e 30: stessi totali nell'export del sito (votazioni/archivio/*.json, tutte le votazioni) e, per le non principali, presenti nel catalogo
//    di «Tutte le votazioni» con lo stesso esito (l'elenco non mostra i totali).
// Il file è un'istantanea del 26/11: se i totali di una votazione cambiano nella fonte, il test lo segnala.
import { describe, expect, it } from "vitest";
import { existsSync, readdirSync, readFileSync } from "node:fs";
import path from "node:path";
import { DATI, OUT } from "./helpers";
import { leggiCsv } from "@/lib/foto";

const FILE = path.resolve(__dirname, "..", "..", "data", "processed", "qa", "controllo_manuale_30.csv");
const righe = existsSync(FILE) ? leggiCsv(readFileSync(FILE, "utf8")) : [];

/** Tutte le votazioni dell'export (archivio a blocchi): id → riga. */
function archivio(): Map<string, { favorevoli: number; contrari: number; astenuti: number; esito: string | null }> {
  const dir = path.join(DATI, "votazioni", "archivio");
  const m = new Map();
  for (const f of readdirSync(dir).filter((x) => x !== "index.json")) for (const v of JSON.parse(readFileSync(path.join(dir, f), "utf8")).votazioni) m.set(v.id, v);
  return m;
}

/** Totali della sezione «I numeri» nell'HTML statico: etichetta → valore finale. */
function totaliPagina(html: string): Record<string, number> {
  const blocco = html.slice(html.indexOf('data-totali="true"'));
  const fine = blocco.indexOf("</section>");
  const out: Record<string, number> = {};
  for (const m of (fine > 0 ? blocco.slice(0, fine) : blocco).matchAll(/data-valore-finale="(\d+)"[\s\S]*?class="kpi-etichetta">([^<]+)</g)) {
    out[m[2].trim()] ??= Number(m[1]);
  }
  return out;
}

describe.skipIf(!righe.length || !existsSync(path.join(OUT, "index.html")))("le 30 votazioni di T5.2 sul sito", () => {
  it("il file ha 30 votazioni, tutte verificate uguali alla fonte", () => {
    expect(righe.length).toBe(30);
    for (const r of righe) for (const k of ["favorevoli", "contrari", "astenuti"]) expect(r[k], `${r.id} ${k}`).toBe(r[`${k}_fonte`]);
  });

  it("export del sito: stessi favorevoli, contrari e astenuti", () => {
    const a = archivio();
    for (const r of righe) {
      const v = a.get(r.id)!;
      expect(v, r.id).toBeDefined();
      expect([v.favorevoli, v.contrari, v.astenuti], r.id).toEqual([Number(r.favorevoli), Number(r.contrari), Number(r.astenuti)]);
    }
  });

  it("pagine delle votazioni principali: stessi totali mostrati", () => {
    const conPagina = righe.filter((r) => existsSync(path.join(OUT, "votazioni", r.id, "index.html")));
    expect(conPagina.length).toBe(righe.filter((r) => r.principale === "sì").length);
    for (const r of conPagina) {
      const t = totaliPagina(readFileSync(path.join(OUT, "votazioni", r.id, "index.html"), "utf8"));
      expect([t.favorevoli, t.contrari, t.astenuti], r.id).toEqual([Number(r.favorevoli), Number(r.contrari), Number(r.astenuti)]);
    }
  });

  it("non principali: nel catalogo di «Tutte le votazioni» con l'esito dell'export", () => {
    const dir = path.join(OUT, "dati", "votazioni", "catalogo");
    const catalogo = new Map<string, string | null>();
    for (const f of readdirSync(dir)) for (const v of JSON.parse(readFileSync(path.join(dir, f), "utf8")).votazioni) catalogo.set(v.i, v.e);
    const ESITO: Record<string, string> = { a: "approvata", r: "respinta" };
    const a = archivio();
    for (const r of righe.filter((x) => x.principale !== "sì")) {
      expect(catalogo.has(r.id), r.id).toBe(true);
      const v = a.get(r.id)!;
      const e = catalogo.get(r.id);
      expect(e ? ESITO[e] : null, r.id).toBe(v.esito);
    }
  });
});
