// T3.2f: nomi brevi di partiti e gruppi (D-87; per i gruppi nomi leggibili approvati, D-97 (5)). La heatmap è tolta (D-92 (h)).
import { describe, expect, it } from "vitest";
import { readFileSync } from "node:fs";
import path from "node:path";
import { DATI, id } from "./helpers";

const json = (f: string) => JSON.parse(readFileSync(path.join(DATI, f), "utf8"));
// Partiti nei dati senza nome breve approvato: nessun nome inventato. Dal 05/11/2026 (T3.3) anche scn ha il nome breve della redazione.
const SENZA_NOME_BREVE = new Set<string>([]);

describe("T3.2f: nomi brevi nell'export", () => {
  it("ogni partito e ogni gruppo ha un nome breve, o è nell'elenco dei segnalati", () => {
    for (const c of ["partiti", "gruppi"]) for (const i of id(c)) {
      const x = json(`${c}/${i}.json`);
      expect("nome_breve" in x, i).toBe(true);
      if (SENZA_NOME_BREVE.has(i)) expect(x.nome_breve, i).toBeNull();
      else expect(typeof x.nome_breve === "string" && x.nome_breve.length > 0, i).toBe(true);
    }
  });
});


describe("U2: nomi brevi leggibili dei gruppi (D-97 (5))", () => {
  it("il nome breve di ogni gruppo è quello approvato in data/mappature/gruppi_nomi_brevi.csv; la sigla resta nel campo sigla", () => {
    const righe = readFileSync(path.join(DATI, "..", "..", "mappature", "gruppi_nomi_brevi.csv"), "utf8").trim().split("\n").slice(1);
    // CSV con virgolette: si leggono solo le prime tre colonne (gruppo_id, nome_ufficiale, nome_breve)
    const campi = (r: string) => [...r.matchAll(/(?:^|,)("(?:[^"]|"")*"|[^,]*)/g)].map((m) => m[1].replace(/^"|"$/g, "").replace(/""/g, '"'));
    const approvati = new Map(righe.map((r) => { const c = campi(r); return [c[0], c[2]]; }));
    for (const g of id("gruppi")) {
      const x = json(`gruppi/${g}.json`);
      expect(x.nome_breve, g).toBe(approvati.get(g));
      expect(x.sigla, g).not.toBe(undefined);
    }
  });
});
