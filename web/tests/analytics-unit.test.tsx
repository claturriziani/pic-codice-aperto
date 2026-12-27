// @vitest-environment jsdom
// S5-04 (T5.7): helper unico degli eventi (doc 12), Do Not Track che non spegne il conteggio (D-164), configurazione di
// Umami solo in produzione, pannello «Come lo calcoliamo» senza evento. La verifica nel browser con le richieste a Umami è in analytics.test.ts.
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { readFileSync } from "node:fs";
import path from "node:path";
import {
  configUmami, sezioneDa, temaDaHref, tipoFonte, traccia, tracciaCambi, tracciaClicLink,
} from "@/lib/analytics";
import { MethodNote } from "@/components/ui/MethodNote";
import { OUT } from "./helpers";

let eventi: [string, unknown][];
beforeEach(() => {
  eventi = [];
  window.umami = { track: (e, d) => { eventi.push([e, d]); } };
  Object.defineProperty(window.navigator, "doNotTrack", { value: null, configurable: true });
});
afterEach(() => { cleanup(); delete window.umami; vi.restoreAllMocks(); });

describe("configurazione di Umami", () => {
  const env = { NEXT_PUBLIC_UMAMI_WEBSITE_ID: "abc", NEXT_PUBLIC_UMAMI_SRC: "https://cloud.umami.is/script.js" };
  it("solo in produzione e con le due variabili", () => {
    expect(configUmami(env, false)).toBeNull();
    expect(configUmami({ ...env, NEXT_PUBLIC_UMAMI_WEBSITE_ID: "" }, true)).toBeNull();
    expect(configUmami({ ...env, NEXT_PUBLIC_UMAMI_SRC: undefined }, true)).toBeNull();
    expect(configUmami({ ...env, NEXT_PUBLIC_UMAMI_SRC: "http://cloud.umami.is/script.js" }, true)).toBeNull();
    expect(configUmami(env, true)).toEqual({ websiteId: "abc", src: env.NEXT_PUBLIC_UMAMI_SRC, dominio: "www.parlamentoinchiaro.it" });
  });
  it("la build di sviluppo e staging (web/out) non contiene lo script", () => {
    const html = readFileSync(path.join(OUT, "index.html"), "utf8");
    expect(html).not.toMatch(/data-website-id|umami\.is/);
  });
});

describe("helper traccia", () => {
  it("manda l'evento con le proprietà", () => {
    traccia("ramo_cambiato", { valore: "camera" });
    expect(eventi).toEqual([["ramo_cambiato", { valore: "camera" }]]);
  });
  it("Do Not Track e Global Privacy Control non spengono il conteggio (D-164)", () => {
    Object.defineProperty(window.navigator, "doNotTrack", { value: "1", configurable: true });
    Object.defineProperty(window.navigator, "globalPrivacyControl", { value: true, configurable: true });
    traccia("ramo_cambiato", { valore: "camera" });
    Object.defineProperty(window.navigator, "globalPrivacyControl", { value: undefined, configurable: true });
    expect(eventi).toEqual([["ramo_cambiato", { valore: "camera" }]]);
  });
  it("senza Umami e con un errore di Umami non rompe la pagina", () => {
    delete window.umami;
    expect(() => traccia("ricerca", { lunghezza: 3, n_risultati: 1 })).not.toThrow();
    window.umami = { track: () => { throw new Error("x"); } };
    expect(() => traccia("ricerca", { lunghezza: 3, n_risultati: 1 })).not.toThrow();
  });
  it("cambio di ramo con gli altri filtri azzerati: un solo evento ramo_cambiato", () => {
    tracciaCambi({ ramo: "senato", gruppo: null, partito: null });
    tracciaCambi({ tema: "sanita" });
    tracciaCambi({ esito: null });
    expect(eventi).toEqual([
      ["ramo_cambiato", { valore: "senato" }],
      ["filtro_usato", { pagina: "home", filtro: "tema", valore: "sanita" }],
      ["filtro_usato", { pagina: "home", filtro: "esito", valore: "tutti" }],
    ]);
  });
});

describe("collegamenti", () => {
  it("tipo della fonte di Camera e Senato", () => {
    expect(tipoFonte("http://dati.camera.it/ocd/votazione.rdf/vs19_103_052")).toBe("votazione");
    expect(tipoFonte("http://dati.senato.it/votazione/57-1-2")).toBe("votazione");
    expect(tipoFonte("http://dati.camera.it/ocd/attocamera.rdf/ac19_1234")).toBe("atto");
    expect(tipoFonte("http://dati.senato.it/ddl/56789")).toBe("atto");
    expect(tipoFonte("http://dati.camera.it/ocd/deputato.rdf/d300001_19")).toBe("scheda");
    expect(tipoFonte("http://dati.senato.it/senatore/32578")).toBe("scheda");
    expect(tipoFonte("https://documenti.camera.it/leg19/resoconti/assemblea/html/sed0001/stenografico.htm")).toBe("resoconto");
    expect(tipoFonte("https://www.senato.it/guida-al-sito/avviso-legale")).toBe("condizioni");
    expect(tipoFonte("https://www.linkedin.com/in/x")).toBeNull();
    expect(tipoFonte("/temi/sanita/")).toBeNull();
  });
  it("tema e sezione: mai lo slug di una persona", () => {
    expect(temaDaHref("/temi/sanita/")).toBe("sanita");
    expect(temaDaHref("/temi/")).toBeNull();
    expect(temaDaHref("/gruppi/camera_gr1/")).toBeNull();
    expect(sezioneDa("/parlamentari/adolfo-urso/")).toBe("parlamentari");
    expect(sezioneDa("/")).toBe("home");
  });
  it("clic: fonte, tema dal menu o dalla pagina, segnalazione", () => {
    document.body.innerHTML = `
      <header><nav aria-label="Principale"><a id="m" href="/temi/sanita/">Sanità</a></nav></header>
      <main><a id="t" href="/temi/lavoro/">Lavoro</a><a id="f" href="http://dati.senato.it/ddl/1">Fonte ↗</a>
      <a id="s" href="/segnala/">Segnala un errore</a><a id="p" href="/parlamentari/adolfo-urso/">Urso</a></main>`;
    for (const id of ["m", "t", "f", "s", "p"]) tracciaClicLink(document.getElementById(id) as HTMLAnchorElement);
    expect(eventi).toEqual([
      ["tema_aperto", { tema: "sanita", origine: "menu" }],
      ["tema_aperto", { tema: "lavoro", origine: "home" }],
      ["fonte_aperta", { tipo: "atto" }],
      ["segnalazione_aperta", { pagina: "home" }],
    ]);
  });
});

describe("«Come lo calcoliamo»", () => {
  it("l'apertura non manda eventi (metodologia_aperta tolto, D-164)", () => {
    render(<MethodNote titolo="Presenza" cosaVedi="x" ancora="parlamentare-presenza" />);
    fireEvent.click(screen.getByRole("button", { name: "Come lo calcoliamo" }));
    expect(screen.getByRole("dialog")).toBeTruthy();
    expect(eventi).toEqual([]);
  });
});
