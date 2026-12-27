// Regola del testo breve delle votazioni per la Metodologia (U5): l'elenco delle formule si legge da etl/config.py
// (TESTO_BREVE_FORMULE_INTERE, TESTO_BREVE_FORMULE, TESTO_BREVE_MIN_PAROLE), gli esempi dall'export. Nessun testo della
// redazione nell'elenco: sono le descrizioni scritte nel file di configurazione dell'ETL. Solo lato server, in build.
import { readFileSync } from "node:fs";
import path from "node:path";
import { ErroreDati, leggi } from "./data";

export const CONFIG_ETL = path.resolve(process.cwd(), "..", "etl", "config.py");

export interface FormulaTestoBreve { nome: string; descrizione: string }
export interface RegolaTestoBreve { intere: FormulaTestoBreve[]; inizio: FormulaTestoBreve[]; minParole: number }

function blocco(sorgente: string, nome: string): FormulaTestoBreve[] {
  const inizio = sorgente.indexOf(`${nome}: list[dict[str, str]] = [`);
  if (inizio < 0) throw new ErroreDati(`etl/config.py: ${nome} non trovato (Metodologia, «Testo breve delle votazioni»)`);
  const fine = sorgente.indexOf("\n]", inizio);
  const testo = sorgente.slice(inizio, fine);
  const voci = [...testo.matchAll(/\{"nome":\s*"([^"]+)"[\s\S]*?"descrizione":\s*"((?:[^"\\]|\\.)*)"\}/g)].map((m) => ({ nome: m[1], descrizione: m[2] }));
  const attese = (testo.match(/\{"nome":/g) ?? []).length;
  if (voci.length === 0 || voci.length !== attese) throw new ErroreDati(`etl/config.py: ${nome}, lette ${voci.length} formule su ${attese}`);
  return voci;
}

export function regolaTestoBreve(sorgente = readFileSync(CONFIG_ETL, "utf8")): RegolaTestoBreve {
  const min = /^TESTO_BREVE_MIN_PAROLE\s*=\s*(\d+)/m.exec(sorgente);
  if (!min) throw new ErroreDati("etl/config.py: TESTO_BREVE_MIN_PAROLE non trovato");
  return { intere: blocco(sorgente, "TESTO_BREVE_FORMULE_INTERE"), inizio: blocco(sorgente, "TESTO_BREVE_FORMULE"), minParole: Number(min[1]) };
}

interface VotazioneArchivio { id: string; tipo: string; oggetto: string | null; oggetto_breve: string | null; data: string; ramo: string }
interface IndiceArchivio { blocchi: { file: string; ramo: string }[] }
export interface EsempioTestoBreve { id: string; data: string; ramo: string; oggetto: string; breve: string }

/**
 * Due esempi reali, il primo che si trova nell'archivio (ordine dei blocchi): un voto finale della Camera con la formula
 * intera e un emendamento con l'intestazione tolta. Se l'export non ne ha più, la build si ferma.
 */
export function esempiTestoBreve(): { finale: EsempioTestoBreve; emendamento: EsempioTestoBreve } {
  const indice = leggi<IndiceArchivio & { run_controlli?: string }>("votazioni/archivio/index.json");
  let finale: EsempioTestoBreve | undefined, emendamento: EsempioTestoBreve | undefined;
  for (const b of indice.blocchi) {
    if (b.ramo !== "camera") continue;
    const f = leggi<{ run_controlli?: string; votazioni: VotazioneArchivio[] }>(b.file);
    for (const v of f.votazioni) {
      if (!v.oggetto || !v.oggetto_breve || v.oggetto === v.oggetto_breve) continue;
      const e = { id: v.id, data: v.data, ramo: v.ramo, oggetto: v.oggetto, breve: v.oggetto_breve };
      if (!finale && v.oggetto_breve === "Votazione finale") finale = e;
      if (!emendamento && v.tipo === "emendamento") emendamento = e;
    }
    if (finale && emendamento) break;
  }
  if (!finale || !emendamento) throw new ErroreDati("Metodologia, «Testo breve delle votazioni»: esempi non trovati nell'archivio delle votazioni");
  return { finale, emendamento };
}
