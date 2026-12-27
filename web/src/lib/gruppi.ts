// Dati delle pagine /gruppi e /gruppi/<id> (U2b), preparati in fase di build. Tutto viene dall'export: membri e blocchi
// (percorsi_membri, D-100), nomi alla data (denominazioni_alla_data), posizioni sulle votazioni principali e file delle
// posizioni su tutte le votazioni (caricati solo su richiesta). Il sito non ricalcola nessuna metrica (B10).
import type { BloccoCatalogo, DenominazioneAllaData, PaginaGruppo, Posizione, Ramo } from "@/types/data";
import { ErroreDati, elencaGruppi, elencaTemi, leggi, leggiGruppo, leggiMeta, leggiParlamentare, leggiTema, leggiVotazione } from "./data";
import { hrefGruppo, hrefParlamentare } from "./rotte";
import type { DatiRigaVotazione } from "@/components/votazioni/RigaVotazione";

export const NOME_RAMO_LUNGO: Record<Ramo, string> = { camera: "Camera dei deputati", senato: "Senato della Repubblica" };

/** Nome del gruppo alla data d (stessa regola di etl/export_sito.denominazione_al): il periodo che contiene d; alla data dei dati, il nome attuale. */
export function denominazioneAl(periodi: DenominazioneAllaData[], d: string, oggi: string): DenominazioneAllaData | null {
  if (d >= oggi) {
    const attuali = periodi.filter((p) => p.origine === "attuale" || (p.origine === "denominazione" && p.data_fine === null));
    if (attuali.length) return attuali[attuali.length - 1];
  }
  const dentro = periodi.filter((p) => p.data_inizio !== null && p.data_inizio <= d && (p.data_fine === null || p.data_fine >= d));
  return dentro.length ? dentro[dentro.length - 1] : null;
}

/* ---------- elenco /gruppi ---------- */

export interface VoceGruppo { id: string; ramo: Ramo; breve: string; nome: string; sigla: string | null; seggi: number; href: string | null }

/** Gruppi per ramo, in ordine alfabetico del nome breve (D-89). */
export function leggiElencoGruppi(): Record<Ramo, VoceGruppo[]> {
  const out: Record<Ramo, VoceGruppo[]> = { camera: [], senato: [] };
  for (const id of elencaGruppi()) {
    const g = leggiGruppo(id);
    out[g.ramo].push({ id, ramo: g.ramo, breve: g.nome_breve ?? g.nome, nome: g.nome, sigla: g.sigla, seggi: g.seggi, href: hrefGruppo(id) });
  }
  for (const r of Object.keys(out) as Ramo[]) out[r].sort((a, b) => a.breve.localeCompare(b.breve, "it") || a.id.localeCompare(b.id));
  return out;
}

/* ---------- pagina del gruppo ---------- */

export interface AltroGruppo {
  id: string; breve: string; href: string | null;
  /** Nome ufficiale del gruppo alla data del passaggio, se diverso da quello di oggi (U2b: nomi corretti alla data). */
  nomeAllaData: string | null;
}
export interface Membro {
  id: string;
  nome: string;
  cognome: string;
  /** genere dalla fonte ("M", "F"), per «Entrato/Entrata», «Uscito/Uscita»; null = forma neutra. */
  genere: string | null;
  href: string | null;
  blocco: "dall_inizio" | "entrato_dopo" | "uscito";
  ingresso: string;
  provenienza: AltroGruppo | null;
  uscita: string | null;
  destinazione: AltroGruppo | null;
  mandatoCessato: string | null;
}

/** Riga di votazione del gruppo: formato unico più la posizione del gruppo e il nome del gruppo alla data. */
export interface VotazioneGruppo extends DatiRigaVotazione {
  tema: string | null;
  posizione: Posizione | null;
  /** Nome del gruppo alla data del voto, solo se diverso da quello di oggi. */
  nomeAllaData: string | null;
  /**
   * Voti dei membri del soggetto nella votazione (posizioni_gruppi / posizioni_partiti di votazioni/<id>.json), per la barra
   * di «Come ha votato» (A2). Solo per le votazioni principali; assente per «Tutte le votazioni» (il file delle posizioni
   * non ha i conteggi) e null se il soggetto non è nel file della votazione.
   */
  conteggi?: ConteggiVoti | null;
}

