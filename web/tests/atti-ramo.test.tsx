// ATTI-RAMO (D-124, D-125): regola del ramo e firme ritirate nella Metodologia, voci del glossario con ancora stabile,
// rimando dalle pagine dei partiti, «Dato non disponibile» al posto di `?? 0` nella Metodologia.
import { describe, expect, it } from "vitest";
import { existsSync, readFileSync } from "node:fs";
import path from "node:path";
import { ANCORE, ESEMPIO_RAMO, firmeRitirate, votazioniEscluse } from "../src/lib/metodologia";
import { DATO_NON_DISPONIBILE, numero } from "../src/lib/format";
import type { Meta } from "../src/types/data";
import { DATI, OUT, WEB } from "./helpers";

const RADICE = path.resolve(WEB, "..");
const costruito = existsSync(path.join(OUT, "cos-e-pic", "index.html"));
const html = (p: string) => readFileSync(path.join(OUT, p), "utf8").replaceAll("<!-- -->", "").replaceAll("&#x27;", "'");
const json = (f: string) => { const x = JSON.parse(readFileSync(path.join(DATI, f), "utf8")); return x.dati ?? x; };
const metaVera = json("meta.json") as Meta;

describe("ATTI-RAMO: valori mancanti nella Metodologia", () => {
  it("un conteggio assente da meta.json è «Dato non disponibile», uno zero dell'export resta 0", () => {
    const senza = { ...metaVera, votazioni_escluse: metaVera.votazioni_escluse.filter((e) => e.motivo !== "voto_segreto") };
    expect(numero(votazioniEscluse(senza, "parlamento", "voto_segreto"))).toBe(DATO_NON_DISPONIBILE);
    expect(numero(votazioniEscluse(metaVera, "camera", "controprova"))).toBe("0");
  });
  it("nessun `?? 0` o `|| 0` nella pagina", () => {
    const src = readFileSync(path.join(WEB, "src", "app", "cos-e-pic", "page.tsx"), "utf8");
    expect(src).not.toMatch(/\?\? 0\b|\|\| 0\b/);
  });
  it("firme ritirate: la build si ferma se la Camera ne ha o se il Senato non ne ha", () => {
    const con = (camera: number, senato: number) => ({ ...metaVera, firme_ritirate: [
      { ramo: "camera", n: camera, n_primo_firmatario: 0, n_cofirmatario: camera },
      { ramo: "senato", n: senato, n_primo_firmatario: 0, n_cofirmatario: senato }] }) as Meta;
    expect(() => firmeRitirate(con(1, 5))).toThrow();
    expect(() => firmeRitirate(con(0, 0))).toThrow();
    expect(firmeRitirate(con(0, 5)).senato.n).toBe(5);
  });
});

describe.skipIf(!costruito)("ATTI-RAMO: Metodologia e partiti (build)", () => {
  const met = () => html("cos-e-pic/index.html");
  it("regola del ramo con l'esempio reale (URI dei due atti) e paragrafo «Firme ritirate» con i numeri dei dati", () => {
    const h = met();
    expect(h).toContain(`href="${ESEMPIO_RAMO.camera}"`);
    expect(h).toContain(`href="${ESEMPIO_RAMO.senato}"`);
    expect(h).toContain(`id="${ANCORE.firmeRitirate}"`);
    expect(h).toContain("Contano le firme in vigore: le firme con una data di ritiro, presenti nei dati del Senato, restano fuori.");
  });
  it("le pagine dei partiti non mostrano più i periodi rispetto al governo, ma la data del primo gruppo (redazione, 17/11)", () => {
    for (const id of ["scn", "fdi"]) {
      const h = html(`partiti/${id}/index.html`);
      expect(h).not.toContain("gl-periodi-maggioranza");
      expect(h).not.toContain("Rispetto al governo");
      expect(h).toMatch(/Primo gruppo o componente nei dati ufficiali: <span class="cifre">\d{2}\/\d{2}\/\d{4}<\/span>/);
    }
  });
  it("profilo: la finestra non dice più che un progetto conta una volta per ramo", () => {
    const h = html("parlamentari/marco-meloni/index.html");
    expect(h).toContain("I progetti di legge del ramo del mandato in cui è primo firmatario o cofirmatario");
    expect(h).not.toContain("una volta per ramo");
  });
});

describe("ATTI-RAMO: documenti", () => {
  it("D-124 e D-125 approvate; D-120 superata in parte", () => {
    const d = readFileSync(path.join(RADICE, "docs", "09_DECISIONI.md"), "utf8");
    expect(d).toMatch(/\| D-124 \|[^\n]*approvata \(redazione, 10\/11\/2026\)/);
    expect(d).toMatch(/\| D-125 \|[^\n]*approvata \(redazione, 10\/11\/2026\)/);
    expect(d).toMatch(/\| D-120 \|[^\n]*superata in parte da D-124 e D-125/);
  });
});
