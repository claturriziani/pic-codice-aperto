// U2b: menu (D-99), pagine dei gruppi (D-100, nomi alla data), card dei temi come collegamento (D-101), esito colorato con
// contrasto AA (D-103), testo centrale dell'emiciclo, FAQ sull'aggiornamento, metodologia (ancore D-81).
// Valori attesi letti dai JSON dell'export: nessun gruppo, tema o numero scritto qui.
import { describe, expect, it } from "vitest";
import { existsSync, readFileSync, readdirSync } from "node:fs";
import path from "node:path";
import { renderToStaticMarkup } from "react-dom/server";
import { RigaVotazione, type DatiRigaVotazione } from "../src/components/votazioni/RigaVotazione";
import { PAGINE_ATTIVE, hrefGruppo, hrefParlamentare, vociMenuAttive } from "../src/lib/rotte";
import { adattaTesto, LARGHEZZA_CARATTERE } from "../src/lib/emiciclo";
import { stessoNome, iniziali } from "../src/lib/nomi";
import { denominazioneAl } from "../src/lib/gruppi";
import { ANCORE } from "../src/lib/metodologia";
import token from "../src/lib/tokens.generated.json";
import { coloriToken } from "./colore";
import { DATI, OUT, id } from "./helpers";

const json = (f: string) => JSON.parse(readFileSync(path.join(DATI, f), "utf8"));
const costruito = existsSync(path.join(OUT, "index.html"));
const html = (p: string) => readFileSync(path.join(OUT, p), "utf8");
const principale = (h: string) => h.slice(h.indexOf("<main"), h.indexOf("</main>")).replace(/<!-- -->/g, "");

/* ---------- contrasto (WCAG 2.x) ---------- */
const lum = (hex: string) => {
  const c = hex.replace("#", "").match(/../g)!.map((x) => parseInt(x, 16) / 255).map((x) => (x <= 0.03928 ? x / 12.92 : ((x + 0.055) / 1.055) ** 2.4));
  return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2];
};
const contrasto = (a: string, b: string) => { const [x, y] = [lum(a), lum(b)].sort((p, q) => p - q); return (y + 0.05) / (x + 0.05); };
/** color-mix(in srgb, a p%, b) su colori esadecimali. */
const mescola = (a: string, p: number, b: string) => {
  const ca = a.replace("#", "").match(/../g)!.map((x) => parseInt(x, 16)), cb = b.replace("#", "").match(/../g)!.map((x) => parseInt(x, 16));
  return `#${ca.map((x, i) => Math.round(x * p + cb[i] * (1 - p)).toString(16).padStart(2, "0")).join("")}`;
};
// colori dei token in esadecimale (alias risolti, oklch convertito: tests/colore.ts); gli altri token come scritti
const T: Record<string, string> = { ...(token as Record<string, string>), ...coloriToken(token as Record<string, string>) };

describe("esito colorato (D-103)", () => {
  const css = readFileSync(path.join(__dirname, "..", "src", "app", "componenti.css"), "utf8");
  it("approvata con il colore favorevole, respinta con il contrario, solo dai token", () => {
    expect(css).toMatch(/\.riga-vot-esito\[data-esito="approvata"\] \{ --esito: var\(--vote-favorevole\); \}/);
    expect(css).toMatch(/\.riga-vot-esito\[data-esito="respinta"\] \{ --esito: var\(--vote-contrario\); \}/);
    expect(css).toMatch(/background: color-mix\(in srgb, var\(--esito\) 12%, var\(--surface\)\)/);
  });
  it("contrasto AA: testo --ink sul fondo dell'etichetta ≥ 4,5:1; bordo e segno sul fondo della pagina ≥ 3:1", () => {
    for (const v of ["--vote-favorevole", "--vote-contrario"]) {
      const fondo = mescola(T[v], 0.12, T["--surface"]);
      expect(contrasto(T["--ink"], fondo), v).toBeGreaterThanOrEqual(4.5);
      expect(contrasto(T[v], T["--bg"]), v).toBeGreaterThanOrEqual(3);
      expect(contrasto(T[v], fondo), v).toBeGreaterThanOrEqual(3);
    }
  });
  it("l'esito è sempre scritto, non solo colore", () => {
    const v: DatiRigaVotazione = { id: "x", ramo: "camera", data: "2026-10-01", titolo: "T", oggetto: "O", oggettoBreve: "O", esito: "respinta", fonteUri: "https://x", openpolis: false };
    const h = renderToStaticMarkup(<RigaVotazione v={v} />);
    expect(h).toMatch(/data-esito="respinta">Respinta</);
    expect(renderToStaticMarkup(<RigaVotazione v={{ ...v, esito: "approvata" }} />)).toMatch(/data-esito="approvata">Approvata</);
  });
  it("riga con la posizione del gruppo: testo scritto, nome alla data se diverso, nessun collegamento per le votazioni senza pagina", () => {
    const v: DatiRigaVotazione = { id: "x", ramo: "camera", data: "2022-11-01", titolo: "T", oggetto: "O", oggettoBreve: "O", esito: "approvata", fonteUri: "https://x", openpolis: false, conPagina: false };
    const h = renderToStaticMarkup(<RigaVotazione v={v} posizione={{ valore: "astenuto", nomeAllaData: "NOME DEL 2022" }} />);
    expect(h).toContain("Posizione del gruppo: ");
    expect(h).toContain("<strong>Astenuto</strong>");
    expect(h).toContain("Gruppo alla data: NOME DEL 2022");
    expect(h).not.toContain("riga-vot-link");
  });
});