/** Conteggi dei voti di un soggetto in una votazione (stessi campi di PosizioneSoggetto). */
export interface ConteggiVoti { favorevoli: number; astenuti: number; contrari: number; non_votanti: number; assenti: number; missione: number }

/**
 * Conteggi per soggetto delle votazioni principali, letti una volta per votazione (cache di processo): solo i numeri di
 * posizioni_gruppi e posizioni_partiti, non i voti individuali. Nessun ricalcolo (B10).
 */
const cacheConteggi = new Map<string, Map<string, ConteggiVoti>>();
export function conteggiVotazione(votazioneId: string, tipo: "gruppo" | "partito", soggettoId: string): ConteggiVoti | null {
  let m = cacheConteggi.get(votazioneId);
  if (!m) {
    const v = leggiVotazione(votazioneId);
    m = new Map();
    for (const [t, righe] of [["gruppo", v.posizioni_gruppi], ["partito", v.posizioni_partiti]] as const) {
      for (const r of righe) {
        m.set(`${t}:${r.soggetto_id}`, { favorevoli: r.favorevoli, astenuti: r.astenuti, contrari: r.contrari, non_votanti: r.non_votanti, assenti: r.assenti, missione: r.missione });
      }
    }
    cacheConteggi.set(votazioneId, m);
  }
  return m.get(`${tipo}:${soggettoId}`) ?? null;
}

export interface DatiGruppo {
  id: string;
  ramo: Ramo;
  breve: string;
  nome: string;
  sigla: string | null;
  data_inizio: string | null;
  fonte_uri: string | null;
  seggi: number;
  seggi_alla_data: string;
  seggi_costituzione: number;
  seggi_costituzione_alla_data: string;
  costituito_dopo: boolean;
  aggiornato_il: string;
  ultimo_dato: { camera: string | null; senato: string | null };
  membri: Membro[];
  denominazioni: DenominazioneAllaData[];
  temi: { id: string; nome: string }[];
  principali: VotazioneGruppo[];
  /** Votazioni con una posizione del gruppo per tema (profili dell'export): numero di «Tutte le votazioni» per tema. */
  nTutteTema: Record<string, number>;
  nPrincipaliTema: Record<string, number>;
  nTutte: number;
  /** File delle posizioni su tutte le votazioni, serviti dalla build in /dati/ (null = non esportati). */
  filePosizioni: string | null;
}

const altro = (id: string | null, d: string | null): AltroGruppo | null => {
  if (!id) return null;
  const g = leggiGruppo(id);
  const oggi = g.membri_oggi_alla_data;
  const attuale = denominazioneAl(g.denominazioni_alla_data, oggi, oggi)?.nome ?? g.nome;
  const breve = g.nome_breve ?? g.nome;
  const den = d ? denominazioneAl(g.denominazioni_alla_data, d, oggi) : null;
  // nome alla data: il nome breve approvato del periodo se c'è (D-106, D-110), altrimenti la denominazione ufficiale
  const alla = den && den.nome !== attuale ? den.nome_breve ?? den.nome : null;
  return { id, breve, href: hrefGruppo(id), nomeAllaData: alla && alla !== breve ? alla : null };
};

let catalogo: Map<string, { e: "a" | "r" | null; t: string | null; titolo: string | null; o: string; u: string; d: string }> | undefined;
/** Righe del catalogo delle votazioni (votazioni/catalogo/<ramo>-NNN.json), lette una volta per build. */
export function rigaCatalogo(id: string) {
  if (!catalogo) {
    catalogo = new Map();
    for (const ramo of ["camera", "senato"] as Ramo[]) {
      const primo = leggi<BloccoCatalogo>(`votazioni/catalogo/${ramo}-001.json`);
      for (let n = 1; n <= primo.n_blocchi; n++) {
        const b = n === 1 ? primo : leggi<BloccoCatalogo>(`votazioni/catalogo/${ramo}-${String(n).padStart(3, "0")}.json`);
        for (const v of b.votazioni) catalogo.set(v.i, { e: v.e, t: v.t, titolo: v.k === null ? null : b.titoli[v.k], o: v.o, u: v.u, d: v.d });
      }
    }
  }
  const r = catalogo.get(id);
  if (!r) throw new ErroreDati(`votazioni/catalogo: votazione ${id} mancante`);
  return r;
}

