// Foto dei parlamentari (D-150, D-151): indirizzi da data/mappature/foto_parlamentari.csv, letti in fase di build (solo
// lato server). Camera: indirizzo ufficiale, il browser del visitatore la carica dal sito della Camera. Senato (D-151): copia
// identica del file ufficiale in web/public/foto/senato/, servita dal sito. Righe con un altro esito: nessuna foto (iniziali).
// Condizioni d'uso: avvisi legali dei due rami (testo nelle didascalie, content/foto.ts).
import { existsSync, readFileSync } from "node:fs";
import path from "node:path";
import type { Ramo } from "@/types/data";

export const FILE_FOTO = path.resolve(process.cwd(), "..", "data", "mappature", "foto_parlamentari.csv");

export interface Foto { url: string; ramo: Ramo }

/** Righe di un CSV con campi tra virgolette (RFC 4180, virgolette raddoppiate). */
export function leggiCsv(testo: string): Record<string, string>[] {
  const righe: string[][] = [];
  let campo = "", riga: string[] = [], virgolette = false;
  for (let i = 0; i < testo.length; i++) {
    const c = testo[i];
    if (virgolette) {
      if (c === '"' && testo[i + 1] === '"') { campo += '"'; i++; }
      else if (c === '"') virgolette = false;
      else campo += c;
    } else if (c === '"') virgolette = true;
    else if (c === ",") { riga.push(campo); campo = ""; }
    else if (c === "\n" || c === "\r") {
      if (c === "\r" && testo[i + 1] === "\n") i++;
      riga.push(campo); campo = "";
      if (riga.some((x) => x !== "")) righe.push(riga);
      riga = [];
    } else campo += c;
  }
  if (campo !== "" || riga.length) { riga.push(campo); righe.push(riga); }
  const [testa, ...corpo] = righe;
  return corpo.map((r) => Object.fromEntries(testa.map((k, i) => [k, r[i] ?? ""])));
}

/** Esiti della mappatura con una foto da mostrare; gli altri (file vuoto, non salvato, non servito) danno le iniziali. */
export const ESITI_CON_FOTO = ["ok_head_200_image", "copia_identica_file_ufficiale"] as const;
const valido = (url: string) => url.startsWith("https://") || /^\/foto\/senato\/\d{8}\.jpg$/.test(url);

let cache: Map<string, Foto> | undefined;

/** persona_id → foto. Senza il file (per esempio nei test con dati ridotti) nessuna foto: il sito mostra le iniziali. */
export function mappaFoto(): Map<string, Foto> {
  if (cache) return cache;
  cache = new Map();
  if (!existsSync(FILE_FOTO)) return cache;
  for (const r of leggiCsv(readFileSync(FILE_FOTO, "utf8"))) {
    if (!valido(r.url_foto) || !(ESITI_CON_FOTO as readonly string[]).includes(r.esito) || (r.ramo !== "camera" && r.ramo !== "senato")) continue;
    cache.set(r.persona_id, { url: r.url_foto, ramo: r.ramo });
  }
  return cache;
}

export const fotoDi = (personaId: string): Foto | null => mappaFoto().get(personaId) ?? null;