describe("menu e rotte (D-99, B7)", () => {
  it("Gruppi e Parlamentari separati; collegamenti ai gruppi attivi, ai profili quando esistono (U4)", () => {
    expect(vociMenuAttive().map((v) => v.href)).toEqual(["/#temi", "/gruppi/", "/parlamentari/", "/votazioni/", "/cos-e-pic/"]);
    expect(hrefGruppo("g")).toBe("/gruppi/g/");
    expect(hrefGruppo("g", "t")).toBe("/gruppi/g/?tema=t#votazioni");
    expect(hrefParlamentare("x")).toBe(PAGINE_ATTIVE.parlamentare ? "/parlamentari/x/" : null);
  });
});

describe("testo centrale dell'emiciclo", () => {
  it("adattaTesto: righe entro la larghezza, al più maxRighe, corpo tra i limiti", () => {
    for (const testo of ["seggi · Misto", "seggi · Civici d'Italia – Noi Moderati", "seggi · AZIONE - ITALIA VIVA - RENEW EUROPE", "seggi · Unapalabramoltolungasenzaspazi"]) {
      for (const larghezza of [40, 60, 70]) {
        const r = adattaTesto(testo, larghezza, 7.5, 5, 3);
        expect(r.righe.length).toBeLessThanOrEqual(3);
        expect(r.fs).toBeGreaterThanOrEqual(5);
        for (const x of r.righe) expect(x.length * r.fs * LARGHEZZA_CARATTERE).toBeLessThanOrEqual(larghezza + 1e-9);
        // nessuna parola nuova: le righe, senza i puntini, sono pezzi del testo
        expect(testo.replace(/\s+/g, " ")).toContain(r.righe[0].replace("…", ""));
      }
    }
  });
  it("il nome ufficiale non si ripete se coincide con il nome breve", () => {
    expect(stessoNome("Misto", "MISTO")).toBe(true);
    expect(stessoNome("Fratelli d'Italia", "FRATELLI D'ITALIA")).toBe(true);
    expect(stessoNome("Azione", "AZIONE-POPOLARI EUROPEISTI RIFORMATORI-RENEW EUROPE")).toBe(false);
    expect(iniziali("Maria Elena", "Boschi")).toBe("MB");
  });
});

describe("nome del gruppo alla data", () => {
  it("stessa regola dell'export: periodo che contiene la data, nome attuale alla data dei dati", () => {
    for (const gid of id("gruppi")) {
      const g = json(`gruppi/${gid}.json`);
      const oggi = g.membri_oggi_alla_data;
      const attuale = denominazioneAl(g.denominazioni_alla_data, oggi, oggi);
      expect(attuale?.nome, gid).toBeTruthy();
      expect(attuale!.nome, gid).toBe(g.nome);
    }
    const home = json("home.json");
    for (const c of home.composizione_2022) {
      for (const x of c.gruppi) {
        const g = json(`gruppi/${x.gruppo_id}.json`);
        expect(denominazioneAl(g.denominazioni_alla_data, c.alla_data, g.membri_oggi_alla_data)?.nome ?? g.nome, x.gruppo_id).toBe(x.nome);
      }
    }
  });
});

