// U4c (D-117): «Maggioranza e opposizioni» tolta; profilo con Percorso Partiti-Gruppi-Incarichi, «Presenza e missioni»
// senza grafico mensile, conteggi dei voti come bottoni-filtro (?voto=), colori dei token di voto nelle righe, evidenza ocra
// del «Voto diverso dal gruppo» (un solo token) e contatori animati con il valore finale nell'HTML; gruppi → partiti.
import { describe, expect, it } from "vitest";
import { existsSync, readFileSync, readdirSync, statSync } from "node:fs";
import { gzipSync } from "node:zlib";
import path from "node:path";
import { renderToStaticMarkup } from "react-dom/server";
import { ElencoVotiProfilo } from "../src/components/parlamentari/VotiPrincipaliProfilo";
import { VOCI_MENU } from "../src/lib/rotte";
import token from "../src/lib/tokens.generated.json";
import { coloriToken } from "./colore";
import { DATI, OUT, WEB } from "./helpers";
import { numero } from "../src/lib/format";

const RADICE = path.resolve(WEB, "..");
const costruito = existsSync(path.join(OUT, "parlamentari", "marco-meloni", "index.html"));
const html = (p: string) => readFileSync(path.join(OUT, p), "utf8").replaceAll("<!-- -->", "");
const principale = (h: string) => h.slice(h.indexOf("<main"), h.indexOf("</main>"));
const esc = (s: string) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
const statistiche = (slug: string) => (JSON.parse(readFileSync(path.join(DATI, "parlamentari", `${slug}.json`), "utf8")).statistiche as Record<string, number | string | null>[]).find((s) => s.ramo !== "parlamento")! as Record<string, number>;
// colori dei token in esadecimale (alias risolti, oklch convertito: tests/colore.ts); gli altri token come scritti
const T: Record<string, string> = { ...(token as Record<string, string>), ...coloriToken(token as Record<string, string>) };
const css = readFileSync(path.join(WEB, "src", "app", "componenti.css"), "utf8");

/* ---------- contrasto (WCAG 2.x) e distanza di colore (CIEDE2000) ---------- */
const rgb = (hex: string) => hex.replace("#", "").match(/../g)!.map((x) => parseInt(x, 16) / 255);
const lin = (x: number) => (x <= 0.04045 ? x / 12.92 : ((x + 0.055) / 1.055) ** 2.4);
const lum = (hex: string) => { const [r, g, b] = rgb(hex).map(lin); return 0.2126 * r + 0.7152 * g + 0.0722 * b; };
const contrasto = (a: string, b: string) => { const [x, y] = [lum(a), lum(b)].sort((p, q) => p - q); return (y + 0.05) / (x + 0.05); };
const mescola = (a: string, p: number, b: string) => {
  const ca = rgb(a), cb = rgb(b);
  return `#${ca.map((x, i) => Math.round((x * p + cb[i] * (1 - p)) * 255).toString(16).padStart(2, "0")).join("")}`;
};
function lab(hex: string) {
  const [r, g, b] = rgb(hex).map(lin);
  const f = (t: number) => (t > 0.008856 ? Math.cbrt(t) : 7.787 * t + 16 / 116);
  const X = f((0.4124 * r + 0.3576 * g + 0.1805 * b) / 0.95047), Y = f(0.2126 * r + 0.7152 * g + 0.0722 * b), Z = f((0.0193 * r + 0.1192 * g + 0.9505 * b) / 1.08883);
  return [116 * Y - 16, 500 * (X - Y), 200 * (Y - Z)];
}
function de2000(a: string, b: string) {
  const [L1, a1, b1] = lab(a), [L2, a2, b2] = lab(b), rad = Math.PI / 180;
  const Cm = (Math.hypot(a1, b1) + Math.hypot(a2, b2)) / 2, G = 0.5 * (1 - Math.sqrt(Cm ** 7 / (Cm ** 7 + 25 ** 7)));
  const a1p = (1 + G) * a1, a2p = (1 + G) * a2, C1 = Math.hypot(a1p, b1), C2 = Math.hypot(a2p, b2);
  const h1 = (Math.atan2(b1, a1p) / rad + 360) % 360, h2 = (Math.atan2(b2, a2p) / rad + 360) % 360;
  let dh = h2 - h1; if (dh > 180) dh -= 360; else if (dh < -180) dh += 360;
  const dH = 2 * Math.sqrt(C1 * C2) * Math.sin((dh / 2) * rad), Lm = (L1 + L2) / 2, Cp = (C1 + C2) / 2;
  const hm = Math.abs(h1 - h2) <= 180 ? (h1 + h2) / 2 : (h1 + h2 + (h1 + h2 < 360 ? 360 : -360)) / 2;
  const Tt = 1 - 0.17 * Math.cos((hm - 30) * rad) + 0.24 * Math.cos(2 * hm * rad) + 0.32 * Math.cos((3 * hm + 6) * rad) - 0.2 * Math.cos((4 * hm - 63) * rad);
  const SL = 1 + (0.015 * (Lm - 50) ** 2) / Math.sqrt(20 + (Lm - 50) ** 2), SC = 1 + 0.045 * Cp, SH = 1 + 0.015 * Cp * Tt;
  const RT = -Math.sin(2 * 30 * Math.exp(-(((hm - 275) / 25) ** 2)) * rad) * 2 * Math.sqrt(Cp ** 7 / (Cp ** 7 + 25 ** 7));
  return Math.sqrt(((L2 - L1) / SL) ** 2 + ((C2 - C1) / SC) ** 2 + (dH / SH) ** 2 + RT * ((C2 - C1) / SC) * (dH / SH));
}