export const ESITO_CATALOGO = { a: "approvata", r: "respinta" } as const;
const ESITO = ESITO_CATALOGO;
const giornoDopo = (d: string) => { const x = new Date(`${d}T12:00:00Z`); x.setUTCDate(x.getUTCDate() + 1); return x.toISOString().slice(0, 10); };

export function leggiDatiGruppo(id: string): DatiGruppo {
  const g: PaginaGruppo = leggiGruppo(id);
  const meta = leggiMeta();
  const openpolis = new Set(meta.votazioni_openpolis.map((v) => v.votazione_id));
  const oggi = g.membri_oggi_alla_data;
  const breve = g.nome_breve ?? g.nome;

  const membri: Membro[] = g.percorsi_membri.map((p) => {
    const persona = leggiParlamentare(p.persona_id);
    return {
      id: p.persona_id, nome: persona.nome, cognome: persona.cognome, genere: persona.genere ?? null, href: hrefParlamentare(p.persona_id),
      blocco: p.blocco, ingresso: p.data_ingresso, provenienza: altro(p.provenienza_gruppo_id, p.data_ingresso), uscita: p.data_uscita,
      // la nuova adesione inizia il giorno dell'uscita o il giorno dopo: il nome alla data è quello del giorno dopo l'uscita
      destinazione: altro(p.destinazione_gruppo_id, p.data_uscita ? giornoDopo(p.data_uscita) : null), mandatoCessato: p.mandato_cessato_il,
    };
  });
  const oggiNome = denominazioneAl(g.denominazioni_alla_data, oggi, oggi)?.nome ?? g.nome;
  const principali: VotazioneGruppo[] = g.posizioni_principali.map((p) => {
    const r = rigaCatalogo(p.votazione_id);
    const alla = denominazioneAl(g.denominazioni_alla_data, r.d, oggi);
    return {
      id: p.votazione_id, ramo: g.ramo, data: r.d, titolo: r.titolo, oggetto: r.o, oggettoBreve: r.o, esito: r.e ? ESITO[r.e] : null,
      fonteUri: r.u, openpolis: openpolis.has(p.votazione_id), tema: r.t, posizione: p.posizione, conteggi: conteggiVotazione(p.votazione_id, "gruppo", id),
      // nome breve approvato del periodo (D-106, D-110), altrimenti la denominazione ufficiale; nulla se coincide con quello di oggi
      nomeAllaData: alla && alla.nome !== oggiNome && (alla.nome_breve ?? alla.nome) !== breve ? alla.nome_breve ?? alla.nome : null,
    };
  }).sort((a, b) => b.data.localeCompare(a.data) || b.id.localeCompare(a.id));

  const temi = elencaTemi().map((t) => ({ id: t, nome: leggiTema(t).tema.nome })).sort((a, b) => a.nome.localeCompare(b.nome, "it"));
  const conta = (solo: boolean) => Object.fromEntries(g.profili.filter((x) => x.solo_principali === solo && x.ramo === g.ramo && x.tema_id)
    .map((x) => [x.tema_id as string, x.n_votazioni]));

  return {
    id, ramo: g.ramo, breve, nome: g.nome, sigla: g.sigla, data_inizio: g.data_inizio, fonte_uri: g.fonte_uri,
    seggi: g.seggi, seggi_alla_data: oggi, seggi_costituzione: g.seggi_costituzione, seggi_costituzione_alla_data: g.seggi_costituzione_alla_data,
    costituito_dopo: g.motivo_membri_2022 === "gruppo_costituito_dopo_la_data",
    aggiornato_il: g.aggiornato_il, ultimo_dato: g.ultimo_dato, membri, denominazioni: g.denominazioni_alla_data, temi, principali,
    nTutteTema: conta(false), nPrincipaliTema: conta(true), nTutte: g.n_posizioni_tutte, filePosizioni: g.file_posizioni_tutte,
  };
}
