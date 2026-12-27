// U2: riga di votazione nel formato unico (D-92 (c)), menu (D-92 (a)), piè di pagina (D-92 (f)), contenuti della FAQ.
import { describe, expect, it } from "vitest";
import { existsSync, readFileSync } from "node:fs";
import path from "node:path";
import { renderToStaticMarkup } from "react-dom/server";
import { RigaVotazione, NOTA_OPENPOLIS, type DatiRigaVotazione } from "../src/components/votazioni/RigaVotazione";
import { VOCI_MENU, colonnePiede, hrefVotazione, vociMenuAttive } from "../src/lib/rotte";
import { PUNTI_CARDINE } from "../src/content/faq";
import { OUT } from "./helpers";

const base: DatiRigaVotazione = {
  id: "camera_2026_0001_001", ramo: "camera", data: "2026-10-01", titolo: "Titolo ufficiale",
  oggetto: "Votazione finale DDL n. 1 – Oggetto ufficiale intero", oggettoBreve: "Oggetto breve della votazione",
  esito: "approvata", fonteUri: "https://dati.camera.it/x", openpolis: false,
};

describe("RigaVotazione (formato unico)", () => {
  const casi: [string, Partial<DatiRigaVotazione>][] = [
    ["Camera, con titolo, approvata", {}],
    ["Senato, respinta", { ramo: "senato", esito: "respinta" }],
    ["senza titolo", { titolo: null }],
    ["Openpolis", { openpolis: true }],
    ["oggetto non accorciato", { oggettoBreve: base.oggetto }],
    ["esito mancante", { esito: null }],
  ];
  for (const [nome, cambi] of casi) {
    it(nome, () => {
      const v = { ...base, ...cambi };
      const h = renderToStaticMarkup(<RigaVotazione v={v} />);
      // esito sempre scritto, mai solo colore
      expect(h).toContain(v.esito === "approvata" ? ">Approvata<" : v.esito === "respinta" ? ">Respinta<" : ">Nessun esito nella fonte<"); // D-115 (redazione, 09/11/2026)
      expect(h).toContain(v.ramo === "camera" ? ">Camera<" : ">Senato<");
      expect(h).toContain(">01/10/2026<");
      // «Fonte ↗» in una nuova scheda, con rel
      expect(h).toMatch(/<a class="link" href="https:\/\/dati\.camera\.it\/x" target="_blank" rel="noopener noreferrer">Fonte ↗/);
      // nessun <a> dentro un altro <a>
      expect(h).not.toMatch(/<a [^>]*>(?:(?!<\/a>).)*<a /);
      // titolo: quello dei dati o, senza, l'oggetto breve (nessun titolo inventato)
      expect(h).toContain(v.titolo ?? v.oggettoBreve);
      if (v.oggettoBreve !== v.oggetto) expect(h).toContain(`Oggetto ufficiale: ${v.oggetto}`);
      expect(h.includes(NOTA_OPENPOLIS)).toBe(v.openpolis);
      // con la pagina della votazione (U3) tutta la riga porta alla pagina; senza pagina (conPagina falso) nessun collegamento (B7)
      expect(hrefVotazione(v.id)).toBe(`/votazioni/${v.id}/`);
      expect(h).toContain(`href="/votazioni/${v.id}/"`);
      expect(renderToStaticMarkup(<RigaVotazione v={{ ...v, conPagina: false }} />)).not.toContain('href="/votazioni/');
    });
  }
  it("sotto il titolo del provvedimento il testo principale è l'oggetto breve", () => {
    const h = renderToStaticMarkup(<RigaVotazione v={base} mostraTitolo={false} livello={4} />);
    expect(h).toContain("<h4");
    expect(h).not.toContain("Titolo ufficiale");
    expect(h).toContain("Oggetto breve della votazione");
  });
});

describe("menu e piè di pagina (B7)", () => {
  it("voci del menu nell'ordine di D-99; compaiono solo quelle attive", () => {
    expect(VOCI_MENU.map((v) => v.etichetta)).toEqual(["Temi", "Gruppi", "Parlamentari", "Votazioni", "Cos’è PIC"]);
    expect(vociMenuAttive().map((v) => v.etichetta)).toEqual(["Temi", "Gruppi", "Parlamentari", "Votazioni", "Cos’è PIC"]);
  });
  it.skipIf(!existsSync(path.join(OUT, "index.html")))("ogni voce attiva di menu e piè di pagina porta a una pagina della build che non è un segnaposto", () => {
    const hrefs = [...vociMenuAttive().map((v) => v.href), ...colonnePiede(false, "https://example.org").flatMap((c) => c.voci.filter((v) => !v.esterna).map((v) => v.href))];
    for (const href of hrefs) {
      const p = href.split("#")[0];
      const f = path.join(OUT, p, "index.html");
      expect(existsSync(f), href).toBe(true);
      expect(readFileSync(f, "utf8"), href).not.toContain("Pagina segnaposto");
    }
    const h = readFileSync(path.join(OUT, "index.html"), "utf8");
    expect(h).toContain("progetto indipendente di");
    expect(h).not.toContain('id="domande-frequenti"');
  });
  it("GitHub nel piè di pagina solo se il repository è pubblico; colonne vuote assenti", () => {
    expect(colonnePiede(false, "https://x").flatMap((c) => c.voci).some((v) => v.etichetta === "Codice su GitHub")).toBe(false);
    expect(colonnePiede(true, "https://x").flatMap((c) => c.voci).some((v) => v.etichetta === "Codice su GitHub")).toBe(true);
    for (const c of colonnePiede(false, "https://x")) expect(c.voci.length).toBeGreaterThan(0);
  });
});

describe.skipIf(!existsSync(path.join(OUT, "cos-e-pic", "index.html")))("metodologia in breve", () => {
  it("ogni card porta a una pagina e a un'ancora che esistono (doc 18, A2)", () => {
    for (const { href } of PUNTI_CARDINE) {
      const [percorso, ancora] = href.split("#");
      const h = readFileSync(path.join(OUT, percorso, "index.html"), "utf8");
      if (ancora) expect(h, href).toMatch(new RegExp(`id="${ancora}"`));
    }
  });
});