describe("U4c: «Maggioranza e opposizioni» tolta (D-117)", () => {
  it("menu a 5 voci, nessuna rotta, componente o interruttore", () => {
    expect(VOCI_MENU.map((v) => v.etichetta)).toEqual(["Temi", "Gruppi", "Parlamentari", "Votazioni", "Cos’è PIC"]);
    for (const p of ["src/app/maggioranza-opposizioni", "src/components/maggioranza"]) expect(existsSync(path.join(WEB, p)), p).toBe(false);
    expect(readFileSync(path.join(WEB, "src", "lib", "rotte.ts"), "utf8")).not.toMatch(/maggioranzaOpposizioni|maggioranza-opposizioni/);
  });
  it("nessun collegamento o frase che rimandi alla pagina tolta nel codice del sito", () => {
    const file: string[] = [];
    const visita = (d: string) => { for (const f of readdirSync(d)) { const p = path.join(d, f); if (statSync(p).isDirectory()) visita(p); else if (/\.(tsx?|css|mjs)$/.test(f)) file.push(p); } };
    visita(path.join(WEB, "src"));
    for (const f of file) expect(readFileSync(f, "utf8"), f).not.toMatch(/maggioranza-opposizioni|Maggioranza e opposizioni/);
  });
  it.skipIf(!costruito)("nessuna pagina né collegamento nella build", () => {
    expect(existsSync(path.join(OUT, "maggioranza-opposizioni"))).toBe(false);
    for (const p of ["index.html", "cos-e-pic/index.html", "partiti/index.html", "partiti/pd/index.html", "parlamentari/marco-meloni/index.html", "gruppi/senato_gr49/index.html"]) {
      expect(html(p), p).not.toMatch(/maggioranza-opposizioni|Maggioranza e opposizioni/);
    }
  });
});

