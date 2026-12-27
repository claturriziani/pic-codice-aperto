// Lettura dei JSON del sito (data/processed/site/) in fase di build, solo lato server.
// Se un file atteso manca o è illeggibile la build fallisce con il nome del file (niente pagine vuote online).
// Cartella dati: ../data/processed/site, oppure PIC_DATI_DIR (usata dai test).
import { existsSync, readdirSync, readFileSync } from "node:fs";
import path from "node:path";
import type {
  Busta, BloccoIndiceVotazioni, Immunita, IndiceVotazioni, IndiceMozioni, IndiceParlamentari, Meta, PaginaCoalizione, PaginaGruppo, PaginaPartito,
  PaginaRamo, PaginaTema, PaginaVotazione, Parlamentare, Ramo, SezioneImmunita, Home,
} from "@/types/data";
import { SCHEMA_VERSIONE } from "@/types/data";

export const DIR_DATI = process.env.PIC_DATI_DIR
  ? path.resolve(process.env.PIC_DATI_DIR)
  : path.resolve(process.cwd(), "..", "data", "processed", "site");

export class ErroreDati extends Error {
  constructor(messaggio: string) {
    super(`[dati] ${messaggio}`);
    this.name = "ErroreDati";
  }
}

let meta: Meta | undefined;

function leggiGrezzo<T>(relativo: string): T {
  const file = path.join(DIR_DATI, relativo);
  if (!existsSync(file)) throw new ErroreDati(`file mancante: ${relativo} (cercato in ${file}). Rigenerare l'export: uv run etl/run.py --step export`);
  try {
    return JSON.parse(readFileSync(file, "utf8")) as T;
  } catch (e) {
    throw new ErroreDati(`file non leggibile: ${relativo} (${(e as Error).message})`);
  }
}

/** meta.json, con il controllo su `run_controlli` e `aggiornato_il` (formati validi, versione dello schema attesa). */
export function leggiMeta(): Meta {
  if (meta) return meta;
  const m = leggiGrezzo<Meta>("meta.json");
  if (m.schema_versione !== SCHEMA_VERSIONE) {
    throw new ErroreDati(`meta.json: schema_versione ${m.schema_versione}, attesa ${SCHEMA_VERSIONE}. Rigenerare web/src/types/data.ts (uv run python etl/export_schema.py)`);
  }
  if (typeof m.run_controlli !== "string" || !/^\d{8}T\d{6}$/.test(m.run_controlli)) {
    throw new ErroreDati(`meta.json: run_controlli mancante o in formato non valido (${JSON.stringify(m.run_controlli)}); atteso AAAAMMGGTHHMMSS`);
  }
  if (typeof m.aggiornato_il !== "string" || !/^\d{4}-\d{2}-\d{2}$/.test(m.aggiornato_il) || Number.isNaN(Date.parse(m.aggiornato_il))) {
    throw new ErroreDati(`meta.json: aggiornato_il mancante o non valido (${JSON.stringify(m.aggiornato_il)}); atteso AAAA-MM-GG`);
  }
  meta = m;
  return m;
}

/** Legge un file e verifica che venga dallo stesso run dei controlli di meta.json. */
export function leggi<T extends Partial<Busta>>(relativo: string): T {
  const m = leggiMeta();
  const d = leggiGrezzo<T>(relativo);
  if (d.run_controlli !== undefined && d.run_controlli !== m.run_controlli) {
    throw new ErroreDati(`${relativo}: run_controlli ${d.run_controlli} diverso da meta.json (${m.run_controlli}); l'export è incoerente`);
  }
  return d;
}

/** Id (nome del file senza .json) dei file di una cartella, in ordine alfabetico. */
export function elencaId(cartella: string, escludi: string[] = ["index"]): string[] {
  const dir = path.join(DIR_DATI, cartella);
  if (!existsSync(dir)) throw new ErroreDati(`cartella mancante: ${cartella} (cercata in ${dir})`);
  const id = readdirSync(dir)
    .filter((f) => f.endsWith(".json"))
    .map((f) => f.slice(0, -5))
    .filter((f) => !escludi.includes(f))
    .sort();
  if (id.length === 0) throw new ErroreDati(`cartella vuota: ${cartella}`);
  return id;
}

// Cartella dei temi: i temi sono i file temi/<tema>.json (le sottocartelle contengono le posizioni).
export const elencaTemi = () => elencaId("temi");
export const elencaPartiti = () => elencaId("partiti");
export const elencaGruppi = () => elencaId("gruppi");
export const elencaCoalizioni = () => elencaId("coalizioni");
/** File dei voti nelle votazioni senza tema, accanto ai profili (parlamentari/<id>-senza-tema[-<anno>].json): non sono pagine. */
export const FILE_SENZA_TEMA = /-senza-tema(-\d{4})?$/;
export const elencaParlamentari = () => elencaId("parlamentari").filter((id) => !FILE_SENZA_TEMA.test(id));
/** Pagine di votazione: principali e sulle immunità (D-71). */
export const elencaVotazioni = () => elencaId("votazioni");
export const RAMI: Ramo[] = ["camera", "senato"];

