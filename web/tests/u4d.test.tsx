// U4d (D-119): bottoni di selezione con gli angolari del marchio, selezionato scuro in sovrimpressione, marchio senza corsivo,
// doc 04 senza la sezione «Maggioranza e opposizioni».
import { describe, expect, it } from "vitest";
import { existsSync, readFileSync } from "node:fs";
import path from "node:path";
import { renderToStaticMarkup } from "react-dom/server";
import { SegmentedControl } from "../src/components/ui/SegmentedControl";
import { FilterPills } from "../src/components/ui/FilterPills";
import { Marchio } from "../src/components/ui/Marchio";
import token from "../src/lib/tokens.generated.json";
import { OUT, WEB } from "./helpers";

const T = token as Record<string, string>;
const RADICE = path.resolve(WEB, "..");
const css = readFileSync(path.join(WEB, "src", "app", "componenti.css"), "utf8");
const sorgenteTokens = readFileSync(path.join(WEB, "design-tokens.css"), "utf8");
const costruito = existsSync(path.join(OUT, "index.html"));
const html = (p: string) => readFileSync(path.join(OUT, p), "utf8");

describe("U4d: token e geometria unica", () => {
  it("nuovi valori solo come token", () => {
    for (const t of ["--angolare-lato", "--angolare-spessore", "--angolare-distanza", "--sel-sporgenza", "--sel-ombra", "--t-sel", "--tocco-min"]) expect(T[t], t).toBeTruthy();
    expect(sorgenteTokens).toMatch(/prefers-reduced-motion: reduce\)[^}]*--t-sel: 0ms/);
  });
  it("le regole dei bottoni di selezione e degli angolari non hanno colori, durate o ombre scritti a mano", () => {
    const i = css.indexOf("/* --- angolari (D-119)"), j = css.indexOf("/* --- controllo segmentato");
    const blocco = css.slice(i, j);
    expect(blocco.length).toBeGreaterThan(500);
    expect(blocco).not.toMatch(/#[0-9a-f]{3,6}\b|rgba?\(|\d+ms/i);
    expect(blocco).toContain("box-shadow: 0 0 0 var(--sel-sporgenza) var(--ink), var(--sel-ombra)");
    expect(blocco).toContain("min-height: var(--tocco-min)");
  });
  it("marchio: angolari condivisi, sigla senza corsivo", () => {
    const h = renderToStaticMarkup(<Marchio />);
    expect(h).toMatch(/<span class="angolari" aria-hidden="true">(<span><\/span>){4}<\/span><span class="marchio-sigla-testo">PIC<\/span>/);
    expect(h).not.toMatch(/<i>|<svg/);
    // D-119 come precisata da D-139: mai corsivo nel marchio, nei bottoni di selezione e nelle pillole; il corsivo del
    // titolo della home («in chiaro.», v3.1) è ammesso fuori da questi componenti
    const regole = [...css.matchAll(/([^{}]+)\{([^}]*)\}/g)].filter(([, sel]) => /\.(marchio|segmentato|pillola|legenda-voce|filtri|chip)/.test(sel));
    expect(regole.length).toBeGreaterThan(0);
    for (const [, sel, corpo] of regole) expect(corpo, sel.trim()).not.toMatch(/italic/);
    for (const f of ["ui/Marchio.tsx", "ui/SegmentedControl.tsx", "ui/FilterPills.tsx", "ui/Angolari.tsx", "ui/Chips.tsx"]) expect(readFileSync(path.join(WEB, "src", "components", f), "utf8"), f).not.toMatch(/italic|<i>|<em>/);
  });
});

describe("U4d: bottoni di selezione", () => {
  it("SegmentedControl e FilterPills: angolari, testo che riserva il grassetto, aria-pressed", () => {
    const s = renderToStaticMarkup(<SegmentedControl etichetta="R" voci={[{ id: "a", etichetta: "Camera" }, { id: "b", etichetta: "Senato" }]} valore="a" onCambia={() => {}} />);
    expect(s).toMatch(/aria-pressed="true"><span class="angolari"/);
    expect(s).toContain('<span class="sel-testo" data-testo="Camera"><span>Camera</span></span>');
    const f = renderToStaticMarkup(<FilterPills etichetta="F" voci={[{ id: "x", etichetta: "Tutti" }]} attive={[]} onCambia={() => {}} />);
    expect(f).toMatch(/class="pillola" aria-pressed="false"><span class="angolari"/);
  });
  it("i bottoni di azione sono rettangolari come gli altri (D-142, supera la pillola di D-119), senza aria-pressed né angolari", () => {
    expect(css).toMatch(/\.pillola \{ border: 1px solid var\(--line\);[^}]*border-radius: 0/);
    expect(css).not.toMatch(/\.pillola:not/);
  });
  it.skipIf(!costruito)("nell'HTML statico: controllo di ramo della home, legenda dell'emiciclo e /styleguide con gli stati", () => {
    const home = html("index.html");
    // home: «Gruppi oggi» unica vista, con l'aspetto del bottone selezionato e non cliccabile (D-145)
    expect(home).toMatch(/class="segmentato" data-chi-siede-vista="oggi"><span class="seg-fisso"><span class="angolari"/);
    expect(home).not.toContain("Gruppi dopo le elezioni 2022");
    expect(home).toMatch(/Aggiornato al <span class="cifre">\d{2}\/\d{2}\/\d{4}<\/span>/);
    // controllo segmentato con il selezionato (/gruppi)
    expect(html("gruppi/index.html")).toMatch(/class="segmentato"><button type="button" aria-pressed="true"><span class="angolari"/);
    expect(home).toMatch(/class="legenda-voce" aria-pressed="false"[^>]*>(?:(?!<\/button>)[^])*?class="angolari"(?:(?!<\/button>)[^])*?class="legenda-spunta"/);
    const sg = html("styleguide/index.html");
    for (const s of ["Normale", "Passaggio", "Focus", "Selezionato", "Disabilitato"]) expect(sg).toContain(`data-testo="${s}"`);
    expect(sg).toContain('data-demo="focus"');
  });
});

describe("U4d: doc 04", () => {
  it("nessuna sezione né rimando a «Maggioranza e opposizioni»", () => {
    const d = readFileSync(path.join(RADICE, "docs", "04_METODOLOGIA.md"), "utf8");
    expect(d).not.toMatch(/Maggioranza e opposizioni|maggioranza-opposizioni/);
    expect(d).toContain("### Pagina del partito");
  });
  it("D-119 registrata e D-118 approvata", () => {
    const d = readFileSync(path.join(RADICE, "docs", "09_DECISIONI.md"), "utf8");
    expect(d).toMatch(/\| D-119 \|/);
    expect(d).toMatch(/\| D-118 \|[^\n]*\| approvata \(redazione, 09\/11\/2026, con D-119\)/);
  });
});
