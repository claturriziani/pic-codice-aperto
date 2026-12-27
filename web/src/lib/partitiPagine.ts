// Dati delle pagine /partiti e /partiti/<id> (U4, D-96 D1: versione ridotta, niente affinità né heatmap), preparati in
// fase di build da partiti/<id>.json. Nessuna metrica ricalcolata (B10): posizioni e quote sono quelle dell'export; i numeri dei
// parlamentari sono conteggi delle righe di `membri` (persone con il partito nell'ultima votazione del ramo).
import type { PaginaPartito, PeriodoGoverno, Posizione, Ramo } from "@/types/data";
import { elencaPartiti, elencaTemi, leggiCoalizione, leggiGruppo, leggiIndiceParlamentari, leggiMeta, leggiPartito, leggiTema } from "./data";
import { conteggiVotazione, ESITO_CATALOGO, rigaCatalogo, type VotazioneGruppo } from "./gruppi";
import { hrefGruppo, hrefParlamentare, hrefPartito } from "./rotte";

export const RAMI_PAGINA: Ramo[] = ["camera", "senato"];

export interface MembroPartito {
  id: string; nome: string; cognome: string; ramo: Ramo; href: string | null;
  /** Gruppo attuale della persona (parlamentari/index.json), nome breve. */
  gruppo: string | null;
  dal: string; al: string;
  /** Con il partito nell'ultima votazione del ramo (al = ultimo_dato del ramo). */
  attuale: boolean;
}

export interface GruppoDelPartito {
  id: string; breve: string; href: string | null; componente: string | null; dal: string | null; al: string | null; ramo: Ramo;
  /** Seggi del gruppo oggi (gruppi/<id>.json), solo se il partito è associato oggi al gruppo intero; null altrimenti. */
  seggi: number | null;
}

export interface DatiPartito {
  id: string; breve: string; nome: string; sigla: string | null; href: string | null;
  governo: { ruolo: PeriodoGoverno["ruolo"]; dal: string; al: string | null }[];
  /** Coalizione elettorale 2022 del partito (coalizione_2022_id → coalizioni/<id>.json), nome dall'export; null se manca. */
  coalizione: string | null;
  gruppi: GruppoDelPartito[];
  membri: MembroPartito[];
  /** Parlamentari con il partito nell'ultima votazione, per ramo (conteggio delle righe di `membri`). */
  attuali: Record<Ramo, number>;
  ultimoDato: Record<Ramo, string | null>;
  aggiornato_il: string;
}

let persone: Map<string, { nome: string; cognome: string; gruppo_id: string | null }> | undefined;
const indicePersone = () =>
  (persone ??= new Map(leggiIndiceParlamentari().parlamentari.map((p) => [p.id, { nome: p.nome, cognome: p.cognome, gruppo_id: p.gruppo_id }])));
const breveGruppo = (id: string) => { const g = leggiGruppo(id); return g.nome_breve ?? g.nome; };
/** Ordine alfabetico per cognome e nome (D-94), come nelle pagine dei gruppi. */
export const perCognome = (a: { cognome: string; nome: string }, b: { cognome: string; nome: string }) =>
  a.cognome.localeCompare(b.cognome, "it", { sensitivity: "base" }) || a.nome.localeCompare(b.nome, "it", { sensitivity: "base" });

export function leggiDatiPartito(id: string): DatiPartito {
  const p: PaginaPartito = leggiPartito(id);
  const ind = indicePersone();
  const ultimo = { camera: p.ultimo_dato.camera, senato: p.ultimo_dato.senato };
  const membri: MembroPartito[] = p.membri.map((m) => {
    const x = ind.get(m.persona_id);
    if (!x) throw new Error(`[dati] partiti/${id}.json: persona ${m.persona_id} assente da parlamentari/index.json`);
    return {
      id: m.persona_id, nome: x.nome, cognome: x.cognome, ramo: m.ramo, href: hrefParlamentare(m.persona_id),
      gruppo: x.gruppo_id ? breveGruppo(x.gruppo_id) : null, dal: m.dal, al: m.al, attuale: m.al === ultimo[m.ramo],
    };
  }).sort(perCognome);
  const attuali = { camera: 0, senato: 0 } as Record<Ramo, number>;
  for (const m of membri) if (m.attuale) attuali[m.ramo]++;
  return {
    id, breve: p.nome_breve ?? p.sigla ?? p.nome, nome: p.nome, sigla: p.sigla, href: hrefPartito(id),
    governo: p.periodi_governo.map((g) => ({ ruolo: g.ruolo, dal: g.data_inizio, al: g.data_fine })),
    coalizione: p.coalizione_2022_id ? leggiCoalizione(p.coalizione_2022_id).nome : null,
    gruppi: p.gruppi.map((g) => {
      const gr = leggiGruppo(g.gruppo_id);
      return {
        id: g.gruppo_id, breve: breveGruppo(g.gruppo_id), href: hrefGruppo(g.gruppo_id), componente: g.componente, dal: g.data_inizio, al: g.data_fine, ramo: gr.ramo,
        seggi: g.componente === null && g.data_fine === null ? gr.seggi : null,
      };
    }),
    membri, attuali, ultimoDato: ultimo, aggiornato_il: p.aggiornato_il,
  };
}

/** Elenco /partiti: in ordine alfabetico del nome breve. */
export function leggiElencoPartiti(): DatiPartito[] {
  return elencaPartiti().map(leggiDatiPartito).sort((a, b) => a.breve.localeCompare(b.breve, "it", { sensitivity: "base" }));
}

let temi: { id: string; nome: string }[] | undefined;
export const temiOrdinati = () =>
  (temi ??= elencaTemi().map((t) => ({ id: t, nome: leggiTema(t).tema.nome })).sort((a, b) => a.nome.localeCompare(b.nome, "it")));

/** Righe delle votazioni principali con la posizione di un soggetto (formato unico, dal catalogo dell'export). */
export function righePosizioni(posizioni: { votazione_id: string; posizione: Posizione | null; motivo: string | null }[], partitoId?: string): VotazioneGruppo[] {
  const op = new Set(leggiMeta().votazioni_openpolis.map((v) => v.votazione_id));
  return posizioni.map((x) => {
    const r = rigaCatalogo(x.votazione_id);
    const ramo = x.votazione_id.startsWith("senato_") ? "senato" : "camera";
    return {
      id: x.votazione_id, ramo, data: r.d, titolo: r.titolo, oggetto: r.o, oggettoBreve: r.o, esito: r.e ? ESITO_CATALOGO[r.e] : null,
      fonteUri: r.u, openpolis: op.has(x.votazione_id), tema: r.t, posizione: x.posizione, nomeAllaData: null,
      ...(partitoId ? { conteggi: conteggiVotazione(x.votazione_id, "partito", partitoId) } : {}),
    } satisfies VotazioneGruppo;
  }).sort((a, b) => b.data.localeCompare(a.data) || b.id.localeCompare(a.id));
}
