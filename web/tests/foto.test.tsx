// @vitest-environment jsdom
// D-150: foto ufficiali dei parlamentari dagli indirizzi di Camera e Senato. Ogni foto ha la didascalia con il link alle
// condizioni d'uso del ramo; se manca o non si carica restano le iniziali (mai uno spazio vuoto).
import { afterEach, describe, expect, it } from "vitest";
import { cleanup, fireEvent, render } from "@testing-library/react";
import { existsSync, readFileSync, readdirSync } from "node:fs";
import path from "node:path";
import { DidascaliaFoto, FotoParlamentare, FotoProfilo } from "@/components/FotoParlamentare";
import { FONTE_FOTO } from "@/content/foto";
import { ESITI_CON_FOTO, leggiCsv } from "@/lib/foto";
import { DATI, OUT, WEB } from "./helpers";

afterEach(cleanup);

const RADICE = path.resolve(WEB, "..");
const FILE = path.join(RADICE, "data", "mappature", "foto_parlamentari.csv");
const mappa = leggiCsv(readFileSync(FILE, "utf8"));
const URL_CAMERA = "https://documenti.camera.it/_dati/leg19/schededeputatinuovosito/fotoDefinitivo/big/d308929.jpg";

describe("mappatura data/mappature/foto_parlamentari.csv", () => {
  const persone = new Map(leggiCsv(readFileSync(path.join(RADICE, "data", "processed", "open", "persone.csv"), "utf8")).map((p) => [p.id, p]));
  it("una riga per persona, in https o copia locale del Senato, con fonte, condizioni del ramo e data di verifica", () => {
    expect(new Set(mappa.map((r) => r.persona_id)).size).toBe(mappa.length);
    for (const r of mappa) {
      const p = persone.get(r.persona_id);
      expect(p, r.persona_id).toBeDefined();
      expect(r.fonte_uri, r.persona_id).toBe(r.ramo === "camera" ? p!.uri_camera : p!.uri_senato);
      expect(r.url_foto, r.persona_id).toMatch(r.ramo === "senato" ? /^(https:\/\/www\.senato\.it\/|\/foto\/senato\/)/ : /^https:\/\//);
      expect(r.condizioni_uri, r.persona_id).toBe(FONTE_FOTO[r.ramo as "camera" | "senato"].condizioni);
      expect(r.condizioni_testo, r.persona_id).not.toBe("");
      expect(r.verificato_il, r.persona_id).toMatch(/^\d{4}-\d{2}-\d{2}$/);
    }
  });
  it("l'URL della foto contiene l'id ufficiale della persona (nessun abbinamento per nome)", () => {
    for (const r of mappa) {
      const id = r.fonte_uri.match(r.ramo === "camera" ? /\/d(\d+)_19$/ : /\/senatore\/(\d+)$/)![1];
      expect(r.url_foto, r.persona_id).toContain(r.ramo === "camera" ? `/d${id}.jpg` : `/${id.padStart(8, "0")}.jpg`);
    }
  });
});

describe("copie del Senato (D-151)", () => {
  const CARTELLA = path.join(WEB, "public", "foto", "senato");
  it("ogni copia della mappatura esiste in web/public/foto/senato ed è un JPEG completo; nessun file in più", () => {
    const copie = mappa.filter((r) => r.esito === "copia_identica_file_ufficiale");
    expect(copie.length).toBeGreaterThan(0);
    for (const r of copie) {
      const b = readFileSync(path.join(WEB, "public", r.url_foto));
      expect(b.subarray(0, 2).toString("hex"), r.persona_id).toBe("ffd8");
      expect(b.length, r.persona_id).toBeGreaterThan(1000);
    }
    expect(readdirSync(CARTELLA).filter((f) => f.endsWith(".jpg")).sort()).toEqual(copie.map((r) => path.basename(r.url_foto)).sort());
  });
  it("solo gli esiti con foto danno una foto; le altre righe del Senato restano con le iniziali", () => {
    for (const r of mappa) if (!(ESITI_CON_FOTO as readonly string[]).includes(r.esito)) expect(r.ramo, r.persona_id).toBe("senato");
  });
});

describe("didascalia e fallback", () => {
  it("didascalia di un ramo: fonte e link alle condizioni d'uso; la licenza solo per il Senato (avviso legale)", () => {
    const c = render(<DidascaliaFoto rami={["camera"]} />).container;
    expect(c.textContent).toBe("Foto: Camera dei deputati · condizioni d’uso\u00a0↗");
    expect(c.querySelector('a[data-condizioni="camera"]')!.getAttribute("href")).toBe(FONTE_FOTO.camera.condizioni);
    expect(c.textContent).not.toMatch(/licenz|CC/i);
    cleanup();
    const s = render(<DidascaliaFoto rami={["senato"]} />).container;
    expect(s.textContent).toBe("Foto: Senato della Repubblica · CC BY · condizioni d’uso\u00a0↗");
    expect(s.querySelector('a[data-condizioni="senato"]')!.getAttribute("href")).toBe(FONTE_FOTO.senato.condizioni);
  });
  it("didascalia delle liste: i due rami, due link", () => {
    const c = render(<DidascaliaFoto rami={["camera", "senato"]} />).container;
    expect(c.textContent).toContain("Foto: Camera dei deputati e Senato della Repubblica · condizioni d’uso:");
    expect([...c.querySelectorAll("a[data-condizioni]")].map((a) => a.getAttribute("href"))).toEqual([FONTE_FOTO.camera.condizioni, FONTE_FOTO.senato.condizioni]);
  });
  it("profilo: foto intera con alt, referrer non inviato e didascalia; all'errore le iniziali", () => {
    const c = render(<FotoProfilo nome="Aboubakar" cognome="Soumahoro" url={URL_CAMERA} ramo="camera" />).container;
    const img = c.querySelector("img")!;
    expect(img.getAttribute("alt")).toBe("Foto ufficiale di Aboubakar Soumahoro");
    expect(img.getAttribute("referrerpolicy")).toBe("no-referrer");
    expect(c.querySelector("figcaption a[data-condizioni='camera']")).not.toBeNull();
    fireEvent.error(img);
    expect(c.querySelector("img")).toBeNull();
    expect(c.querySelector("figcaption")).toBeNull();
    expect(c.querySelector(".avatar.profilo-iniziali")!.textContent).toBe("AS");
  });
  it("senza foto: le iniziali di oggi; nelle liste foto lazy e decorativa, all'errore le iniziali", () => {
    expect(render(<FotoProfilo nome="Ada" cognome="Lopreiato" url={null} ramo="senato" />).container.querySelector(".avatar")!.textContent).toBe("AL");
    cleanup();
    const c = render(<FotoParlamentare nome="Ada" cognome="Lopreiato" url="https://www.senato.it/leg/19/Immagini/Senatori/00036404.jpg" classeIniziali="membro-iniziali" classeFoto="membro-foto" lazy />).container;
    const img = c.querySelector("img")!;
    expect(img.getAttribute("loading")).toBe("lazy");
    expect(img.getAttribute("alt")).toBe("");
    fireEvent.error(img);
    expect(c.querySelector(".membro-iniziali")!.textContent).toBe("AL");
  });
});

const costruito = existsSync(path.join(OUT, "parlamentari", "aboubakar-soumahoro", "index.html"));
describe.skipIf(!costruito)("foto nella build", () => {
  const html = (p: string) => readFileSync(path.join(OUT, p), "utf8").replaceAll("<!-- -->", "");
  const principale = (h: string) => h.slice(h.indexOf("<main"), h.indexOf("</main>"));
  const conFoto = new Map(mappa.filter((r) => (ESITI_CON_FOTO as readonly string[]).includes(r.esito)).map((r) => [r.persona_id, r]));
  it("profili: con la foto mappata figura, alt e didascalia con le condizioni del ramo; senza, l'avatar con le iniziali", () => {
    const profili = readdirSync(path.join(DATI, "parlamentari")).filter((f) => f.endsWith(".json") && f !== "index.json" && !/-senza-tema/.test(f)).map((f) => f.slice(0, -5));
    for (const s of profili) {
      const h = principale(html(`parlamentari/${s}/index.html`));
      const r = conFoto.get(s);
      if (!r) { expect(h, s).toContain('class="avatar profilo-iniziali"'); expect(h, s).not.toMatch(/<img/); continue; }
      expect(h, s).toContain(`src="${r.url_foto}"`);
      expect(h, s).toMatch(/alt="Foto ufficiale di [^"]+"/);
      expect(h, s).toContain("data-didascalia-foto");
      expect(h, s).toContain(`href="${FONTE_FOTO[r.ramo as "camera" | "senato"].condizioni}"`);
    }
  });
  it("/parlamentari e pagine dei gruppi: una sola didascalia con i link alle condizioni sotto l'elenco", () => {
    const p = principale(html("parlamentari/index.html"));
    expect((p.match(/data-didascalia-foto/g) ?? []).length).toBe(1);
    for (const r of ["camera", "senato"] as const) expect(p).toContain(`href="${FONTE_FOTO[r].condizioni}"`);
    for (const d of readdirSync(path.join(OUT, "gruppi"), { withFileTypes: true }).filter((x) => x.isDirectory())) {
      const g = principale(html(`gruppi/${d.name}/index.html`));
      expect((g.match(/data-didascalia-foto/g) ?? []).length, d.name).toBe(1);
    }
  });
});
