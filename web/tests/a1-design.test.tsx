// A1 (D-138): fondamenta del design system v3.1 (docs/11_DESIGN_v3.1.md e _ISTRUZIONI.md): token del capitolo 13,
// font con next/font, marchio e icone dei temi, componenti condivisi del §1.2.
import { describe, expect, it } from "vitest";
import { existsSync, readFileSync, readdirSync } from "node:fs";
import path from "node:path";
import { renderToStaticMarkup } from "react-dom/server";
import token from "../src/lib/tokens.generated.json";
import { ICONA_TEMA, TEMA_PATHS } from "../src/lib/temiIcone";
import { TemaIcon } from "../src/components/ui/TemaIcon";
import { Counter } from "../src/components/ui/Counter";
import { PageHead } from "../src/components/ui/PageHead";
import { DATI, OUT, WEB } from "./helpers";
import { hexToken } from "./colore";

const RADICE = path.resolve(WEB, "..");
const T = token as Record<string, string>;
const leggi = (p: string) => readFileSync(p, "utf8");
const norm = (v: string) => v.replace(/\s+/g, " ").trim();

describe("A1: documenti e token", () => {
  it("i due documenti v3.1 sono nel repository e CLAUDE.md dice che prevalgono", () => {
    expect(existsSync(path.join(RADICE, "docs", "11_DESIGN_v3.1.md"))).toBe(true);
    expect(existsSync(path.join(RADICE, "docs", "11_DESIGN_v3.1_ISTRUZIONI.md"))).toBe(true);
    expect(leggi(path.join(RADICE, "CLAUDE.md"))).toMatch(/11_DESIGN_v3\.1\.md[^\n]*prevale su doc 11 e sull'addendum v2/);
  });
  it("ogni token del capitolo 13 è in design-tokens.css con lo stesso valore", () => {
    const doc = leggi(path.join(RADICE, "docs", "11_DESIGN_v3.1.md"));
    const blocco = doc.slice(doc.indexOf("## 13."), doc.indexOf("## 14."));
    const attesi = [...blocco.matchAll(/^\s*(--[a-z0-9-]+)\s*:\s*([^;]+);/gm)].filter((m) => m[1] !== "--grain");
    expect(attesi.length).toBeGreaterThan(40);
    // --radius resta quello di prima (8 px nei due documenti); --grain contiene un «;» e si confronta sul file
    for (const [, nome, valore] of attesi) expect(norm(T[nome] ?? ""), nome).toBe(norm(valore));
    expect(leggi(path.join(WEB, "design-tokens.css"))).toContain("--grain: url(\"data:image/svg+xml;utf8,<svg");
  });
  it("i nomi precedenti sono alias dei token v3.1 (stesso colore)", () => {
    const alias: [string, string][] = [["--bg", "--background"], ["--vote-favorevole", "--v-fav"], ["--vote-astenuto", "--v-ast"], ["--vote-contrario", "--v-con"],
      ["--party-pd", "--p-pd"], ["--party-azione", "--p-az"], ["--party-noi-moderati", "--p-nm"], ["--party-altri", "--p-misto"], ["--seat-neutral", "--seat"]];
    for (const [vecchio, nuovo] of alias) expect(hexToken(T, vecchio), vecchio).toBe(hexToken(T, nuovo));
    // D-138 A (a): il partito non elencato nel §3.3 tiene il suo token
    expect(T["--party-azione-iv"]).toBe("#943854");
  });
  it("colori di voto vicini ai valori esadecimali del §3.2 (≈ nel documento, colori di D-52)", () => {
    // il §3.2 scrive i valori esadecimali come «≈»: i valori oklch del §13 ne differiscono di poco (fino a 13 unità su un canale)
    const vicino = (a: string, b: string) => [1, 3, 5].every((i) => Math.abs(parseInt(a.slice(i, i + 2), 16) - parseInt(b.slice(i, i + 2), 16)) <= 16);
    for (const [t, hex] of [["--v-fav", "#118A6E"], ["--v-ast", "#A9881A"], ["--v-con", "#C13B2A"]]) expect(vicino(hexToken(T, t), hex), `${t} ${hexToken(T, t)}`).toBe(true);
  });
});

describe("A1: font", () => {
  it("Newsreader, Archivo e IBM Plex Mono con next/font; niente Inter né Instrument Serif; nessun <link> a Google", () => {
    const layout = leggi(path.join(WEB, "src", "app", "layout.tsx"));
    expect(layout).toMatch(/import \{ Archivo, IBM_Plex_Mono, Newsreader \} from "next\/font\/google"/);
    expect(layout).not.toMatch(/Inter|Instrument/);
    expect(layout).not.toMatch(/fonts\.googleapis/);
    const globali = leggi(path.join(WEB, "src", "app", "globals.css"));
    expect(globali).toContain("--serif: var(--font-newsreader)");
    expect(globali).toContain("--sans: var(--font-archivo)");
    expect(globali).toContain("--mono: var(--font-plex-mono)");
  });
});

describe("A1: marchio e icone dei temi", () => {
  const temi = readdirSync(path.join(DATI, "temi")).filter((f) => f.endsWith(".json") && f !== "index.json").map((f) => f.slice(0, -5));
  it("file del marchio e delle icone in web/public", () => {
    for (const f of ["PIC_logo.svg", "PIC_logo_trasparente.svg", "PIC_marchio.svg", "PIC_marchio_trasparente.svg"]) expect(existsSync(path.join(WEB, "public", "marchio", f)), f).toBe(true);
    for (const slug of Object.keys(TEMA_PATHS)) expect(existsSync(path.join(WEB, "public", "temi", `tema_${slug}.svg`)), slug).toBe(true);
  });
  it("ogni tema dell'export ha la sua icona, una per tema; il tracciato è quello del file SVG", () => {
    expect(temi.length).toBeGreaterThan(0);
    expect(new Set(Object.keys(ICONA_TEMA))).toEqual(new Set(temi));
    expect(new Set(Object.values(ICONA_TEMA)).size).toBe(temi.length);
    for (const [id, slug] of Object.entries(ICONA_TEMA)) {
      const svg = leggi(path.join(WEB, "public", "temi", `tema_${slug}.svg`));
      expect(svg, id).toContain(`d="${TEMA_PATHS[slug]}"`);
    }
  });
  it("TemaIcon: inchiostro (currentColor), mirino, nascosta alle tecnologie assistive; nulla per un tema sconosciuto", () => {
    const h = renderToStaticMarkup(<TemaIcon tema={Object.keys(ICONA_TEMA)[0]} size={44} />);
    expect(h).toMatch(/^<svg aria-hidden="true"/);
    expect(h).toContain('stroke="currentColor"');
    expect(h).toContain('viewBox="-6 -6 36 36"');
    expect(h).not.toMatch(/#[0-9a-f]{3,6}/i);
    expect(renderToStaticMarkup(<TemaIcon tema="tema-che-non-esiste" />)).toBe("");
  });
});

describe("A1: componenti condivisi", () => {
  it("Counter: valore finale nell'HTML con num-font; «Dato non disponibile» se manca, mai 0", () => {
    expect(renderToStaticMarkup(<Counter valore={1234} />)).toMatch(/class="num-font" data-valore-finale="1234"><span>1\.234<\/span>/);
    const vuoto = renderToStaticMarkup(<Counter valore={null} />);
    expect(vuoto).toContain("Dato non disponibile");
    expect(vuoto).not.toMatch(/>0</);
  });
  it("PageHead: occhiello, un titolo display e introduzione nell'ordine, con le classi di entrata d1–d3", () => {
    const h = renderToStaticMarkup(<PageHead occhiello="Occhiello" titolo="Titolo" intro={<p>Intro</p>} />);
    expect(h).toMatch(/<p class="kicker slide-in d1">Occhiello<\/p><h1 class="display slide-in d2">Titolo<\/h1><div class="page-head-intro slide-in d3">/);
  });
  it("i nomi del §1.2 esistono come componenti condivisi", () => {
    const src = (p: string) => leggi(path.join(WEB, "src", "components", p));
    expect(src("ui/KpiNumber.tsx")).toContain("export const Kpi = KpiNumber");
    expect(src("ui/SegmentedControl.tsx")).toContain("export const Seg = SegmentedControl");
    expect(src("ui/MethodNote.tsx")).toContain("export const HowDialog = MethodNote");
    expect(src("ui/SiteHeader.tsx")).toContain("export const Header = SiteHeader");
    for (const f of ["ui/Marchio.tsx", "ui/SectionHead.tsx", "ui/Reveal.tsx", "ui/Counter.tsx", "ui/PageHead.tsx", "ui/TemaIcon.tsx", "ui/Testatina.tsx", "Footer.tsx"]) expect(existsSync(path.join(WEB, "src", "components", f)), f).toBe(true);
  });
  it("animazioni ferme con movimento ridotto; header opaco", () => {
    const css = leggi(path.join(WEB, "src", "app", "componenti.css"));
    expect(css).toMatch(/@media \(prefers-reduced-motion: reduce\) \{ \.slide-in \{ animation: none; \} \}/);
    const header = css.slice(css.indexOf(".sito-header {"), css.indexOf("}", css.indexOf(".sito-header {")));
    expect(header).toContain("background-color: var(--background)");
    expect(header).not.toMatch(/blur|--bg-blur/);
  });
});

describe.skipIf(!existsSync(path.join(OUT, "styleguide", "index.html")))("A1: build", () => {
  it("/styleguide mostra i componenti v3.1 e le dieci icone con il nome del tema; testatina con la data dei dati", () => {
    const h = readFileSync(path.join(OUT, "styleguide", "index.html"), "utf8").replaceAll("<!-- -->", "");
    const icone = h.slice(h.indexOf('data-temi-icone="true"'), h.indexOf("</ul>", h.indexOf('data-temi-icone="true"')));
    expect((icone.match(/<svg /g) ?? []).length).toBe(Object.keys(ICONA_TEMA).length);
    expect(h).toContain('data-page-head="true"');
    const meta = JSON.parse(readFileSync(path.join(DATI, "meta.json"), "utf8"));
    const [a, m, g] = meta.aggiornato_il.split("-");
    expect(h).toMatch(new RegExp(`data-testatina="true"><div class="contenitore testatina-riga"><p>XIX legislatura · Edizione del <span class="cifre">${g}/${m}/${a}</span>`));
  });
});