describe.skipIf(!costruito)("pagine /gruppi e /gruppi/<id>", () => {
  it("/gruppi: sezioni Camera e Senato, un gruppo per file dell'export, con nome breve, sigla e seggi", () => {
    const h = principale(html("gruppi/index.html"));
    for (const ramo of ["camera", "senato"]) {
      const sez = h.slice(h.indexOf(`data-ramo="${ramo}"`));
      const attesi = id("gruppi").filter((g) => json(`gruppi/${g}.json`).ramo === ramo);
      const trovati = [...sez.slice(0, sez.indexOf("</ul>")).matchAll(/data-gruppo="([^"]+)"/g)].map((m) => m[1]);
      expect(new Set(trovati), ramo).toEqual(new Set(attesi));
    }
    for (const g of id("gruppi").map((x) => json(`gruppi/${x}.json`))) {
      expect(h).toContain(`href="/gruppi/${g.id}/"`);
      if (g.sigla) expect(h).toContain(g.sigla.replaceAll("&", "&amp;").replaceAll("'", "&#x27;"));
    }
  });

  it("/gruppi/<id>: intestazione, tre blocchi uguali ai percorsi dell'export, seggi oggi e alla costituzione", () => {
    for (const gid of id("gruppi")) {
      const g = json(`gruppi/${gid}.json`);
      const h = principale(html(`gruppi/${gid}/index.html`));
      expect(h, gid).toContain(`>${(g.nome_breve ?? g.nome).replaceAll("&", "&amp;").replaceAll("'", "&#x27;")}</h1>`);
      for (const blocco of ["dall_inizio", "entrato_dopo", "uscito"]) {
        const sez = h.slice(h.indexOf(`data-blocco="${blocco}"`));
        const fine = sez.indexOf('class="membri-blocco"', 10);
        const trovati = [...(fine > 0 ? sez.slice(0, fine) : sez.slice(0, sez.indexOf("</section>"))).matchAll(/data-persona="([^"]+)"/g)].map((m) => m[1]);
        expect(trovati, `${gid} ${blocco}`).toEqual(g.percorsi_membri.filter((p: { blocco: string }) => p.blocco === blocco).map((p: { persona_id: string }) => p.persona_id));
      }
      const finali = [...h.slice(h.indexOf('class="gruppo-numeri"')).matchAll(/data-valore-finale="(\d+)"/g)].slice(0, 2).map((m) => Number(m[1]));
      expect(finali, gid).toEqual([g.seggi, g.seggi_costituzione]);
      // gli usciti hanno sempre l'etichetta scritta (non solo il colore attenuato)
      const usciti = h.slice(h.indexOf('data-blocco="uscito"'));
      expect((usciti.match(/data-blocco="uscito" data-persona/g) ?? []).length).toBe((usciti.match(/(Uscit[oa]|Uscita dal gruppo|Mandato cessato) il/g) ?? []).length);
      // nessun collegamento ai profili finché non esistono (B7)
      if (!PAGINE_ATTIVE.parlamentare) expect(h).not.toMatch(/href="\/parlamentari\//);
    }
  });

  it("votazioni del gruppo: le principali nell'HTML (prime righe) con la posizione scritta; file di «Tutte» nella build", () => {
    for (const gid of id("gruppi")) {
      const g = json(`gruppi/${gid}.json`);
      const h = principale(html(`gruppi/${gid}/index.html`));
      const sez = h.slice(h.indexOf('id="votazioni"'));
      const righe = (sez.match(/class="riga-vot"/g) ?? []).length;
      expect(righe, gid).toBe(Math.min(7, g.posizioni_principali.length));
      expect(sez).toContain("Posizione del gruppo: ");
      expect(existsSync(path.join(OUT, "dati", g.file_posizioni_tutte)), gid).toBe(true);
    }
    expect(readdirSync(path.join(OUT, "dati", "votazioni", "catalogo")).length).toBe(readdirSync(path.join(DATI, "votazioni", "catalogo")).length);
  });
});

describe.skipIf(!costruito)("card dei temi come collegamento (D-101) e FAQ", () => {
  it("in home e in /temi ogni card è un solo collegamento a /temi/<id>/ (dalla testata, D-149); nessun pannello apribile", () => {
    for (const p of ["index.html", "temi/index.html"]) {
      const h = principale(html(p));
      for (const t of id("temi")) expect(h, `${p} ${t}`).toContain(`href="/temi/${t}/"`);
      expect(h).not.toContain("card-tema-pulsante");
      expect(h).not.toContain("pannello-tema");
    }
    for (const t of id("temi")) expect(html(`temi/${t}/index.html`)).toMatch(/id="votazioni"/);
  });
  it("le nuove ancore della Metodologia esistono e sono nell'indice (D-81)", () => {
    const m = html("cos-e-pic/index.html");
    for (const a of [ANCORE.temaNumeroVotazioni, ANCORE.votazioniPrincipaliTutte, ANCORE.gruppoMembri, ANCORE.temaPosizioni]) {
      expect(m).toMatch(new RegExp(`id="${a}"`));
    }
    for (const a of [ANCORE.voci, ANCORE.pagine]) expect(m).toContain(`href="#${a}"`);
  });
});
