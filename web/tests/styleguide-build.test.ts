// Richiede una build in web/out/ (npm run build).
import { describe, expect, it } from "vitest";
import { readFileSync } from "node:fs";
import path from "node:path";
import { OUT, DATI, esiste } from "./helpers";

const file = path.join(OUT, "styleguide", "index.html");
describe.skipIf(!esiste(file))("/styleguide nell'HTML statico", () => {
  const html = esiste(file) ? readFileSync(file, "utf8") : "";
  it("è noindex", () => expect(html).toMatch(/name="robots" content="noindex/));
  it("contatori e anelli hanno il valore finale nel markup", () => {
    for (const v of ["12.345", "87,5", "92,3%", "18,6%"]) expect(html).toContain(v);
  });
  it("il titolo della home è completo e un solo h1 nella pagina", () => {
    expect(html.replace(/<[^>]+>/g, "").replace(/\s+/g, " ")).toContain("Parlamento in chiaro.");
    expect(html.match(/<h1[ >]/g)).toHaveLength(1);
  });
  it("«Aggiornato al» usa la data reale di meta.json", () => {
    const meta = JSON.parse(readFileSync(path.join(DATI, "meta.json"), "utf8"));
    const [a, m, g] = meta.aggiornato_il.split("-");
    expect(html.replace(/<!-- -->/g, "")).toContain(`Aggiornato al ${g}/${m}/${a}`);
  });
  it("nessun nome di partito reale nei dati dimostrativi degli emicicli", () => {
    const sezione = html.slice(html.indexOf('id="emicicli"'), html.indexOf('id="posizioni"'));
    expect(sezione).not.toMatch(/Fratelli|Democratico|Lega|Forza Italia|Stelle/);
  });
});
