// Dati del profilo /parlamentari/<slug> (U4, perimetro ridotto di docs/15 §3 D8) e dell'elenco /parlamentari, preparati
// in fase di build dal file della persona (parlamentari/<slug>.json), dal ramo (rami/<ramo>.json → presenza mediana) e
// dall'indice delle votazioni principali. Il sito non ricalcola nessuna metrica (B10): percentuali e conteggi sono quelli
// dell'export; qui si scelgono solo le righe da mostrare e si traducono i codici in etichette.
import type { Espressione, Incarico, Motivo, Parlamentare, Posizione, Profilo, Ramo, Statistiche } from "@/types/data";
import { ErroreDati, leggiGruppo, leggiMeta, leggiParlamentare, leggiPartito, leggiRamo } from "./data";
import { denominazioneAl } from "./gruppi";
import { hrefGruppo, hrefPartito } from "./rotte";
import { CODICE_ESPRESSIONE, leggiPrincipali, leggiTemi } from "./votazioni";
import { sempreInMissione } from "./format";

export const NOME_RAMO: Record<Ramo, string> = { camera: "Camera dei deputati", senato: "Senato della Repubblica" };

/** Codici di una lettera della posizione del gruppo (payload compatto del componente client). */
export const CODICE_POSIZIONE: Record<Posizione, string> = { favorevole: "f", contrario: "c", astenuto: "a", diviso: "d", non_votante: "n", assente: "s" };

export interface RiferimentoGruppo { id: string; breve: string; nome: string; href: string | null }
export interface RiferimentoPartito { id: string; breve: string; nome: string; href: string | null }

export interface TappaGruppo {
  gruppo: RiferimentoGruppo;
  componente: string | null;
  dal: string;
  al: string | null;
}
export interface TappaPartito { partito: RiferimentoPartito | null; misto: boolean; dal: string; al: string }

export interface NumeriPresenza {
  /** Statistiche del ramo del mandato (mai ricalcolate). */
  s: Statistiche | null;
  /** Presenza mediana del ramo (rami/<ramo>.json → kpi.presenza_mediana). */
  mediana: number | null;
  nPersoneMediana: number | null;
  sempreInMissione: boolean;
  /** D-47 (Camera) e D-50 (Senato): nel periodo della presidenza presenza e allineamento non si mostrano. */
  presidenza: boolean;
}

/** Quote del profilo per tema di una persona (doc 04 §Profilo per tema): cinque quote, «diviso» non c'è per le persone. */
export interface QuoteTemaPersona { n: number; favorevoli: number; contrari: number; astenuti: number; assenti: number; non_votanti: number }
/** Profilo per tema della persona nel ramo del mandato (C, D-138): votazioni principali del tema e tutte; null = nessun profilo. */
export interface ProfiloTemaPersona { principali: QuoteTemaPersona | null; tutte: QuoteTemaPersona | null }

/** Testo delle prime righe (le più recenti), già nell'HTML statico (stessa forma di /dati/votazioni/principali.json). */
export interface TestoVoto { d: string; t: string | null; o: string; e: "approvata" | "respinta" | null }

export interface DatiProfilo {
  id: string;
  nome: string;
  cognome: string;
  genere: string | null;
  ramo: Ramo;
  inCarica: boolean;
  dataInizio: string;
  dataFine: string | null;
  motivoFine: string | null;
  circoscrizione: string | null;
  collegio: string | null;
  fonteUri: string | null;
  aggiornato_il: string;
  ultimoDato: string | null;
  gruppo: TappaGruppo | null;
  partito: TappaPartito | null;
  gruppi: TappaGruppo[];
  partiti: TappaPartito[];
  incarichi: Incarico[];
  incarichiGoverno: Incarico[];
  presenza: NumeriPresenza;
  /** Votazioni principali in forma compatta (componente VotiPrincipaliProfilo): id dalla più recente, 3 codici per voto. */
  voti: { ids: string[]; codici: string; diversi: number[] };
  gruppiVoti: { breve: string; nome: string }[];
  testi: Record<string, TestoVoto>;
  conteggi: { codice: string; n: number }[];
  /** Filtro per tema (C, D-138): temi dell'export, tema di ogni votazione principale (un carattere per voto: indice
   * in `temi` in base 36, «-» senza tema), profili per tema del file della persona, soglia «Pochi dati» (D-76, D-85). */
  temi: { id: string; nome: string }[];
  temiVoti: string;
  profiliTema: Record<string, ProfiloTemaPersona>;
  sogliaPochiDati: number;
  /** Atti presentati (D-120): solo i due numeri dell'export, niente elenco nella pagina; null se il campo manca. */
  atti: { primo: number | null; cofirmatario: number | null };
}

