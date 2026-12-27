import { TITOLARE } from "../src/lib/site";
// U4e (D-120): marchio in quadrante nero; «Atti presentati» nel profilo con contatori (valore finale nell'HTML), dati dall'export.
import { describe, expect, it } from "vitest";
import { existsSync, readFileSync, readdirSync } from "node:fs";
import { gzipSync } from "node:zlib";
import path from "node:path";
import { renderToStaticMarkup } from "react-dom/server";
import { Marchio } from "../src/components/ui/Marchio";
import token from "../src/lib/tokens.generated.json";
import { hexToken } from "./colore";
import { DATI, OUT, WEB } from "./helpers";
import { numero } from "../src/lib/format";

const T = token as Record<string, string>;
const RADICE = path.resolve(WEB, "..");
const css = readFileSync(path.join(WEB, "src", "app", "componenti.css"), "utf8");
const costruito = existsSync(path.join(OUT, "parlamentari", "marco-meloni", "index.html"));
const html = (p: string) => readFileSync(path.join(OUT, p), "utf8").replaceAll("<!-- -->", "");
const principale = (h: string) => h.slice(h.indexOf("<main"), h.indexOf("</main>"));
const json = (f: string) => JSON.parse(readFileSync(path.join(DATI, f), "utf8"));
const lum = (hex: string) => { const c = hex.replace("#", "").match(/../g)!.map((x) => parseInt(x, 16) / 255).map((x) => (x <= 0.04045 ? x / 12.92 : ((x + 0.055) / 1.055) ** 2.4)); return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]; };
const contrasto = (a: string, b: string) => { const [x, y] = [lum(a), lum(b)].sort((p, q) => p - q); return (y + 0.05) / (x + 0.05); };

describe("U4e: marchio in quadrante nero", () => {
  it("token del quadrante e del segno, contrasto ≥ 4,5:1, solo token nel CSS", () => {
    expect(T["--marchio-fondo"]).toBe("var(--ink)");
    expect(T["--marchio-segno"]).toBe("var(--bg)");
    expect(contrasto(hexToken(T, "--bg"), hexToken(T, "--ink"))).toBeGreaterThanOrEqual(4.5);
    expect(css).toMatch(/\.marchio-sigla \{[^}]*width: 40px; height: 40px; background: var\(--marchio-fondo\); color: var\(--marchio-segno\); --angolare-distanza: calc\(-1 \* var\(--marchio-angolare-rientro\)\); \}/);
  });
  it("angolari condivisi e sigla regular", () => {
    expect(renderToStaticMarkup(<Marchio />)).toMatch(/<span class="angolari" aria-hidden="true">(<span><\/span>){4}<\/span><span class="marchio-sigla-testo">PIC<\/span>/);
  });
});

describe.skipIf(!costruito)("U4e: atti presentati nel profilo (build)", () => {
  const atti = (s: string) => {
    const h = principale(html(`parlamentari/${s}/index.html`));
    return h.slice(h.indexOf('data-atti="true"'), h.indexOf("</section>", h.indexOf('data-atti="true"')));
  };
  it("valore finale nell'HTML statico: profilo con atti (Marco Meloni) e con 0 atti veri (Carlo Nordio)", () => {
    const m = json("parlamentari/marco-meloni.json");
    // coerenza (D-133): numeri dal file della persona, che ha atti in entrambi i ruoli
    const [primo, cofirmatario] = [m.n_atti_primo_firmatario as number, m.n_atti_cofirmatario as number];
    expect(primo).toBeGreaterThan(0);
    expect(cofirmatario).toBeGreaterThan(0);
    const a = atti("marco-meloni");
    // A2 (D-140): gli atti sono Kpi nella sezione «Numeri dell'attività»
    expect(a).toContain(`data-conteggio="atti-primo"><div class="kpi"><div class="kpi-num" data-valore-finale="${primo}"><span>${numero(primo)}</span></div><div class="kpi-etichetta">progetti di legge come primo firmatario</div>`);
    expect(a).toContain(`data-valore-finale="${cofirmatario}"><span>${numero(cofirmatario)}</span></div><div class="kpi-etichetta">progetti di legge come cofirmatario</div>`);
    const n = json("parlamentari/carlo-nordio.json");
    expect([n.n_atti_primo_firmatario, n.n_atti_cofirmatario]).toEqual([0, 0]);
    const b = atti("carlo-nordio");
    expect(b).toMatch(/data-valore-finale="0"><span>0<\/span><\/div><div class="kpi-etichetta">progetti di legge come primo firmatario/);
    expect(b).not.toContain("Dato non disponibile");
  });
  it("ogni profilo ha i due numeri dell'export; nessun elenco degli atti nel payload; sotto i 20 KB con gzip", () => {
    let massimo = 0;
    for (const f of readdirSync(path.join(DATI, "parlamentari")).filter((x) => x.endsWith(".json") && x !== "index.json" && !/-senza-tema/.test(x))) {
      const s = f.slice(0, -5), d = json(`parlamentari/${f}`);
      const raw = readFileSync(path.join(OUT, "parlamentari", s, "index.html"));
      massimo = Math.max(massimo, gzipSync(raw).length);
      const a = atti(s);
      expect(a, s).toContain(`data-valore-finale="${d.n_atti_primo_firmatario}"`);
      expect(a, s).toContain(`data-valore-finale="${d.n_atti_cofirmatario}"`);
      if (d.atti_primo_firmatario.length) expect(raw.toString("utf8"), s).not.toContain(d.atti_primo_firmatario[0].fonte_uri);
    }
    expect(massimo).toBeLessThan(20 * 1024);
  });
  it("collegamento alla Metodologia e nessun blocco per gli atti di indirizzo e controllo", () => {
    const a = atti("luca-pastorino");
    expect(a).toContain(">Come lo calcoliamo<");
    expect(html("cos-e-pic/index.html")).toContain('id="parlamentare-atti"');
    expect(principale(html("parlamentari/luca-pastorino/index.html"))).not.toMatch(/[Ii]nterrogazioni presentate|[Mm]ozioni presentate/);
  });
});

describe("U4e: documenti", () => {
  it("doc 04 con «Atti presentati» nell'indice e nella sezione; D-120 approvata", () => {
    const d = readFileSync(path.join(RADICE, "docs", "04_METODOLOGIA.md"), "utf8");
    expect(d).toContain("| Atti presentati nel profilo (U4e, D-120); regola del ramo e firme ritirate (D-124, D-125) | `### Atti presentati` |");
    expect(d).toContain("### Atti presentati\n");
    const sez = d.slice(d.indexOf("### Atti presentati\n"), d.indexOf("### Pagina del partito"));
    expect(sez).not.toMatch(new RegExp(`${TITOLARE.nome.split(" ")[0]}|probabilmente|perché`));
    expect(readFileSync(path.join(RADICE, "docs", "09_DECISIONI.md"), "utf8")).toMatch(/\| D-120 \|[^\n]*\| approvata \(redazione, 09\/11\/2026\)/);
  });
});
