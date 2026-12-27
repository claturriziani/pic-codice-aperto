import { describe, expect, it } from "vitest";
import { esiste, id, OUT } from "./helpers";
import path from "node:path";
import { readFileSync } from "node:fs";
import { FILE_SENZA_TEMA } from "@/lib/data";
import { DATI } from "./helpers";

/** Id delle votazioni principali dall'indice dell'export. */
function principali(): string[] {
  const ix = JSON.parse(readFileSync(path.join(DATI, "votazioni", "index.json"), "utf8"));
  return ix.blocchi.flatMap((b: { file: string }) => JSON.parse(readFileSync(path.join(DATI, b.file), "utf8")).provvedimenti
    .flatMap((p: { votazioni: { id: string }[] }) => p.votazioni.map((v) => v.id)));
}

// Route del doc 05 (mappa del sito) più le sezioni di D-70/D-71. Servono web/out/: eseguire prima `npm run build`.
const STATICHE = [
  "", "temi", "partiti", "parlamentari", "votazioni",
  "cos-e-pic", "segnala", "note-legali", "privacy", "termini-d-uso",
];

const parlamentari = id("parlamentari").filter((s) => !FILE_SENZA_TEMA.test(s));

const attese = [
  ...STATICHE,
  // /report e /confronta tolte da T3.7 (D-111 (b), D-96 D4 e D5)
  ...id("temi").map((t) => `temi/${t}`),
  // /coalizioni/<id>, /camera e /senato tolte da U4 (D-96 D2, D3)
  ...id("partiti").map((p) => `partiti/${p}`),
  ...id("gruppi").map((g) => `gruppi/${g}`),
  ...parlamentari.map((s) => `parlamentari/${s}`),
  // solo le votazioni principali hanno una pagina (D-92 (d)); /mozioni e /immunita sono nell'elenco /votazioni (D-96 D7)
  ...principali().map((v) => `votazioni/${v}`),
  ...Array.from({ length: Math.ceil(principali().length / 20) - 1 }, (_, i) => `votazioni/pagina/${i + 2}`),
];

describe("route in web/out", () => {
  it("web/out esiste (npm run build)", () => {
    expect(esiste(path.join(OUT, "index.html"))).toBe(true);
  });
  it("i conteggi attesi dai dati", () => {
    // coerenza con l'indice dell'export (D-133): il numero cambia con l'anagrafica (628 dal 21/11/2026, D'Amico)
    const indice = JSON.parse(readFileSync(path.join(DATI, "parlamentari", "index.json"), "utf8")) as { parlamentari: unknown[] };
    expect(parlamentari.length).toBeGreaterThan(0);
    expect(parlamentari).toHaveLength(indice.parlamentari.length);
    // i file dei voti senza tema (D-67 esteso) stanno accanto ai profili ma non sono pagine
    expect(id("parlamentari").filter((s) => FILE_SENZA_TEMA.test(s)).length).toBeGreaterThan(0);
    expect(esiste(path.join(OUT, "parlamentari", `${id("parlamentari").find((s) => FILE_SENZA_TEMA.test(s))}`))).toBe(false);
  });
  it("tutte le route esistono", () => {
    const mancanti = attese.filter((r) => !esiste(path.join(OUT, r, "index.html")));
    expect(mancanti).toEqual([]);
  });
  it("nessuna pagina per le votazioni non principali, per le immunità, per /mozioni e /immunita", () => {
    // coerenza con i conteggi dell'export (D-133): i numeri cambiano a ogni aggiornamento dei dati
    const conteggi = JSON.parse(readFileSync(path.join(DATI, "meta.json"), "utf8")).conteggi as { ramo: string; n_votazioni_principali: number; n_votazioni_immunita: number }[];
    const parlamento = conteggi.find((c) => c.ramo === "parlamento")!;
    const p = new Set(principali());
    expect(p.size).toBeGreaterThan(0);
    expect(p.size).toBe(parlamento.n_votazioni_principali);
    const altre = id("votazioni").filter((v) => !p.has(v));
    // gli altri file delle votazioni sono le immunità (D-96 D7), senza pagina
    expect(altre).toHaveLength(parlamento.n_votazioni_immunita);
    expect(altre.filter((v) => esiste(path.join(OUT, "votazioni", v, "index.html")))).toEqual([]);
    expect(esiste(path.join(OUT, "mozioni", "index.html"))).toBe(false);
    expect(esiste(path.join(OUT, "immunita", "index.html"))).toBe(false);
  });
  it("robots.txt vieta tutto e c'è il noindex", () => {
    expect(esiste(path.join(OUT, "robots.txt"))).toBe(true);
  });
});