/** Righe delle votazioni principali già scritte nell'HTML; le altre si caricano su richiesta (/dati/votazioni/principali.json). */
export const VOTI_STATICI = 10;

const rifGruppo = (id: string, d?: string): RiferimentoGruppo => {
  const g = leggiGruppo(id);
  const oggi = g.membri_oggi_alla_data;
  // nome breve alla data (D-104, D-106) quando il periodo ne ha uno approvato, altrimenti quello di oggi
  const alla = d ? denominazioneAl(g.denominazioni_alla_data, d, oggi) : null;
  return { id, breve: alla?.nome_breve ?? g.nome_breve ?? g.nome, nome: alla?.nome ?? g.nome, href: hrefGruppo(id) };
};
const rifPartito = (id: string): RiferimentoPartito => {
  const p = leggiPartito(id);
  return { id, breve: p.nome_breve ?? p.sigla ?? p.nome, nome: p.nome, href: hrefPartito(id) };
};

export function leggiDatiProfilo(slug: string): DatiProfilo {
  const p: Parlamentare = leggiParlamentare(slug);
  const mandati = [...p.mandati].sort((a, b) => a.data_inizio.localeCompare(b.data_inizio));
  if (!mandati.length) throw new Error(`[dati] parlamentari/${slug}.json: nessun mandato`);
  const ultimo = mandati[mandati.length - 1];
  const ramo = ultimo.ramo;

  const gruppi: TappaGruppo[] = [...p.adesioni].sort((a, b) => a.data_inizio.localeCompare(b.data_inizio))
    .map((a) => ({ gruppo: rifGruppo(a.gruppo_id), componente: a.componente, dal: a.data_inizio, al: a.data_fine }));
  const partiti: TappaPartito[] = [...p.partiti].sort((a, b) => a.dal.localeCompare(b.dal))
    .map((x) => ({ partito: x.partito_id ? rifPartito(x.partito_id) : null, misto: x.stato_partito === "misto_nessuna_componente", dal: x.dal, al: x.al }));

  const r = leggiRamo(ramo);
  const s = p.statistiche.find((x) => x.ramo === ramo) ?? null;
  const presidenza = p.presidenze_assemblea.some((x) => x.ramo === ramo) && s?.motivo === "presidenza_assemblea";

  const principali = new Map(leggiPrincipali().map((v) => [v.id, v]));
  const gruppiVoti: { breve: string; nome: string }[] = [];
  const chiaviGruppi = new Map<string, number>();
  const righe = p.voti_principali.map((v) => {
    const riga = principali.get(v.votazione_id);
    if (!riga) throw new Error(`[dati] parlamentari/${slug}.json: votazione principale ${v.votazione_id} assente dall'indice`);
    let k = -1;
    if (v.gruppo_id) {
      const g = rifGruppo(v.gruppo_id, riga.data);
      const chiave = `${g.breve}\u0000${g.nome}`;
      if (!chiaviGruppi.has(chiave)) { chiaviGruppi.set(chiave, gruppiVoti.length); gruppiVoti.push({ breve: g.breve, nome: g.nome }); }
      k = chiaviGruppi.get(chiave)!;
    }
    if (k > 35) throw new Error(`[dati] parlamentari/${slug}.json: troppi gruppi diversi per la codifica compatta`);
    const pos = v.motivo === "voto_segreto" ? "x" : v.posizione_gruppo ? CODICE_POSIZIONE[v.posizione_gruppo] : "-";
    return { riga, codice: `${CODICE_ESPRESSIONE[v.espressione as Espressione]}${pos}${k < 0 ? "-" : k.toString(36)}`, diverso: v.diverso_dal_gruppo === true };
  }).sort((a, b) => b.riga.data.localeCompare(a.riga.data) || b.riga.id.localeCompare(a.riga.id));
  const voti = { ids: righe.map((x) => x.riga.id), codici: righe.map((x) => x.codice).join(""), diversi: righe.flatMap((x, j) => (x.diverso ? [j] : [])) };

  const temi = leggiTemi();
  if (temi.length > 36) throw new ErroreDati("troppi temi per la codifica compatta del profilo");
  const indiceTema = new Map(temi.map((t, j) => [t.id, j.toString(36)]));
  const temiVoti = righe.map(({ riga: x }) => {
    if (x.tema_id === null) return "-";
    const c = indiceTema.get(x.tema_id);
    if (c === undefined) throw new ErroreDati(`votazioni/indice: tema ${x.tema_id} di ${x.id} assente dai temi dell'export`);
    return c;
  }).join("");
  // profili del ramo del mandato, come le statistiche (il sito non ricalcola nulla, B10)
  const quoteDi = (x: Profilo | undefined): QuoteTemaPersona | null => (x && x.n_votazioni > 0
    ? { n: x.n_votazioni, favorevoli: x.pct_favorevole, contrari: x.pct_contrario, astenuti: x.pct_astenuto, assenti: x.pct_assente, non_votanti: x.pct_non_votante }
    : null);
  const profiliTema: Record<string, ProfiloTemaPersona> = {};
  for (const t of temi) {
    const del = (solo: boolean) => p.profili.find((x) => x.ramo === ramo && x.tema_id === t.id && x.solo_principali === solo);
    profiliTema[t.id] = { principali: quoteDi(del(true)), tutte: quoteDi(del(false)) };
  }
  const sogliaPochiDati = leggiMeta().soglie.pochi_dati;
  if (sogliaPochiDati === undefined) throw new ErroreDati("meta.json: soglie.pochi_dati mancante (D-85)");

  const testi: Record<string, TestoVoto> = {};
  for (const { riga: x } of righe.slice(0, VOTI_STATICI)) testi[x.id] = { d: x.data, t: x.titolo_breve, o: x.oggetto_breve, e: x.esito };
  const conteggi = new Map<string, number>();
  for (const x of righe) conteggi.set(x.codice[0], (conteggi.get(x.codice[0]) ?? 0) + 1);

  return {
    id: p.id, nome: p.nome, cognome: p.cognome, genere: p.genere ?? null, ramo,
    inCarica: ultimo.data_fine === null, dataInizio: mandati[0].data_inizio, dataFine: ultimo.data_fine, motivoFine: ultimo.motivo_fine,
    circoscrizione: ultimo.circoscrizione, collegio: ultimo.collegio, fonteUri: p.fonte_uri,
    aggiornato_il: p.aggiornato_il, ultimoDato: p.ultimo_dato[ramo],
    gruppo: gruppi.length ? gruppi[gruppi.length - 1] : null,
    partito: partiti.length ? partiti[partiti.length - 1] : null,
    gruppi, partiti,
    incarichi: p.incarichi.filter((i) => i.tipo !== "governo"),
    incarichiGoverno: p.incarichi.filter((i) => i.tipo === "governo"),
    atti: { primo: p.n_atti_primo_firmatario ?? null, cofirmatario: p.n_atti_cofirmatario ?? null },
    presenza: { s, mediana: r.kpi.presenza_mediana, nPersoneMediana: r.kpi.n_persone_presenza, sempreInMissione: sempreInMissione(s), presidenza },
    voti, gruppiVoti, testi,
    temi, temiVoti, profiliTema, sogliaPochiDati,
    conteggi: [...conteggi].map(([codice, n]) => ({ codice, n })),
  };
}

export type { Motivo };
