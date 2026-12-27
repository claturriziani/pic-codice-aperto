// T3.2e: nessun nome di partito, gruppo o tema nel codice del sito. La heatmap della home è tolta (D-92 (h), U2) con i suoi test.
import { describe, expect, it } from "vitest";
import { readFileSync, readdirSync, statSync } from "node:fs";
import path from "node:path";
import { DATI, WEB, id } from "./helpers";

const json = (f: string) => JSON.parse(readFileSync(path.join(DATI, f), "utf8"));
describe("T3.2e: nessun nome di partito, gruppo o tema nel codice del sito", () => {
  it("i nomi vengono dai dati", () => {
    const nomi = [
      ...id("temi").map((t) => json(`temi/${t}.json`).tema.nome as string),
      ...id("partiti").map((p) => json(`partiti/${p}.json`).nome as string),
      // «Misto» è anche il nome comune del gruppo nel testo della metodologia (doc 04), non un nome scritto al posto dei dati
      ...id("gruppi").map((g) => json(`gruppi/${g}.json`).nome as string).filter((n) => !/^misto$/i.test(n)),
    ];
    const sorgenti: string[] = [];
    const scorri = (d: string) => { for (const f of readdirSync(d)) { const p = path.join(d, f); if (statSync(p).isDirectory()) scorri(p); else if (/\.(ts|tsx)$/.test(f) && !p.includes("styleguide")) sorgenti.push(readFileSync(p, "utf8")); } };
    scorri(path.join(WEB, "src"));
    // parola intera: «Lega» non deve scattare su «Legale» (colonna del piè di pagina, D-160)
    const parola = (n: string) => new RegExp(`(?<![\\p{L}\\p{N}])${n.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}(?![\\p{L}\\p{N}])`, "u");
    for (const n of nomi) expect(sorgenti.some((s) => parola(n).test(s)), n).toBe(false);
  });
});