export const leggiHome = () => leggi<Home>("home.json");
export const leggiTema = (id: string) => leggi<PaginaTema>(`temi/${id}.json`);
export const leggiPartito = (id: string) => leggi<PaginaPartito>(`partiti/${id}.json`);
export const leggiGruppo = (id: string) => leggi<PaginaGruppo>(`gruppi/${id}.json`);
export const leggiCoalizione = (id: string) => leggi<PaginaCoalizione>(`coalizioni/${id}.json`);
export const leggiRamo = (ramo: Ramo) => leggi<PaginaRamo>(`rami/${ramo}.json`);
export const leggiParlamentare = (slug: string) => leggi<Parlamentare>(`parlamentari/${slug}.json`);
export const leggiIndiceParlamentari = () => leggi<IndiceParlamentari>("parlamentari/index.json");
export const leggiVotazione = (id: string) => leggi<PaginaVotazione>(`votazioni/${id}.json`);
export const leggiIndiceMozioni = () => leggi<IndiceMozioni>("sezioni/mozioni.json");
export const leggiImmunita = () => leggi<SezioneImmunita>("sezioni/immunita.json");
export type { Immunita };


let verificata: Meta | undefined;

/**
 * Controlli sull'intero export (una volta per processo). Le cartelle si enumerano dal disco, quindi un file
 * cancellato sparirebbe in silenzio: l'elenco atteso viene dagli indici e dai conteggi di meta.json.
 */
export function verificaEsportazione(): Meta {
  if (verificata) return verificata;
  const m = leggiMeta();
  for (const f of ["home.json", "votazioni/index.json", "affinita.json", "sezioni/mozioni.json", "sezioni/immunita.json", "rami/camera.json", "rami/senato.json"]) {
    leggi(f);
  }
  const mancanti = (nome: string, attesi: Iterable<string>, presenti: string[]) => {
    const ci = new Set(presenti);
    const no = [...new Set(attesi)].filter((x) => !ci.has(x));
    if (no.length) throw new ErroreDati(`${nome}: file mancanti ${no.slice(0, 5).join(", ")}${no.length > 5 ? ` (+${no.length - 5})` : ""}`);
  };
  const parlamento = m.conteggi.find((c) => c.ramo === "parlamento");
  if (!parlamento) throw new ErroreDati("meta.json: conteggi del Parlamento mancanti");

  const persone = leggiIndiceParlamentari().parlamentari;
  const files = elencaParlamentari();
  mancanti("parlamentari/", persone.map((p) => p.id), files);
  if (files.length !== persone.length) throw new ErroreDati(`parlamentari/: ${files.length} profili, parlamentari/index.json ne elenca ${persone.length}`);
  if (persone.length !== parlamento.n_persone) throw new ErroreDati(`parlamentari/index.json: ${persone.length} voci, meta.json ne indica ${parlamento.n_persone}`);
  mancanti("partiti/", persone.map((p) => p.partito_id).filter((x): x is string => !!x), elencaPartiti());
  mancanti("gruppi/", persone.map((p) => p.gruppo_id).filter((x): x is string => !!x), elencaGruppi());
  mancanti("gruppi/", RAMI.flatMap((r) => leggiRamo(r).gruppi.map((g) => g.id)), elencaGruppi());

  const temi = elencaTemi();
  mancanti("temi/", leggiHome().heatmap.map((c) => c.tema_id), temi);
  // il numero dei temi non è fissato nel codice (la classificazione può cambiare, D-67): basta che ogni tema citato abbia il suo file

  const nominate = [
    ...leggi<IndiceVotazioni>("votazioni/index.json").blocchi.flatMap((b) =>
      leggi<BloccoIndiceVotazioni>(b.file).provvedimenti.flatMap((p) => p.votazioni.map((v) => v.id))),
    ...leggiImmunita().votazioni.map((i) => i.votazione.id),
  ];
  mancanti("votazioni/", nominate, elencaVotazioni());
  const attese = parlamento.n_votazioni_principali + parlamento.n_votazioni_immunita;
  const votazioni = elencaVotazioni().length;
  if (votazioni !== attese) throw new ErroreDati(`votazioni/: ${votazioni} pagine, meta.json ne indica ${attese} (principali + immunità)`);

  verificata = m;
  return m;
}