describe("U4c: evidenza «Voto diverso dal gruppo» (token unico)", () => {
  const ocra = T["--evidenza-diverso"];
  const tinta = mescola(ocra, 0.08, T["--surface"]);
  it("un solo valore in design-tokens.css, la tinta ne deriva; la riga usa solo i token", () => {
    expect(ocra).toMatch(/^#[0-9A-F]{6}$/i);
    expect(T["--evidenza-diverso-tinta"]).toBe("color-mix(in srgb, var(--evidenza-diverso) 8%, var(--surface))");
    expect(css).toMatch(/\.voto-profilo\[data-diverso="true"\] \{ background: var\(--evidenza-diverso-tinta\); box-shadow: inset 4px 0 0 var\(--evidenza-diverso\);/);
  });
  it("contrasto del testo sulla tinta ≥ 4,5:1 (anche --gray-2); bordo ≥ 3:1 sulla tinta", () => {
    for (const t of ["--ink", "--gray-1", "--gray-2"]) expect(contrasto(T[t], tinta), t).toBeGreaterThanOrEqual(4.5);
    expect(contrasto(ocra, tinta)).toBeGreaterThanOrEqual(3);
  });
  it("si distingue dai colori di voto (Astenuto compreso) e dalle tinte dei partiti e delle coalizioni (ΔE2000 ≥ 10)", () => {
    for (const [k, v] of Object.entries(T)) {
      if (!/^--(vote|party|coal)-/.test(k) || !/^#[0-9A-F]{6}$/i.test(v)) continue;
      expect(de2000(ocra, v), k).toBeGreaterThanOrEqual(10);
    }
    expect(de2000(ocra, T["--vote-astenuto"])).toBeGreaterThanOrEqual(15);
  });
});

/* ---------- componente delle votazioni del profilo, con filtro ---------- */
const BASE = {
  ids: "v1,v2,v3,v4",
  // espressione, posizione del gruppo, gruppo (base 36)
  codici: "ff0" + "cf0" + "mf0" + "fc0",
  diversi: [1, 3],
  gruppi: [{ breve: "G", nome: "Gruppo" }],
  gruppoAttuale: "G",
  testi: Object.fromEntries(["v1", "v2", "v3", "v4"].map((id, i) => [id, { d: `2026-01-0${i + 1}`, t: `Titolo ${id}`, o: "Oggetto", e: "approvata" as const }])),
  // filtro per tema (C, D-138): nessun tema scelto in questi test
  nome: "Nome Cognome", temi: [{ id: "t1", nome: "Tema uno" }], temiVoti: "00-0", profiliTema: { t1: { principali: null, tutte: null } }, sogliaPochiDati: 5,
  tema: null, onTema: () => {},
};

describe("U4c: conteggi come bottoni-filtro e colori di voto", () => {
  it("senza filtro: bottoni .legenda-voce con aria-pressed=false, tutte le righe, nessun «Togli il filtro»", () => {
    const h = renderToStaticMarkup(<ElencoVotiProfilo {...BASE} filtro={null} onFiltro={() => {}} />);
    expect((h.match(/class="legenda-voce" aria-pressed="false"/g) ?? []).length).toBe(3);
    expect(h).toMatch(/data-testo="Favorevole"><span>Favorevole<\/span><\/span><span class="sel-testo cifre" data-testo="2">/);
    expect((h.match(/class="voto-profilo"/g) ?? []).length).toBe(4);
    expect(h).not.toContain("Togli il filtro");
  });
  it("con il filtro «Contrario»: bottone premuto con la spunta, solo le righe con quel voto, totale e «Togli il filtro»", () => {
    const h = renderToStaticMarkup(<ElencoVotiProfilo {...BASE} filtro="c" onFiltro={() => {}} />);
    expect(h).toMatch(/aria-pressed="true"><span class="angolari" aria-hidden="true">(<span><\/span>){4}<\/span><span class="legenda-spunta" aria-hidden="true">✓<\/span>/);
    expect(h).toContain('data-filtro-voto="contrario"');
    expect(h.match(/data-votazione="([^"]+)"/g)).toEqual(['data-votazione="v2"']);
    expect(h).toContain("1 votazione principale con voto «Contrario».");
    expect(h).toContain("Togli il filtro");
  });
  it("filtro senza votazioni: messaggio chiaro, nessun elenco", () => {
    const h = renderToStaticMarkup(<ElencoVotiProfilo {...BASE} filtro="a" onFiltro={() => {}} />);
    expect(h).toContain("Nessuna votazione principale con voto «Astenuto».");
    expect(h).not.toContain("elenco-voti-profilo");
  });
  it("voto e posizione del gruppo con il quadratino del token di voto e l'etichetta; diverso dal gruppo con il badge", () => {
    const h = renderToStaticMarkup(<ElencoVotiProfilo {...BASE} filtro={null} onFiltro={() => {}} />);
    const riga = h.slice(h.indexOf('data-votazione="v2"'), h.indexOf("</li>", h.indexOf('data-votazione="v2"')));
    expect(riga).toContain('data-diverso="true"');
    expect(riga).toMatch(/data-posizione="contrario" aria-hidden="true"><\/span><strong>Contrario<\/strong>/);
    expect(riga).toMatch(/data-posizione="favorevole" aria-hidden="true"><\/span>Favorevole/);
    expect(riga).toContain(">Voto diverso dal gruppo<");
    // la missione non è un voto diverso (regola invariata)
    const m = h.slice(h.indexOf('data-votazione="v3"'), h.indexOf("</li>", h.indexOf('data-votazione="v3"')));
    expect(m).not.toContain("data-diverso");
  });
});

describe("D-143: esito colorato e ombra delle righe del profilo", () => {
  it("esito nell'etichetta di D-103; ombra ocra se diverso dal gruppo, colore del voto se uguale, neutra negli altri casi", () => {
    const h = renderToStaticMarkup(<ElencoVotiProfilo {...BASE} filtro={null} onFiltro={() => {}} />);
    const riga = (id: string) => h.slice(h.indexOf(`data-votazione="${id}"`), h.indexOf("</li>", h.indexOf(`data-votazione="${id}"`)));
    const ombra = (id: string) => /data-ombra="([^"]+)"/.exec(riga(id))![1];
    expect(ombra("v1")).toBe("favorevole"); // favorevole come il gruppo
    expect(ombra("v2")).toBe("diverso"); // contrario, gruppo favorevole
    expect(ombra("v3")).toBe("neutra"); // in missione
    expect(ombra("v4")).toBe("diverso"); // favorevole, gruppo contrario
    expect(riga("v1")).toMatch(/class="riga-vot-esito" data-esito="approvata">Approvata</);
  });
});

describe.skipIf(!costruito)("U4c: profilo (build)", () => {
  it("Percorso: Partiti, Gruppi, Incarichi in quest'ordine", () => {
    const h = principale(html("parlamentari/marco-meloni/index.html"));
    const i = (t: string) => h.indexOf(`class="membri-titolo">${t}<`);
    expect(i("Partiti")).toBeGreaterThan(0);
    expect(i("Partiti")).toBeLessThan(i("Gruppi"));
    expect(i("Gruppi")).toBeLessThan(i("Incarichi"));
  });
  it("nessun grafico né tabella mensile, nessun dato mensile nel payload", () => {
    for (const s of ["marco-meloni", "giorgio-napolitano", "luca-pastorino"]) {
      const h = html(`parlamentari/${s}/index.html`);
      expect(h, s).not.toMatch(/mesi-barra|mesi-tabella|data-mesi|presenze_mensili|\\"mesi\\"/);
    }
  });
  it("contatori animati: valore finale nell'HTML statico, formato invariato (presenza normale e sempre in missione)", () => {
    // coerenza (D-133): valori attesi letti dal file della persona
    const s = statistiche("marco-meloni"), sn = statistiche("giorgio-napolitano");
    const finale = (v: number, testo: string) => `data-valore-finale="${esc(String(v))}"><span>${esc(testo)}<\\/span>`;
    const m = principale(html("parlamentari/marco-meloni/index.html"));
    expect(m).toMatch(new RegExp(`${finale(s.pct_presenza, numero(s.pct_presenza, 1))}<span class="kpi-unita">%<\\/span>`));
    expect(m).toMatch(new RegExp(finale(s.pct_allineamento_gruppo, numero(s.pct_allineamento_gruppo, 1))));
    expect(m).toMatch(new RegExp(`${finale(s.n_presenze, numero(s.n_presenze))}<\\/strong> presenze`));
    expect(m).toMatch(new RegExp(`${finale(s.n_missioni, numero(s.n_missioni))}<\\/strong> in missione`));
    expect(m).toMatch(new RegExp(`${finale(s.n_assenze, numero(s.n_assenze))}<\\/strong> assenze`));
    const n = principale(html("parlamentari/giorgio-napolitano/index.html"));
    expect(n).toMatch(/kpi-num">In missione/);
    expect(sn.n_missioni).toBe(sn.n_votazioni);
    expect(n).toMatch(new RegExp(`${finale(sn.n_missioni, numero(sn.n_missioni))}<\\/strong> in missione`));
  });
  it("bottoni-filtro nell'HTML statico, nessun filtro attivo; righe diverse dal gruppo con il badge", () => {
    const h = principale(html("parlamentari/luca-pastorino/index.html"));
    expect(h).toContain('aria-label="Filtra le votazioni principali per voto"');
    // A2 (D-140): solo «Tutti» premuto, nessun filtro di voto attivo
    expect(h.match(/aria-pressed="true"/g) ?? []).toHaveLength(1);
    expect(h).toMatch(/data-espressione="tutti"><button type="button" class="legenda-voce" aria-pressed="true">/);
    expect(h).toMatch(/data-diverso="true"[^]*?>Voto diverso dal gruppo</);
  });
  it("ogni profilo resta sotto i 20 KB con gzip", () => {
    const profili = readdirSync(path.join(DATI, "parlamentari")).filter((f) => f.endsWith(".json") && f !== "index.json" && !/-senza-tema/.test(f));
    let massimo = 0;
    for (const f of profili) massimo = Math.max(massimo, gzipSync(readFileSync(path.join(OUT, "parlamentari", f.slice(0, -5), "index.html"))).length);
    expect(massimo).toBeLessThan(20 * 1024);
  });
});

describe.skipIf(!costruito)("U4c: dai gruppi ai partiti", () => {
  it("la pagina del gruppo collega i partiti associati, che esistono nella build", () => {
    for (const g of readdirSync(path.join(DATI, "gruppi")).filter((f) => /^(camera|senato)_.*\.json$/.test(f)).map((f) => f.slice(0, -5))) {
      const pt = readdirSync(path.join(DATI, "partiti")).filter((f) => f.endsWith(".json"))
        .filter((f) => JSON.parse(readFileSync(path.join(DATI, "partiti", f), "utf8")).gruppi.some((x: { gruppo_id: string }) => x.gruppo_id === g));
      if (!pt.length) continue;
      const h = principale(html(`gruppi/${g}/index.html`));
      expect(h, g).toContain("data-partiti-gruppo");
      for (const f of pt) expect(h, `${g} → ${f}`).toContain(`href="/partiti/${f.slice(0, -5)}/"`);
    }
  });
  it("D-117 registrata in docs/09", () => {
    expect(readFileSync(path.join(RADICE, "docs", "09_DECISIONI.md"), "utf8")).toMatch(/\| D-117 \|/);
  });
});
